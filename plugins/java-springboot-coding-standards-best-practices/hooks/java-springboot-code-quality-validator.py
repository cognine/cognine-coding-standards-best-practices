#!/usr/bin/env python3
"""
java-springboot-code-quality-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Java/Spring Boot files written or edited by Claude against §1.4
(Mandatory Coding Standards / Java Specific Coding Standards) and §5.2
(Spring Boot Dependency Injection Standards) of the Coding Standards & Best
Practices (Java and Spring Boot) document, covering:

  §1.4  Java Specific Coding Standards       — no wildcard imports, never
                                                swallow exceptions silently
                                                (empty catch blocks), file
                                                length under 300 lines
  §5.2  Spring Boot Dependency Injection      — avoid field injection
        Standards                             (@Autowired on fields);
                                                never use @Lazy as a
                                                production workaround for
                                                circular dependencies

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

JAVA_EXT = '.java'
SKIP_DIRS = {'target', 'build', '.git', 'node_modules', '.gradle', '.mvn'}

WILDCARD_IMPORT = re.compile(r'^\s*import\s+(?:static\s+)?[\w.]+\.\*\s*;', re.MULTILINE)
EMPTY_CATCH = re.compile(r'catch\s*\([^)]*\)\s*\{\s*\}')

FIELD_AUTOWIRED = re.compile(
    r'@Autowired\s*(?:\([^)]*\))?\s*\n\s*(?:private|protected|public)?\s*(?:final\s+)?[\w<>\[\],\s]+\s+\w+\s*;'
)

LAZY_ANNOTATION = re.compile(r'@Lazy\b')

REF = {
    'wildcard': 'Coding Standards & Best Practices (Java and Spring Boot) §1.4 Java Specific Coding Standards (no wildcard imports)',
    'catch':    'Coding Standards & Best Practices (Java and Spring Boot) §1.4 Mandatory Coding Standards (never swallow exceptions silently)',
    'length':   'Coding Standards & Best Practices (Java and Spring Boot) §1.4 Java Specific Coding Standards (file length under 300 lines)',
    'field_di': 'Coding Standards & Best Practices (Java and Spring Boot) §5.2 Spring Boot Dependency Injection Standards (avoid field injection)',
    'lazy':     'Coding Standards & Best Practices (Java and Spring Boot) §5.2 Spring Boot Dependency Injection Standards (never use @Lazy as a circular-dependency workaround)',
}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix != JAVA_EXT:
        return True
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    return False


def is_test_file(path: Path) -> bool:
    return path.stem.endswith('Test') or path.stem.endswith('IT') or path.stem.endswith('Tests')


def validate_wildcard_imports(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in WILDCARD_IMPORT.finditer(content):
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='Wildcard Import',
            message=(
                f'Line {line_no}: a wildcard import was found. §1.4: no wildcard imports — '
                f'static imports only for test assertions.'
            ),
            ref=REF['wildcard'],
        ))
    return v


def validate_empty_catch(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in EMPTY_CATCH.finditer(content):
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='Swallowed Exception (Empty Catch Block)',
            message=(
                f'Line {line_no}: an empty catch block was found. §1.4: never swallow '
                f'exceptions silently — implement proper exception handling (log, rethrow, or '
                f'translate into a domain-specific exception).'
            ),
            ref=REF['catch'],
        ))
    return v


def validate_file_length(content: str) -> List[Violation]:
    v: List[Violation] = []
    line_count = len(content.splitlines())
    if line_count > 300:
        v.append(Violation(
            rule='File Length Exceeds Guideline',
            message=(
                f'File is {line_count} lines. §1.4: aim for file length under 300 lines — '
                f'extract a class/helper to bring this back in range.'
            ),
            ref=REF['length'],
        ))
    return v


def validate_field_injection(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in FIELD_AUTOWIRED.finditer(content):
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='Field Injection (@Autowired on Field)',
            message=(
                f'Line {line_no}: @Autowired appears directly above a field declaration. §5.2: '
                f'field injection is to be avoided — it hides dependencies and complicates '
                f'testing. Use constructor injection instead (with @RequiredArgsConstructor and '
                f'final fields if using Lombok).'
            ),
            ref=REF['field_di'],
        ))
    return v


def validate_lazy_workaround(content: str) -> List[Violation]:
    v: List[Violation] = []
    if LAZY_ANNOTATION.search(content):
        v.append(Violation(
            rule='@Lazy Used to Resolve Circular Dependency',
            message=(
                '§5.2: circular dependencies must be resolved by refactoring — never use @Lazy '
                'as a workaround in production code. Verify this @Lazy usage is not masking a '
                'circular dependency between beans.'
            ),
            ref=REF['lazy'],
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
    violations += validate_wildcard_imports(content)
    violations += validate_empty_catch(content)
    violations += validate_file_length(content)

    if not is_test_file(path):
        violations += validate_field_injection(content)
        violations += validate_lazy_workaround(content)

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
    lines = ['', f'Java/Spring Boot Code Quality — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
