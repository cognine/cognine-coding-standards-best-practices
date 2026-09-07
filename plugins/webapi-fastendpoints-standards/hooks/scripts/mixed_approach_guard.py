#!/usr/bin/env python3
"""
mixed_approach_guard.py

Fires on: PreToolUse / Write -> new *.cs files under a Controllers/ or
Endpoints/ style path.

Non-blocking advisory only: the standards document explicitly allows a
one-time, branch-isolated migration between the two styles, so this hook
never blocks -- it just flags when a Write looks like it is introducing
the "other" style into a project that already has an established one.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hookutil import read_input, allow, warn, get_tool_name, get_tool_input  # noqa: E402


def find_project_root(file_path):
    d = os.path.dirname(os.path.abspath(file_path))
    for _ in range(10):
        try:
            entries = os.listdir(d)
        except OSError:
            return None
        if any(e.endswith(".csproj") for e in entries):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


def project_has_style(root, suffix):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("bin", "obj", "node_modules", ".git")]
        for f in filenames:
            if f.endswith(suffix):
                return True
    return False


def main():
    payload = read_input()
    tool_name = get_tool_name(payload)
    tool_input = get_tool_input(payload)

    if tool_name != "Write":
        allow()

    file_path = tool_input.get("file_path", "") or ""
    if not file_path.endswith(".cs"):
        allow()

    is_new_controller = file_path.endswith("Controller.cs") or "/Controllers/" in file_path
    is_new_endpoint = file_path.endswith("Endpoint.cs") or "/Endpoints/" in file_path

    if not is_new_controller and not is_new_endpoint:
        allow()

    root = find_project_root(file_path)
    if not root:
        allow()

    has_controllers = project_has_style(root, "Controller.cs")
    has_endpoints = project_has_style(root, "Endpoint.cs")

    if is_new_controller and has_endpoints and not has_controllers:
        warn(
            f"Advisory (Section 2): this project already uses FastEndpoints "
            f"(*Endpoint.cs files found under {root}), but {os.path.basename(file_path)} "
            "looks like a traditional controller. The standards require picking one "
            "approach per project and applying it consistently -- confirm this is an "
            "intentional, test-covered migration on a dedicated branch, not accidental mixing."
        )
    elif is_new_endpoint and has_controllers and not has_endpoints:
        warn(
            f"Advisory (Section 2): this project already uses traditional Web API "
            f"controllers (*Controller.cs files found under {root}), but "
            f"{os.path.basename(file_path)} looks like a FastEndpoints endpoint. The "
            "standards require picking one approach per project and applying it "
            "consistently -- confirm this is an intentional, test-covered migration on "
            "a dedicated branch, not accidental mixing."
        )

    allow()


if __name__ == "__main__":
    main()
