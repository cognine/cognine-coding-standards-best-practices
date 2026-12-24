#!/usr/bin/env python3
"""
Shared helpers for the Blazor coding-standards hooks.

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


# ----------------------------------------------------------------------------- Blazor helpers
def _read(path):
    import os
    try:
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8", errors="ignore") as f:
                return f.read()
    except Exception:
        pass
    return None


def file_states(payload: dict):
    """
    Return (path, before, after, is_full_write) for a file-writing tool call.

    `after` is the WHOLE file as it will look after the call: for Edit/str_replace/MultiEdit the
    replacement is applied to the file on disk. If the file isn't on disk (or the old text isn't
    found) `after` falls back to the replacement snippet. `before` is the current file ("" if new).
    Hooks compare findings(before) with findings(after) and only block NEW violations, so an edit
    is never blamed for problems that already existed elsewhere in the file.
    """
    tool_name = payload.get("tool_name", "")
    ti = payload.get("tool_input", {}) or {}
    if tool_name not in FILE_TOOLS:
        return None, None, None, False
    path = norm_path(ti.get("file_path") or ti.get("path") or "")
    disk = _read(ti.get("file_path") or ti.get("path"))
    before = disk or ""
    if tool_name in WRITE_TOOLS:
        return path, before, ti.get("content") or ti.get("file_text") or "", True
    edits = ti.get("edits") if tool_name == "MultiEdit" else [
        {"old_string": ti.get("old_string", ti.get("old_str", "")),
         "new_string": ti.get("new_string", ti.get("new_str", ""))}]
    edits = [e for e in (edits or []) if isinstance(e, dict)]
    if disk is not None:
        after = disk
        ok = True
        for e in edits:
            old, new = e.get("old_string") or "", e.get("new_string") or ""
            if old and old in after:
                after = after.replace(old, new, 1)
            else:
                ok = False
        if ok:
            return path, before, after, False
    snippet = "\n".join((e.get("new_string") or "") for e in edits)
    return path, "", snippet, False


def sibling_text(path: str):
    """For X.razor return X.razor.cs content (and vice versa) from disk, else ""."""
    if path.endswith(".razor"):
        return _read(path + ".cs") or ""
    if path.endswith(".razor.cs"):
        return _read(path[:-3]) or ""
    return ""


def strip_razor_comments(text: str) -> str:
    """Blank out @* ... *@ comments (keeping newlines so line numbers stay correct)."""
    return re.sub(r"@\*.*?\*@", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)


def match_paren(text: str, open_idx: int, open_ch="(", close_ch=")"):
    """Index just past the bracket matching text[open_idx] (which must be open_ch); -1 if none."""
    depth = 0
    for i in range(open_idx, len(text)):
        c = text[i]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


def line_no(text: str, idx: int) -> int:
    return text.count("\n", 0, idx) + 1


def new_findings(check_fn, before: str, after: str, *args):
    """Run check_fn on before/after text; return only findings that are new in `after`."""
    def key(f):
        return (f[2], " ".join(str(f[1]).split()))
    old = {key(f) for f in check_fn(before, *args)} if before else set()
    return [f for f in check_fn(after, *args) if key(f) not in old]


def is_component_file(path: str, text: str) -> bool:
    low = path.lower()
    if low.endswith((".razor", ".razor.cs")):
        return True
    return low.endswith(".cs") and bool(re.search(
        r":\s*(ComponentBase|LayoutComponentBase|OwningComponentBase\b|InputBase\s*<)", text or ""))
