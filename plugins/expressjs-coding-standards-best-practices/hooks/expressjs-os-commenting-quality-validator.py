#!/usr/bin/env python3
"""
expressjs-os-commenting-quality-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Express.js files written or edited by Claude against §4
(Commenting and Documentation Standards) and §8.2 (Required ESLint Rules)
of the Coding Standards & Best Practices (Express Js) document, covering:

  §4.1  Inline Commenting Standards      — TODO/FIX comments must include a
                                            ticket reference
  §4.2  Function and Module Documentation — public functions/classes/modules
                                            must contain a JSDoc comment;
                                            deprecated code must carry the
                                            @deprecated JSDoc tag
  §8.2  Required ESLint Rules            — "no-empty": no empty catch blocks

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

EXPORTED_FUNCTION = re.compile(
    r'''(?:^|\n)\s*(?:module\.exports\.\w+|exports\.\w+)\s*=\s*(?:async\s+)?function|'''
    r'''(?:^|\n)\s*export\s+(?:async\s+)?function\s+\w+|'''
    r'''(?:^|\n)\s*export\s+class\s+\w+''',
)

TODO_NO_TICKET = re.compile(r'//\s*(TODO|FIXME|FIX)(?!\([A-Z]+-\d+\))\b', re.IGNORECASE)

DEPRECATED_MARKER = re.compile(r'@deprecated', re.IGNORECASE)
DEPRECATED_MENTION = re.compile(r'\bdeprecated\b', re.IGNORECASE)

EMPTY_CATCH = re.compile(r'catch\s*\([^)]*\)\s*\{\s*\}')

REF = {
    'todo':       'Coding Standards & Best Practices (Express Js) §4.1 Inline Commenting Standards',
    'jsdoc':      'Coding Standards & Best Practices (Express Js) §4.2 Function and Module Documentation',
    'deprecated': 'Coding Standards & Best Practices (Express Js) §4.2 Function and Module Documentation',
    'empty_catch':'Coding Standards & Best Practices (Express Js) §8.2 Required ESLint Rules ("no-empty")',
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


def validate_todo(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in TODO_NO_TICKET.finditer(content):
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='TODO/FIX Without Ticket Reference',
            message=(
                f'Line {line_no}: a TODO/FIX comment has no ticket reference. §4.1 requires a '
                f'ticket reference (e.g., TODO(JIRA-452)) and forbids leaving it unresolved in '
                f'production.'
            ),
            ref=REF['todo'],
        ))
    return v


def validate_jsdoc(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in EXPORTED_FUNCTION.finditer(content):
        preceding = content[max(0, m.start() - 300):m.start()]
        if '/**' not in preceding:
            line_no = content.count('\n', 0, m.start()) + 1
            v.append(Violation(
                rule='Public Function/Class Missing JSDoc',
                message=(
                    f'Line {line_no}: an exported function/class has no preceding JSDoc block. '
                    f'§4.2 requires all public functions, classes, and modules to contain a '
                    f'JSDoc comment explaining their purpose.'
                ),
                ref=REF['jsdoc'],
            ))
    return v


def validate_deprecated(content: str) -> List[Violation]:
    v: List[Violation] = []
    if DEPRECATED_MENTION.search(content) and not DEPRECATED_MARKER.search(content):
        v.append(Violation(
            rule='Deprecated Code Missing @deprecated Tag',
            message=(
                'The word "deprecated" appears in this file but no @deprecated JSDoc tag is '
                'present. §4.2 requires deprecated code to be marked with an @deprecated JSDoc '
                'tag indicating the replacement.'
            ),
            ref=REF['deprecated'],
        ))
    return v


def validate_empty_catch(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in EMPTY_CATCH.finditer(content):
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='Empty Catch Block',
            message=(
                f'Line {line_no}: an empty catch block was found. §8.2 requires the '
                f'"no-empty" ESLint rule — handle or log the error, or at minimum re-throw it.'
            ),
            ref=REF['empty_catch'],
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
    violations += validate_todo(content)
    violations += validate_empty_catch(content)

    if not is_test_file(path):
        violations += validate_jsdoc(content)
        violations += validate_deprecated(content)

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
    lines = ['', f'Express.js Commenting & Quality — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
