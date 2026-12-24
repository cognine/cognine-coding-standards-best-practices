#!/usr/bin/env python3
"""
nextjs-security-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Next.js files written or edited by Claude against §5.3 (Secure Coding
Expectations, incl. Next.js Security Additions) and §1.4 of the Next.js Open
Source Coding Standards document, covering:

  §5.3 Hard-coded Credentials     — literal secrets in source
  §1.4 / §5.3 NEXT_PUBLIC_        — secret-looking env vars exposed to the client
  §5.3 localStorage               — sensitive data in browser localStorage
  §5.3 XSS                        — dangerouslySetInnerHTML without DOMPurify
  §5.3 Error exposure             — stack traces / raw errors in API responses
  §5.3 JWT                        — tokens signed without a short expiry
  §5.3 Deprecated / eval          — eval() and new Function()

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

EXTS = {'.ts', '.tsx', '.js', '.jsx', '.mjs'}
SKIP_DIRS = {'node_modules', '.git', '.next', 'dist', 'build', 'out', 'coverage', '.cache'}

DOC = 'Next.js Coding Standards'
REF = {
    'credentials': f'{DOC} §5.3 Secure Coding Expectations (Hard-coded Credentials)',
    'public':      f'{DOC} §1.4 / §5.3 (only safe variables prefixed NEXT_PUBLIC_; never expose secrets to the client)',
    'storage':     f'{DOC} §5.3 Next.js Security Additions (avoid storing sensitive user information in localStorage)',
    'xss':         f'{DOC} §5.3 Next.js Security Additions (sanitize user input with DOMPurify)',
    'error':       f'{DOC} §5.3 Next.js Security Additions (no internal errors or stack traces in API responses)',
    'jwt':         f'{DOC} §5.3 Authentication and Authorization (signed JWTs with short expiration)',
    'eval':        f'{DOC} §5.3 / §7 (no eval-based execution)',
}

SECRET_LITERAL = re.compile(
    r"""\b\w*(password|passwd|apikey|api_key|secret|token|accesskey|access_key|private_key)\w*\s*[:=]\s*['"][^'"$\s]{6,}['"]""",
    re.IGNORECASE)
PUBLIC_SECRET = re.compile(
    r'\bNEXT_PUBLIC_\w*(SECRET|PASSWORD|PRIVATE|DATABASE_URL|DB_|JWT|API_KEY|TOKEN)\w*', re.IGNORECASE)
LOCAL_STORAGE_SENSITIVE = re.compile(
    r"""localStorage\s*\.\s*setItem\s*\(\s*['"`][^'"`]*(password|token|jwt|secret|ssn|card|session)[^'"`]*['"`]""",
    re.IGNORECASE)
DANGEROUS_HTML = re.compile(r'dangerouslySetInnerHTML\s*=\s*\{\{\s*__html\s*:\s*([^}]+)\}\}')
ERROR_LEAK = re.compile(
    r'(?:NextResponse\.json|Response\.json|res\s*(?:\.\s*status\([^)]*\))?\s*\.\s*(?:json|send))\s*\(\s*\{[^}]*?\b(?:e|err|error)\s*(?:\.\s*(?:stack|message))?\s*[,}]'
    r'|(?:NextResponse\.json|Response\.json|res\s*(?:\.\s*status\([^)]*\))?\s*\.\s*(?:json|send))\s*\(\s*\{[^}]*?\.stack\b')
JWT_SIGN = re.compile(r'\bjwt\.sign\s*\(([^;]*)\)', re.S)
EVAL = re.compile(r'(?<![\w.])eval\s*\(|new\s+Function\s*\(')


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix not in EXTS:
        return True
    return any(part in SKIP_DIRS for part in path.parts)


def is_test_file(path: Path) -> bool:
    return bool(re.search(r'\.test\.[jt]sx?$', path.name)) or '__tests__' in path.parts


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')


def validate_credentials(content: str) -> List[Violation]:
    out: List[Violation] = []
    for m in SECRET_LITERAL.finditer(content):
        if 'process.env' in m.group(0):
            continue
        out.append(Violation('Hard-coded credential',
                             f"Literal secret assigned ('{m.group(0)[:40]}…'); load it from environment variables / a secret manager.",
                             REF['credentials']))
        break
    m = PUBLIC_SECRET.search(content)
    if m:
        out.append(Violation('Secret exposed via NEXT_PUBLIC_',
                             f"'{m.group(0)}' is shipped to the browser; never expose DB credentials, API keys or JWT secrets to the client.",
                             REF['public']))
    return out


def validate_client_side(content: str) -> List[Violation]:
    out: List[Violation] = []
    if LOCAL_STORAGE_SENSITIVE.search(content):
        out.append(Violation('Sensitive data in localStorage',
                             'Do not store tokens, passwords or other sensitive user data in browser localStorage.',
                             REF['storage']))
    for m in DANGEROUS_HTML.finditer(content):
        if 'DOMPurify' not in m.group(1) and 'sanitize' not in m.group(1).lower():
            out.append(Violation('Unsanitized dangerouslySetInnerHTML',
                                 'Sanitize with DOMPurify before rendering raw HTML; never render raw user input.', REF['xss']))
            break
    return out


def validate_server_side(content: str) -> List[Violation]:
    out: List[Violation] = []
    if ERROR_LEAK.search(content):
        out.append(Violation('Internal error exposed in API response',
                             'Return a generic, consistent error body; log the error server-side instead of sending the error/stack.',
                             REF['error']))
    for m in JWT_SIGN.finditer(content):
        if not re.search(r'expiresIn|exp\b', m.group(1)):
            out.append(Violation('JWT without expiration',
                                 'jwt.sign() call has no expiresIn; use short-lived signed tokens.', REF['jwt']))
            break
    if EVAL.search(content):
        out.append(Violation('eval-based execution', 'Do not use eval() or new Function().', REF['eval']))
    return out


def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')
    if not file_path_str:
        return [], ''
    path = Path(file_path_str)
    if should_skip(path) or is_test_file(path):
        return [], file_path_str
    content = read_content(path, tool_input)
    if not content:
        return [], file_path_str

    violations: List[Violation] = []
    violations += validate_credentials(content)
    violations += validate_client_side(content)
    violations += validate_server_side(content)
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

    divider = '-' * 70
    lines = ['', f'Next.js Security — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
