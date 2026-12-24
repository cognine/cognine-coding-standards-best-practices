#!/usr/bin/env python3
"""
swift-security-quality-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates Swift files written or edited by Claude against the SwiftUI Coding
Standards, covering:
  §5.7 / §5.8   Avoid force unwrapping (!)
  §5.7          No sensitive data in UserDefaults (use Keychain)
  §5.7          HTTPS only for network calls
  §5.7          No API keys/secrets hardcoded in the app
  §4.1          No commented-out code
  §7            Icon-only buttons need an accessibility label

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
SENSITIVE = r'(password|passwd|token|secret|apikey|api_key|credential)'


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


def strip_code(line: str) -> str:
    line = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
    return re.sub(r'//.*$', '', line)


def validate_force_unwrap(raw_lines) -> List[Violation]:
    v = []
    for n, line in raw_lines:
        t = re.sub(r'\btry!', 'try', strip_code(line))
        if re.search(r'(?<=[\w\)\]])!(?!=)', t):
            v.append(Violation('Avoid force unwrapping (!)', f'Line {n}: force unwrap/cast found. Use guard let / if let / ?? instead.', 'Standards §5.7, §5.8'))
    return v


def validate_userdefaults(raw_lines) -> List[Violation]:
    v = []
    for n, line in raw_lines:
        if 'UserDefaults' in line and re.search(r'\.(set|string|object|data)\s*\(|forKey', line) and re.search(SENSITIVE, line, re.I):
            v.append(Violation('No sensitive data in UserDefaults', f'Line {n}: sensitive value stored in UserDefaults. Use the Keychain.', 'Standards §5.7'))
    return v


def validate_https(raw_lines) -> List[Violation]:
    v = []
    for n, line in raw_lines:
        if re.search(r'"http://(?!localhost|127\.0\.0\.1)', line):
            v.append(Violation('HTTPS required', f'Line {n}: plain http:// URL. Use https:// for all network calls.', 'Standards §5.7'))
    return v


def validate_hardcoded_keys(raw_lines) -> List[Violation]:
    v = []
    for n, line in raw_lines:
        if re.search(r'\b(?:let|var)\s+\w*(apiKey|api_key|secret|clientSecret|accessToken)\w*\s*(?::\s*String)?\s*=\s*"[^"\s]{8,}"', line, re.I):
            v.append(Violation('No hardcoded API keys', f'Line {n}: literal key/secret in source. Do not expose API keys in the app.', 'Standards §5.7'))
    return v


def validate_commented_code(raw_lines) -> List[Violation]:
    v = []
    pat = r'^\s*//(?!/)\s*(?:(?:let|var|func|if|for|guard|return|import|struct|class|@State|@Published|print\()\b|.*[;{}]\s*$)'
    for n, line in raw_lines:
        if re.match(pat, line) and not re.match(r'^\s*//\s*(MARK|TODO|FIXME|swiftlint)', line):
            v.append(Violation('No commented-out code', f'Line {n}: commented-out code. Remove it before merging.', 'Standards §4.1'))
    return v


def validate_accessibility(raw_lines) -> List[Violation]:
    v = []
    for idx, (n, line) in enumerate(raw_lines):
        if re.search(r'\bButton\b', line) and not line.strip().startswith('//'):
            window = '\n'.join(l for _, l in raw_lines[idx: idx + 8])
            if re.search(r'Image\s*\(', window) and not re.search(r'\bText\s*\(|Label\s*\(', window) and 'accessibilityLabel' not in window:
                v.append(Violation('Accessibility label required', f'Line {n}: icon-only Button without .accessibilityLabel.', 'Standards §1.4(g), §7'))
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

    raw_lines = list(enumerate(content.splitlines(), 1))
    violations: List[Violation] = []
    violations += validate_commented_code(raw_lines)
    if not is_test_file(path):
        violations += validate_force_unwrap(raw_lines)
        violations += validate_userdefaults(raw_lines)
        violations += validate_https(raw_lines)
        violations += validate_hardcoded_keys(raw_lines)
        violations += validate_accessibility(raw_lines)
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
    lines = ['', f'Swift Security & Quality — {len(violations)} violation(s) in: {file_path}', divider, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}]  {v.rule}', f'       Ref : {v.ref}', f'       {v.message}', '']
    lines += [divider, 'Action required: address every violation listed above before considering this file complete.', '']
    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
