#!/usr/bin/env python3
"""
vuejs-naming-structure-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Vue.js project files written or edited by Claude against §2
(Naming Conventions, Folder and File Structure) and §3 (File Naming
Conventions) of the Coding Standards & Best Practices (Vue.js) document,
covering:

  §2.1  Naming Conventions          — PascalCase component/file names,
                                       camelCase composables prefixed 'use'
  §2.3  Folder Structure Guidelines — avoid direct API calls inside Vue
                                       components; centralize API
                                       communication in service modules
  §3.2  File Naming by Type         — composables/services/store/utils/
                                       constants files use camelCase, not
                                       PascalCase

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

PASCAL_CASE = re.compile(r'^[A-Z][a-zA-Z0-9]*$')
CAMEL_CASE = re.compile(r'^[a-z][a-zA-Z0-9]*$')
USE_PREFIX = re.compile(r'^use[A-Z][a-zA-Z0-9]*$')

API_CALL_PATTERN = re.compile(
    r'\baxios\.(get|post|put|patch|delete)\s*\(|'
    r'(?<!\.)\bfetch\s*\(',
)

REF = {
    'pascal':    'Coding Standards & Best Practices (Vue.js) §2.1 Naming Conventions (PascalCase component/file names)',
    'composable':'Coding Standards & Best Practices (Vue.js) §2.1 Naming Conventions (composables camelCase, prefixed "use")',
    'api':       'Coding Standards & Best Practices (Vue.js) §2.3 Folder Structure Guidelines (no direct API calls in components)',
    'camel':     'Coding Standards & Best Practices (Vue.js) §3.2 File Naming by Type (camelCase for services/store/utils/constants)',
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
        if part == 'components':
            return 'component'
        if part == 'views':
            return 'view'
        if part == 'composables':
            return 'composable'
        if part == 'services':
            return 'service'
        if part == 'store':
            return 'store'
        if part == 'utils':
            return 'util'
        if part == 'constants':
            return 'constant'
    return None


def validate_vue_component_naming(path: Path) -> List[Violation]:
    v: List[Violation] = []
    if path.suffix == VUE_EXT and path.stem not in {'App'}:
        if not PASCAL_CASE.match(path.stem):
            v.append(Violation(
                rule='Vue Component File Naming — PascalCase Required',
                message=(
                    f'"{path.name}" does not use PascalCase. §2.1/§3.1 require PascalCase for '
                    f'Vue single-file component names (e.g., UserProfile.vue, AppHeader.vue).'
                ),
                ref=REF['pascal'],
            ))
    return v


def validate_composable_naming(path: Path, category: Optional[str]) -> List[Violation]:
    v: List[Violation] = []
    is_composable_by_name = USE_PREFIX.match(path.stem)
    if category == 'composable' or is_composable_by_name:
        if not USE_PREFIX.match(path.stem):
            v.append(Violation(
                rule='Composable Naming — camelCase Prefixed "use" Required',
                message=(
                    f'"{path.name}" is in composables/ but its name is not camelCase prefixed '
                    f'with "use". §2.1: use camelCase for composable function names prefixed '
                    f'with "use" (e.g., useAuth.js, useFetchData.js).'
                ),
                ref=REF['composable'],
            ))
    return v


def validate_camel_case_by_type(path: Path, category: Optional[str]) -> List[Violation]:
    v: List[Violation] = []
    if category in {'service', 'store', 'util', 'constant'} and path.suffix in JS_EXTS:
        if not CAMEL_CASE.match(path.stem) and not USE_PREFIX.match(path.stem):
            v.append(Violation(
                rule='File Naming by Type — camelCase Required',
                message=(
                    f'"{path.name}" is in {category}s/ but is not camelCase. §3.2 expects '
                    f'camelCase for {category} files (e.g., authService.js, userStore.js, '
                    f'formatDate.js, apiConstants.js).'
                ),
                ref=REF['camel'],
            ))
    return v


def validate_no_direct_api_in_component(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if path.suffix == VUE_EXT and API_CALL_PATTERN.search(content):
        v.append(Violation(
            rule='Direct API Call in Component',
            message=(
                'This component appears to call axios/fetch directly. §2.3: avoid direct API '
                'calls inside Vue components — centralize API communication in service '
                'modules and call the service from the component instead.'
            ),
            ref=REF['api'],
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
    category = category_from_path(path)

    violations: List[Violation] = []
    violations += validate_vue_component_naming(path)

    if not is_test_file(path):
        violations += validate_composable_naming(path, category)
        violations += validate_camel_case_by_type(path, category)
        violations += validate_no_direct_api_in_component(path, content)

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
    lines = ['', f'Vue.js Naming & Structure — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
