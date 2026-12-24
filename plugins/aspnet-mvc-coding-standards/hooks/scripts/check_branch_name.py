#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces Cognine ASP.NET Core MVC Coding Standards (GitFlow Strategy) branch names:

    main | develop
    feature/JIRA-{id}-{short-desc}
    bugfix/BUG-{id}-{short-desc}
    hotfix/HF-{id}-{short-desc}
    release/v{major}.{minor}.{patch}

Recognises branch creation/rename via:
    git checkout -b <n> / -B <n>, git switch -c <n> / -C <n>,
    git branch <n> [start], git branch -m [old] <new>
and ignores git branch -d/-D/--list/-a/-r/-v and other non-creating forms.

Exit 0 -> allow. Exit 2 -> block with the expected patterns.
"""
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, bash_command, run, git_subcommands  # noqa: E402

PATTERNS = (
    re.compile(r"^feature/JIRA-\d+-[a-z0-9][a-z0-9\-]*$"),
    re.compile(r"^bugfix/BUG-\d+-[a-z0-9][a-z0-9\-]*$"),
    re.compile(r"^hotfix/HF-\d+-[a-z0-9][a-z0-9\-]*$"),
    re.compile(r"^release/v\d+\.\d+\.\d+$"),
)
PERMANENT = {"main", "develop"}
NON_CREATING_BRANCH_FLAGS = {
    "-d", "-D", "--delete", "-l", "--list", "-a", "--all", "-r", "--remotes", "-v", "-vv",
    "--verbose", "--show-current", "--contains", "--merged", "--no-merged", "-u",
    "--set-upstream-to", "--unset-upstream", "--edit-description", "-c", "-C", "--copy",
}


def branch_names(sub: str):
    try:
        tokens = shlex.split(sub)
    except ValueError:
        return []
    if len(tokens) < 3 or tokens[0] != "git":
        return []
    verb, args = tokens[1], tokens[2:]

    if verb == "checkout":
        for i, t in enumerate(args):
            if t in ("-b", "-B") and i + 1 < len(args):
                return [args[i + 1]]
        return []
    if verb == "switch":
        for i, t in enumerate(args):
            if t in ("-c", "-C", "--create", "--force-create") and i + 1 < len(args):
                return [args[i + 1]]
        return []
    if verb == "branch":
        if any(a in NON_CREATING_BRANCH_FLAGS for a in args):
            return []
        if any(a in ("-m", "-M", "--move") for a in args):
            positional = [a for a in args if not a.startswith("-")]
            return positional[-1:] if positional else []
        positional = [a for a in args if not a.startswith("-")]
        return positional[:1]
    return []


def main():
    payload = read_payload()
    command = bash_command(payload)
    if "git" not in command:
        sys.exit(0)

    bad = []
    for sub in git_subcommands(command):
        for name in branch_names(sub):
            if name in PERMANENT or any(p.match(name) for p in PATTERNS):
                continue
            bad.append(name)

    if not bad:
        sys.exit(0)

    sys.stderr.write(
        "Cognine ASP.NET Core MVC Coding Standards (GitFlow) blocked this branch "
        f"name: {', '.join(repr(b) for b in bad)}\n\n"
        "Expected one of:\n"
        "  feature/JIRA-{id}-{short-desc}   e.g. feature/JIRA-1234-employee-search  (from develop)\n"
        "  bugfix/BUG-{id}-{short-desc}     e.g. bugfix/BUG-567-payslip-date-format (from develop)\n"
        "  hotfix/HF-{id}-{short-desc}      e.g. hotfix/HF-42-login-redirect-loop   (from main)\n"
        "  release/v{major}.{minor}.{patch} e.g. release/v2.4.0                     (from develop)\n\n"
        "The ticket prefix must match the branch type; short-desc is lowercase kebab-case.\n"
        "If you don't know the ticket ID, ask the user rather than inventing one.\n"
    )
    sys.exit(2)


if __name__ == "__main__":
    run(main)
