#!/usr/bin/env python3
"""
nextjs-naming-structure-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Next.js files written or edited by Claude against §2 and §3 of the
Next.js Open Source Coding Standards document, covering:

  §2.1 / §3.2  React component files PascalCase, file name matches component
  §2.1 / §3.2  Custom hooks prefixed with 'use' (camelCase file)
  §2.1         PascalCase interfaces/types; UPPER_SNAKE_CASE enum members
  §2.1 / §3.2  kebab-case API route paths
  §3.1 / §3.2  Test files use .test.ts / .test.tsx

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

EXTS = {'.ts', '.tsx'}
SKIP_DIRS = {'node_modules', '.git', '.next', 'dist', 'build', 'out', 'coverage', '.cache'}
# Next.js-reserved file names follow the framework's own convention.
RESERVED_STEMS = {'page', 'layout', 'route', 'loading', 'error', 'not-found', 'template',
                  'default', 'middleware', 'global-error', 'index', 'instrumentation'}

DOC = 'Next.js Coding Standards'
REF = {
    'component': f'{DOC} §2.1 / §3.2 (React components: PascalCase, file name matches component)',
    'hook':      f'{DOC} §2.1 / §3.2 (custom hooks prefixed with use)',
    'type':      f'{DOC} §2.1 (TypeScript interfaces and types: PascalCase)',
    'enum':      f'{DOC} §2.1 (constants and enums: UPPER_SNAKE_CASE)',
    'route':     f'{DOC} §2.1 / §3.2 (API route paths: kebab-case)',
    'test':      f'{DOC} §3.1 / §3.2 (test files: .test.ts / .test.tsx)',
}

PASCAL = re.compile(r'^[A-Z][A-Za-z0-9]*$')
UPPER_SNAKE = re.compile(r'^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$')
KEBAB = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
HOOK_CALL = re.compile(r'\b(?:useState|useEffect|useReducer|useRef|useMemo|useCallback|useContext)\s*\(')


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix not in EXTS:
        return True
    return any(part in SKIP_DIRS for part in path.parts)


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')


def validate_component_file(path: Path, content: str) -> List[Violation]:
    out: List[Violation] = []
    if path.suffix != '.tsx' or path.stem in RESERVED_STEMS:
        return out
    names = re.findall(r'^\s*export\s+(?:default\s+)?(?:async\s+)?(?:function|const)\s+([A-Z]\w*)', content, re.M)
    if not names:
        return out
    if not PASCAL.match(path.stem):
        out.append(Violation('Component file not PascalCase',
                             f"'{path.name}' exports a React component; name the file in PascalCase (e.g. LoginForm.tsx).",
                             REF['component']))
    elif path.stem not in names:
        out.append(Violation('Component file name mismatch',
                             f"'{path.name}' exports {', '.join(names)}; the file name must match the component name.",
                             REF['component']))
    return out


def validate_hooks(path: Path, content: str) -> List[Violation]:
    out: List[Violation] = []
    if path.parent.name == 'hooks' and path.stem != 'index' and not re.match(r'^use[A-Z]\w*$', path.stem):
        out.append(Violation('Hook file not prefixed with use',
                             f"'{path.name}' lives in hooks/; custom hook files are camelCase prefixed with 'use' (e.g. useAuth.ts).",
                             REF['hook']))
    # lowercase-named functions that call React hooks but lack the use prefix
    for m in re.finditer(r'^\s*(?:export\s+)?(?:default\s+)?(?:function|const)\s+([a-z]\w*)', content, re.M):
        name = m.group(1)
        if name.startswith('use'):
            continue
        if HOOK_CALL.search(content[m.end():m.end() + 500]):
            out.append(Violation('Custom hook not prefixed with use',
                                 f"'{name}' calls React hooks; custom hooks must be named use<Name> (e.g. useFetchUser).",
                                 REF['hook']))
    return out


def validate_types(content: str) -> List[Violation]:
    out: List[Violation] = []
    for m in re.finditer(r'^\s*(?:export\s+)?(?:interface|type)\s+([A-Za-z_]\w*)', content, re.M):
        if not PASCAL.match(m.group(1)):
            out.append(Violation('Type/interface not PascalCase',
                                 f"'{m.group(1)}' should be PascalCase (e.g. UserProfile, ApiResponse).", REF['type']))
    for m in re.finditer(r'^\s*(?:export\s+)?(?:const\s+)?enum\s+(\w+)\s*\{([^}]*)\}', content, re.M | re.S):
        for member in re.findall(r'^\s*([A-Za-z_]\w*)\s*(?:=|,|$)', m.group(2), re.M):
            if not UPPER_SNAKE.match(member):
                out.append(Violation('Enum member not UPPER_SNAKE_CASE',
                                     f"Enum '{m.group(1)}' member '{member}' should be UPPER_SNAKE_CASE.", REF['enum']))
    return out


def validate_routes(path: Path, content: str) -> List[Violation]:
    out: List[Violation] = []
    seen = set()
    for m in re.finditer(r"""['"`](/api/[^'"`\s?]*)""", content):
        route = m.group(1)
        for seg in route.split('/')[2:]:
            if not seg or seg[0] in '[:${':
                continue
            if not KEBAB.match(seg) and (route, seg) not in seen:
                seen.add((route, seg))
                out.append(Violation('API route path not kebab-case',
                                     f"Segment '{seg}' in '{route}' should be kebab-case (e.g. /api/user-profile).", REF['route']))
    parts = path.parts
    if 'api' in parts:
        idx = len(parts) - 1 - parts[::-1].index('api')
        for seg in parts[idx + 1:-1]:
            if seg[0] in '[(@':
                continue
            if not KEBAB.match(seg):
                out.append(Violation('API route folder not kebab-case',
                                     f"Route folder '{seg}' should be kebab-case.", REF['route']))
    return out


def validate_test_file(path: Path) -> List[Violation]:
    if re.search(r'\.(spec|tests?)\.(ts|tsx)$', path.name) and not re.search(r'\.test\.(ts|tsx)$', path.name):
        return [Violation('Test file naming',
                          f"'{path.name}' should use the .test.ts / .test.tsx pattern (e.g. userService.test.ts).", REF['test'])]
    return []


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

    violations: List[Violation] = validate_test_file(path)
    if '.test' not in path.name:
        violations += validate_component_file(path, content)
        violations += validate_hooks(path, content)
        violations += validate_types(content)
        violations += validate_routes(path, content)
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
    lines = ['', f'Next.js Naming & Structure — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
