#!/usr/bin/env python3
"""
angular-security-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Angular files written or edited by Claude against §5.2 (Secure
Coding Expectations) of the Coding Standards & Best Practices (Angular)
document, covering:

  Hard-coded Credentials         — never commit API keys/tokens/credentials
  Angular-Specific Security      — avoid direct DOM manipulation
                                    (innerHTML/ElementRef) without
                                    DomSanitizer; prefer sessionStorage over
                                    localStorage for sensitive tokens

Exit codes
  0  All validations passed (or file is outside scope — skip silently)
  2  Violations found; stdout is returned to Claude as actionable feedback
"""

import sys
import json
import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

TS_EXTS = {'.ts'}
SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.angular', '.cache'}

SECRET_LITERAL = re.compile(
    r'''\b\w*(password|passwd|apikey|api_key|secret|token|accesskey|access_key)\w*\s*[:=]\s*['"][^'"$]{6,}['"]''',
    re.IGNORECASE,
)

INNER_HTML_ASSIGN = re.compile(r'\.innerHTML\s*=|\[innerHTML\]\s*=')
DOM_SANITIZER_HINT = re.compile(r'DomSanitizer|bypassSecurityTrust')

LOCAL_STORAGE_TOKEN = re.compile(
    r'''localStorage\.setItem\s*\(\s*['"][^'"]*(token|auth|jwt|session)[^'"]*['"]''',
    re.IGNORECASE,
)

REF = {
    'credentials': 'Coding Standards & Best Practices (Angular) §5.2 Secure Coding Expectations (Hard-coded Credentials)',
    'sanitizer':   'Coding Standards & Best Practices (Angular) §5.2 Secure Coding Expectations (Angular-Specific Security Practices — DomSanitizer)',
    'storage':     'Coding Standards & Best Practices (Angular) §5.2 Secure Coding Expectations (Angular-Specific Security Practices — sessionStorage over localStorage)',
}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix not in TS_EXTS:
        return True
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    return False


def is_test_file(path: Path) -> bool:
    return path.name.endswith('.spec.ts')


def validate_credentials(content: str) -> List[Violation]:
    v: List[Violation] = []
    for match in SECRET_LITERAL.finditer(content):
        line_no = content.count('\n', 0, match.start()) + 1
        v.append(Violation(
            rule='Hard-coded Credential',
            message=(
                f'Line {line_no}: a literal password/API key/secret/token was found in source. '
                f'§5.2: avoid hardcoded credentials — store secrets outside the codebase '
                f'(Angular environment files, secure storage) and never commit them to version '
                f'control.'
            ),
            ref=REF['credentials'],
        ))
    return v


def validate_dom_sanitizer(content: str) -> List[Violation]:
    v: List[Violation] = []
    if INNER_HTML_ASSIGN.search(content) and not DOM_SANITIZER_HINT.search(content):
        v.append(Violation(
            rule='innerHTML Without DomSanitizer',
            message=(
                'innerHTML is assigned with no visible DomSanitizer usage in this file. §5.2: '
                'avoid direct DOM manipulation (ElementRef, innerHTML) without sanitization — use '
                "Angular's built-in DomSanitizer when necessary."
            ),
            ref=REF['sanitizer'],
        ))
    return v


def validate_storage(content: str) -> List[Violation]:
    v: List[Violation] = []
    if LOCAL_STORAGE_TOKEN.search(content):
        v.append(Violation(
            rule='Sensitive Token in localStorage',
            message=(
                '§5.2: prefer sessionStorage over localStorage for sensitive tokens (if '
                'required) — localStorage persists across sessions and is more exposed to XSS.'
            ),
            ref=REF['storage'],
        ))
    return v


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')


def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')
    if not file_path_str:
        return [], ''

    path = Path(file_path_str)
    if should_skip(path):
        return [], file_path_str

    content = read_content(path, tool_input)
    if not content:
        return [], file_path_str

    violations: List[Violation] = []
    if not is_test_file(path):
        violations += validate_credentials(content)
        violations += validate_dom_sanitizer(content)
        violations += validate_storage(content)

    return violations, file_path_str


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        sys.exit(0)

    violations, file_path = run(payload)
    if not violations:
        sys.exit(0)

    width = 70
    divider = '-' * width
    lines = ['', f'Angular Security — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
