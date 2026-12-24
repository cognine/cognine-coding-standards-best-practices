#!/usr/bin/env python3
"""Structural check of known QA artifacts. Two uses:
- PostToolUse hook (Write|Edit|MultiEdit): payload on stdin; checks only files inside an `artifacts` or `outputs` folder.
- Direct check, used by the E2E pipeline after a phase: validate_artifact.py --check <file> [--phase <skill>]
  exit 0 = structurally valid, 2 = invalid (message on stderr).
It checks that the file exists, is not empty, parses, has the top-level keys its skill defines, that those are
not empty, and (with --phase) that the file was produced for that phase. A pass is NOT approval and says
nothing about content quality. Exit 2 from the hook cannot undo the write; it only reports to Claude.
"""
import json
import os
import sys
sys.dont_write_bytecode = True   # never leave __pycache__ / .pyc beside the plugin (python -I ignores PYTHONDONTWRITEBYTECODE)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

from qa_core.artifact_check import problems  # noqa: E402,F401  (one implementation: the backend uses it too)


def main(argv):
    if "--check" in argv:
        args = argv[argv.index("--check") + 1:]
        phase = argv[argv.index("--phase") + 1] if "--phase" in argv else None
        found = problems(args[0], phase) if args and not args[0].startswith("--") else ["usage: --check <file> [--phase <skill>]"]
        if found:
            sys.stderr.write("INVALID: " + "; ".join(found) + "\n")
            return 2
        print("VALID (structural check only, not approval): " + args[0])
        return 0
    try:
        payload = json.load(sys.stdin)
        path = (payload.get("tool_input") or {}).get("file_path") or ""
    except (ValueError, AttributeError):
        return 0
    parts = os.path.normpath(path).split(os.sep)
    if not any(x in ("artifacts", "outputs") for x in [p.lower() for p in parts[:-1]]) or not os.path.isfile(path):
        return 0
    found = problems(path)
    if found:
        sys.stderr.write("; ".join(found) + ". Fix it before it is used downstream "
                         "(see the owning skill's schema). This check is structural only and is not approval.\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
