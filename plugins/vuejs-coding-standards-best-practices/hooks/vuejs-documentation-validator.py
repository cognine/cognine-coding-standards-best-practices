#!/usr/bin/env python3
"""
vuejs-documentation-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Vue.js files written or edited by Claude against §4.2 (Component
and Function Documentation) of the Coding Standards & Best Practices
(Vue.js) document, covering:

  §4.2  Component and Function Documentation — reusable components need a
        description comment at the top of <script>; composable functions
        need JSDoc with @param/@returns; service modules must document the
        API endpoints they call

Exit codes
  0  All validations passed (or file is outside scope — skip silently)
  2  Violations found; stdout is returned to Claude as actionable feedback
"""

import sys
import json
import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.cache'}
VUE_EXT = '.vue'
JS_EXTS = {'.js', '.ts'}

SCRIPT_BLOCK = re.compile(r'<script[^>]*>(.*?)</script>', re.DOTALL)
LEADING_COMMENT = re.compile(r'^\s*(?://.*\n\s*)*\s*(/\*\*?[\s\S]*?\*/|//[^\n]*)')

USE_PREFIX = re.compile(r'^use[A-Z][a-zA-Z0-9]*$')
EXPORTED_FUNCTION = re.compile(
    r'(?:^|\n)\s*export\s+(?:default\s+)?function\s+(\w+)|'
    r'(?:^|\n)\s*export\s+(?:default\s+)?const\s+(\w+)\s*=\s*\('
)

HTTP_CALL_PATTERN = re.compile(r'\baxios\.(get|post|put|patch|delete)\s*\(|\bfetch\s*\(')
ENDPOINT_DOC_PATTERN = re.compile(
    r'//\s*(GET|POST|PUT|PATCH|DELETE)\s+/|@endpoint|@api\b',
    re.IGNORECASE,
)

REF = {
    'component': 'Coding Standards & Best Practices (Vue.js) §4.2 Component and Function Documentation (component description comment)',
    'composable':'Coding Standards & Best Practices (Vue.js) §4.2 Component and Function Documentation (composable JSDoc @param/@returns)',
    'service':   'Coding Standards & Best Practices (Vue.js) §4.2 Component and Function Documentation (service modules must document endpoints)',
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


def category_from_path(path: Path) -> Optional[str]:
    for part in path.parts:
        if part == 'composables':
            return 'composable'
        if part == 'services':
            return 'service'
    return None


def validate_component_description(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if path.suffix != VUE_EXT:
        return v
    m = SCRIPT_BLOCK.search(content)
    if not m:
        return v
    script_body = m.group(1)
    if not LEADING_COMMENT.match(script_body.lstrip('\n')):
        v.append(Violation(
            rule='Component Missing Description Comment',
            message=(
                'This component has no description comment at the top of its <script> '
                'section. §4.2: reusable components must include a brief description of '
                'their purpose via a comment block at the top of the <script> section.'
            ),
            ref=REF['component'],
        ))
    return v


def validate_composable_jsdoc(path: Path, content: str, category: Optional[str]) -> List[Violation]:
    v: List[Violation] = []
    is_composable = category == 'composable' or USE_PREFIX.match(path.stem)
    if not is_composable:
        return v

    for m in EXPORTED_FUNCTION.finditer(content):
        fn_name = m.group(1) or m.group(2)
        if not fn_name or not USE_PREFIX.match(fn_name):
            continue
        preceding = content[max(0, m.start() - 300):m.start()]
        has_jsdoc = '/**' in preceding
        has_param = '@param' in preceding
        has_returns = '@returns' in preceding or '@return' in preceding
        line_no = content.count('\n', 0, m.start()) + 1

        if not has_jsdoc:
            v.append(Violation(
                rule='Composable Missing JSDoc',
                message=(
                    f'Line {line_no}: "{fn_name}" has no preceding JSDoc block. §4.2: '
                    f'composable functions must include JSDoc comments with @param and '
                    f'@returns.'
                ),
                ref=REF['composable'],
            ))
        else:
            if not has_param:
                v.append(Violation(
                    rule='Composable JSDoc Missing @param',
                    message=f'Line {line_no}: "{fn_name}" JSDoc has no @param tag.',
                    ref=REF['composable'],
                ))
            if not has_returns:
                v.append(Violation(
                    rule='Composable JSDoc Missing @returns',
                    message=f'Line {line_no}: "{fn_name}" JSDoc has no @returns tag.',
                    ref=REF['composable'],
                ))
    return v


def validate_service_endpoint_docs(path: Path, content: str, category: Optional[str]) -> List[Violation]:
    v: List[Violation] = []
    if category != 'service':
        return v
    if HTTP_CALL_PATTERN.search(content) and not ENDPOINT_DOC_PATTERN.search(content):
        v.append(Violation(
            rule='Service Module Missing Endpoint Documentation',
            message=(
                'This service makes HTTP calls but does not document the endpoints it '
                'interacts with. §4.2: service modules must document the API endpoints they '
                'interact with, e.g. a comment "// GET /api/users/:id" above the call.'
            ),
            ref=REF['service'],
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

    if is_test_file(path):
        return [], file_path_str

    category = category_from_path(path)

    violations: List[Violation] = []
    violations += validate_component_description(path, content)
    violations += validate_composable_jsdoc(path, content, category)
    violations += validate_service_endpoint_docs(path, content, category)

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
    lines = ['', f'Vue.js Documentation — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
