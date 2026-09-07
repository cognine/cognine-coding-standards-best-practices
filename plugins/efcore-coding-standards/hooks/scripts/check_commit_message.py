#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces the commit message format for EF Core projects: a mandatory ticket reference,
followed by a type prefix, followed by a description:

    <TICKET-ID>: <type>: <short description>   (subject line max 72 chars)

Allowed types: feat, fix, refactor, test, chore, docs, perf.

Behaviour mirrors the standards document's own worked examples exactly (e.g.
"JIRA-1234: feat: add employee search by department").

Exit 0 -> allow. Exit 2 -> block; stderr reason is surfaced back to Claude so it can rewrite
the message and retry.

If no -m message is present (interactive editor commit), this hook cannot see the final
message and allows the call through unchanged.
"""
import json
import re
import sys

ALLOWED_TYPES = ("feat", "fix", "refactor", "test", "chore", "docs", "perf")

# <TICKET>: <type>: <description>
SUBJECT_RE = re.compile(
    r"^[A-Za-z]+-\d+:\s+(" + "|".join(ALLOWED_TYPES) + r"):\s+\S.{3,}$"
)

BANNED_EXACT = {"wip", "fix bug", "minor changes", "misc", "update", "updates", "fixed stuff"}


def extract_messages(command: str):
    messages = []
    for m in re.finditer(r"(?:-m|--message)\s*=?\s*(\"([^\"]*)\"|'([^']*)')", command):
        messages.append(m.group(2) if m.group(2) is not None else m.group(3))
    return messages


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    if payload.get("tool_name", "") != "Bash":
        sys.exit(0)

    command = payload.get("tool_input", {}).get("command", "") or ""
    if "git commit" not in command:
        sys.exit(0)

    if re.search(r"git commit\b.*--amend\b", command) and "-m" not in command:
        sys.exit(0)

    messages = extract_messages(command)
    if not messages:
        sys.exit(0)

    first_line = messages[0].strip().splitlines()[0] if messages[0].strip() else ""

    problems = []
    if not first_line:
        problems.append("The commit message is empty.")
    elif first_line.lower() in BANNED_EXACT:
        problems.append(f'"{first_line}" is a placeholder-style message with no real content.')
    elif len(first_line) > 72:
        problems.append(f"Subject line is {len(first_line)} characters — must be 72 or fewer.")
    elif not SUBJECT_RE.match(first_line):
        problems.append(
            f'"{first_line}" does not match the required '
            f"<TICKET-ID>: <type>: <description> format, or is missing a ticket reference."
        )

    if problems:
        reason = (
            "This commit was blocked for not matching the required message format:\n"
            + "\n".join(f"  - {p}" for p in problems)
            + "\n\nRequired format: <TICKET-ID>: <type>: <short description> (max 72 chars)\n"
            "Allowed types: " + ", ".join(ALLOWED_TYPES) + "\n"
            "Examples:\n"
            "  JIRA-1234: feat: add employee search by department\n"
            "  BUG-567: fix: null reference on empty leave request\n"
            "  JIRA-6012: perf: add AsNoTracking to list queries\n"
            "The ticket reference is mandatory — it's the single most important habit for "
            "traceability back to the work item.\n"
            "Rewrite the -m message and re-run the commit."
        )
        sys.stderr.write(reason + "\n")
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
