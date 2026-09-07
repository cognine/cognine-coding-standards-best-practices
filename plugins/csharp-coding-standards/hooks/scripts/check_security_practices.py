#!/usr/bin/env python3
"""
PreToolUse hook — matches Write, Edit, str_replace, create_file.

Enforces Cognine C# Coding Standards, Section 8 (Security Practices) whenever Claude writes
or edits a .cs (or .cshtml/.razor) file:
  8.1 Never hardcode credentials — secrets must come from Azure Key Vault / Managed Identity.
  8.3 Parameterised queries only — no string-built SQL.

This is a fast, heuristic, local guardrail — it complements, and does not replace, the real
SAST tooling (Snyk / SonarQube) named in Section 8.5's PR checklist. It will have false
positives on unusual code and false negatives on obfuscated secrets; treat a block as "stop
and look", not as a guarantee either way.

Exit 0 -> allow. Exit 2 -> block; stderr reason (with matched lines) is surfaced to Claude so
it can rewrite the offending line (e.g. pull the secret from Key Vault, or parameterise the
query) before retrying.
"""
import json
import re
import sys

CODE_EXTENSIONS = (".cs", ".cshtml", ".razor")

# Lines containing any of these are treated as "already doing the safe thing" and skipped,
# even if they'd otherwise match a secret/SQL pattern (keeps false positives down).
SAFE_MARKERS = (
    "keyvault", "defaultazurecredential", "iconfiguration", "getconnectionstring",
    "environment.getenvironmentvariable", "ioptions", "usersecrets", "fromsqlinterpolated",
    "executesqlinterpolated",
)

SECRET_PATTERNS = [
    # e.g. private const string _apiKey = "sk-live-abc123...";
    re.compile(
        r'(?i)\b(api[_-]?key|secret|token|password|pwd|access[_-]?key)\s*=\s*'
        r'"(?!"\s*;)[^"$]{4,}"'
    ),
    # e.g. "ConnectionString": "Server=prod;Password=P@ss..."  or  Password=... inside a literal
    re.compile(r'(?i)password\s*=\s*[^;"\'\s]{3,}'),
    # well-known live-key shaped secrets
    re.compile(r'\bsk-live-[A-Za-z0-9]{10,}'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{10,}'),
]

SQL_INTERPOLATION_PATTERN = re.compile(
    r'\$"\s*(SELECT|INSERT|UPDATE|DELETE|DROP|EXEC)\b[^"]*\{', re.IGNORECASE
)
SQL_CONCAT_PATTERN = re.compile(
    r'"[^"]*\b(SELECT|INSERT|UPDATE|DELETE|DROP|EXEC)\b[^"]*"\s*\+', re.IGNORECASE
)
UNSAFE_RAW_SQL_CALL = re.compile(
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

        for pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append((lineno, line.strip(), "possible hardcoded secret (Sec. 8.1)"))
                break

        if UNSAFE_RAW_SQL_CALL.search(line):
            findings.append(
                (lineno, line.strip(), "interpolated string passed to FromSqlRaw/ExecuteSqlRaw — "
                                        "use FromSqlInterpolated/parameters instead (Sec. 8.3)")
            )
        elif SQL_INTERPOLATION_PATTERN.search(line) or SQL_CONCAT_PATTERN.search(line):
            findings.append(
                (lineno, line.strip(), "SQL built via string interpolation/concatenation — "
                                        "possible SQL injection (Sec. 8.3)")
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

    lines = [
        "Cognine C# Coding Standards, Section 8 (Security Practices) blocked this write to "
        f'"{path}":'
    ]
    for lineno, snippet, why in findings:
        lines.append(f"  - line ~{lineno}: {why}\n      {snippet}")
    lines.append(
        "\nFix the offending line(s) — pull secrets from Azure Key Vault / configuration "
        "instead of hardcoding, and use EF Core LINQ or FromSqlInterpolated/parameterised "
        "queries instead of building SQL with string interpolation or concatenation — then "
        "retry. See the csharp-security-practices skill for compliant examples."
    )
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(2)


if __name__ == "__main__":
    main()
