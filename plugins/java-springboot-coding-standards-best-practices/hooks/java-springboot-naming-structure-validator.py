#!/usr/bin/env python3
"""
java-springboot-naming-structure-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Java/Spring Boot files written or edited by Claude against §2
(Naming Conventions, Folder and File Structure), §3 (File Naming
Conventions), and §2.3 (Project Structure Guidelines) of the Coding
Standards & Best Practices (Java and Spring Boot) document, covering:

  §2.1  Naming Conventions          — PascalCase classes/interfaces/enums
  §3.1  General File Naming Rules   — the file name must match the public
                                       class/interface/enum name exactly
  §3.2  File Naming by Type         — suffix must match its Spring
                                       annotation (Controller ↔
                                       @RestController/@Controller,
                                       Service ↔ @Service, Repository ↔
                                       @Repository, Config ↔ @Configuration)
  §2.3  Project Structure Guidelines — controllers must not contain direct
                                       repository/data-access calls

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

JAVA_EXT = '.java'
SKIP_DIRS = {'target', 'build', '.git', 'node_modules', '.gradle', '.mvn'}

PASCAL_CASE = re.compile(r'^[A-Z][a-zA-Z0-9]*$')

PUBLIC_TYPE_DECL = re.compile(
    r'\bpublic\s+(?:final\s+|abstract\s+)?(?:class|interface|enum|record)\s+([A-Za-z_$][A-Za-z0-9_$]*)'
)

REPO_CALL_PATTERN = re.compile(
    r'\brepository\.\w+\s*\(|'
    r'\.(findById|findAll|save|deleteById|delete)\s*\(|'
    r'\bentityManager\.\w+\s*\(|'
    r'\bjdbcTemplate\.\w+\s*\(',
)

SUFFIX_ANNOTATION = {
    'Controller': ('@RestController or @Controller', re.compile(r'@(RestController|Controller)\b')),
    'Service': ('@Service', re.compile(r'@Service\b')),
    'Repository': ('@Repository', re.compile(r'@Repository\b')),
    'Config': ('@Configuration', re.compile(r'@Configuration\b')),
}

REF = {
    'pascal':   'Coding Standards & Best Practices (Java and Spring Boot) §2.1 Naming Conventions (PascalCase classes/interfaces)',
    'filename': 'Coding Standards & Best Practices (Java and Spring Boot) §3.1 General File Naming Rules (file must match public class name)',
    'suffix':   'Coding Standards & Best Practices (Java and Spring Boot) §3.2 File Naming by Type',
    'layering': 'Coding Standards & Best Practices (Java and Spring Boot) §2.3 Project Structure Guidelines (controllers must not contain business logic/data access)',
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


def validate_filename_matches_public_class(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    m = PUBLIC_TYPE_DECL.search(content)
    if m:
        public_name = m.group(1)
        if public_name != path.stem:
            v.append(Violation(
                rule='File Name Does Not Match Public Class',
                message=(
                    f'This file declares "public ... {public_name}" but is named '
                    f'"{path.name}". §3.1: Java source files must match the public class '
                    f'name exactly (e.g., OrderService.java for "public class OrderService").'
                ),
                ref=REF['filename'],
            ))
    return v


def validate_pascal_case(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in re.finditer(r'\b(?:class|interface|enum|record)\s+([A-Za-z_$][A-Za-z0-9_$]*)', content):
        name = m.group(1)
        if not PASCAL_CASE.match(name):
            line_no = content.count('\n', 0, m.start()) + 1
            v.append(Violation(
                rule='Class/Interface Naming — PascalCase Required',
                message=(
                    f'Line {line_no}: "{name}" is not PascalCase. §2.1 requires PascalCase for '
                    f'classes and interfaces (e.g., OrderService, PaymentRepository).'
                ),
                ref=REF['pascal'],
            ))
    return v


def validate_suffix_annotation(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    for suffix, (annotation_desc, pattern) in SUFFIX_ANNOTATION.items():
        if path.stem.endswith(suffix) and not pattern.search(content):
            v.append(Violation(
                rule='File Naming by Type — Annotation Mismatch',
                message=(
                    f'"{path.name}" carries the "{suffix}" suffix but no {annotation_desc} '
                    f'annotation was found in its content. §3.2 expects the suffix and the '
                    f'Spring stereotype to agree.'
                ),
                ref=REF['suffix'],
            ))
    return v


def validate_controller_layering(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if path.stem.endswith('Controller') and REPO_CALL_PATTERN.search(content):
        v.append(Violation(
            rule='Direct Data Access in Controller',
            message=(
                'This controller appears to call a repository/EntityManager/JdbcTemplate '
                'method directly. §2.3: controllers must handle HTTP requests/responses only '
                'and never contain business logic — delegate to a @Service instead.'
            ),
            ref=REF['layering'],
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
    violations += validate_filename_matches_public_class(path, content)
    violations += validate_pascal_case(content)

    if not is_test_file(path):
        violations += validate_suffix_annotation(path, content)
        violations += validate_controller_layering(path, content)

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
    lines = ['', f'Java/Spring Boot Naming & Structure — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
