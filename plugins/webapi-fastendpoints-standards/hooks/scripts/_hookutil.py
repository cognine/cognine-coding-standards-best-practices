"""
Shared helpers for standards-enforcement hooks.

Claude Code invokes each hook script as a subprocess and writes a JSON
payload to stdin, e.g.:

{
  "session_id": "...",
  "cwd": "/path/to/project",
  "hook_event_name": "PreToolUse",
  "tool_name": "Bash",
  "tool_input": { "command": "git commit -m \"...\"" }
}

Exit code contract used throughout this plugin:
  0 -> allow / no issue (stdout is informational only, non-blocking)
  2 -> block the tool call; stderr text is surfaced back to Claude
  1 -> internal hook error (treated as non-blocking by Claude Code)

We always fail OPEN on unexpected input (missing fields, parse errors,
files we can't read) rather than blocking a developer's workflow because
of a bug in the hook itself.
"""
import json
import sys


def read_input():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        return json.loads(raw)
    except Exception:
        return {}


def allow(message=None):
    if message:
        print(message)
    sys.exit(0)


def warn(message):
    """Non-blocking advisory: printed, tool call proceeds."""
    print(message)
    sys.exit(0)


def block(reason):
    """Blocking violation: printed to stderr, tool call is stopped."""
    sys.stderr.write(reason.rstrip() + "\n")
    sys.exit(2)


def get_tool_name(payload):
    return payload.get("tool_name", "")


def get_tool_input(payload):
    return payload.get("tool_input", {}) or {}


def get_cwd(payload):
    return payload.get("cwd", ".") or "."
