#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces Cognine ASP.NET Core MVC Coding Standards (Commit Message Standards):

    <TICKET>: <type>: <short present-tense description>     (subject line max 72 chars)

    Allowed types: feat, fix, refactor, test, chore, docs, perf
    e.g.  JIRA-1234: feat: add paginated employee list with department filter

Also rejects:
  - placeholder messages ("fix bug", "minor changes", "wip", ...), which the standard calls out;
  - past-tense descriptions ("added ...", "fixed ...") — the standard requires present tense.

Understands -m "..." / -m '...' / --message=..., and the common
-m "$(cat <<'EOF' ... EOF)" heredoc form. If no message is visible on the command line
(interactive editor), the hook can't see it and allows the call.

Exit 0 -> allow. Exit 2 -> block; stderr reason surfaced to Claude so it can rewrite and retry.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, bash_command, run  # noqa: E402

ALLOWED_TYPES = ("feat", "fix", "refactor", "test", "chore", "docs", "perf")

SUBJECT_RE = re.compile(
    r"^[A-Z][A-Z0-9]*-\d+:\s(" + "|".join(ALLOWED_TYPES) + r"):\s\S.{3,}$"
)

BANNED_DESCRIPTIONS = {
    "wip", "fix bug", "fix bugs", "bug fix", "minor changes", "minor change", "misc",
    "update", "updates", "changes", "fixed stuff", "fix stuff", "temp", "tmp", "test",
}

PAST_TENSE_STARTS = {
    "added", "fixed", "updated", "removed", "changed", "implemented", "refactored",
    "created", "deleted", "renamed", "moved", "improved", "upgraded", "resolved",
    "corrected", "extracted", "simplified", "introduced", "replaced", "cleaned",
}


def extract_messages(command: str):
    messages = []
    pattern = re.compile(r"(?:-m|--message)(?:\s+|=)(\"((?:[^\"\\]|\\.)*)\"|'([^']*)')", re.S)
    for m in pattern.finditer(command):
        msg = m.group(2) if m.group(2) is not None else m.group(3)
        messages.append(unwrap_heredoc(msg))
    return messages


def unwrap_heredoc(msg: str) -> str:
    """Turn '$(cat <<'EOF'\\nsubject\\n\\nbody\\nEOF\\n)' into 'subject\\n\\nbody'."""
    m = re.match(r"^\s*\$\(cat\s+<<-?\s*['\"]?(\w+)['\"]?\s*\n(.*?)\n\s*\1\s*\n?\s*\)\s*$", msg, re.S)
    return m.group(2) if m else msg


def subject_problems(subject: str):
    if not subject:
        return ["The commit message is empty."]
    if len(subject) > 72:
        return [f"Subject line is {len(subject)} characters — must be 72 or fewer."]

    m = SUBJECT_RE.match(subject)
    if not m:
        bare = subject.lower().strip(" .")
        if bare in BANNED_DESCRIPTIONS:
            return [f'"{subject}" is a vague placeholder message (the standard explicitly forbids '
                    'messages like "fix bug" or "minor changes").']
        return [f'"{subject}" does not match <TICKET>: <type>: <description>, or is missing '
                "the mandatory ticket reference."]

    description = subject.split(":", 2)[2].strip()
    problems = []
    if description.lower().strip(" .") in BANNED_DESCRIPTIONS:
        problems.append(f'Description "{description}" is too vague to understand without the diff.')
    first_word = description.split()[0].lower() if description.split() else ""
    if first_word in PAST_TENSE_STARTS:
        problems.append(
            f'Description starts with past tense "{first_word}" — the standard requires present '
            'tense ("add feature", not "added feature"; likewise fix, update, remove).'
        )
    return problems


def main():
    payload = read_payload()
    command = bash_command(payload)
    if not re.search(r"\bgit\s+commit\b", command):
        sys.exit(0)

    messages = extract_messages(command)
    if not messages:
        sys.exit(0)  # editor / -F file / --no-edit amend: nothing visible to check

    first = messages[0].strip()
    subject = first.splitlines()[0].strip() if first else ""
    problems = subject_problems(subject)
    if not problems:
        sys.exit(0)

    sys.stderr.write(
        "Cognine ASP.NET Core MVC Coding Standards (Commit Message Standards) "
        "blocked this commit:\n"
        + "\n".join(f"  - {p}" for p in problems)
        + "\n\nRequired: <TICKET>: <type>: <short present-tense description> (max 72 chars)\n"
        "Types: " + ", ".join(ALLOWED_TYPES) + "\n"
        "Examples:\n"
        "  JIRA-1234: feat: add paginated employee list with department filter\n"
        "  BUG-567: fix: correct date format on payslip report\n"
        "  JIRA-4102: chore: upgrade NuGet packages to latest stable versions\n"
        "Add a second -m with a body paragraph if the WHY isn't obvious.\n"
        "If you don't know the ticket ID, ask the user — never invent one.\n"
    )
    sys.exit(2)


if __name__ == "__main__":
    run(main)
