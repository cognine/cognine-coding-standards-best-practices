#!/usr/bin/env python3
"""
expressjs-os-security-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Express.js files written or edited by Claude against §5.2
(Secure Coding Expectations) of the Coding Standards & Best Practices
(Express Js) document, covering:

  Hard-coded Credentials         — never commit passwords/API keys to source
  Authentication & Authorization — SQL injection via string-built queries,
                                    error responses leaking stack traces,
                                    logging sensitive information,
                                    missing helmet()/rate-limiting/CORS on
                                    the app entry point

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

JS_EXTS = {'.js', '.ts'}
SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.cache'}

SECRET_LITERAL = re.compile(
    r'''\b\w*(password|passwd|apikey|api_key|secret|token|accesskey|access_key)\w*\s*[:=]\s*['"][^'"$]{6,}['"]''',
    re.IGNORECASE,
)

SQL_STRING_CONCAT = re.compile(
    r'''(SELECT|INSERT|UPDATE|DELETE)\b[^'"`]*['"`]\s*\+\s*|'''
    r'''['"`]\s*\+\s*\w+\s*\+\s*['"`][^'"`]*(SELECT|WHERE|FROM)\b''',
    re.IGNORECASE,
)

LOG_SENSITIVE = re.compile(
    r'''(console\.(log|info|warn|error)|logger\.\w+)\s*\([^)]*\b(password|token|ssn|creditcard|apikey)\b''',
    re.IGNORECASE,
)

ERROR_LEAK = re.compile(
    r'''\bres\.(?:status\([^)]*\)\s*\.\s*)?(?:json|send)\s*\(\s*\{[^}]*?\b(?:err(?:or)?\.(?:stack|message))\b''',
)

REF = {
    'credentials': 'Coding Standards & Best Practices (Express Js) §5.2 Secure Coding Expectations (Hard-coded Credentials)',
    'sql':         'Coding Standards & Best Practices (Express Js) §5.2 Secure Coding Expectations (parameterized queries)',
    'logging':     'Coding Standards & Best Practices (Express Js) §5.2 Secure Coding Expectations (logging must avoid sensitive information)',
    'error':       'Coding Standards & Best Practices (Express Js) §5.2 Secure Coding Expectations (error responses must not expose internals)',
    'headers':     'Coding Standards & Best Practices (Express Js) §5.2 Secure Coding Expectations (helmet/rate-limit/CORS)',
}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix not in JS_EXTS:
        return True
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    return False


def is_test_file(path: Path) -> bool:
    return '.test.' in path.name or '.spec.' in path.name or 'tests' in path.parts


def is_entry_point(path: Path) -> bool:
    return path.name in {'app.js', 'server.js', 'app.ts', 'server.ts'}


def validate_credentials(content: str) -> List[Violation]:
    v: List[Violation] = []
    for match in SECRET_LITERAL.finditer(content):
        line_no = content.count('\n', 0, match.start()) + 1
        v.append(Violation(
            rule='Hard-coded Credential',
            message=(
                f'Line {line_no}: a literal password/API key/secret/token was found in source. '
                f'Avoid hardcoded credentials — store them outside the codebase (env vars, a '
                f'Cloud Secret Manager) and never commit them to version control.'
            ),
            ref=REF['credentials'],
        ))
    return v


def validate_sql(content: str) -> List[Violation]:
    v: List[Violation] = []
    if SQL_STRING_CONCAT.search(content):
        v.append(Violation(
            rule='SQL Built via String Concatenation',
            message=(
                'A SQL statement appears to be built by concatenating strings/variables. Use '
                'parameterized queries or ORM protections (Prisma, Knex) to prevent SQL injection.'
            ),
            ref=REF['sql'],
        ))
    return v


def validate_logging(content: str) -> List[Violation]:
    v: List[Violation] = []
    if LOG_SENSITIVE.search(content):
        v.append(Violation(
            rule='Sensitive Data in Log Statement',
            message=(
                'A log call appears to reference password/token/SSN/credit-card data directly. '
                'Logging must avoid storing sensitive information (passwords, tokens, PII).'
            ),
            ref=REF['logging'],
        ))
    return v


def validate_error_leak(content: str) -> List[Violation]:
    v: List[Violation] = []
    if ERROR_LEAK.search(content):
        v.append(Violation(
            rule='Error Response Exposes Internal Details',
            message=(
                'A response payload appears to include err.stack/err.message directly. Error '
                'responses must not expose stack traces or internal system details.'
            ),
            ref=REF['error'],
        ))
    return v


def validate_entry_point_headers(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if not is_entry_point(path):
        return v

    if 'helmet' not in content:
        v.append(Violation(
            rule='Missing helmet() Middleware',
            message='Use helmet() middleware to set secure HTTP headers.',
            ref=REF['headers'],
        ))
    if 'express-rate-limit' not in content and 'rateLimit' not in content:
        v.append(Violation(
            rule='Missing Rate Limiting',
            message='Implement rate limiting on public API endpoints using express-rate-limit.',
            ref=REF['headers'],
        ))
    if 'cors' not in content:
        v.append(Violation(
            rule='Missing CORS Configuration',
            message='Configure CORS to restrict allowed origins, never allow unrestricted access.',
            ref=REF['headers'],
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
        violations += validate_sql(content)
        violations += validate_logging(content)
        violations += validate_error_leak(content)
        violations += validate_entry_point_headers(path, content)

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
    lines = ['', f'Express.js Security — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
