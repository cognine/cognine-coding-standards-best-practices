#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces the GitFlow branch naming pattern, where each branch type uses its own ticket prefix:

    main
    develop
    feature/JIRA-{id}-{short-desc}
    bugfix/BUG-{id}-{short-desc}
    hotfix/HF-{id}-{short-desc}

Recognises: git checkout -b <name>, git switch -c <name>, git branch <name> (creation form).

Exit 0 -> allow. Exit 2 -> block, reason surfaced to Claude so it can pick a compliant name.
"""
import json
import re
import sys

BRANCH_CREATE_RE = re.compile(r"git\s+(?:checkout\s+-b|switch\s+-c|branch)\s+([^\s]+)")

PATTERNS = {
    "feature": re.compile(r"^feature/JIRA-\d+-[a-z0-9][a-z0-9\-]*$"),
    "bugfix": re.compile(r"^bugfix/BUG-\d+-[a-z0-9][a-z0-9\-]*$"),
    "hotfix": re.compile(r"^hotfix/HF-\d+-[a-z0-9][a-z0-9\-]*$"),
}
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

    if any(pattern.match(branch_name) for pattern in PATTERNS.values()):
        sys.exit(0)

    reason = (
        f'This branch name was blocked: "{branch_name}"\n\n'
        "Expected one of:\n"
        "  feature/JIRA-{id}-{short-desc}   e.g. feature/JIRA-1234-employee-search\n"
        "  bugfix/BUG-{id}-{short-desc}     e.g. bugfix/BUG-567-null-approver-ref\n"
        "  hotfix/HF-{id}-{short-desc}      e.g. hotfix/HF-42-payment-500\n\n"
        "Note the ticket prefix must match the branch type (JIRA- for feature, BUG- for "
        "bugfix, HF- for hotfix). Rename the branch and retry.\n"
        "Reminder: entity changes and their EF Core migrations must be committed together "
        "in this same branch — don't split them across branches."
    )
    sys.stderr.write(reason + "\n")
    sys.exit(2)


if __name__ == "__main__":
    main()
