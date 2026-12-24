#!/usr/bin/env python3
"""
kotlin-naming-docs-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Kotlin files written or edited by Claude against the Kotlin Coding
Standards, covering:
  §2.1  Naming conventions   — PascalCase classes, camelCase variables, no is-prefix booleans
  §4.1  Inline comments      — commented-out code must be removed before merging
  §4.2  KDoc                 — public classes/functions need KDoc (/** */)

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

SKIP_DIRS = {'build', '.gradle', '.idea', 'generated', 'node_modules'}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix != '.kt':
        return True
    return any(part in SKIP_DIRS for part in path.parts)


def is_test_file(path: Path) -> bool:
    return (path.stem.endswith('Test') or path.stem.endswith('Tests')
            or any(p in ('test', 'androidTest') for p in path.parts))


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '') or tool_input.get('new_string', '')


def validate_naming(content: str) -> List[Violation]:
    v = []
    for i, line in enumerate(content.splitlines(), 1):
        s = line.strip()
        if s.startswith(('//', '*', '/*', 'import ', 'package ')):
            continue
        m = re.match(r'(?:\w+\s+)*(?:class|interface|object)\s+([A-Za-z_]\w*)', s)
        if m and not re.match(r'^[A-Z][A-Za-z0-9]*$', m.group(1)):
            v.append(Violation('Class name not PascalCase',
                f'Line {i}: `{m.group(1)}` — classes use PascalCase (e.g. UserRepository).', 'Standards §2.1'))
        m = re.search(r'\b(?:val|var)\s+([A-Za-z]\w*)\b', s)
        if m:
            n = m.group(1)
            if ('_' in n or n[0].isupper()) and not n.isupper():
                v.append(Violation('Variable name not camelCase',
                    f'Line {i}: `{n}` — variables use camelCase (e.g. itemCount).', 'Standards §2.1'))
        m = re.search(r'\b(is[A-Z]\w*)\s*(?::\s*Boolean\b|=\s*(?:true|false)\b)', s)
        if m:
            v.append(Violation('Boolean with is-prefix',
                f'Line {i}: `{m.group(1)}` — avoid the `is` prefix for booleans; use a meaningful name (e.g. `active`, `loading`).',
                'Standards §2.1'))
    return v


def validate_commented_out_code(content: str) -> List[Violation]:
    pat = re.compile(r'^\s*//\s*(?:val\s|var\s|fun\s|class\s|if\s*\(|for\s*\(|while\s*\(|return\b|import\s|\w+(?:\.\w+)*\(.*\)\s*\{?\s*$)')
    return [Violation('Commented-out code',
            f'Line {i}: Remove commented-out code before merging.', 'Standards §4.1')
            for i, line in enumerate(content.splitlines(), 1) if pat.match(line)]


def validate_kdoc(content: str) -> List[Violation]:
    v = []
    lines = content.splitlines()
    decl = re.compile(r'^(\s*)((?:(?:public|open|abstract|data|sealed|enum|suspend|inline|value|annotation)\s+)*)(fun|class|interface|object)\s+(?:<[^>]*>\s*)?([\w.]+)')
    for idx, line in enumerate(lines):
        m = decl.match(line)
        if not m:
            continue
        if len(m.group(1).replace('\t', '    ')) > 4:
            continue
        j = idx - 1
        while j >= 0 and lines[j].strip().startswith('@'):
            j -= 1
        if j >= 0 and lines[j].strip().endswith('*/'):
            continue
        v.append(Violation('Missing KDoc on public API',
            f'Line {idx + 1}: public {m.group(3)} `{m.group(4)}` needs KDoc (/** */) documenting parameters, return values and exceptions.',
            'Standards §4.2'))
    return v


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
    violations += validate_naming(content)
    violations += validate_commented_out_code(content)
    if not is_test_file(path):
        violations += validate_kdoc(content)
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

    divider = '-' * 70
    lines = ['', f'Kotlin Naming & Documentation — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
