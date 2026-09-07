#!/usr/bin/env python3
"""
angular-code-quality-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Angular files written or edited by Claude against §1.4 (Angular
Specific Coding Standards) and §5.3 (Performance Guidelines) of the Coding
Standards & Best Practices (Angular) document, covering:

  §1.4  Angular Specific Coding Standards — avoid wildcard imports, avoid
                                             `any`, ensure subscription
                                             cleanup, file length under
                                             300-400 lines
  §5.3  Performance Guidelines            — use OnPush change detection,
                                             use trackBy with *ngFor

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

TS_EXTS = {'.ts'}
SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', 'coverage', '.angular', '.cache'}

WILDCARD_IMPORT = re.compile(r"""import\s+\*\s+as\s+\w+\s+from""")
ANY_TYPE = re.compile(r':\s*any\b(?!\w)')
SUBSCRIBE_CALL = re.compile(r'\.subscribe\s*\(')
CLEANUP_HINT = re.compile(r'takeUntil|take\s*\(\s*1\s*\)|takeUntilDestroyed|toSignal|\|\s*async\b')

COMPONENT_DECORATOR = re.compile(r'@Component\s*\(\s*\{', re.DOTALL)
CHANGE_DETECTION_ONPUSH = re.compile(r'changeDetection\s*:\s*ChangeDetectionStrategy\.OnPush')

NGFOR_WITHOUT_TRACKBY = re.compile(r'\*ngFor\s*=\s*["\'][^"\']*?\blet\b[^"\']*?["\']')
TRACKBY_HINT = re.compile(r'trackBy')

REF = {
    'wildcard':  'Coding Standards & Best Practices (Angular) §1.4 Angular Specific Coding Standards (no wildcard imports)',
    'any':       'Coding Standards & Best Practices (Angular) §1.4 Angular Specific Coding Standards (avoid `any`; use strict typing)',
    'cleanup':   'Coding Standards & Best Practices (Angular) §1.4 Angular Specific Coding Standards (ensure subscription cleanup)',
    'length':    'Coding Standards & Best Practices (Angular) §1.4 Angular Specific Coding Standards (file length under 300-400 lines)',
    'onpush':    'Coding Standards & Best Practices (Angular) §5.3 Performance Guidelines (use OnPush change detection)',
    'trackby':   'Coding Standards & Best Practices (Angular) §5.3 Performance Guidelines (use trackBy in *ngFor)',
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
    return False


def is_test_file(path: Path) -> bool:
    return path.name.endswith('.spec.ts')


def validate_wildcard_imports(content: str) -> List[Violation]:
    v: List[Violation] = []
    for m in WILDCARD_IMPORT.finditer(content):
        line_no = content.count('\n', 0, m.start()) + 1
        v.append(Violation(
            rule='Wildcard Import',
            message=(
                f'Line {line_no}: a wildcard ("import * as ...") import was found. §1.4: avoid '
                f'wildcard imports; import only what is required.'
            ),
            ref=REF['wildcard'],
        ))
    return v


def validate_any_type(content: str) -> List[Violation]:
    v: List[Violation] = []
    matches = list(ANY_TYPE.finditer(content))
    if matches:
        v.append(Violation(
            rule='Explicit `any` Type',
            message=(
                f'{len(matches)} explicit ": any" annotation(s) found. §1.4: avoid `any`; use '
                f'strict typing and interfaces instead.'
            ),
            ref=REF['any'],
        ))
    return v


def validate_subscription_cleanup(content: str) -> List[Violation]:
    v: List[Violation] = []
    subscribe_calls = list(SUBSCRIBE_CALL.finditer(content))
    if subscribe_calls and not CLEANUP_HINT.search(content):
        v.append(Violation(
            rule='Missing Subscription Cleanup',
            message=(
                f'{len(subscribe_calls)} .subscribe() call(s) found with no visible cleanup '
                f'mechanism (takeUntil, take(1), takeUntilDestroyed, or the async pipe). §1.4: '
                f'ensure proper subscription cleanup to avoid memory leaks.'
            ),
            ref=REF['cleanup'],
        ))
    return v


def validate_file_length(content: str) -> List[Violation]:
    v: List[Violation] = []
    line_count = len(content.splitlines())
    if line_count > 400:
        v.append(Violation(
            rule='File Length Exceeds Guideline',
            message=(
                f'File is {line_count} lines. §1.4: aim for file length under 300-400 lines — '
                f'extract a component/service/utility to bring this back in range.'
            ),
            ref=REF['length'],
        ))
    return v


def validate_onpush(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []
    if path.name.endswith('.component.ts') and COMPONENT_DECORATOR.search(content):
        if not CHANGE_DETECTION_ONPUSH.search(content):
            v.append(Violation(
                rule='Missing OnPush Change Detection',
                message=(
                    '§5.3: use OnPush change detection strategy to avoid unnecessary change '
                    'detection cycles. Add "changeDetection: ChangeDetectionStrategy.OnPush" to '
                    'the @Component decorator.'
                ),
                ref=REF['onpush'],
            ))
    return v


def validate_trackby(content: str) -> List[Violation]:
    v: List[Violation] = []
    ngfor_matches = list(NGFOR_WITHOUT_TRACKBY.finditer(content))
    if ngfor_matches and not TRACKBY_HINT.search(content):
        v.append(Violation(
            rule='*ngFor Without trackBy',
            message=(
                f'{len(ngfor_matches)} *ngFor usage(s) found with no visible trackBy function. '
                f'§5.3: use trackBy in *ngFor to improve rendering performance.'
            ),
            ref=REF['trackby'],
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
    violations += validate_file_length(content)

    if not is_test_file(path):
        violations += validate_any_type(content)
        violations += validate_subscription_cleanup(content)
        violations += validate_onpush(path, content)
        violations += validate_trackby(content)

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
    lines = ['', f'Angular Code Quality & Performance — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
