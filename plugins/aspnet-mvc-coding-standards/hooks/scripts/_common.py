#!/usr/bin/env python3
"""
Shared helpers for the ASP.NET Core MVC coding-standards hooks.

Every hook script:
  - reads the PreToolUse JSON payload from stdin,
  - FAILS OPEN (exit 0) on anything it can't parse or doesn't understand,
  - exits 2 with a human-readable reason on stderr to block a tool call, so Claude can read
    the reason, fix the problem, and retry without the user having to intervene.
"""
import json
import re
import sys

WRITE_TOOLS = ("Write", "create_file")
EDIT_TOOLS = ("Edit", "str_replace", "MultiEdit")
FILE_TOOLS = WRITE_TOOLS + EDIT_TOOLS


def read_payload():
    """Return the parsed hook payload, or exit 0 (fail open) if it isn't valid JSON."""
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            sys.exit(0)
        return payload
    except Exception:
        sys.exit(0)


def norm_path(path: str) -> str:
    """Normalise Windows separators so path checks work the same on every OS."""
    return (path or "").replace("\\", "/")


def file_change(payload: dict):
    """
    Return (path, text, is_full_write) for a file-writing tool call, or (None, None, False).

    - Write/create_file: text is the whole new file content, is_full_write=True.
    - Edit/str_replace: text is the replacement snippet, is_full_write=False.
    - MultiEdit: text is every replacement snippet joined by newlines, is_full_write=False.
    """
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}
    if tool_name not in FILE_TOOLS:
        return None, None, False

    path = norm_path(tool_input.get("file_path") or tool_input.get("path") or "")

    if tool_name in WRITE_TOOLS:
        text = tool_input.get("content") or tool_input.get("file_text") or ""
        return path, text, True

    if tool_name == "MultiEdit":
        edits = tool_input.get("edits") or []
        parts = [(e or {}).get("new_string") or "" for e in edits if isinstance(e, dict)]
        return path, "\n".join(parts), False

    text = tool_input.get("new_string") or tool_input.get("new_str") or ""
    return path, text, False


def bash_command(payload: dict) -> str:
    if payload.get("tool_name", "") != "Bash":
        return ""
    return (payload.get("tool_input", {}) or {}).get("command", "") or ""


def strip_line_comment(line: str) -> str:
    """Drop a trailing // comment (naive: ignores // inside strings, good enough for heuristics)."""
    stripped = line.lstrip()
    if stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("/*"):
        return ""
    idx = line.find("//")
    if idx >= 0 and '"' not in line[:idx]:
        return line[:idx]
    return line


def block(header: str, findings, footer: str):
    """Write a standard blocking message and exit 2."""
    lines = [header]
    for item in findings:
        if isinstance(item, tuple) and len(item) == 3:
            lineno, snippet, why = item
            lines.append(f"  - line ~{lineno}: {why}\n      {snippet}")
        else:
            lines.append(f"  - {item}")
    if footer:
        lines.append("\n" + footer)
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(2)


def run(main_fn):
    """Run a hook's main(), failing open on any unexpected exception (but not on sys.exit)."""
    try:
        main_fn()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
    sys.exit(0)


def git_subcommands(command: str):
    """Split a shell command on && / ; / || so 'cd x && git commit ...' is still seen."""
    return [part.strip() for part in re.split(r"&&|\|\||;", command) if part.strip()]
