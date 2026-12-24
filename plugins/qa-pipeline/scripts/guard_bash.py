#!/usr/bin/env python3
"""PreToolUse hook (Bash and PowerShell): a shell command must not rewrite, delete or move an approved QA artifact or a run record.

guard_artifacts.py protects these files from the Write/Edit tools; this covers the shell (redirects, tee, sed -i, rm/mv/cp, Out-File, Set-Content, python open(..., 'w') ...).
It only ever restricts; it never approves anything. The plugin's own commands (python .../qa_core.py ..., validate_artifact.py, ...) are not touched: they write through the backend, which
is the one legitimate writer of run records. A command that merely READS a protected file is allowed. This is a safety net against accidents and a model's shortcut, not a security
boundary: a determined shell user can always get round a pattern check.
"""
import json
import re
import sys

sys.dont_write_bytecode = True   # never leave __pycache__ / .pyc beside the plugin (python -I ignores PYTHONDONTWRITEBYTECODE)

PROTECTED = re.compile(r"(run_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_[0-9a-f]+\.json|QA-Run-Report_[^\s'\"]*|run-package_[^\s'\"]*|QA_Plugin_Run_[^\s'\"]*|\.active-run\.json|(^|[\s/\\'\"])run\.json"
                       r"|[\w.-]*[._-]approved[._-][\w.-]*)", re.I)
# something that changes or removes a file; a plain `>` also matches `2>&1`, so that form is removed first
WRITER = re.compile(r"(?<![<\w])>{1,2}(?!&)|\btee\b|\bsed\s+(-[a-z]*i|--in-place)|\b(rm|mv|cp|del|erase|rd|rmdir|move|copy|ren|rename|truncate|dd|ln|install|chmod)\b"
                    r"|\b(Out-File|Set-Content|Add-Content|Clear-Content|Remove-Item|Move-Item|Copy-Item|Rename-Item|New-Item|Set-ItemProperty)\b"
                    r"|open\s*\([^)]*['\"][wax+]|write_text|write_bytes|\.write\(|json\.dump|os\.(remove|replace|rename|unlink)|shutil\.|pathlib", re.I)
OWN_TOOL = re.compile(r"^\s*(?:&\s*)?(?:\"?[\w:\\/.\- ]*?(?:python3?|py)(?:\.exe)?\"?)\s+(?:-[A-Za-z]+\s+)*[\"']?[^\s\"']*[\\/]?(qa_core|validate_artifact|build_run_report|discover_inputs|guard_artifacts|guard_bash)\.py\b", re.I)
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
# The pane calls the backend itself (never through the shell tool) and declares `--via pane` only for its own Approve button. A shell command that claims the pane channel is an attempt to approve without the person.
PANE_CLAIM = re.compile(r"\bqa_core\.py\b.*\bworkflow\b.*--via(?:\s+|=)['\"]?(?:pane|prompt)\b|\bqa_core\.py\b.*--via(?:\s+|=)['\"]?(?:pane|prompt)\b.*\bworkflow\b", re.I | re.S)


ENV_PREFIX = re.compile(r"^\s*(?:(?:export\s+)?[A-Za-z_]\w*=(?:'[^']*'|\"[^\"]*\"|\S*)\s+)+")


def _segments(cmd):
    """The command split at `&&`, `||`, `;` and new lines that are OUTSIDE quotes (a question text may hold any of them)."""
    out, cur, q = [], [], None
    i = 0
    while i < len(cmd):
        ch = cmd[i]
        if q:
            cur.append(ch)
            q = None if ch == q else q
        elif ch in "'\"":
            q = ch
            cur.append(ch)
        elif cmd.startswith(("&&", "||"), i):
            out.append("".join(cur))
            cur = []
            i += 2
            continue
        elif ch in ";\n":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur))
    return [x for x in out if x.strip()]


def _writes(seg):
    """Whether one command segment can write a file. In the plugin's own command (after any VAR=value prefix) quoted arguments are data: only an operator outside
    quotes (a redirect, a pipe into tee) counts. In any other command everything counts (a python -c script may write inside its quotes). Issue 13, 16 Dec 2026."""
    bare = ENV_PREFIX.sub("", seg)
    if OWN_TOOL.match(bare):
        return bool(WRITER.search(QUOTED.sub("''", bare)))
    return bool(WRITER.search(seg))


def violation(command):
    """The reason a command is refused, or '' when it is allowed."""
    if PANE_CLAIM.search(command or ""):
        return ("a shell command cannot claim the QA pane's or the answer dialog's channel (--via pane / --via prompt): an approval comes only from the Approve button of the pane, pressed by the person. "
                "Ask the question with `workflow ask --approval ...` and let the person answer it in the pane.")
    cmd = re.sub(r"\d?>&\d", "", command or "")
    if not PROTECTED.search(cmd):
        return ""
    if not any(_writes(seg) for seg in _segments(cmd)):
        return ""
    return ("this command would change or remove an approved QA artifact or a run record. Run records are written only by qa_core.py workflow ...; an approved artifact is never edited: "
            "write a new timestamped file for a revision and put it through the approval step.")


def main():
    try:
        payload = json.load(sys.stdin)
        command = (payload.get("tool_input") or {}).get("command") or ""
    except (ValueError, AttributeError):
        return 0
    why = violation(str(command))
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
