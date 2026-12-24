#!/usr/bin/env python3
"""
flutter-standards-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Dart files written or edited by Claude against the Flutter Coding
Standards document, covering:
  §5 / Mandatory   Null-assertion operator (!) must be avoided
  §2.1             Boolean names must not use the "is" prefix
  §Mandatory/§10   Controllers, FocusNodes, subscriptions must be disposed
  §Mandatory/§3/§15 const for compile-time static widgets
  §15              ListView.builder for long / generated lists
  §15              build() must stay pure (no heavy work / allocations)
  §Mandatory       Hardcoded strings and colors belong in utils/l10n files
  §Mandatory       async/await instead of .then() chains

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
CONST_DIRS = {'utils', 'constants', 'theme', 'l10n'}
UI_DIRS = {'views', 'widgets', 'screens', 'pages'}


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


def mask(src: str) -> str:
    """Blank out comments and string contents, preserving offsets and newlines."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j == -1 else j
            out.append(' ' * (j - i))
            i = j
        elif src.startswith('/*', i):
            j = src.find('*/', i + 2)
            j = n if j == -1 else j + 2
            out.append(''.join(ch if ch == '\n' else ' ' for ch in src[i:j]))
            i = j
        elif c in '\'"':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n':
                j += 2 if src[j] == '\\' else 1
            j = min(j + 1, n)
            out.append(c + ' ' * max(j - i - 2, 0) + (c if j - i >= 2 else ''))
            i = j
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def line_of(text: str, pos: int) -> int:
    return text.count('\n', 0, pos) + 1


def block_after(masked: str, open_idx: int) -> Tuple[int, int]:
    depth, i = 0, open_idx
    while i < len(masked):
        if masked[i] == '{':
            depth += 1
        elif masked[i] == '}':
            depth -= 1
            if depth == 0:
                return open_idx, i
        i += 1
    return open_idx, len(masked) - 1


def validate_null_assertion(masked: str) -> List[Violation]:
    out = []
    for m in re.finditer(r'(?<=[\w\)\]])!(?=[\.\)\]\[,;\s])', masked):
        out.append(Violation('Null-assertion operator (!)',
                             f'Line {line_of(masked, m.start())}: avoid "!"; use "?." and "??" or a null check.',
                             'Standards §5 / Mandatory Coding Standards'))
    return out


def validate_bool_prefix(masked: str) -> List[Violation]:
    out = []
    for m in re.finditer(r'\b(?:final\s+|late\s+|static\s+|const\s+)*bool\??\s+(_?is[A-Z]\w*)', masked):
        out.append(Violation('Boolean "is" prefix',
                             f'Line {line_of(masked, m.start())}: boolean "{m.group(1)}" uses the "is" prefix; the standard says to avoid it.',
                             'Standards §2.1'))
    return out


DISPOSABLES = {
    'TextEditingController': 'dispose', 'AnimationController': 'dispose', 'ScrollController': 'dispose',
    'PageController': 'dispose', 'TabController': 'dispose', 'FocusNode': 'dispose',
    'StreamSubscription': 'cancel', 'StreamController': 'close',
}


def validate_dispose(masked: str) -> List[Violation]:
    out = []
    for m in re.finditer(r'class\s+\w+\s+extends\s+(?:Consumer)?State<[^{]*\{', masked):
        s, e = block_after(masked, m.end() - 1)
        body = masked[s:e]
        for d in re.finditer(r'\b(' + '|'.join(DISPOSABLES) + r')(?:<[^>]*>)?\??\s+(_?\w+)\s*[;=]', body):
            typ, name = d.group(1), d.group(2)
            action = DISPOSABLES[typ]
            if not re.search(rf'\b{re.escape(name)}\??\.{action}\(', body):
                out.append(Violation('Missing dispose',
                                     f'Line {line_of(masked, s + d.start())}: {typ} "{name}" is never released with {name}.{action}() in dispose().',
                                     'Standards Mandatory Coding Standards / §10'))
    return out


def validate_const(masked: str) -> List[Violation]:
    out = []
    pat = re.compile(r'(?<![\w.])(SizedBox|Icon)\(\s*(?:Icons\.\w+|(?:width|height):\s*[\d.]+(?:\s*,\s*(?:width|height):\s*[\d.]+)?)\s*,?\s*\)')
    lines = masked.split('\n')
    for m in pat.finditer(masked):
        ln = line_of(masked, m.start())
        ctx = '\n'.join(lines[max(0, ln - 4):ln - 1]) + masked[masked.rfind('\n', 0, m.start()) + 1:m.start()]
        if 'const' in ctx:
            continue
        out.append(Violation('Missing const',
                             f'Line {ln}: {m.group(1)}(...) has only compile-time arguments; prefix with const.',
                             'Standards Mandatory Coding Standards / §3 / §15'))
    return out


def validate_listview(masked: str) -> List[Violation]:
    out = []
    pat = re.compile(r'ListView\(\s*(?:[\w:\s.,]*?)children:\s*(?:[\w.]+\.map\(|\[\s*for\s*\()')
    for m in pat.finditer(masked):
        out.append(Violation('ListView without builder',
                             f'Line {line_of(masked, m.start())}: generated children in ListView(...); use ListView.builder for lazy loading.',
                             'Standards §15'))
    return out


def validate_build_purity(masked: str) -> List[Violation]:
    out = []
    heavy = re.compile(r'\b(jsonDecode|jsonEncode|Future\.delayed|Isolate\.run|TextEditingController\(|AnimationController\(|ScrollController\(|\.sort\(|http\.\w+\(|dio\.\w+\()')
    for m in re.finditer(r'Widget\s+build\(\s*BuildContext\s+\w+\s*\)\s*\{', masked):
        s, e = block_after(masked, m.end() - 1)
        for h in heavy.finditer(masked[s:e]):
            out.append(Violation('Impure build()',
                                 f'Line {line_of(masked, s + h.start())}: "{h.group(1)}" inside build(); move heavy logic/allocations out of build().',
                                 'Standards §15'))
    return out


def validate_hardcoded_ui(path: Path, masked: str, raw: str) -> List[Violation]:
    out = []
    parts = set(path.parts[:-1])
    if parts & CONST_DIRS:
        return out
    for m in re.finditer(r'\bColor\(\s*0x[0-9A-Fa-f]{6,8}\s*\)', masked):
        out.append(Violation('Hardcoded color',
                             f'Line {line_of(masked, m.start())}: literal Color(0x...) in UI code; move colors to a utils/theme file.',
                             'Standards Mandatory Coding Standards'))
    if parts & UI_DIRS:
        for m in re.finditer(r'\bText\(\s*(["\'])([^"\'$\n]*[A-Za-z][^"\'$\n]*)\1', raw):
            out.append(Violation('Hardcoded string',
                                 f'Line {line_of(raw, m.start())}: literal text "{m.group(2)[:30]}" in widget; move to a utils/localization file.',
                                 'Standards Mandatory Coding Standards'))
    return out


def validate_then(masked: str) -> List[Violation]:
    return [Violation('.then() chain',
                      f'Line {line_of(masked, m.start())}: use async/await instead of .then().',
                      'Standards Mandatory Coding Standards')
            for m in re.finditer(r'\)\s*\.then\(', masked)]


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
    raw = read_content(path, tool_input)
    if not raw:
        return [], file_path_str
    masked = mask(raw)
    v: List[Violation] = []
    v += validate_null_assertion(masked)
    v += validate_bool_prefix(masked)
    if not is_test_file(path):
        v += validate_dispose(masked)
        v += validate_const(masked)
        v += validate_listview(masked)
        v += validate_build_purity(masked)
        v += validate_hardcoded_ui(path, masked, raw)
        v += validate_then(masked)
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
    lines = ['', f'Flutter Standards — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
