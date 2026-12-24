#!/usr/bin/env python3
"""
swift-view-architecture-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates SwiftUI files written or edited by Claude against the SwiftUI Coding
Standards, covering:
  §1.4 a / §3 / §5.1   Avoid AnyView
  §1.4 b / §5.2        No heavy logic / async work inside init()
  §1.4 c / §5.10       No direct network calls in Views
  §1.4 d / §5.2        Use .task instead of .onAppear for async work
  §5.4                 No root-level GeometryReader
  §6                   Avoid global .animation() (use withAnimation)
  §2.1                 ObservableObject classes use the ViewModel suffix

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

SKIP_DIRS = {'.build', 'Pods', 'Carthage', 'DerivedData', 'build', '.swiftpm', 'checkouts'}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix != '.swift':
        return True
    return any(part in SKIP_DIRS for part in path.parts)


def is_test_file(path: Path) -> bool:
    return path.stem.endswith('Tests') or path.stem.endswith('Test') or 'Tests' in path.parts


def read_content(path: Path, tool_input: dict) -> str:
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '') or tool_input.get('new_string', '')


def code_lines(content: str) -> List[Tuple[int, str]]:
    """(line number, line with string literals and // comments removed)."""
    out = []
    for i, line in enumerate(content.splitlines(), 1):
        stripped = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
        stripped = re.sub(r'//.*$', '', stripped)
        out.append((i, stripped))
    return out


def block_after(lines: List[Tuple[int, str]], idx: int) -> str:
    """Text of the brace block that opens at or after lines[idx]."""
    depth, started, buf = 0, False, []
    for _, text in lines[idx:]:
        buf.append(text)
        depth += text.count('{') - text.count('}')
        if '{' in text:
            started = True
        if started and depth <= 0:
            break
    return '\n'.join(buf)


def validate_anyview(lines) -> List[Violation]:
    return [Violation('Avoid AnyView', f'Line {n}: AnyView breaks SwiftUI diffing. Use @ViewBuilder, Group or a generic View instead.', 'Standards §1.4(a), §3, §5.1')
            for n, t in lines if re.search(r'\bAnyView\b', t)]


def validate_init_logic(lines) -> List[Violation]:
    v = []
    for idx, (n, t) in enumerate(lines):
        if re.search(r'^\s*(?:(?:public|private|fileprivate|convenience)\s+)*init\s*\(', t):
            body = block_after(lines, idx)
            if re.search(r'URLSession|\bTask\s*[{(]|\.fetch|\.load\w*\(|\bawait\b', body):
                v.append(Violation('No heavy logic inside init()', f'Line {n}: init() starts async/network work. Move it to .task {{ }} or a ViewModel method.', 'Standards §1.4(b), §5.2'))
    return v


def validate_network_in_view(lines) -> List[Violation]:
    v = []
    for idx, (n, t) in enumerate(lines):
        if re.search(r'\bstruct\s+\w+\s*:[^{]*\bView\b', t):
            body = block_after(lines, idx)
            if re.search(r'URLSession|AF\.request|Alamofire|\.dataTask\(', body):
                v.append(Violation('No direct network calls in Views', f'Line {n}: View performs a network call. Move API calls into a ViewModel/Service (MVVM).', 'Standards §1.4(c), §5.10'))
    return v


def validate_onappear_async(lines) -> List[Violation]:
    v = []
    for idx, (n, t) in enumerate(lines):
        if '.onAppear' in t:
            body = block_after(lines, idx)
            if re.search(r'\bTask\s*[{(]|\bawait\b', body):
                v.append(Violation('Use .task for async work', f'Line {n}: .onAppear launches async work. Use .task {{ }} so cancellation is automatic.', 'Standards §1.4(d), §5.2'))
    return v


def validate_root_geometry(lines) -> List[Violation]:
    v = []
    for idx, (n, t) in enumerate(lines):
        if re.search(r'var\s+body\s*:\s*some\s+View\s*\{', t):
            for _, nxt in lines[idx + 1: idx + 6]:
                if nxt.strip():
                    if re.match(r'\s*GeometryReader\b', nxt):
                        v.append(Violation('No root-level GeometryReader', f'Line {n}: body begins with GeometryReader. Use it only on a small inner view.', 'Standards §5.4'))
                    break
    return v


def validate_global_animation(lines) -> List[Violation]:
    v = []
    for n, t in lines:
        if re.search(r'\.animation\s*\(', t) and 'value:' not in t:
            v.append(Violation('Avoid global .animation()', f'Line {n}: .animation() without a value animates everything. Use withAnimation {{ }}.', 'Standards §6'))
    return v


def validate_viewmodel_suffix(lines) -> List[Violation]:
    v = []
    for n, t in lines:
        m = re.search(r'\bclass\s+(\w+)\s*:[^{]*\bObservableObject\b', t)
        if m and not m.group(1).endswith('ViewModel'):
            v.append(Violation('ViewModel naming', f'Line {n}: class {m.group(1)} is an ObservableObject; suffix it with ViewModel (e.g. UserViewModel).', 'Standards §2.1'))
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
    violations += validate_anyview(lines)
    violations += validate_init_logic(lines)
    violations += validate_onappear_async(lines)
    violations += validate_root_geometry(lines)
    violations += validate_global_animation(lines)
    if not is_test_file(path):
        violations += validate_network_in_view(lines)
        violations += validate_viewmodel_suffix(lines)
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
    lines = ['', f'SwiftUI View & Architecture — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
