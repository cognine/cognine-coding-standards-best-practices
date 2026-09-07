#!/usr/bin/env python3
"""
expressjs-os-naming-structure-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Express.js project files written or edited by Claude against
sections §2 (Naming Conventions, Folder and File Structure) and §3 (File
Naming Conventions) of the Coding Standards & Best Practices (Express Js)
document, covering:

  §2.1  Naming Conventions          — kebab-case for file/folder names,
                                       PascalCase for class names
  §2.3  Folder Structure Guidelines — route files must not contain DB
                                       queries; controllers must not access
                                       the database; the service layer must
                                       not reference Express req/res/next
  §3.2  File Naming by Type         — file suffix must match its folder
                                       (routes/*.routes.js, controllers/
                                       *.controller.js, services/*.service.js,
                                       middleware/*.middleware.js,
                                       validators/*.validator.js)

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

JS_EXTS = {'.js', '.ts'}
SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.cache'}
SKIP_STEMS = {'eslint.config', 'jest.config', 'webpack.config'}

KEBAB_CASE = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
PASCAL_CASE = re.compile(r'^[A-Z][a-zA-Z0-9]*$')

DB_CALL_PATTERN = re.compile(
    r'\b(knex|prisma)\s*\.|'
    r'\.(findOne|findMany|findById|find|create|update|delete|save|query|exec)\s*\(|'
    r'\bmongoose\.model\b|'
    r'\bSELECT\s+.+\s+FROM\b',
    re.IGNORECASE,
)

CLASS_DECLARATION = re.compile(r'\bclass\s+([A-Za-z_$][A-Za-z0-9_$]*)')

REF = {
    'kebab':    'Coding Standards & Best Practices (Express Js) §2.1 Naming Conventions (kebab-case files/folders)',
    'pascal':   'Coding Standards & Best Practices (Express Js) §2.1 Naming Conventions (PascalCase classes)',
    'layering': 'Coding Standards & Best Practices (Express Js) §2.3 Folder Structure Guidelines (layer separation)',
    'framework':'Coding Standards & Best Practices (Express Js) §2.3 Folder Structure Guidelines (framework-agnostic services)',
    'suffix':   'Coding Standards & Best Practices (Express Js) §3.2 File Naming by Type',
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
    if path.stem in SKIP_STEMS:
        return True
    return False


def is_test_file(path: Path) -> bool:
    return '.test.' in path.name or '.spec.' in path.name or '.api.test.' in path.name or 'tests' in path.parts


def category_from_path(path: Path) -> Optional[str]:
    for part in path.parts:
        if part == 'routes':
            return 'route'
        if part == 'controllers':
            return 'controller'
        if part == 'services':
            return 'service'
        if part == 'middleware':
            return 'middleware'
        if part == 'validators':
            return 'validator'
    return None


SUFFIX_TO_CATEGORY = {
    '.routes': 'route',
    '.controller': 'controller',
    '.service': 'service',
    '.repository': 'repository',
    '.middleware': 'middleware',
    '.validator': 'validator',
}


def category_from_suffix(stem: str) -> Optional[str]:
    for suffix, cat in SUFFIX_TO_CATEGORY.items():
        if stem.endswith(suffix):
            return cat
    return None


# ── §2.1 — kebab-case file/folder naming ────────────────────────────────────

def validate_kebab_case(path: Path) -> List[Violation]:
    v: List[Violation] = []
    if not KEBAB_CASE.match(path.stem):
        v.append(Violation(
            rule='File Naming — kebab-case Required',
            message=(
                f'"{path.name}" does not use kebab-case. §2.1 requires kebab-case for file '
                f'and folder names (e.g., user-profile.service.js, auth-token.middleware.js).'
            ),
            ref=REF['kebab'],
        ))
    return v


# ── §2.1 — PascalCase class names ───────────────────────────────────────────

def validate_class_naming(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in CLASS_DECLARATION.finditer(content):
        name = m.group(1)
        if not PASCAL_CASE.match(name):
            line_no = content.count('\n', 0, m.start()) + 1
            v.append(Violation(
                rule='Class Naming — PascalCase Required',
                message=(
                    f'Line {line_no}: class "{name}" is not PascalCase. §2.1 requires '
                    f'PascalCase for class names (e.g., UserService, AppError).'
                ),
                ref=REF['pascal'],
            ))
    return v


# ── §2.3 — layer separation ──────────────────────────────────────────────────

def validate_layering(content: str, category: Optional[str]) -> List[Violation]:
    v: List[Violation] = []

    if category in {'route', 'controller'} and DB_CALL_PATTERN.search(content):
        v.append(Violation(
            rule='Direct Database Access Outside Repository Layer',
            message=(
                f'This {category} file appears to call a database/ORM method directly. §2.3: '
                f'route files must be separated from business logic (no direct DB queries in '
                f'route handlers); controllers must only handle request/response orchestration '
                f'and must not contain database access code.'
            ),
            ref=REF['layering'],
        ))

    if category == 'service':
        express_object_usage = re.search(
            r'\(\s*req\s*,\s*res\b|'
            r'\breq\.(params|query|body|headers)\b|'
            r'\bres\.(json|send|status)\s*\(',
            content,
        )
        if express_object_usage:
            v.append(Violation(
                rule='Service Layer References Express Objects',
                message=(
                    'This service file appears to reference Express request/response objects '
                    '(req, res, next). §2.3: the service layer must not reference Express '
                    'objects, to remain framework-agnostic.'
                ),
                ref=REF['framework'],
            ))

    return v


# ── §3.2 — file suffix must match its folder ────────────────────────────────

def validate_suffix_placement(path: Path, cat_by_path: Optional[str], cat_by_suffix: Optional[str]) -> List[Violation]:
    v: List[Violation] = []
    if cat_by_suffix and cat_by_path and cat_by_suffix != cat_by_path:
        v.append(Violation(
            rule='File Naming by Type — Folder Mismatch',
            message=(
                f'"{path.name}" carries the "*.{cat_by_suffix}.js" suffix (§3.2: {cat_by_suffix} '
                f'files) but is located under "{cat_by_path}s/". Keep the file\'s suffix and its '
                f'containing folder in agreement.'
            ),
            ref=REF['suffix'],
        ))
    return v


# ── Entry point ──────────────────────────────────────────────────────────────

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
    cat_path = category_from_path(path)
    cat_suffix = category_from_suffix(path.stem)

    violations: List[Violation] = []
    violations += validate_kebab_case(path)

    if not is_test_file(path):
        violations += validate_class_naming(content)
        violations += validate_layering(content, cat_path)
        violations += validate_suffix_placement(path, cat_path, cat_suffix)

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
    lines = ['', f'Express.js Naming & Structure — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
