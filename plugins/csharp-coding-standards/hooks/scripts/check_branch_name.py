#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces Cognine C# Coding Standards, Section 6.1 (Git Flow Branching Strategy) whenever
Claude creates a new git branch on the user's behalf.

Recognises:
  git checkout -b <name> [...]
  git switch -c <name> [...]
  git branch <name> [...]           (creation form, not the no-args "list branches" form)

Allowed patterns:
  main
  develop
  feature/{TICKET}-{kebab-description}
  bugfix/{TICKET}-{kebab-description}
  hotfix/{TICKET}-{kebab-description}
  release/{major}.{minor}.{patch}

Exit 0 -> allow. Exit 2 -> block, reason surfaced to Claude so it can pick a compliant name.
"""
import json
import re
import sys

BRANCH_CREATE_RE = re.compile(
    r"git\s+(?:checkout\s+-b|switch\s+-c|branch)\s+([^\s]+)"
)

TICKET_BRANCH_RE = re.compile(r"^(feature|bugfix|hotfix)/[A-Za-z]+-\d+-[a-z0-9][a-z0-9\-]*$")
RELEASE_BRANCH_RE = re.compile(r"^release/\d+\.\d+\.\d+$")
PERMANENT_BRANCHES = {"main", "develop"}


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    if payload.get("tool_name", "") != "Bash":
        sys.exit(0)

    command = payload.get("tool_input", {}).get("command", "") or ""

    match = BRANCH_CREATE_RE.search(command)
    if not match:
        sys.exit(0)

    branch_name = match.group(1).strip()

    if branch_name in PERMANENT_BRANCHES:
        sys.exit(0)

    if TICKET_BRANCH_RE.match(branch_name) or RELEASE_BRANCH_RE.match(branch_name):
        sys.exit(0)

    reason = (
        "Cognine C# Coding Standards, Section 6.1 (Git Flow Branching Strategy) blocked this "
        f"branch name: \"{branch_name}\"\n\n"
        "Expected one of:\n"
        "  feature/{TICKET}-{kebab-description}   e.g. feature/PROJ-123-bulk-order-import\n"
        "  bugfix/{TICKET}-{kebab-description}    e.g. bugfix/PROJ-456-null-ref-checkout\n"
        "  hotfix/{TICKET}-{kebab-description}    e.g. hotfix/PROJ-789-payment-500\n"
        "  release/{major}.{minor}.{patch}        e.g. release/2.1.0\n\n"
        "Rename the branch to match one of these patterns and retry."
    )
    sys.stderr.write(reason + "\n")
    sys.exit(2)


if __name__ == "__main__":
    main()
