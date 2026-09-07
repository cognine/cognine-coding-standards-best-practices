#!/usr/bin/env python3
"""
PreToolUse hook — matches Write, Edit, str_replace, create_file.

Enforces the security rules for EF Core code whenever Claude writes or edits a .cs file:
  - Never hardcode a connection string with credentials.
  - Never build SQL via string concatenation.
  - Never call FromSqlRaw/ExecuteSqlRaw/ExecuteSqlRawAsync with an interpolated ($"...")
    string — that's the specific, easy-to-miss unsafe pattern this standard calls out, since
    it looks identical to the SAFE FromSqlInterpolated/ExecuteSqlInterpolatedAsync calls but
    does not parameterise anything.

This is a fast, heuristic, local guardrail, not a replacement for real SAST tooling.

Exit 0 -> allow. Exit 2 -> block; stderr reason (with matched lines) is surfaced to Claude so
it can rewrite the offending line before retrying.
"""
import json
import re
import sys

CODE_EXTENSIONS = (".cs",)

SAFE_MARKERS = (
    "keyvault", "defaultazurecredential", "iconfiguration", "getconnectionstring",
    "environment.getenvironmentvariable", "ioptions", "usersecrets",
    "fromsqlinterpolated", "executesqlinterpolated",
)

# Connection-string-shaped literal containing both a server/host part and credentials.
CONNECTION_STRING_PATTERN = re.compile(
    r'(?i)"[^"]*\b(server|data source)\s*=\s*[^;"]+;[^"]*\bpassword\s*=\s*[^;"]+[^"]*"'
)

SQL_CONCAT_PATTERN = re.compile(
    r'"[^"]*\b(SELECT|INSERT|UPDATE|DELETE|DROP|EXEC)\b[^"]*"\s*\+', re.IGNORECASE
)

# The specific EF Core trap: FromSqlRaw/ExecuteSqlRaw given an interpolated string.
# This looks like the safe FromSqlInterpolated but does NOT parameterise.
UNSAFE_RAW_SQL_INTERPOLATED = re.compile(
    r'\.(FromSqlRaw|ExecuteSqlRaw|ExecuteSqlRawAsync)\s*\(\s*\$"', re.IGNORECASE
)


def get_text_and_path(tool_name: str, tool_input: dict):
    path = tool_input.get("file_path") or tool_input.get("path") or ""
    if tool_name in ("Write", "create_file"):
        text = tool_input.get("content") or tool_input.get("file_text") or ""
    elif tool_name in ("Edit", "str_replace"):
        text = tool_input.get("new_string") or tool_input.get("new_str") or ""
    else:
        text = ""
    return path, text


def scan(text: str):
    findings = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        lower = line.lower()
        if any(marker in lower for marker in SAFE_MARKERS):
            continue

        if CONNECTION_STRING_PATTERN.search(line):
            findings.append(
                (lineno, line.strip(),
                 "hardcoded connection string with credentials — use User Secrets (local) "
                 "or Azure Key Vault + Managed Identity (shared/production)")
            )

        if UNSAFE_RAW_SQL_INTERPOLATED.search(line):
            findings.append(
                (lineno, line.strip(),
                 "interpolated string passed to FromSqlRaw/ExecuteSqlRaw — this does NOT "
                 "parameterise (unlike FromSqlInterpolated). Use FromSqlInterpolated/"
                 "ExecuteSqlInterpolatedAsync, or pass explicit SqlParameter objects")
            )
        elif SQL_CONCAT_PATTERN.search(line):
            findings.append(
                (lineno, line.strip(),
                 "SQL built via string concatenation — possible SQL injection; use LINQ or "
                 "FromSqlInterpolated instead")
            )
    return findings


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}

    path, text = get_text_and_path(tool_name, tool_input)
    if not path.endswith(CODE_EXTENSIONS) or not text:
        sys.exit(0)

    findings = scan(text)
    if not findings:
        sys.exit(0)

    lines = [f'This write to "{path}" was blocked by the EF Core security check:']
    for lineno, snippet, why in findings:
        lines.append(f"  - line ~{lineno}: {why}\n      {snippet}")
    lines.append(
        "\nFix the offending line(s), then retry. See the efcore-security-practices skill "
        "for the compliant patterns."
    )
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(2)


if __name__ == "__main__":
    main()
