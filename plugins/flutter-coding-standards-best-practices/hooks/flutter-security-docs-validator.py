#!/usr/bin/env python3
"""
flutter-security-docs-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Dart files written or edited by Claude against the Flutter Coding
Standards document, covering:
  §13   Security   — no committed API keys/tokens/credentials; tokens and PII
                     must use flutter_secure_storage, not shared_preferences
  §4.1  Comments   — remove commented-out code
  §4.2  Docs       — public classes documented with /// doc comments

Exit codes
  0  All validations passed (or file is outside scope — skip silently)
  2  Violations found; stdout is returned to Claude as actionable feedback
"""
import sys, json, re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

SKIP_DIRS = {'.dart_tool', 'build', '.git', 'node_modules', 'ios', 'android', 'web', 'windows', 'linux', 'macos'}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix != '.dart':
        return True
    if path.name.endswith(('.g.dart', '.freezed.dart', '.gr.dart')):
        return True
    return any(p in SKIP_DIRS for p in path.parts[:-1])


def is_test_file(path: Path) -> bool:
    return path.name.endswith('_test.dart') or 'test' in path.parts[:-1] or 'integration_test' in path.parts[:-1]


def validate_secrets(lines: List[str]) -> List[Violation]:
    out = []
    pat = re.compile(r"""(api[_-]?key|secret|token|password|passwd|client[_-]?secret)\w*\s*[:=]\s*['"][A-Za-z0-9_\-./+=]{8,}['"]""", re.I)
    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith('//'):
            continue
        if 'fromEnvironment' in line or 'dotenv' in line:
            continue
        if pat.search(line):
            out.append(Violation('Hardcoded credential',
                                 f'Line {i}: literal key/token/password in source; use --dart-define or an untracked .env file.',
                                 'Standards §13'))
    return out


def validate_secure_storage(lines: List[str]) -> List[Violation]:
    out = []
    pat = re.compile(r"""\.set(?:String|StringList)\(\s*['"][^'"]*(token|password|secret|ssn|pii)[^'"]*['"]""", re.I)
    for i, line in enumerate(lines, 1):
        if pat.search(line):
            out.append(Violation('Sensitive data in key-value storage',
                                 f'Line {i}: tokens/PII must be stored with flutter_secure_storage, not shared_preferences.',
                                 'Standards §13'))
    return out


def validate_commented_code(lines: List[str]) -> List[Violation]:
    out = []
    pat = re.compile(r'^\s*//\s*(?:(?:final|var|const|if|for|while|return|await|import|setState)\b.*|[A-Za-z_][\w.]*\(.*\)\s*;|[A-Za-z_][\w.]*\s*=\s*.+;)\s*$')
    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith('///'):
            continue
        if pat.match(line):
            out.append(Violation('Commented-out code',
                                 f'Line {i}: remove commented-out code before merging.',
                                 'Standards §4.1'))
    return out


def validate_class_docs(lines: List[str]) -> List[Violation]:
    out = []
    pat = re.compile(r'^(?:abstract\s+|sealed\s+|final\s+|base\s+|interface\s+|mixin\s+)*(?:class|mixin|enum)\s+([A-Z]\w*)')
    for i, line in enumerate(lines):
        m = pat.match(line)
        if not m:
            continue
        j = i - 1
        while j >= 0 and (lines[j].strip().startswith('@') or not lines[j].strip()):
            j -= 1
        if j < 0 or not lines[j].strip().startswith('///'):
            out.append(Violation('Missing doc comment',
                                 f'Line {i + 1}: public type "{m.group(1)}" has no /// doc comment explaining why it exists.',
                                 'Standards §4.2'))
    return out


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
    lines = content.split('\n')
    v: List[Violation] = []
    v += validate_commented_code(lines)
    if not is_test_file(path):
        v += validate_secrets(lines)
        v += validate_secure_storage(lines)
        v += validate_class_docs(lines)
    return v, file_path_str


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
    lines = ['', f'Flutter Security & Docs — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
