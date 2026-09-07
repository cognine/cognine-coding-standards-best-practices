#!/usr/bin/env python3
"""
java-springboot-security-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Java/Spring Boot files written or edited by Claude against §5.5
(Secure Coding Expectations, including "Java & Spring Boot Security
Standards") of the Coding Standards & Best Practices (Java and Spring
Boot) document, covering:

  Hard-coded Credentials       — never commit passwords/API keys to source
  SQL Injection                — use parameterized queries or JPA Criteria
                                  API, never concatenate SQL strings
  CORS                         — never use wildcard (*) origins in
                                  production configuration
  Input Validation             — request bodies must be validated with
                                  @Valid / @Validated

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

SECRET_LITERAL = re.compile(
    r'''\b\w*(password|passwd|apikey|api_key|secret|token|accesskey|access_key)\w*\s*=\s*"[^"$]{6,}"''',
    re.IGNORECASE,
)

SQL_STRING_CONCAT = re.compile(
    r'''(SELECT|INSERT|UPDATE|DELETE)\b[^"]*"\s*\+\s*|'''
    r'''"\s*\+\s*\w+\s*\+\s*"[^"]*(SELECT|WHERE|FROM)\b''',
    re.IGNORECASE,
)

CORS_WILDCARD = re.compile(
    r'''@CrossOrigin\s*\(\s*origins\s*=\s*"\*"|allowedOrigins\s*\(\s*"\*"\s*\)''',
)

REQUEST_BODY_WITHOUT_VALID = re.compile(
    r'@RequestBody\s+(?!@Valid\b|@Validated\b)([A-Z]\w*)\s+\w+\s*[,)]'
)

REF = {
    'credentials': 'Coding Standards & Best Practices (Java and Spring Boot) §5.5 Secure Coding Expectations (Hard-coded Credentials)',
    'sql':         'Coding Standards & Best Practices (Java and Spring Boot) §5.5 Java & Spring Boot Security Standards (parameterized queries / JPA Criteria API)',
    'cors':        'Coding Standards & Best Practices (Java and Spring Boot) §5.5 Java & Spring Boot Security Standards (never use wildcard CORS in production)',
    'validation':  'Coding Standards & Best Practices (Java and Spring Boot) §5.5 Java & Spring Boot Security Standards (validate all incoming request data with @Valid/@Validated)',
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


def validate_credentials(content: str) -> List[Violation]:
    v: List[Violation] = []
    for match in SECRET_LITERAL.finditer(content):
        line_no = content.count('\n', 0, match.start()) + 1
        v.append(Violation(
            rule='Hard-coded Credential',
            message=(
                f'Line {line_no}: a literal password/API key/secret/token was found in source. '
                f'§5.5: avoid hardcoded credentials — store them outside the codebase (secure '
                f'environments, Spring Cloud Config, AWS SSM, Azure Key Vault, or Kubernetes '
                f'Secrets) and never commit them to version control.'
            ),
            ref=REF['credentials'],
        ))
    return v


def validate_sql(content: str) -> List[Violation]:
    v: List[Violation] = []
    if SQL_STRING_CONCAT.search(content):
        v.append(Violation(
            rule='SQL Built via String Concatenation',
            message=(
                'A SQL statement appears to be built by concatenating strings/variables. §5.5: '
                'use parameterized queries or the JPA Criteria API — never concatenate SQL '
                'strings.'
            ),
            ref=REF['sql'],
        ))
    return v


def validate_cors(content: str) -> List[Violation]:
    v: List[Violation] = []
    if CORS_WILDCARD.search(content):
        v.append(Violation(
            rule='Wildcard CORS Origin',
            message=(
                '§5.5: configure CORS explicitly via WebMvcConfigurer; never use a wildcard '
                '(*) origin in production.'
            ),
            ref=REF['cors'],
        ))
    return v


def validate_request_body_validation(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in REQUEST_BODY_WITHOUT_VALID.finditer(content):
        dto_name = m.group(1)
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='@RequestBody Without @Valid',
            message=(
                f'Line {line_no}: @RequestBody {dto_name} has no @Valid/@Validated annotation. '
                f'§5.5: validate all incoming request data using Bean Validation '
                f'(jakarta.validation) with @Valid / @Validated.'
            ),
            ref=REF['validation'],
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
    if not is_test_file(path):
        violations += validate_credentials(content)
        violations += validate_sql(content)
        violations += validate_cors(content)
        violations += validate_request_body_validation(content)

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
    lines = ['', f'Java/Spring Boot Security — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
