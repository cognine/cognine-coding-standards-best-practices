#!/usr/bin/env python3
"""
logging_antipattern_guard.py

Fires on: PreToolUse / Write, Edit -> *.cs files.

Blocks two specific, explicitly-called-out logging anti-patterns:
  1. Passing an interpolated ($"...") or concatenated string as the message
     template to an ILogger call, which throws away structured logging
     properties.
  2. Calling the static Serilog `Log.*` methods from application code
     instead of an injected `ILogger<T>`.

Program.cs is exempted from rule 2: a static `Log.Logger = ...` bootstrap
logger assigned before the host is built is a standard Serilog pattern for
capturing host-startup failures, and is unrelated to the "always inject
ILogger<T> in services" rule this hook enforces.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hookutil import read_input, allow, block, get_tool_name, get_tool_input  # noqa: E402

LOG_METHODS = r"(?:LogInformation|LogWarning|LogError|LogDebug|LogTrace|LogCritical)"

INTERPOLATED_LOG = re.compile(
    r"\b\w+\." + LOG_METHODS + r"\s*\(\s*\$\""
)
CONCATENATED_LOG = re.compile(
    r"\b\w+\." + LOG_METHODS + r"\s*\(\s*\"[^\"]*\"\s*\+"
)
STATIC_SERILOG_CALL = re.compile(
    r"\bLog\.(?:Information|Warning|Error|Debug|Verbose|Fatal)\s*\("
)


def main():
    payload = read_input()
    tool_name = get_tool_name(payload)
    tool_input = get_tool_input(payload)

    if tool_name not in ("Write", "Edit"):
        allow()

    file_path = tool_input.get("file_path", "") or ""
    if not file_path.endswith(".cs"):
        allow()

    if tool_name == "Write":
        text = tool_input.get("content", "") or ""
    else:
        old_string = tool_input.get("old_string", "") or ""
        new_string = tool_input.get("new_string", "") or ""
        current = ""
        try:
            if os.path.isfile(file_path):
                with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
                    current = fh.read()
        except OSError:
            current = ""
        text = current.replace(old_string, new_string, 1) if current else new_string

    is_program_cs = os.path.basename(file_path) == "Program.cs"

    findings = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if INTERPOLATED_LOG.search(line):
            findings.append(
                f"  - line {line_no}: interpolated string passed to a logger call "
                f"(loses structured properties -- use message templates with named "
                f"placeholders instead): {line.strip()}"
            )
        elif CONCATENATED_LOG.search(line):
            findings.append(
                f"  - line {line_no}: concatenated string passed to a logger call "
                f"(loses structured properties): {line.strip()}"
            )
        if not is_program_cs and STATIC_SERILOG_CALL.search(line):
            findings.append(
                f"  - line {line_no}: static Log.* call used instead of an injected "
                f"ILogger<T> (Program.cs bootstrap logging is exempt): {line.strip()}"
            )

    if findings:
        block(
            "Logging standards violation (Section 15.2, Structured Logging):\n"
            + "\n".join(findings)
            + "\n\nUse named structured properties, e.g.\n"
              '  logger.LogInformation("Creating employee {Email} in department {DeptId}", '
              "dto.Email, dto.DepartmentId);"
        )

    allow()


if __name__ == "__main__":
    main()
