#!/usr/bin/env python3
"""
kotlin-safety-concurrency-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Kotlin files written or edited by Claude against the Kotlin Coding
Standards, covering:
  §1.4(a) Use val by default      — private/local var that is never reassigned
  §1.4(b), §5  Avoid !!           — non-null assertion operator
  §1.4(d)      Coroutines, not threads — Thread(...) / thread { }
  §1.4(e), §9  No GlobalScope     — GlobalScope.launch / async
  §3           String templates   — manual string concatenation
  §13          No secrets in code — hardcoded key/password/token literals
  §14          State exposure     — public MutableStateFlow (use private _state + asStateFlow)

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


def code_lines(content: str) -> List[Tuple[int, str]]:
    """Lines with string-literal bodies and comments blanked out."""
    out = []
    in_block = False
    for i, line in enumerate(content.splitlines(), 1):
        s = line
        if in_block:
            if '*/' in s:
                s = s.split('*/', 1)[1]
                in_block = False
            else:
                continue
        while '/*' in s:
            pre, rest = s.split('/*', 1)
            if '*/' in rest:
                s = pre + rest.split('*/', 1)[1]
            else:
                s = pre
                in_block = True
        s = re.sub(r'"(?:\\.|[^"\\])*"', '""', s)
        s = re.sub(r'//.*$', '', s)
        out.append((i, s))
    return out


def validate_not_null_assertion(lines) -> List[Violation]:
    v = []
    for i, s in lines:
        if re.search(r'[\w\)\]]\s*!!', s):
            v.append(Violation('Non-null assertion (!!)',
                f'Line {i}: `!!` can crash at runtime. Use a safe call with Elvis, e.g. `s?.length ?: 0`, or `runCatching {{ }}`.',
                'Standards §1.4(b), §5'))
    return v


def validate_global_scope(lines) -> List[Violation]:
    return [Violation('GlobalScope usage',
            f'Line {i}: `GlobalScope` breaks structured concurrency. Use `coroutineScope {{ launch {{ }} }}` or a lifecycle-bound scope.',
            'Standards §1.4(e), §9')
            for i, s in lines if re.search(r'\bGlobalScope\b', s)]


def validate_threads(lines) -> List[Violation]:
    return [Violation('Raw thread usage',
            f'Line {i}: Use coroutines instead of threads.',
            'Standards §1.4(d)')
            for i, s in lines if re.search(r'\bThread\s*\(|\bthread\s*(?:\(|\{)', s)]


def validate_string_concat(lines) -> List[Violation]:
    v = []
    for i, s in lines:
        if s.lstrip().startswith(('import ', 'package ')):
            continue
        if re.search(r'""\s*\+|\+\s*""', s):
            v.append(Violation('Manual string concatenation',
                f'Line {i}: Use string templates such as "Hi, $name" instead of concatenation.',
                'Standards §3'))
    return v


def validate_secrets(content: str) -> List[Violation]:
    v = []
    pat = re.compile(r'(?i)\b\w*(api[_-]?key|secret|password|passwd|token)\w*\s*(?::\s*String\s*)?=\s*"([^"$]{8,})"')
    for i, line in enumerate(content.splitlines(), 1):
        if line.lstrip().startswith('//'):
            continue
        if pat.search(line):
            v.append(Violation('Hardcoded secret',
                f'Line {i}: Do not store secrets in code. Use local.properties or secure storage.',
                'Standards §13'))
    return v


def validate_state_exposure(lines) -> List[Violation]:
    v = []
    for i, s in lines:
        if re.match(r'^\s*(?:public\s+)?va[lr]\s+\w+\s*(?::[^=]+)?=\s*MutableStateFlow\b', s):
            v.append(Violation('Public MutableStateFlow',
                f'Line {i}: Keep `private val _state = MutableStateFlow(...)` and expose `val state = _state.asStateFlow()`.',
                'Standards §14'))
    return v


def validate_val_by_default(lines) -> List[Violation]:
    v = []
    text = '\n'.join(s for _, s in lines)
    decl = re.compile(r'^\s*(?:private\s+)?var\s+(\w+)\b')
    for i, s in lines:
        m = decl.match(s)
        if not m or 'lateinit' in s or re.search(r'\bby\b', s):
            continue
        name = m.group(1)
        if name.startswith('_'):
            continue
        n = re.escape(name)
        assign = re.compile(
            r'\b' + n + r'\s*(?:[+\-*/%]?=(?!=)|\+\+|--)|(?:\+\+|--)\s*' + n + r'\b')
        if len(assign.findall(text)) - len(assign.findall(s)) == 0:
            v.append(Violation('var never reassigned',
                f'Line {i}: `var {name}` is never reassigned; use `val` (immutability by default).',
                'Standards §1.4(a)'))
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

    lines = code_lines(content)
    violations: List[Violation] = []
    violations += validate_not_null_assertion(lines)
    violations += validate_global_scope(lines)
    violations += validate_threads(lines)
    violations += validate_string_concat(lines)
    violations += validate_state_exposure(lines)
    violations += validate_val_by_default(lines)
    if not is_test_file(path):
        violations += validate_secrets(content)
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
    lines = ['', f'Kotlin Safety & Concurrency — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
