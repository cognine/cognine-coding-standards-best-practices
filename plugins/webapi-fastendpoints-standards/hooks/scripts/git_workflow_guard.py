#!/usr/bin/env python3
"""
git_workflow_guard.py

Fires on: PreToolUse / Bash.

Enforces the mechanical parts of the branching/merging standards:
  - Commit messages must reference a ticket and use a recognised type
    prefix: "<TICKET-ID>: <type>: <description>", subject line <=72 chars.
  - New branches must follow one of: feature/*, bugfix/*, hotfix/*,
    release/v{major}.{minor}.{patch}.
  - Direct `git commit` or `git push` to main/develop is blocked --
    changes must go through a Pull Request.

This hook only inspects the Bash command text Claude is about to run; it
does not replace real server-side branch protection.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hookutil import read_input, allow, block, get_tool_name, get_tool_input, get_cwd  # noqa: E402

PROTECTED_BRANCHES = {"main", "develop"}

TICKET_TYPE_SUBJECT_RE = re.compile(
    r"^[A-Za-z][A-Za-z0-9]*-\d+:\s*(feat|fix|refactor|test|chore|docs|perf):\s*\S.+$"
)

BRANCH_PATTERNS = [
    re.compile(r"^feature/[A-Za-z][A-Za-z0-9]*-\d+-[a-z0-9][a-z0-9-]*$"),
    re.compile(r"^bugfix/[A-Za-z][A-Za-z0-9]*-\d+-[a-z0-9][a-z0-9-]*$"),
    re.compile(r"^hotfix/[A-Za-z][A-Za-z0-9]*-\d+-[a-z0-9][a-z0-9-]*$"),
    re.compile(r"^release/v\d+\.\d+\.\d+$"),
]
BRANCH_HELP = (
    "  feature/{TICKET}-{short-desc}   e.g. feature/JIRA-1234-employee-search\n"
    "  bugfix/{TICKET}-{short-desc}    e.g. bugfix/BUG-567-null-approver\n"
    "  hotfix/{TICKET}-{short-desc}    e.g. hotfix/HF-12-payroll-crash\n"
    "  release/v{major}.{minor}.{patch} e.g. release/v2.1.0"
)


def get_current_branch(cwd):
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=cwd, capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


def extract_commit_subject(command):
    # Handles -m "subject" / -m 'subject' as the first -m occurrence.
    m = re.search(r"-m\s+(\"([^\"]*)\"|'([^']*)')", command)
    if not m:
        return None
    return m.group(2) if m.group(2) is not None else m.group(3)


def extract_new_branch_name(command):
    m = re.search(r"git\s+checkout\s+-b\s+([^\s]+)", command)
    if m:
        return m.group(1)
    m = re.search(r"git\s+switch\s+-c\s+([^\s]+)", command)
    if m:
        return m.group(1)
    m = re.search(r"git\s+branch\s+([^\s]+)\s*$", command)
    if m:
        return m.group(1)
    return None


def extract_push_target_branch(command, cwd):
    # `git push origin <branch>` / `git push origin HEAD:<branch>`
    m = re.search(r"git\s+push\s+(?:-\S+\s+)*[\w.\-@:/]+\s+([^\s]+)", command)
    if m:
        target = m.group(1)
        target = target.split(":")[-1]  # handle HEAD:branch or local:remote
        return target
    # bare `git push` -> pushes current branch
    if re.search(r"git\s+push\s*$", command.strip()) or re.search(r"git\s+push\s+-\S+\s*$", command.strip()):
        return get_current_branch(cwd)
    return None


def main():
    payload = read_input()
    tool_name = get_tool_name(payload)
    tool_input = get_tool_input(payload)
    cwd = get_cwd(payload)

    if tool_name != "Bash":
        allow()

    command = tool_input.get("command", "") or ""
    if "git" not in command:
        allow()

    violations = []

    # --- New branch naming -------------------------------------------------
    if re.search(r"git\s+(checkout\s+-b|switch\s+-c|branch\s+\S)", command):
        branch = extract_new_branch_name(command)
        if branch and branch not in PROTECTED_BRANCHES:
            if not any(p.match(branch) for p in BRANCH_PATTERNS):
                violations.append(
                    f"Branch name '{branch}' doesn't match an approved pattern "
                    f"(Section 16.1, GitFlow Strategy). Expected one of:\n{BRANCH_HELP}"
                )

    # --- Commit message + protected-branch commit ---------------------------
    if re.search(r"git\s+commit\b", command):
        current_branch = get_current_branch(cwd)
        if current_branch in PROTECTED_BRANCHES:
            violations.append(
                f"Direct commit to protected branch '{current_branch}' is not allowed "
                "(Section 16.1/16.3): changes must go through a feature/bugfix/hotfix "
                "branch and a Pull Request."
            )
        if " -m " in f" {command} " or command.strip().endswith("-m"):
            subject = extract_commit_subject(command)
            if subject is not None:
                if not TICKET_TYPE_SUBJECT_RE.match(subject.strip()):
                    violations.append(
                        "Commit message doesn't match the required format "
                        '"<TICKET-ID>: <type>: <description>" (Section 16.2, Commit '
                        "Message Standards). Type must be one of: feat, fix, refactor, "
                        "test, chore, docs, perf.\n"
                        f'  Got:      "{subject}"\n'
                        '  Example:  "JIRA-1234: feat: add employee search endpoint"'
                    )
                elif len(subject.strip()) > 72:
                    violations.append(
                        f"Commit subject line is {len(subject.strip())} characters; "
                        "the standard requires <=72 characters (Section 16.2)."
                    )

    # --- Push to protected branch -------------------------------------------
    if re.search(r"git\s+push\b", command):
        target = extract_push_target_branch(command, cwd)
        if target in PROTECTED_BRANCHES:
            violations.append(
                f"Direct push to protected branch '{target}' is not allowed "
                "(Section 16.1/16.3): merge via a reviewed Pull Request instead."
            )

    if violations:
        block(
            "Git workflow standards violation:\n\n"
            + "\n\n".join(f"- {v}" for v in violations)
        )

    allow()


if __name__ == "__main__":
    main()
