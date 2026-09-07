#!/usr/bin/env python3
"""
angular-naming-structure-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Angular project files written or edited by Claude against §2
(Naming Conventions, Folder and File Structure) and §3 (File Naming
Conventions) of the Coding Standards & Best Practices (Angular) document,
covering:

  §2.1  Naming Conventions          — kebab-case file/folder names,
                                       PascalCase classes/interfaces
  §2.3  Folder Structure Guidelines — avoid direct API calls inside Angular
                                       components; centralize API
                                       communication in service modules
  §3.2  File Naming by Type         — a file's suffix must match its
                                       Angular decorator (.component.ts →
                                       @Component, .service.ts →
                                       @Injectable, .directive.ts →
                                       @Directive, .pipe.ts → @Pipe)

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

TS_EXTS = {'.ts'}
SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.angular', '.cache'}
SKIP_STEMS = {'eslint.config', 'karma.conf', 'jest.config', 'webpack.config'}

KEBAB_CASE = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
PASCAL_CASE = re.compile(r'^[A-Z][a-zA-Z0-9]*$')

CLASS_OR_INTERFACE = re.compile(r'\b(?:export\s+)?(?:class|interface)\s+([A-Za-z_$][A-Za-z0-9_$]*)')

HTTP_CLIENT_CALL = re.compile(
    r'\bhttp\.(get|post|put|patch|delete)\s*\(|\bHttpClient\b.*\.(get|post|put|patch|delete)\s*\(',
)

SUFFIX_TO_DECORATOR = {
    '.component': ('@Component', re.compile(r'@Component\s*\(')),
    '.service': ('@Injectable', re.compile(r'@Injectable\s*\(')),
    '.directive': ('@Directive', re.compile(r'@Directive\s*\(')),
    '.pipe': ('@Pipe', re.compile(r'@Pipe\s*\(')),
}

REF = {
    'kebab':   'Coding Standards & Best Practices (Angular) §2.1 Naming Conventions (kebab-case files/folders)',
    'pascal':  'Coding Standards & Best Practices (Angular) §2.1 Naming Conventions (PascalCase classes/interfaces)',
    'api':     'Coding Standards & Best Practices (Angular) §2.3 Folder Structure Guidelines (no direct API calls in components)',
    'suffix':  'Coding Standards & Best Practices (Angular) §3.2 File Naming by Type',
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
    if path.stem in SKIP_STEMS:
        return True
    return False


def is_test_file(path: Path) -> bool:
    return path.name.endswith('.spec.ts')


def strip_suffix_chain(stem: str) -> str:
    """Return the stem with a trailing '.spec' removed, if present."""
    if stem.endswith('.spec'):
        return stem[: -len('.spec')]
    return stem


def is_component_selector_valid(content: str) -> bool:
    m = re.search(r"selector\s*:\s*['\"]([^'\"]+)['\"]", content)
    if not m:
        return True  # nothing to check
    selector = m.group(1)
    return bool(re.match(r'^[a-z][a-z0-9]*(-[a-z0-9]+)*$', selector))


def validate_kebab_case(path: Path) -> List[Violation]:
    v: List[Violation] = []
    stem = strip_suffix_chain(path.stem)
    # strip known type suffix (e.g. "user.service" -> "user")
    base = re.sub(r'\.(component|service|directive|pipe|guard|interceptor|model|interface|store|util|constants|routes)$', '', stem)
    if not KEBAB_CASE.match(base):
        v.append(Violation(
            rule='File Naming — kebab-case Required',
            message=(
                f'"{path.name}" does not use kebab-case. §2.1/§3.1 require kebab-case for '
                f'Angular file names (e.g., user-profile.component.ts, app-header.component.ts).'
            ),
            ref=REF['kebab'],
        ))
    return v


def validate_class_naming(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in CLASS_OR_INTERFACE.finditer(content):
        name = m.group(1)
        if not PASCAL_CASE.match(name):
            line_no = content.count('\n', 0, m.start()) + 1
            v.append(Violation(
                rule='Class/Interface Naming — PascalCase Required',
                message=(
                    f'Line {line_no}: "{name}" is not PascalCase. §2.1 requires PascalCase for '
                    f'classes and interfaces (e.g., UserService, PaymentComponent).'
                ),
                ref=REF['pascal'],
            ))
    return v


def validate_no_direct_api_in_component(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if path.name.endswith('.component.ts') and HTTP_CLIENT_CALL.search(content):
        v.append(Violation(
            rule='Direct API Call in Component',
            message=(
                'This component appears to call HttpClient/an HTTP method directly. §2.3: avoid '
                'direct API calls inside Angular components — centralize API communication in '
                'service modules and inject the service into the component instead.'
            ),
            ref=REF['api'],
        ))
    return v


def validate_suffix_decorator_match(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    for suffix, (decorator_name, decorator_pattern) in SUFFIX_TO_DECORATOR.items():
        if path.name.endswith(f'{suffix}.ts') and not path.name.endswith('.spec.ts'):
            if not decorator_pattern.search(content):
                v.append(Violation(
                    rule='File Naming by Type — Decorator Mismatch',
                    message=(
                        f'"{path.name}" carries the "*{suffix}.ts" suffix but no {decorator_name} '
                        f'decorator was found in its content. §3.2 expects the suffix and the '
                        f'Angular construct to agree.'
                    ),
                    ref=REF['suffix'],
                ))
    return v


def validate_component_selector(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if path.name.endswith('.component.ts') and not is_component_selector_valid(content):
        v.append(Violation(
            rule='Component Selector Naming',
            message=(
                '§2.1 expects a kebab-case component selector (e.g., "app-user-list"). The '
                'selector found in this file does not match that pattern.'
            ),
            ref=REF['pascal'],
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

    violations: List[Violation] = []
    violations += validate_kebab_case(path)

    if not is_test_file(path):
        violations += validate_class_naming(content)
        violations += validate_no_direct_api_in_component(path, content)
        violations += validate_suffix_decorator_match(path, content)
        violations += validate_component_selector(path, content)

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
    lines = ['', f'Angular Naming & Structure — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
