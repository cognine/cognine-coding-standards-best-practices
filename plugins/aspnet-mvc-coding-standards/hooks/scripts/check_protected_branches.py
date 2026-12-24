#!/usr/bin/env python3
"""
PreToolUse hook — Bash matcher.

Enforces Cognine ASP.NET Core MVC Coding Standards:
  "main ... Protected — no direct push", "develop ... Protected — all changes via Pull Request
   only", and "Never commit directly to main or develop — always via a Pull Request."

Blocks:
  - `git commit` while the checked-out branch (in the payload's cwd) is main or develop;
  - `git push` whose destination is main/develop, or a bare `git push` while on main/develop.
Allows tag pushes (`git push origin v1.2.0`, `--tags`) and branch deletions of other branches.

If git isn't available or the branch can't be determined, the hook fails open.
"""
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, bash_command, run, git_subcommands  # noqa: E402

PROTECTED = {"main", "develop"}


def current_branch(cwd: str):
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=cwd or None, capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


def push_destinations(tokens):
    """Return the destination branch names of a `git push` token list ([] = default push)."""
    args = tokens[2:]
    if any(a in ("--tags", "--delete", "-d") for a in args):
        return None  # tag-only push or deletion: not a protected-branch write
    positional = [a for a in args if not a.startswith("-")]
    if len(positional) <= 1:
        return []  # `git push` / `git push origin` -> pushes current branch
    dests = []
    for refspec in positional[1:]:
        refspec = refspec.lstrip("+")
        dest = refspec.split(":", 1)[1] if ":" in refspec else refspec
        dest = re.sub(r"^refs/heads/", "", dest)
        if dest == "HEAD":
            dests.append("HEAD")
        elif dest:
            dests.append(dest)
    return dests


def main():
    payload = read_payload()
    command = bash_command(payload)
    if "git" not in command:
        sys.exit(0)
    cwd = payload.get("cwd") or ""

    problems = []
    for sub in git_subcommands(command):
        if re.match(r"^git\s+commit\b", sub):
            branch = current_branch(cwd)
            if branch in PROTECTED:
                problems.append(
                    f"You are on '{branch}'. Never commit directly to main or develop — create "
                    "a feature/bugfix/hotfix branch and merge via Pull Request."
                )
        elif re.match(r"^git\s+push\b", sub):
            try:
                tokens = shlex.split(sub)
            except ValueError:
                continue
            dests = push_destinations(tokens)
            if dests is None:
                continue
            if not dests or "HEAD" in dests:
                branch = current_branch(cwd)
                if branch in PROTECTED:
                    problems.append(f"This push would update '{branch}' directly.")
            for d in dests:
                if d in PROTECTED:
                    problems.append(f"This push targets protected branch '{d}'.")

    if not problems:
        sys.exit(0)

    sys.stderr.write(
        "Cognine ASP.NET Core MVC Coding Standards (Branching & Merging) blocked "
        "this git command:\n"
        + "\n".join(f"  - {p}" for p in problems)
        + "\n\nmain and develop are protected — all changes arrive via Pull Request (2 approvals, "
        "green CI). Push your feature/bugfix/hotfix/release branch instead and open a PR.\n"
    )
    sys.exit(2)


if __name__ == "__main__":
    run(main)
