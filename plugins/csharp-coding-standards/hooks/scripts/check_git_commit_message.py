#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces Cognine C# Coding Standards, Section 6.2 (Commit Message Convention) and
Section 6.4 (Pull Request Checklist) whenever Claude runs `git commit` on the user's behalf.

Behaviour:
  - Only inspects Bash commands that invoke `git commit`.
  - Extracts every -m/--message value from the command line.
  - Validates the first line of the message against Conventional Commits:
        <type>(<scope>): <short imperative description>
    where <type> is one of: feat fix refactor test docs chore ci perf style build revert
  - Rejects well-known low-effort messages (e.g. "wip", "fixed stuff") even if no -m was used
    to build them, since these fail Section 6.4's PR checklist regardless of format.
  - Exit 0  -> allow the tool call.
  - Exit 2  -> block the tool call; stderr is surfaced back to Claude as the reason,
               so Claude can immediately rewrite the commit message and retry.

If the commit doesn't set a message via -m (e.g. it will open an interactive editor), this
hook cannot see the final message, so it allows the call through unchanged.
"""
import json
import re
import sys

CONVENTIONAL_TYPES = (
    "feat", "fix", "refactor", "test", "docs", "chore", "ci", "perf", "style", "build", "revert"
)

CONVENTIONAL_RE = re.compile(
    r"^(" + "|".join(CONVENTIONAL_TYPES) + r")(\([a-z0-9\-_.]+\))?:\s+\S.{4,}$"
)

BANNED_EXACT = {
    "wip", "fixed stuff", "fix stuff", "fixes", "fix", "update", "updates",
    "changes", "misc", "test", "asdf", "temp", "tmp", "checkpoint",
}


def extract_messages(command: str):
    """Pull every -m "..." / -m '...' / --message="..." value out of a git commit command."""
    messages = []
    # -m "..."  or  -m '...'
    for m in re.finditer(r"(?:-m|--message)\s*=?\s*(\"([^\"]*)\"|'([^']*)')", command):
        messages.append(m.group(2) if m.group(2) is not None else m.group(3))
    return messages


def looks_like_bare_ticket(message: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z]+-\d+\.?", message.strip()))


def looks_like_possessive_note(message: str) -> bool:
    # e.g. "John's changes", "Sarah's fix"
    return bool(re.match(r"^[A-Za-z]+'s\s+", message.strip()))


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        # Can't parse input — fail open rather than blocking unrelated tool calls.
        sys.exit(0)

    tool_name = payload.get("tool_name", "")
    if tool_name != "Bash":
        sys.exit(0)

    command = payload.get("tool_input", {}).get("command", "") or ""

    if "git commit" not in command:
        sys.exit(0)

    # Amend without -m just reuses the previous message — nothing new to validate.
    if re.search(r"git commit\b.*--amend\b", command) and "-m" not in command:
        sys.exit(0)

    messages = extract_messages(command)

    if not messages:
        # No -m found — probably opens $EDITOR interactively. We can't inspect that message,
        # so allow it through; the branch-protection PR review step is the backstop.
        sys.exit(0)

    first_line = messages[0].strip().splitlines()[0] if messages[0].strip() else ""

    problems = []

    if not first_line:
        problems.append("The commit message is empty.")
    elif first_line.lower() in BANNED_EXACT:
        problems.append(f'"{first_line}" is a placeholder-style message with no real content.')
    elif looks_like_bare_ticket(first_line):
        problems.append(
            f'"{first_line}" is just a ticket ID with no description of WHAT changed.'
        )
    elif looks_like_possessive_note(first_line):
        problems.append(f'"{first_line}" reads like a personal note, not a commit message.')
    elif not CONVENTIONAL_RE.match(first_line):
        problems.append(
            f'"{first_line}" does not follow Conventional Commits '
            f'(type(scope): description).'
        )

    if problems:
        reason = (
            "Cognine C# Coding Standards, Section 6.2 (Commit Message Convention) blocked this "
            "commit:\n"
            + "\n".join(f"  - {p}" for p in problems)
            + "\n\nUse: <type>(<scope>): <short imperative description>\n"
            "Allowed types: " + ", ".join(CONVENTIONAL_TYPES) + "\n"
            "Examples:\n"
            '  feat(orders): add bulk order import REST endpoint\n'
            '  fix(auth): handle expired refresh token with 401 instead of 500\n'
            '  refactor(domain): extract Address to a proper ValueObject\n'
            "Rewrite the -m message and re-run the commit."
        )
        sys.stderr.write(reason + "\n")
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
