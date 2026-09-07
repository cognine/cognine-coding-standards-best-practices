#!/usr/bin/env python3
"""
secrets_scanner.py

Fires on: PreToolUse / Write, Edit (any file).

Blocks high-confidence hardcoded secrets before they are written, per the
standards document's secrets-management rule: "Never store API keys,
database passwords, or JWT signing keys in appsettings.json or source
code." Deliberately conservative: it only flags patterns that are very
unlikely to be legitimate, so it stays out of the way of normal
configuration-driven code (config[...], environment variables, Key
Vault clients, DI-injected options, etc).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hookutil import read_input, allow, block, get_tool_name, get_tool_input  # noqa: E402

PLACEHOLDER_VALUES = {
    "", "changeme", "change_me", "xxxx", "xxxxxxxx", "todo", "placeholder",
    "your_password", "yourpassword", "password", "your-jwt-token", "redacted",
    "secret", "example", "test", "fakekey", "dummy", "*****", "****",
}

SECRET_FIELD_NAMES = r"(?:ApiKey|SecretKey|ClientSecret|AccessKey|PrivateKey|AccountKey|AuthToken)"

PATTERNS = [
    (
        "private key block",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    ),
    (
        "AWS access key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "hardcoded secret-like field assignment",
        re.compile(
            r'\b' + SECRET_FIELD_NAMES + r'\b\s*(?:=|:)\s*"([^"$]{6,})"'
        ),
    ),
    (
        "connection string with embedded password",
        re.compile(
            r'"[^"\n]*\b(?:Server|Data Source)\s*=[^"\n]*\b(?:Password|Pwd)\s*=\s*([^;"\n]{3,})[^"\n]*"',
            re.IGNORECASE,
        ),
    ),
]


def looks_like_placeholder(value):
    v = value.strip().strip("{}").lower()
    return v in PLACEHOLDER_VALUES or v.startswith("$") or v.startswith("{")


def scan_text(text):
    findings = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in PATTERNS:
            m = pattern.search(line)
            if not m:
                continue
            if m.groups():
                candidate = m.group(1)
                if looks_like_placeholder(candidate):
                    continue
            snippet = line.strip()
            if len(snippet) > 120:
                snippet = snippet[:117] + "..."
            findings.append(f"  - line {line_no} ({label}): {snippet}")
    return findings


def main():
    payload = read_input()
    tool_name = get_tool_name(payload)
    tool_input = get_tool_input(payload)

    if tool_name not in ("Write", "Edit"):
        allow()

    file_path = tool_input.get("file_path", "") or ""
    if file_path.endswith((".png", ".jpg", ".jpeg", ".gif", ".dll", ".pdb", ".zip")):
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

    findings = scan_text(text)
    if findings:
        block(
            "Blocked: possible hardcoded secret/credential detected "
            f"in {file_path or '(new file)'} (Section 14.5, Secrets Management):\n"
            + "\n".join(findings)
            + "\n\nUse configuration (appsettings + user-secrets/environment variables) "
            "or a managed secret store (Azure Key Vault via DefaultAzureCredential) instead "
            "of literal values in source."
        )

    allow()


if __name__ == "__main__":
    main()
