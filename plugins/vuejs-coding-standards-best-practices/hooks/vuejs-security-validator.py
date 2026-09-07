#!/usr/bin/env python3
"""
vuejs-security-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Vue.js files written or edited by Claude against §5.2 (Secure
Coding Expectations, including "Vue specific Security Practices") of the
Coding Standards & Best Practices (Vue.js) document, covering:

  Hard-coded Credentials        — never commit API keys/tokens to source
  Vue-Specific Security         — avoid storing sensitive info in
                                   localStorage; sanitize/validate user
                                   input (v-html without sanitization)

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

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.cache'}
VUE_EXT = '.vue'
JS_EXTS = {'.js', '.ts'}

SECRET_LITERAL = re.compile(
    r'''\b\w*(password|passwd|apikey|api_key|secret|token|accesskey|access_key)\w*\s*[:=]\s*['"][^'"$]{6,}['"]''',
    re.IGNORECASE,
)

LOCAL_STORAGE_SENSITIVE = re.compile(
    r'''localStorage\.setItem\s*\(\s*['"][^'"]*(token|auth|jwt|session|password)[^'"]*['"]''',
    re.IGNORECASE,
)

V_HTML_USAGE = re.compile(r'v-html\s*=')
SANITIZER_HINT = re.compile(r'DOMPurify|sanitize', re.IGNORECASE)

REF = {
    'credentials': 'Coding Standards & Best Practices (Vue.js) §5.2 Secure Coding Expectations (Hard-coded Credentials)',
    'storage':     'Coding Standards & Best Practices (Vue.js) §5.2 Vue Specific Security Practices (avoid storing sensitive information in localStorage)',
    'vhtml':       'Coding Standards & Best Practices (Vue.js) §5.2 Vue Specific Security Practices (sanitize and validate user input)',
}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix != VUE_EXT and path.suffix not in JS_EXTS:
        return True
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    return False


def is_test_file(path: Path) -> bool:
    return '.test.' in path.name or '.spec.' in path.name


def validate_credentials(content: str) -> List[Violation]:
    v: List[Violation] = []
    for match in SECRET_LITERAL.finditer(content):
        line_no = content.count('\n', 0, match.start()) + 1
        v.append(Violation(
            rule='Hard-coded Credential',
            message=(
                f'Line {line_no}: a literal password/API key/secret/token was found in source. '
                f'§5.2: avoid hardcoded credentials — never expose API keys in frontend code; '
                f'use secure environment configuration (.env, build-time variables) instead.'
            ),
            ref=REF['credentials'],
        ))
    return v


def validate_local_storage(content: str) -> List[Violation]:
    v: List[Violation] = []
    if LOCAL_STORAGE_SENSITIVE.search(content):
        v.append(Violation(
            rule='Sensitive Data in localStorage',
            message=(
                '§5.2: avoid storing sensitive information (tokens, auth data, passwords) in '
                'localStorage — it is exposed to XSS and persists across sessions.'
            ),
            ref=REF['storage'],
        ))
    return v


def validate_v_html(content: str) -> List[Violation]:
    v: List[Violation] = []
    if V_HTML_USAGE.search(content) and not SANITIZER_HINT.search(content):
        v.append(Violation(
            rule='v-html Without Sanitization',
            message=(
                'v-html is used with no visible sanitization (DOMPurify or equivalent) in this '
                'file. §5.2: sanitize and validate user input before rendering it as raw HTML.'
            ),
            ref=REF['vhtml'],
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
        violations += validate_local_storage(content)
        violations += validate_v_html(content)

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
    lines = ['', f'Vue.js Security — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
