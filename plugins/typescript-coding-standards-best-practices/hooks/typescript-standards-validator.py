#!/usr/bin/env python3
"""
typescript-standards-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates TypeScript files written or edited by Claude against the TypeScript
Coding Standards document, covering:
  Avoid using any                              — no `any` annotations or casts
  Use const instead of let ...                 — `let` that is never reassigned
  Define function return types                 — functions without explicit return type
  Use interfaces for object structures         — inline object type annotations
  Prefer arrow functions                       — `function` declarations
  Use destructuring                            — `const x = obj.x`
  Avoid magic numbers                          — numeric literals in if/while comparisons
  Use async/await instead of then              — `.then(` chains
  Use strict TypeScript mode                   — tsconfig without "strict": true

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

SKIP_DIRS = {'node_modules', 'dist', 'build', '.next', 'out', 'coverage', '.cache'}
TS_EXTS = {'.ts', '.tsx'}
REF = 'TypeScript Standards — '


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    if path.name.startswith('tsconfig') and path.suffix == '.json':
        return False
    if path.name.endswith('.d.ts'):
        return True
    return path.suffix not in TS_EXTS


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')


def strip_comments_and_strings(src: str) -> str:
    """Blank out comments and string contents, keeping line numbers intact."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        two = src[i:i + 2]
        if two == '//':
            while i < n and src[i] != '\n':
                out.append(' ')
                i += 1
        elif two == '/*':
            while i < n and src[i:i + 2] != '*/':
                out.append('\n' if src[i] == '\n' else ' ')
                i += 1
            out.append('  ')
            i += 2
        elif c in '"\'`':
            q = c
            out.append(q)
            i += 1
            while i < n and src[i] != q:
                if src[i] == '\\':
                    out.append('  ')
                    i += 2
                    continue
                out.append('\n' if src[i] == '\n' else ' ')
                i += 1
            out.append(q)
            i += 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def v(rule: str, line: int, msg: str, heading: str) -> Violation:
    return Violation(rule, f'line {line}: {msg}', f'{REF}{heading}')


def validate_ts(code: str) -> List[Violation]:
    out: List[Violation] = []
    for no, ln in enumerate(code.split('\n'), 1):
        if re.search(r':\s*any\b|\bas\s+any\b|<any>', ln):
            out.append(v('TS-ANY', no, 'Avoid `any`; use an interface, `unknown` or a generic.', 'Avoid using any'))
        if re.search(r'\b(?:let|const|var)\s+\w+\s*:\s*\{', ln):
            out.append(v('TS-INLINE-TYPE', no, 'Inline object type; declare an `interface` and use it.', 'Use interfaces for object structures'))
        m = re.search(r'\bfunction\s+\*?\s*(\w+)\s*(?:<[^>]*>)?\s*\(([^)]*)\)\s*(:?)', ln)
        if m:
            out.append(v('TS-ARROW', no, f'`function {m.group(1)}` declaration; prefer an arrow function.', 'Prefer arrow functions'))
            if not m.group(3):
                out.append(v('TS-RETURN-TYPE', no, f'Function `{m.group(1)}` has no explicit return type.', 'Define function return types'))
        m = re.search(r'\b(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?\(([^()]*)\)\s*=>', ln)
        if m:
            out.append(v('TS-RETURN-TYPE', no, f'Arrow function `{m.group(1)}` has no explicit return type.', 'Define function return types'))
        if re.search(r'\.then\s*\(', ln):
            out.append(v('TS-THEN', no, 'Promise `.then` chain; use `async/await`.', 'Use async/await instead of then'))
        m = re.search(r'\bconst\s+(\w+)\s*=\s*\w+\.(\w+)\s*;?\s*$', ln)
        if m and m.group(1) == m.group(2):
            out.append(v('TS-DESTRUCTURE', no, f'`const {m.group(1)} = ….{m.group(1)}`; use destructuring.', 'Use destructuring'))
        if re.search(r'\b(?:if|while)\b', ln):
            for mm in re.finditer(r'(?:[<>]=?|[!=]==?)\s*(\d+(?:\.\d+)?)\b', ln):
                if mm.group(1) not in ('0', '1'):
                    out.append(v('TS-MAGIC-NUMBER', no, f'Magic number {mm.group(1)} in comparison; use a named constant.', 'Avoid magic numbers'))
    for m in re.finditer(r'\blet\s+(\w+)\s*(?::[^=;]+)?=(?!=)', code):
        name = m.group(1)
        writes = re.findall(
            rf'(?<![\w.]){name}\s*(?:\*\*|<<|>>>?|\?\?|&&|\|\||[-+*/%&|^])?=(?![=>])'
            rf'|(?:\+\+|--)\s*{name}\b|\b{name}\s*(?:\+\+|--)', code)
        if len(writes) <= 1:
            no = code.count('\n', 0, m.start()) + 1
            out.append(v('TS-CONST', no, f'`let {name}` is never reassigned; use `const`.', "Use const instead of let when values don't change"))
    return out


def validate_tsconfig(content: str) -> List[Violation]:
    if '"compilerOptions"' not in content or '"extends"' in content:
        return []
    if re.search(r'"strict"\s*:\s*true', content):
        return []
    return [Violation('TS-STRICT', 'tsconfig compilerOptions does not set "strict": true.',
                      REF + 'Use strict TypeScript mode')]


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
    if path.suffix == '.json':
        return validate_tsconfig(content), file_path_str
    return validate_ts(strip_comments_and_strings(content)), file_path_str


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
    lines = ['', f'TypeScript Standards — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, vio in enumerate(violations, 1):
        lines += [f'  [{i}]  {vio.rule}', f'       Ref : {vio.ref}', f'       {vio.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
