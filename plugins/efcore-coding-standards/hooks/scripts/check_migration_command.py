#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

The standard says `dotnet ef database update` must never target a shared/production database
— only local development. A hook can't reliably tell local and production apart from the
command text alone, so instead this hook makes Claude ask the user, once per session, and
remembers the answer for the rest of that session:

  1. First time `dotnet ef database update` is run in a session, this hook BLOCKS it and tells
     Claude to ask the user whether the target database is LOCAL or SHARED/PRODUCTION.
  2. If the user says LOCAL: Claude re-runs the exact same command with `CONFIRMED_LOCAL_DB=1`
     prefixed. This hook sees that marker, allows the command, and writes a per-session marker
     file so it won't ask again for the rest of this session.
  3. If the user says SHARED/PRODUCTION: Claude should NOT run `database update` at all —
     it should run `dotnet ef migrations script --idempotent` instead and hand the script to
     the DBA review process. (This hook still blocks `database update` either way if
     CONFIRMED_LOCAL_DB=1 isn't present — it never auto-allows a "production" answer.)

The session marker is keyed by the hook payload's session_id, stored under /tmp, so it's
scoped to one Claude session and doesn't persist across unrelated sessions or machines.

Exit 0 -> allow. Exit 2 -> block; stderr reason surfaced to Claude.
"""
import json
import os
import re
import sys
import tempfile

CONFIRM_TOKEN = "CONFIRMED_LOCAL_DB=1"
MARKER_DIR = os.path.join(tempfile.gettempdir(), "efcore-plugin-migration-confirmations")


def marker_path(session_id: str) -> str:
    safe_id = re.sub(r"[^A-Za-z0-9_\-]", "_", session_id or "unknown-session")
    return os.path.join(MARKER_DIR, f"{safe_id}.confirmed")


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    if payload.get("tool_name", "") != "Bash":
        sys.exit(0)

    command = payload.get("tool_input", {}).get("command", "") or ""
    if "dotnet ef database update" not in command:
        sys.exit(0)

    session_id = payload.get("session_id", "")
    marker = marker_path(session_id)

    # Already confirmed local earlier this session — allow without asking again.
    if os.path.exists(marker):
        sys.exit(0)

    if CONFIRM_TOKEN in command:
        os.makedirs(MARKER_DIR, exist_ok=True)
        with open(marker, "w") as f:
            f.write("local database confirmed for this session\n")
        sys.exit(0)

    reason = (
        "This `dotnet ef database update` command was blocked pending a confirmation.\n\n"
        "The standard requires never running `dotnet ef database update` against a "
        "shared/production database — only local development. Before proceeding:\n\n"
        "1. Ask the user directly: \"Is the target database for this migration your LOCAL "
        "development database, or a SHARED/PRODUCTION database?\"\n\n"
        "2. If the user says LOCAL:\n"
        f"   Re-run the exact same command with `{CONFIRM_TOKEN}` prefixed, e.g.:\n"
        f"     {CONFIRM_TOKEN} dotnet ef database update ...\n"
        "   This will be allowed, and you won't need to ask again for the rest of this "
        "session.\n\n"
        "3. If the user says SHARED/PRODUCTION (or is unsure):\n"
        "   Do NOT run `dotnet ef database update` at all. Instead run:\n"
        "     dotnet ef migrations script --idempotent --output Scripts/<name>.sql\n"
        "   and hand the generated script to the DBA review process — that is the only "
        "approved path for shared/production schema changes."
    )
    sys.stderr.write(reason + "\n")
    sys.exit(2)


if __name__ == "__main__":
    main()
