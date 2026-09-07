#!/usr/bin/env python3
"""
react-coding-security-dependency-hook-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Scans React source files, package.json, and environment files for:

  §5.2  Secure Coding Expectations
        • Hardcoded secrets (generic variable-name pattern)
        • Service-specific secrets (AWS, GitHub, Stripe, Google, Slack, JWT, PEM)
        • Database connection strings with embedded credentials
        • XSS vectors (dangerouslySetInnerHTML, eval, innerHTML, document.write)
        • Insecure token storage (localStorage / sessionStorage)
        • Insecure HTTP endpoints in API calls (should be HTTPS)
        • API keys embedded in URL query strings

  §6    Approved Libraries
        • Imports checked against the approved library registry

  §7    Libraries to Avoid
        • Deprecated packages (moment, enzyme, request, underscore)
        • DOM manipulation libraries (jQuery and variants)
        • Direct redux import (use @reduxjs/toolkit)
        • Known vulnerable / historically compromised packages
        • package.json scripts with suspicious install-time commands

Routes by file type:
  .ts / .tsx / .js / .jsx   — full security + import governance scan
  package.json               — dependency governance scan
  .env / .env.*              — environment file secret scan

Exit codes:
  0  All checks passed (or file is out of scope — skipped silently)
  2  Violations found; stdout is returned to Claude as required corrections
"""

import sys
import json
import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# ─────────────────────────────────────────────────────────────────────────────
# Data model
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Violation:
    category: str            # SECRETS | XSS | NETWORK | DEP | PKG | ENV
    severity: str            # CRITICAL | HIGH | MEDIUM
    rule:     str
    message:  str
    ref:      str
    line:     Optional[int] = None

REF = {
    'sec':   'Standards §5.2 — Secure Coding Expectations',
    'dep':   'Standards §6 — Approved Libraries / Dependencies',
    'avoid': 'Standards §7 — Libraries to Avoid',
}

SEVERITY_ORDER = {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2}

# ─────────────────────────────────────────────────────────────────────────────
# Scope guards
# ─────────────────────────────────────────────────────────────────────────────

REACT_EXTS  = {'.tsx', '.ts', '.jsx', '.js'}
SKIP_DIRS   = {
    'node_modules', 'dist', 'build', '.next', 'out',
    'coverage', '__mocks__', '.cache', '.turbo',
}
SKIP_STEMS  = {
    'vite.config', 'jest.config', 'tailwind.config', 'next.config',
    'babel.config', 'eslint.config', 'prettier.config', 'rollup.config',
    'webpack.config', 'postcss.config', 'tsconfig',
}


def file_scope(path: Path) -> str:
    """Return 'source' | 'package_json' | 'env' | 'skip'."""
    if any(part in SKIP_DIRS for part in path.parts):
        return 'skip'
    if path.name == 'package-lock.json' or path.name == 'yarn.lock':
        return 'skip'          # auto-generated, too noisy to scan
    if path.name == 'package.json':
        return 'package_json'
    if path.suffix not in REACT_EXTS:
        # env files:  .env  .env.local  .env.production  .env.staging
        # SAFE (skip): .env.example  .env.sample  .env.template
        safe_env_suffixes = ('example', 'sample', 'template', 'dist')
        if path.name.startswith('.env') and not any(path.name.endswith(s) for s in safe_env_suffixes):
            return 'env'
        return 'skip'
    if path.stem in SKIP_STEMS or any(path.name.startswith(s) for s in SKIP_STEMS):
        return 'skip'
    return 'source'


def is_test_file(path: Path) -> bool:
    return '.test.' in path.name or '.spec.' in path.name or '__tests__' in path.parts


# ─────────────────────────────────────────────────────────────────────────────
# Source pre-processing
# ─────────────────────────────────────────────────────────────────────────────

def non_comment_lines(src: str) -> List[Tuple[int, str]]:
    """
    Return (line_number, line_text) for every source line that is not a
    comment. Used for secret scanning so we don't flag commented-out examples.
    """
    result = []
    for i, line in enumerate(src.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith('//') or stripped.startswith('*') or stripped.startswith('/*'):
            continue
        result.append((i, line))
    return result


def strip_comments(src: str) -> str:
    """Strip // and /* */ comments, preserving newlines for line-number accuracy."""
    out = list(src)
    i = 0
    while i < len(src):
        if src[i] == '/' and i + 1 < len(src):
            if src[i + 1] == '/':                         # single-line comment
                while i < len(src) and src[i] != '\n':
                    out[i] = ' '; i += 1
                continue
            if src[i + 1] == '*':                         # block comment
                out[i] = out[i + 1] = ' '; i += 2
                while i < len(src) - 1:
                    if src[i] == '*' and src[i + 1] == '/':
                        out[i] = out[i + 1] = ' '; i += 2; break
                    if src[i] != '\n':
                        out[i] = ' '
                    i += 1
                continue
        i += 1
    return ''.join(out)


def line_of(src: str, pos: int) -> int:
    return src[:pos].count('\n') + 1


# ─────────────────────────────────────────────────────────────────────────────
# § 5.2  SECRETS — Hardcoded credential detection
# ─────────────────────────────────────────────────────────────────────────────

# Generic variable-name + string-value pattern
# Detects: apiKey = "realvalue"  /  password: "realvalue"  etc.
_SECRET_VAR_RE = re.compile(
    r'\b('
    r'api_?key|apikey|api_?secret|access_?key|secret_?key|private_?key|'
    r'client_?secret|auth_?token|bearer_?token|password|passwd|pwd|'
    r'webhook_?secret|encryption_?key|signing_?key|db_?password|'
    r'database_?password|connection_?string|db_?url|database_?url'
    r')\b',
    re.IGNORECASE,
)

# Flags a string that looks like a real secret value (not a placeholder / env ref)
_SECRET_VALUE_RE = re.compile(
    r'''[=:]\s*['"]'''                          # assignment / JSON colon + opening quote
    r'(?!'                                      # negative lookahead for safe patterns
    r'process\.env|import\.meta\.env'           # environment variable reference
    r'|config\.|settings\.'                     # config object reference
    r'|your[-_]|YOUR[-_]|<your|<YOUR'           # placeholder text
    r'|example|placeholder|changeme|xxx|XXX'    # example/dummy values
    r'|dummy|test[-_]?key|sample[-_]?key'       # test keys
    r'|todo|TODO|\{\{|\$\{'                     # template/todo markers
    r')'
    r'([a-zA-Z0-9+/\-_.!@#$%^&*]{8,})'         # real-looking value ≥ 8 chars
    r"""['"]""",
    re.IGNORECASE,
)

# Service-specific high-confidence secret patterns (no variable name required)
_SERVICE_SECRETS: List[Tuple[re.Pattern, str, str]] = [
    (re.compile(r'\bAKIA[A-Z0-9]{16}\b'),
     'AWS Access Key ID', 'CRITICAL'),

    (re.compile(r'\bghp_[a-zA-Z0-9]{36}\b'),
     'GitHub Personal Access Token (classic)', 'CRITICAL'),

    (re.compile(r'\bgithub_pat_[a-zA-Z0-9_]{59}\b'),
     'GitHub Fine-grained PAT', 'CRITICAL'),

    (re.compile(r'\bsk_live_[a-zA-Z0-9]{16,}\b'),
     'Stripe Live Secret Key', 'CRITICAL'),

    (re.compile(r'\bsk_test_[a-zA-Z0-9]{16,}\b'),
     'Stripe Test Secret Key', 'HIGH'),

    (re.compile(r'\bSG\.[a-zA-Z0-9._\-]{16,66}\b'),
     'SendGrid API Key', 'CRITICAL'),

    (re.compile(r'\bAIza[0-9A-Za-z\-_]{35}\b'),
     'Google API Key', 'HIGH'),

    (re.compile(r'\bxox[bpors]-[0-9A-Za-z\-]{10,}'),
     'Slack Token', 'CRITICAL'),

    (re.compile(r'-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY'),
     'Private Key PEM Block', 'CRITICAL'),

    (re.compile(
        r'(?:mongodb(?:\+srv)?|postgresql|postgres|mysql|redis|amqp)://'
        r'[^:@\s\'"]{1,64}:[^@\s\'"]{1,64}@'
    ),
     'Database Connection String with Embedded Credentials', 'CRITICAL'),

    (re.compile(r'\beyJ[a-zA-Z0-9+/=]{20,}\.[a-zA-Z0-9+/=]{10,}\.[a-zA-Z0-9+/=\-_]+'),
     'Hardcoded JWT Token', 'HIGH'),
]


def validate_secrets(src: str, path: Path) -> List[Violation]:
    v: List[Violation] = []
    lines = non_comment_lines(src)    # skip comment lines to avoid false positives

    # ── Generic variable-name + hardcoded string value ────────────────────────
    for ln, line in lines:
        if _SECRET_VAR_RE.search(line):
            val_match = _SECRET_VALUE_RE.search(line)
            if val_match:
                var_match = _SECRET_VAR_RE.search(line)
                var_name  = var_match.group(0) if var_match else 'variable'
                val       = val_match.group(1)
                masked    = val[:4] + '*' * min(len(val) - 4, 8) + '…'
                v.append(Violation(
                    category = 'SECRETS',
                    severity = 'CRITICAL',
                    rule     = 'Hardcoded Credential',
                    message  = (
                        f'"{var_name}" is assigned a hardcoded string value ({masked}) on line {ln}. '
                        f'Hardcoded credentials must never appear in source code. '
                        f'Replace with an environment variable reference:\n'
                        f'  const {var_name} = process.env.{var_name.upper()};\n'
                        f'  // or for Vite: import.meta.env.VITE_{var_name.upper()}'
                    ),
                    ref  = REF['sec'],
                    line = ln,
                ))

    # ── Service-specific secret patterns ─────────────────────────────────────
    for pattern, label, severity in _SERVICE_SECRETS:
        for m in pattern.finditer(src):
            match_line = line_of(src, m.start())
            # Check it's not in a comment
            raw_line = src.splitlines()[match_line - 1].strip() if match_line <= src.count('\n') + 1 else ''
            if raw_line.startswith('//') or raw_line.startswith('*'):
                continue
            v.append(Violation(
                category = 'SECRETS',
                severity = severity,
                rule     = f'Service Secret — {label}',
                message  = (
                    f'A {label} pattern was detected in source code. '
                    f'Service credentials must never be committed to version control. '
                    f'Store in environment variables and access via process.env or import.meta.env. '
                    f'Rotate the credential immediately if it is genuine.'
                ),
                ref  = REF['sec'],
                line = match_line,
            ))

    # ── Auth tokens in localStorage / sessionStorage ──────────────────────────
    storage_token = re.compile(
        r'(?:localStorage|sessionStorage)\.setItem\s*\(\s*["\']'
        r'[^"\']*(?:token|key|auth|secret|jwt|session|credential|password)[^"\']*'
        r'["\']',
        re.IGNORECASE,
    )
    for m in storage_token.finditer(src):
        ln = line_of(src, m.start())
        v.append(Violation(
            category = 'SECRETS',
            severity = 'HIGH',
            rule     = 'Insecure Token Storage — localStorage / sessionStorage',
            message  = (
                'An authentication token or credential is being stored in '
                'localStorage/sessionStorage. These are accessible to any JavaScript '
                'on the page and are vulnerable to XSS-based token theft. '
                'Store authentication tokens in HTTP-only cookies instead:\n'
                '  • Set-Cookie: token=...; HttpOnly; Secure; SameSite=Strict\n'
                '  • Never store JWTs, session IDs, or API keys in Web Storage.'
            ),
            ref  = REF['sec'],
            line = ln,
        ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# § 5.2  XSS — Cross-Site Scripting and unsafe DOM patterns
# ─────────────────────────────────────────────────────────────────────────────

def validate_xss(src: str, stripped: str) -> List[Violation]:
    v: List[Violation] = []

    # ── dangerouslySetInnerHTML without DOMPurify ─────────────────────────────
    has_dangerous_html = bool(re.search(r'dangerouslySetInnerHTML', stripped))
    has_dompurify      = bool(re.search(r'DOMPurify|dompurify', src))

    if has_dangerous_html and not has_dompurify:
        m = re.search(r'dangerouslySetInnerHTML', stripped)
        v.append(Violation(
            category = 'XSS',
            severity = 'CRITICAL',
            rule     = 'XSS — dangerouslySetInnerHTML Without DOMPurify',
            message  = (
                'dangerouslySetInnerHTML is used without DOMPurify sanitization. '
                'Rendering unsanitized HTML is a critical XSS vulnerability. '
                'Always sanitize with DOMPurify before rendering:\n'
                '  import DOMPurify from "dompurify";\n'
                '  <div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(userContent) }} />\n'
                'Install: npm install dompurify @types/dompurify'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()) if m else None,
        ))
    elif has_dangerous_html and has_dompurify:
        # Check that DOMPurify.sanitize() is actually called alongside it
        sanitize_near_dangerous = re.search(
            r'DOMPurify\.sanitize\s*\(',
            src,
        )
        if not sanitize_near_dangerous:
            v.append(Violation(
                category = 'XSS',
                severity = 'HIGH',
                rule     = 'XSS — DOMPurify Imported but .sanitize() Not Called',
                message  = (
                    'DOMPurify is imported but DOMPurify.sanitize() does not appear '
                    'to be called. Ensure the HTML content is sanitized before passing '
                    'it to dangerouslySetInnerHTML:\n'
                    '  __html: DOMPurify.sanitize(userContent)'
                ),
                ref  = REF['sec'],
            ))

    # ── eval() usage ──────────────────────────────────────────────────────────
    eval_usage = re.compile(r'\beval\s*\(')
    for m in eval_usage.finditer(stripped):
        v.append(Violation(
            category = 'XSS',
            severity = 'CRITICAL',
            rule     = 'XSS — eval() Usage',
            message  = (
                'eval() is used, which executes arbitrary code and is a critical security risk. '
                'It is also flagged by OWASP Top 10 A03 (Injection). '
                'Remove eval() entirely — there is always a safer alternative:\n'
                '  JSON.parse()     for parsing JSON strings\n'
                '  Function lookup tables for dynamic dispatch\n'
                '  Proper templating for dynamic content'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()),
        ))

    # ── Direct .innerHTML assignment ──────────────────────────────────────────
    inner_html = re.compile(r'\.innerHTML\s*=(?!=)')   # = but not ==
    for m in inner_html.finditer(stripped):
        v.append(Violation(
            category = 'XSS',
            severity = 'HIGH',
            rule     = 'XSS — Direct .innerHTML Assignment',
            message  = (
                'Direct .innerHTML assignment bypasses React\'s virtual DOM and is '
                'an XSS vulnerability when the content includes user-controlled data. '
                'Use dangerouslySetInnerHTML with DOMPurify if HTML rendering is '
                'genuinely required, or use React\'s JSX rendering for everything else.'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()),
        ))

    # ── document.write() ──────────────────────────────────────────────────────
    doc_write = re.compile(r'\bdocument\.write\s*\(')
    for m in doc_write.finditer(stripped):
        v.append(Violation(
            category = 'XSS',
            severity = 'HIGH',
            rule     = 'XSS — document.write()',
            message  = (
                'document.write() is deprecated, overrides the entire page, and '
                'is an XSS risk when used with dynamic content. '
                'Remove it — use React\'s JSX rendering instead.'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()),
        ))

    # ── Disabling Content Security Policy inline ───────────────────────────────
    csp_disable = re.compile(
        r'(?:unsafe-inline|unsafe-eval)',
        re.IGNORECASE,
    )
    for m in csp_disable.finditer(src):
        # Only flag if in a string context (not a comment explaining CSP)
        raw_line = src.splitlines()[line_of(src, m.start()) - 1].strip()
        if not raw_line.startswith('//') and not raw_line.startswith('*'):
            v.append(Violation(
                category = 'XSS',
                severity = 'HIGH',
                rule     = 'XSS — CSP unsafe-inline / unsafe-eval',
                message  = (
                    f'"{m.group(0)}" found in source — this disables Content Security Policy '
                    f'protections against XSS and inline script injection. '
                    f'Remove unsafe-inline and unsafe-eval from CSP headers and use '
                    f'nonce-based or hash-based CSP instead.'
                ),
                ref  = REF['sec'],
                line = line_of(src, m.start()),
            ))
            break   # one violation per file for CSP

    return v


# ─────────────────────────────────────────────────────────────────────────────
# § 5.2  NETWORK — Insecure network and API patterns
# ─────────────────────────────────────────────────────────────────────────────

def validate_network(src: str, stripped: str) -> List[Violation]:
    v: List[Violation] = []

    # ── HTTP (not HTTPS) used in API calls or baseURL ─────────────────────────
    http_in_call = re.compile(
        r'''(?:fetch|axios|httpClient)\s*(?:\.\w+)?\s*\(\s*['"]http://'''
        r'|baseURL\s*:\s*[\'"]http://'
        r'|baseUrl\s*:\s*[\'"]http://',
        re.IGNORECASE,
    )
    for m in http_in_call.finditer(src):
        raw_line = src.splitlines()[line_of(src, m.start()) - 1].strip()
        if raw_line.startswith('//') or raw_line.startswith('*'):
            continue
        v.append(Violation(
            category = 'NETWORK',
            severity = 'HIGH',
            rule     = 'Network Security — HTTP Instead of HTTPS',
            message  = (
                'An API call or base URL uses http:// instead of https://. '
                'All API calls must use HTTPS to prevent man-in-the-middle attacks '
                'and credential interception in transit. '
                'Replace http:// with https:// or reference it via an environment variable:\n'
                '  baseURL: import.meta.env.VITE_API_BASE_URL   // set to https:// in .env'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()),
        ))

    # ── API key or secret embedded in URL query string ────────────────────────
    key_in_url = re.compile(
        r'''['"]https?://[^'"]*[?&](?:api_?key|apikey|token|secret|key)\s*=\s*[^&'"]{4,}['"]''',
        re.IGNORECASE,
    )
    for m in key_in_url.finditer(src):
        raw_line = src.splitlines()[line_of(src, m.start()) - 1].strip()
        if raw_line.startswith('//') or raw_line.startswith('*'):
            continue
        v.append(Violation(
            category = 'NETWORK',
            severity = 'HIGH',
            rule     = 'Network Security — Credential in URL Query String',
            message  = (
                'An API key or token appears to be embedded in a URL query string. '
                'URL query parameters are logged in server logs, browser history, '
                'and proxy caches — they must not carry credentials. '
                'Send credentials in request headers instead:\n'
                '  headers: { Authorization: `Bearer ${token}` }'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()),
        ))

    # ── CORS wildcard or disabled credentials check ───────────────────────────
    cors_wildcard = re.compile(
        r'''(?:Access-Control-Allow-Origin['"]\s*:\s*['"][*]|'''
        r'''withCredentials\s*:\s*false)''',
        re.IGNORECASE,
    )
    for m in cors_wildcard.finditer(stripped):
        v.append(Violation(
            category = 'NETWORK',
            severity = 'MEDIUM',
            rule     = 'Network Security — CORS Wildcard / Disabled Credentials',
            message  = (
                'A CORS wildcard (*) or withCredentials: false pattern was found. '
                'Wildcard CORS on authenticated endpoints allows any origin to make '
                'credentialed requests. Restrict Access-Control-Allow-Origin to '
                'known trusted origins and use withCredentials: true where auth is needed.'
            ),
            ref  = REF['sec'],
            line = line_of(src, m.start()),
        ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# § 6 / § 7  DEP — Library import governance (source files)
# ─────────────────────────────────────────────────────────────────────────────

# §6 — Approved library registry
APPROVED_PACKAGES = {
    # Core React
    'react', 'react-dom', 'react-scripts',
    # Routing (§6)
    'react-router-dom', 'react-router',
    # State (§6)
    '@reduxjs/toolkit', 'zustand', 'reselect', 'immer',
    # HTTP (§6)
    'axios',
    # UI (§6)
    '@mui/material', '@mui/icons-material', '@mui/system', '@mui/lab',
    '@emotion/react', '@emotion/styled',
    'antd', '@ant-design/icons',
    # Validation (§6)
    'zod', 'yup', '@hookform/resolvers',
    # Forms (§6)
    'react-hook-form',
    # Dates (§6)
    'date-fns', 'date-fns-tz',
    # Utilities (§6)
    'lodash', 'lodash-es',
    # Testing (§6)
    'jest', '@jest/globals', 'jest-environment-jsdom',
    '@testing-library/react', '@testing-library/user-event', '@testing-library/jest-dom',
    'ts-jest', 'babel-jest',
    # Performance (react-performance skill)
    'react-window', 'react-virtualized',
    # Security
    'dompurify',
    # Accessibility
    'focus-trap-react',
    # Error boundaries
    'react-error-boundary',
    # TypeScript
    'typescript',
    # Build
    'vite', '@vitejs/plugin-react', '@vitejs/plugin-react-swc',
    'webpack', 'webpack-cli',
    # Linting
    'eslint', 'prettier',
    '@typescript-eslint/eslint-plugin', '@typescript-eslint/parser',
    'eslint-plugin-react', 'eslint-plugin-react-hooks', 'eslint-plugin-jsx-a11y',
    # Type stubs
    '@types/react', '@types/react-dom', '@types/lodash', '@types/node',
    '@types/jest', '@types/dompurify',
    # Query / server state
    '@tanstack/react-query',
    # Monitoring
    '@sentry/react', '@sentry/browser',
    # i18n
    'react-i18next', 'i18next',
    # Misc
    'classnames', 'clsx', 'uuid',
    'styled-components', 'sass', 'less',
}

# §7 — Prohibited packages with reason and replacement
PROHIBITED_PACKAGES: dict = {
    # ── Deprecated libraries (§7) ──────────────────────────────────────────
    'moment': (
        'DEPRECATED',
        'moment.js is listed in §7 as a deprecated library. '
        'It is deprecated by its own maintainers, has a 67KB gzipped bundle, '
        'and mutates date objects. Use date-fns instead (approved §6):\n'
        '  npm uninstall moment && npm install date-fns'
    ),
    'moment-timezone': (
        'DEPRECATED',
        'Use date-fns-tz instead — it is the tree-shakeable, immutable alternative.'
    ),
    'enzyme': (
        'DEPRECATED',
        'enzyme is listed in §7 as deprecated. Use @testing-library/react instead (approved §6):\n'
        '  npm uninstall enzyme && npm install @testing-library/react @testing-library/user-event'
    ),
    'enzyme-adapter-react-16': ('DEPRECATED', 'Remove along with enzyme. Use @testing-library/react.'),
    'enzyme-adapter-react-17': ('DEPRECATED', 'Remove along with enzyme. Use @testing-library/react.'),
    'request':         ('DEPRECATED', 'request is deprecated. Use axios instead (approved §6).'),
    'request-promise': ('DEPRECATED', 'request-promise is deprecated. Use axios instead.'),
    'underscore':      ('DEPRECATED', 'Superseded by lodash (approved §6) and built-in array methods.'),
    'backbone':        ('DEPRECATED', 'Legacy MVC framework — use React component patterns.'),

    # ── DOM manipulation libraries (§7) ────────────────────────────────────
    'jquery': (
        'PROHIBITED',
        'jQuery is a DOM manipulation library prohibited by §7. '
        'It directly mutates the real DOM, conflicting with React\'s virtual DOM reconciler '
        'and causing unpredictable rendering bugs. Remove and replace with React state/refs.'
    ),
    'jquery-ui':    ('PROHIBITED', 'jQuery UI is a DOM manipulation library — remove (§7).'),
    'jquery.min':   ('PROHIBITED', 'jQuery bundle — DOM manipulation library (§7).'),
    'prototype':    ('PROHIBITED', 'DOM manipulation library — conflicts with React (§7).'),
    'mootools':     ('PROHIBITED', 'DOM manipulation library — conflicts with React (§7).'),
    'dojo':         ('PROHIBITED', 'DOM manipulation library — conflicts with React (§7).'),

    # ── Legacy Redux (§5.5 / §7) ────────────────────────────────────────────
    'redux': (
        'LEGACY',
        'Plain "redux" as a direct dependency is the legacy pattern (§5.5). '
        '@reduxjs/toolkit includes redux internally — add @reduxjs/toolkit directly:\n'
        '  npm uninstall redux && npm install @reduxjs/toolkit'
    ),
    'react-redux': (
        'LEGACY',
        'react-redux should be a dependency of @reduxjs/toolkit, not a standalone entry. '
        'If you need Redux bindings for React, depend on @reduxjs/toolkit only — it re-exports '
        'the necessary react-redux bindings.'
    ),

    # ── Legacy test libraries (§7 — use approved alternatives) ─────────────
    'mocha':    ('DISCOURAGED', 'Use Jest instead (approved §6).'),
    'jasmine':  ('DISCOURAGED', 'Use Jest instead (approved §6).'),
    'chai':     ('DISCOURAGED', 'Use Jest built-in matchers (expect) instead.'),
    'sinon':    ('DISCOURAGED', 'Use Jest mock functions (jest.fn(), jest.spyOn()) instead.'),

    # ── Known security / supply-chain risk (§7 — known vulnerabilities) ────
    'event-stream': (
        'SECURITY',
        'event-stream was the target of a high-profile supply chain attack (2018). '
        'Do not use this package under any circumstances (§7 — known vulnerabilities).'
    ),
    'node-serialize': (
        'SECURITY',
        'node-serialize has a known Remote Code Execution (RCE) vulnerability. '
        'Remove immediately (§7 — known vulnerabilities).'
    ),
    'flatmap-stream': (
        'SECURITY',
        'flatmap-stream was the malicious payload in the event-stream supply chain attack. '
        'Remove immediately (§7 — known vulnerabilities).'
    ),
    'eslint-scope': (
        'SECURITY',
        'An older version of eslint-scope was compromised in a credential-theft attack. '
        'Ensure you are on the latest version and run npm audit.'
    ),
}

# Regex to extract package name from import/require statements
_IMPORT_RE = re.compile(
    r'''(?:import\s+.*?\s+from\s+|import\s+|require\s*\(\s*)['"]([^'"./][^'"]*?)['"]''',
    re.MULTILINE,
)


def _pkg_root(name: str) -> str:
    """Return the top-level package name (strip sub-paths like @mui/material/Button)."""
    if name.startswith('@'):
        parts = name.split('/')
        return '/'.join(parts[:2])   # @scope/pkg
    return name.split('/')[0]


def validate_library_imports(src: str) -> List[Violation]:
    v: List[Violation] = []
    seen: set = set()

    for m in _IMPORT_RE.finditer(src):
        raw_name = m.group(1).strip()
        pkg = _pkg_root(raw_name)

        if pkg in seen:
            continue
        seen.add(pkg)

        if pkg in PROHIBITED_PACKAGES:
            kind, reason = PROHIBITED_PACKAGES[pkg]
            severity_map = {
                'SECURITY': 'CRITICAL', 'PROHIBITED': 'HIGH',
                'DEPRECATED': 'HIGH',   'LEGACY': 'HIGH', 'DISCOURAGED': 'MEDIUM',
            }
            v.append(Violation(
                category = 'DEP',
                severity = severity_map.get(kind, 'HIGH'),
                rule     = f'Library Governance — {kind}: "{pkg}"',
                message  = reason,
                ref      = REF['avoid'],
                line     = line_of(src, m.start()),
            ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# § 6 / § 7  PKG — package.json dependency governance
# ─────────────────────────────────────────────────────────────────────────────

# Suspicious postinstall / install script patterns (supply-chain hygiene)
_SUSPICIOUS_SCRIPTS = [
    (re.compile(r'\bcurl\b'),   'curl in install script — can download and execute remote code'),
    (re.compile(r'\bwget\b'),   'wget in install script — can download and execute remote code'),
    (re.compile(r'\beval\b'),   'eval in install script — executes arbitrary code'),
    (re.compile(r'\bsh\s+-c\b'), 'sh -c in install script — executes arbitrary shell commands'),
    (re.compile(r'\bbash\s+-c\b'), 'bash -c in install script'),
]


def validate_package_json(content: str, path: Path) -> List[Violation]:
    v: List[Violation] = []

    try:
        pkg = json.loads(content)
    except json.JSONDecodeError as e:
        v.append(Violation(
            category = 'PKG',
            severity = 'MEDIUM',
            rule     = 'package.json — JSON Parse Error',
            message  = f'package.json could not be parsed: {e}. Fix the JSON syntax.',
            ref      = REF['dep'],
        ))
        return v

    # ── Check dependencies and devDependencies ────────────────────────────────
    all_deps: dict = {}
    all_deps.update(pkg.get('dependencies', {}))
    all_deps.update(pkg.get('devDependencies', {}))
    all_deps.update(pkg.get('peerDependencies', {}))

    seen_pkgs: set = set()

    for dep_name in all_deps:
        pkg_root = _pkg_root(dep_name)
        if pkg_root in seen_pkgs:
            continue
        seen_pkgs.add(pkg_root)

        if pkg_root in PROHIBITED_PACKAGES:
            kind, reason = PROHIBITED_PACKAGES[pkg_root]
            severity_map = {
                'SECURITY': 'CRITICAL', 'PROHIBITED': 'HIGH',
                'DEPRECATED': 'HIGH',   'LEGACY': 'HIGH', 'DISCOURAGED': 'MEDIUM',
            }
            v.append(Violation(
                category = 'PKG',
                severity = severity_map.get(kind, 'HIGH'),
                rule     = f'Dependency Governance — {kind}: "{pkg_root}"',
                message  = (
                    f'"{dep_name}" is in your dependencies but is listed in §7 as '
                    f'a library to avoid.\n{reason}'
                ),
                ref      = REF['avoid'],
            ))

    # ── Warn on packages not on the approved list (informational) ─────────────
    unrecognised = [
        dep for dep in seen_pkgs
        if dep not in PROHIBITED_PACKAGES and dep not in APPROVED_PACKAGES
        and not dep.startswith('@types/')   # type stubs are generally fine
        and not dep.startswith('@babel/')   # build tooling
        and not dep.startswith('eslint-')   # linting plugins
        and not dep.startswith('babel-')    # babel presets
        and not dep.startswith('@swc/')     # swc build
    ]

    if unrecognised:
        v.append(Violation(
            category = 'PKG',
            severity = 'MEDIUM',
            rule     = 'Dependency Governance — Unapproved Library Review Required',
            message  = (
                'The following packages are not on the approved library list (§6) '
                'and require review before use. Per §6, all dependencies must come from '
                'a trusted repository, be actively maintained, and pass vulnerability scanning:\n'
                + '\n'.join(f'  • {pkg}' for pkg in sorted(unrecognised))
                + '\n\nFor each: verify the license (MIT/Apache 2.0/BSD/ISC), run npm audit, '
                'check bundle size at bundlephobia.com, and confirm TypeScript types are available.'
            ),
            ref = REF['dep'],
        ))

    # ── Suspicious lifecycle scripts ──────────────────────────────────────────
    scripts = pkg.get('scripts', {})
    risky_script_hooks = ('preinstall', 'postinstall', 'install', 'prepare')

    for hook_name in risky_script_hooks:
        script_val = scripts.get(hook_name, '')
        if not script_val:
            continue
        for pattern, description in _SUSPICIOUS_SCRIPTS:
            if pattern.search(script_val):
                v.append(Violation(
                    category = 'PKG',
                    severity = 'HIGH',
                    rule     = f'Dependency Security — Suspicious Install Script ({hook_name})',
                    message  = (
                        f'The "{hook_name}" script contains a suspicious command: {description}.\n'
                        f'Script value: {script_val[:120]}\n'
                        f'Malicious packages often use install-time scripts to exfiltrate '
                        f'credentials or install backdoors. Review this script and remove it '
                        f'if it is not explicitly required by a trusted dependency.'
                    ),
                    ref = REF['avoid'],
                ))
                break   # one violation per script hook

    # ── Flag missing npm audit / vulnerability tooling ────────────────────────
    has_audit_script = any(
        'audit' in v_val or 'snyk' in v_val
        for v_val in scripts.values()
    )
    if not has_audit_script and len(all_deps) > 5:
        v.append(Violation(
            category = 'PKG',
            severity = 'MEDIUM',
            rule     = 'Dependency Security — No Audit Script Defined',
            message  = (
                'No "audit" or "snyk" command is defined in npm scripts. '
                'Per §6 and §7, dependencies must pass vulnerability scanning. '
                'Add an audit step to your scripts and CI pipeline:\n'
                '  "scripts": { "audit": "npm audit --audit-level=high" }'
            ),
            ref = REF['avoid'],
        ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# § 5.2  ENV — Environment file scanning
# ─────────────────────────────────────────────────────────────────────────────

# Pattern to match a key=value line in a .env file (excluding blank / comment lines)
_ENV_LINE_RE    = re.compile(r'^([A-Z_][A-Z0-9_]*)\s*=\s*(.+)$', re.MULTILINE | re.IGNORECASE)

# Values that are obviously placeholders — do not flag these
_PLACEHOLDER_RE = re.compile(
    r'^(?:your[_\-]|YOUR[_\-]|<your|<YOUR|example|placeholder|'
    r'xxx|XXX|changeme|todo|TODO|dummy|test|sample|""|\'\').*$',
    re.IGNORECASE,
)


def validate_env_file(content: str, path: Path) -> List[Violation]:
    v: List[Violation] = []

    # ── Always remind: this file must be in .gitignore ────────────────────────
    v.append(Violation(
        category = 'ENV',
        severity = 'HIGH',
        rule     = 'Environment File — Must Be in .gitignore',
        message  = (
            f'"{path.name}" is an environment file and must be listed in .gitignore. '
            f'Committing it to version control exposes all credentials to anyone with '
            f'repository access. Ensure your .gitignore includes:\n'
            f'  .env\n'
            f'  .env.local\n'
            f'  .env.*.local\n'
            f'Also maintain a .env.example with placeholder values for documentation.'
        ),
        ref = REF['sec'],
    ))

    # ── Scan for high-confidence secret patterns in values ────────────────────
    for m in _ENV_LINE_RE.finditer(content):
        key   = m.group(1)
        value = m.group(2).strip().strip('"').strip("'")

        if not value or _PLACEHOLDER_RE.match(value):
            continue

        # Check value against service-specific secret patterns
        for pattern, label, severity in _SERVICE_SECRETS:
            if pattern.search(value):
                v.append(Violation(
                    category = 'ENV',
                    severity = severity,
                    rule     = f'Environment File — {label} Detected',
                    message  = (
                        f'A {label} pattern was found in "{key}" of {path.name}. '
                        f'If this file is not already gitignored, add it immediately:\n'
                        f'  echo "{path.name}" >> .gitignore\n'
                        f'If this credential has already been committed, rotate it now — '
                        f'git history is permanent even after deletion.'
                    ),
                    ref  = REF['sec'],
                    line = content[:m.start()].count('\n') + 1,
                ))
                break

    return v


# ─────────────────────────────────────────────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────────────────────────────────────────────

def read_file(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')


def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input    = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')
    if not file_path_str:
        return [], ''

    path  = Path(file_path_str)
    scope = file_scope(path)

    if scope == 'skip':
        return [], file_path_str

    content = read_file(path, tool_input)
    if not content.strip():
        return [], file_path_str

    all_violations: List[Violation] = []

    if scope == 'source':
        stripped = strip_comments(content)
        all_violations += validate_secrets(content, path)
        all_violations += validate_xss(content, stripped)
        all_violations += validate_network(content, stripped)
        if not is_test_file(path):
            all_violations += validate_library_imports(content)

    elif scope == 'package_json':
        all_violations += validate_package_json(content, path)

    elif scope == 'env':
        all_violations += validate_env_file(content, path)

    # Sort by severity (CRITICAL first), then by line number
    all_violations.sort(
        key=lambda v_: (SEVERITY_ORDER.get(v_.severity, 9), v_.line or 0)
    )

    return all_violations, file_path_str


def main() -> None:
    try:
        raw     = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, Exception):
        sys.exit(0)

    violations, file_path = run(payload)

    if not violations:
        sys.exit(0)

    # ── Formatted report ──────────────────────────────────────────────────────
    width   = 72
    divider = '─' * width

    sev_icons = {'CRITICAL': '🔴 CRITICAL', 'HIGH': '🟠 HIGH', 'MEDIUM': '🟡 MEDIUM'}
    cat_labels = {
        'SECRETS': '🔑 SECRETS & CREDENTIALS',
        'XSS':     '💉 XSS / UNSAFE DOM',
        'NETWORK': '🌐 NETWORK SECURITY',
        'DEP':     '📦 LIBRARY IMPORTS',
        'PKG':     '📋 PACKAGE.JSON GOVERNANCE',
        'ENV':     '🗝️  ENVIRONMENT FILE',
    }

    by_cat: dict = {}
    for viol in violations:
        by_cat.setdefault(viol.category, []).append(viol)

    lines = [
        '',
        f'⚠️  React Security & Dependency Check — {len(violations)} violation(s)',
        f'   File: {file_path}',
        divider,
        '',
    ]

    n = 1
    for cat in ('SECRETS', 'XSS', 'NETWORK', 'DEP', 'PKG', 'ENV'):
        if cat not in by_cat:
            continue
        lines.append(f'  {cat_labels.get(cat, cat)}')
        lines.append('')
        for viol in by_cat[cat]:
            loc = f'  (line {viol.line})' if viol.line else ''
            sev = sev_icons.get(viol.severity, viol.severity)
            lines += [
                f'  [{n}]  {sev}  {viol.rule}{loc}',
                f'       Ref: {viol.ref}',
            ]
            for msg_line in viol.message.splitlines():
                lines.append(f'       {msg_line}')
            lines.append('')
            n += 1

    lines += [
        divider,
        'Action required: resolve every violation above before this file is complete.',
        'Security violations (CRITICAL/HIGH) must be fixed — they are not optional.',
        '',
    ]

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
