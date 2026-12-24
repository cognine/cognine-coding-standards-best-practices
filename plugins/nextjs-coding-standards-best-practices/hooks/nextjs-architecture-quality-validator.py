#!/usr/bin/env python3
"""
nextjs-architecture-quality-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Next.js files written or edited by Claude against the architecture,
commenting, dependency and linting rules of the Next.js Open Source Coding
Standards document, covering:

  §1.4 / §8.1  TypeScript: no '@ts-nocheck'
  §5.2         API route handlers stay thin — no direct DB client or
               third-party HTTP calls in route files; input validated with Zod
  §5.2         Services must not instantiate repositories/clients with 'new'
  §4.1         Commented-out code / debugging console.log left in source
  §7           Libraries to avoid: moment, redux
  §8.2         eslint-disable without a documented reason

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

EXTS = {'.ts', '.tsx', '.js', '.jsx'}
SKIP_DIRS = {'node_modules', '.git', '.next', 'dist', 'build', 'out', 'coverage', '.cache'}

DOC = 'Next.js Coding Standards'
REF = {
    'ts':       f'{DOC} §1.4 / §8.1 (TypeScript for type safety; strict type checking)',
    'thin':     f'{DOC} §5.2 (API routes only handle HTTP; delegate to services; wrap external integrations)',
    'zod':      f'{DOC} §5.2 (API routes validate input using Zod)',
    'di':       f'{DOC} §5.2 (Dependency Injection; do not instantiate dependencies inside services)',
    'comment':  f'{DOC} §4.1 (remove commented-out code and debugging comments before merging)',
    'avoid':    f'{DOC} §7 (List of Libraries to Avoid)',
    'eslint':   f'{DOC} §8.2 (avoid disabling ESLint rules; document the reason if disabled)',
}

DB_CLIENT = re.compile(r'\b(prisma\s*\.\s*\w+\s*\.\s*(?:find|create|update|delete|upsert|count|aggregate)\w*|new\s+PrismaClient\s*\()')
EXTERNAL_HTTP = re.compile(r"""\b(axios\s*\.\s*(?:get|post|put|patch|delete|request)\s*\(|fetch\s*\(\s*['"`]https?://)""")
DEBUG_LOG = re.compile(r'^\s*console\.(?:log|debug)\s*\(', re.M)
COMMENTED_CODE = re.compile(
    r'^\s*//\s*(?:const|let|var|import|export|return|if\s*\(|for\s*\(|await\s|function\s|\w+\.\w+\(.*\)\s*;?\s*$)', re.M)
ESLINT_DISABLE = re.compile(r'(?://|/\*)\s*eslint-disable(?:-next-line|-line)?\b([^\n]*)')
MOMENT = re.compile(r"""(?:from\s+|require\(\s*)['"]moment(?:-timezone)?['"]""")
REDUX = re.compile(r"""(?:from\s+|require\(\s*)['"](?:redux|react-redux|@reduxjs/toolkit)['"]""")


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


def is_route_handler(path: Path) -> bool:
    parts = path.parts
    if path.stem == 'route' and 'app' in parts:
        return True
    return 'pages' in parts and 'api' in parts


def is_service(path: Path) -> bool:
    return path.parent.name == 'services' or path.stem.endswith('Service')


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')


def validate_route_thin(content: str) -> List[Violation]:
    out: List[Violation] = []
    if DB_CLIENT.search(content):
        out.append(Violation('DB access inside API route',
                             'Route handler touches the database client directly; call a service (Route → Service → Repository).',
                             REF['thin']))
    if EXTERNAL_HTTP.search(content):
        out.append(Violation('Third-party API called from route handler',
                             'Wrap external integrations behind a service/client layer instead of calling them from a route handler.',
                             REF['thin']))
    has_body = re.search(r'\b(?:req\.body|request\.json\s*\(|await\s+req\.json\s*\(|searchParams)', content)
    if has_body and not re.search(r'\bz\.\w+|\.(?:safeParse|parse)\s*\(|from\s+[\'"]zod[\'"]', content):
        out.append(Violation('Route input not validated with Zod',
                             'Route reads request data but no Zod schema/parse is present; validate input before processing.',
                             REF['zod']))
    return out


def validate_service_di(content: str) -> List[Violation]:
    out: List[Violation] = []
    for m in re.finditer(r'\bnew\s+(\w*(?:Repository|Client|PrismaClient)\w*)\s*\(', content):
        out.append(Violation('Dependency instantiated inside service',
                             f"'new {m.group(1)}()' inside a service couples it to the dependency; inject it instead.",
                             REF['di']))
    return out


def validate_comments(content: str) -> List[Violation]:
    out: List[Violation] = []
    if COMMENTED_CODE.search(content):
        out.append(Violation('Commented-out code',
                             'Remove commented-out code before merging; version control keeps history.', REF['comment']))
    if DEBUG_LOG.search(content):
        out.append(Violation('Debugging console.log left in source',
                             'Remove debugging output before merging (use the server-side logger where logging is needed).',
                             REF['comment']))
    return out


def validate_eslint_and_ts(content: str) -> List[Violation]:
    out: List[Violation] = []
    for m in ESLINT_DISABLE.finditer(content):
        if '--' not in m.group(1):
            out.append(Violation('eslint-disable without reason',
                                 "Document why the rule is disabled, e.g. '// eslint-disable-next-line rule -- reason'.",
                                 REF['eslint']))
            break
    if re.search(r'@ts-nocheck', content):
        out.append(Violation('@ts-nocheck used',
                             'Do not switch off type checking for a file; strict TypeScript must be enforced.', REF['ts']))
    return out


def validate_avoided_libs(content: str) -> List[Violation]:
    out: List[Violation] = []
    if MOMENT.search(content):
        out.append(Violation('moment.js imported', 'moment.js is deprecated; use Day.js or date-fns.', REF['avoid']))
    if REDUX.search(content):
        out.append(Violation('Redux imported',
                             'Redux is on the avoid list unless justified; prefer Zustand or TanStack Query.', REF['avoid']))
    return out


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
    violations += validate_eslint_and_ts(content)
    if not is_test_file(path):
        violations += validate_comments(content)
        violations += validate_avoided_libs(content)
        if is_route_handler(path):
            violations += validate_route_thin(content)
        if is_service(path):
            violations += validate_service_di(content)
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
    lines = ['', f'Next.js Architecture & Quality — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
