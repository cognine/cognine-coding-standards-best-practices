#!/usr/bin/env python3
"""
react-coding-standards-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Validates React project files written or edited by Claude against the
React Coding Standards & Best Practices document, covering:

  §2.1  Naming Conventions          — case rules, max line length
  §2.2  Folder Structure            — recognised src/ subdirectories
  §2.3  Folder Structure Guidelines — cross-concern placement rules
  §3.1  General File Naming Rules   — PascalCase for components, descriptive names
  §3.2  File Naming by Type         — per-category naming & extension rules
  §4.1  Inline Commenting           — no debug artifacts, meaningful comments
  §4.2  Component & Function Docs   — JSDoc on components, hooks, and services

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

# ── Compiled patterns ─────────────────────────────────────────────────────────

PASCAL_CASE = re.compile(r'^[A-Z][a-zA-Z0-9]*$')
CAMEL_CASE  = re.compile(r'^[a-z][a-zA-Z0-9]*$')
UPPER_SNAKE = re.compile(r'^[A-Z][A-Z0-9_]*$')
USE_PREFIX  = re.compile(r'^use[A-Z][a-zA-Z0-9]*$')

# ── Directory & extension sets ────────────────────────────────────────────────

# Section 2.2 — recognised top-level src/ subdirectories
VALID_SRC_DIRS = {
    'assets', 'components', 'features', 'pages',
    'hooks',  'services',   'store',    'utils', 'constants',
}

COMPONENT_EXTS = {'.tsx', '.jsx'}
LOGIC_EXTS     = {'.ts',  '.js'}
REACT_EXTS     = COMPONENT_EXTS | LOGIC_EXTS

# Directories and config stems to skip entirely
SKIP_DIRS  = {'node_modules', 'dist', 'build', '.next', 'out', 'coverage', '__mocks__', '.cache'}
SKIP_STEMS = {
    'vite.config',     'jest.config',    'tailwind.config', 'next.config',
    'babel.config',    'eslint.config',  'prettier.config', 'rollup.config',
    'webpack.config',  'postcss.config', 'tsconfig',
}

# Standard reference tags used in all violation messages
REF = {
    'naming':    'Standards §2.1',
    'structure': 'Standards §2.2–2.3',
    'file_name': 'Standards §3.1–3.2',
    'comments':  'Standards §4.1',
    'jsdoc':     'Standards §4.2',
}

# ── Data types ────────────────────────────────────────────────────────────────

@dataclass
class Violation:
    rule:    str
    message: str
    ref:     str

# ── Category detection ────────────────────────────────────────────────────────

def _category_from_path(path: Path) -> Optional[str]:
    """Infer category from directory hierarchy."""
    for part in path.parts:
        if part == 'components': return 'component'
        if part == 'pages':      return 'page'
        if part == 'hooks':      return 'hook'
        if part == 'services':   return 'service'
        if part == 'store':      return 'store'
        if part == 'utils':      return 'util'
        if part == 'constants':  return 'constant'
    return None


def _category_from_name(stem: str, ext: str) -> Optional[str]:
    """Infer category from file name when directory is ambiguous."""
    if USE_PREFIX.match(stem):                                return 'hook'
    if stem.endswith('Service') and ext in LOGIC_EXTS:       return 'service'
    if (stem.endswith('Slice') or stem == 'store'):           return 'store'
    if stem.endswith('Page')   and ext in COMPONENT_EXTS:    return 'page'
    if PASCAL_CASE.match(stem) and ext in COMPONENT_EXTS:    return 'component'
    if CAMEL_CASE.match(stem)  and ext in LOGIC_EXTS:        return 'util'
    return None

# ─────────────────────────────────────────────────────────────────────────────
# VALIDATOR  §2.1 / §3.1 / §3.2  —  Naming conventions
# ─────────────────────────────────────────────────────────────────────────────

def validate_naming(stem: str, ext: str, category: str) -> List[Violation]:
    v: List[Violation] = []

    if category == 'component':
        # §3.2 — React Components must use PascalCase
        if not PASCAL_CASE.match(stem):
            v.append(Violation(
                rule    = 'File Naming — Component (PascalCase)',
                message = (
                    f'"{stem}{ext}" must use PascalCase for component files '
                    f'(e.g. UserProfile.tsx, LoginForm.tsx).'
                ),
                ref = REF['file_name'],
            ))
        # §3.2 — Base/App prefix rule is a recommendation; flag if clearly wrong
        if stem.startswith('base') or stem.startswith('app'):
            v.append(Violation(
                rule    = 'File Naming — Base/App Component Prefix',
                message = (
                    f'"{stem}{ext}" appears to be a base/app component but uses lowercase prefix. '
                    f'Use PascalCase prefix: BaseButton.tsx or AppInput.tsx.'
                ),
                ref = REF['file_name'],
            ))
        if ext not in COMPONENT_EXTS:
            v.append(Violation(
                rule    = 'File Extension — Component',
                message = (
                    f'Component file "{stem}{ext}" should use a .tsx or .jsx extension, '
                    f'got "{ext}".'
                ),
                ref = REF['file_name'],
            ))

    elif category == 'page':
        # §3.2 — View/Page components: PascalCase, suffix "Page"
        if not PASCAL_CASE.match(stem):
            v.append(Violation(
                rule    = 'File Naming — Page Component (PascalCase)',
                message = (
                    f'"{stem}{ext}" must use PascalCase for page files '
                    f'(e.g. DashboardPage.tsx, HomePage.tsx).'
                ),
                ref = REF['file_name'],
            ))
        if not stem.endswith('Page'):
            v.append(Violation(
                rule    = 'File Naming — Page Suffix',
                message = (
                    f'"{stem}{ext}" is in pages/ but does not end with "Page". '
                    f'Rename to "{stem}Page{ext}" (e.g. DashboardPage.tsx).'
                ),
                ref = REF['file_name'],
            ))
        if ext not in COMPONENT_EXTS:
            v.append(Violation(
                rule    = 'File Extension — Page',
                message = f'Page file "{stem}{ext}" should use .tsx or .jsx extension.',
                ref = REF['file_name'],
            ))

    elif category == 'hook':
        # §3.2 — Custom hooks: camelCase prefixed with "use"
        if not USE_PREFIX.match(stem):
            v.append(Violation(
                rule    = 'File Naming — Custom Hook (use prefix)',
                message = (
                    f'"{stem}{ext}" must use camelCase with a "use" prefix '
                    f'(e.g. useAuth.ts, useFetchData.ts).'
                ),
                ref = REF['file_name'],
            ))
        if ext not in LOGIC_EXTS:
            v.append(Violation(
                rule    = 'File Extension — Hook',
                message = (
                    f'Hook file "{stem}{ext}" should use .ts extension '
                    f'(use .tsx only if it returns JSX directly).'
                ),
                ref = REF['file_name'],
            ))

    elif category == 'service':
        # §3.2 — Services: camelCase ending with "Service"
        if not CAMEL_CASE.match(stem):
            v.append(Violation(
                rule    = 'File Naming — Service (camelCase)',
                message = (
                    f'"{stem}{ext}" must use camelCase for service files '
                    f'(e.g. authService.ts, userService.ts).'
                ),
                ref = REF['file_name'],
            ))
        if not stem.endswith('Service'):
            v.append(Violation(
                rule    = 'File Naming — Service Suffix',
                message = (
                    f'"{stem}{ext}" is in services/ but does not end with "Service". '
                    f'Rename to "{stem}Service{ext}" (e.g. authService.ts).'
                ),
                ref = REF['file_name'],
            ))
        if ext not in LOGIC_EXTS:
            v.append(Violation(
                rule    = 'File Extension — Service',
                message = f'Service file "{stem}{ext}" must use .ts extension.',
                ref = REF['file_name'],
            ))

    elif category == 'store':
        # §3.2 — Store/slices: camelCase (userSlice.ts, cartSlice.ts, store.ts)
        allowed = {'store', 'rootReducer', 'middleware'}
        if stem not in allowed and not stem.endswith('Slice') and not stem.endswith('Api'):
            if not CAMEL_CASE.match(stem):
                v.append(Violation(
                    rule    = 'File Naming — Store/Slice (camelCase)',
                    message = (
                        f'"{stem}{ext}" must use camelCase and typically end with "Slice" '
                        f'or "Api" (e.g. userSlice.ts, productApi.ts, store.ts).'
                    ),
                    ref = REF['file_name'],
                ))

    elif category == 'util':
        # §3.2 — Utility files: camelCase
        if not CAMEL_CASE.match(stem):
            v.append(Violation(
                rule    = 'File Naming — Utility (camelCase)',
                message = (
                    f'"{stem}{ext}" must use camelCase for utility files '
                    f'(e.g. formatDate.ts, validateInput.ts).'
                ),
                ref = REF['file_name'],
            ))
        if ext not in LOGIC_EXTS:
            v.append(Violation(
                rule    = 'File Extension — Utility',
                message = f'Utility file "{stem}{ext}" should use .ts extension.',
                ref = REF['file_name'],
            ))

    elif category == 'constant':
        # §3.2 — Constants: camelCase or UPPER_SNAKE_CASE
        if not CAMEL_CASE.match(stem) and not UPPER_SNAKE.match(stem):
            v.append(Violation(
                rule    = 'File Naming — Constants',
                message = (
                    f'"{stem}{ext}" must use camelCase or UPPER_SNAKE_CASE '
                    f'(e.g. apiConstants.ts, APP_CONFIG.ts).'
                ),
                ref = REF['file_name'],
            ))

    return v

# ─────────────────────────────────────────────────────────────────────────────
# VALIDATOR  §2.2 / §2.3  —  Project folder structure
# ─────────────────────────────────────────────────────────────────────────────

def validate_structure(path: Path) -> List[Violation]:
    v: List[Violation] = []
    parts = list(path.parts)

    # Only validate files that live under a src/ directory
    try:
        src_idx = next(i for i, p in enumerate(parts) if p == 'src')
    except StopIteration:
        return v  # Not under src/ — skip structure checks

    sub = parts[src_idx + 1:]
    if not sub:
        return v

    top_dir = sub[0]

    # §2.2 — Top-level directory must be one of the recognised set
    # (single-level files like App.tsx / main.tsx are exempt)
    if len(sub) == 1:
        return v  # Root src-level file — allowed

    if top_dir not in VALID_SRC_DIRS:
        v.append(Violation(
            rule    = 'Folder Structure — Unrecognised Directory',
            message = (
                f'"src/{top_dir}/" is not a recognised top-level directory. '
                f'Valid directories: {", ".join(sorted(VALID_SRC_DIRS))}. '
                f'For feature modules use src/features/<feature-name>/.'
            ),
            ref = REF['structure'],
        ))
        return v  # Can't do placement checks without a known directory

    # §2.3 — Cross-concern placement: file type must match its directory
    stem = path.stem
    ext  = path.suffix
    inferred_cat = _category_from_name(stem, ext)

    cross_concern_rules = [
        # (file_category, wrong_directories, fix_advice)
        (
            'hook',
            {'components', 'pages', 'services', 'utils', 'constants'},
            'Custom hooks belong in src/hooks/ or src/features/<feature>/hooks/.',
        ),
        (
            'service',
            {'components', 'pages', 'hooks', 'utils', 'constants'},
            'Service files belong in src/services/ or src/features/<feature>/services/.',
        ),
        (
            'component',
            {'services', 'hooks', 'utils', 'constants', 'store'},
            'Component files belong in src/components/, src/features/<feature>/components/, or src/pages/.',
        ),
    ]

    if inferred_cat:
        for cat, wrong_dirs, advice in cross_concern_rules:
            if inferred_cat == cat and top_dir in wrong_dirs:
                v.append(Violation(
                    rule    = 'Folder Placement — Cross-Concern Violation',
                    message = (
                        f'"{path.name}" looks like a {cat} but is inside src/{top_dir}/. '
                        f'{advice}'
                    ),
                    ref = REF['structure'],
                ))

    # §2.3 — Business logic should be separate from UI
    # API calls must be centralised in services (enforced in content checks below)

    return v

# ─────────────────────────────────────────────────────────────────────────────
# VALIDATOR  §4.1 / §4.2  —  Commenting & documentation
# ─────────────────────────────────────────────────────────────────────────────

def validate_documentation(path: Path, content: str, category: Optional[str]) -> List[Violation]:
    v: List[Violation] = []

    if not content:
        return v

    lines = content.splitlines()

    # ── §4.1  Inline Commenting ───────────────────────────────────────────────

    # Debug artifacts must be removed before merge
    debug_checks = [
        (re.compile(r'(?<!//)(?<!\*)\s*console\.(log|warn|debug|info)\('), 'console.log/warn/debug/info'),
        (re.compile(r'(?<!//)(?<!\*)\s*debugger\s*;'),                    'debugger statement'),
    ]
    for pattern, label in debug_checks:
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith('//') or stripped.startswith('*'):
                continue
            if pattern.search(line):
                v.append(Violation(
                    rule    = 'Debugging Artifact',
                    message = (
                        f'Line {i}: {label} detected — remove before merging. '
                        f'({stripped[:70]})'
                    ),
                    ref = REF['comments'],
                ))

    # Commented-out code blocks (5+ consecutive comment lines likely = dead code)
    commented_code = re.findall(r'(?:^\s*//.*\n){5,}', content, re.MULTILINE)
    if commented_code:
        v.append(Violation(
            rule    = 'Commented-Out Code',
            message = (
                f'{len(commented_code)} block(s) of commented-out code found. '
                f'Remove dead code before merging; use version control for history.'
            ),
            ref = REF['comments'],
        ))

    # ── §4.2  Component and Function Documentation ───────────────────────────

    # Determine actual roles based on both path and naming
    is_component = category == 'component' or (
        category is None
        and path.suffix in COMPONENT_EXTS
        and PASCAL_CASE.match(path.stem)
    )
    is_page = category == 'page'
    is_hook = category == 'hook' or (
        category is None and USE_PREFIX.match(path.stem)
    )
    is_service = category == 'service' or (
        category is None and path.stem.endswith('Service')
    )

    if is_component or is_page:
        # §4.2 — Reusable components must be documented
        export_match = re.search(
            r'export\s+(?:default\s+)?(?:function|const|class)\s+([A-Z]\w*)',
            content,
        )
        has_jsdoc = bool(re.search(r'/\*\*', content))

        if export_match and not has_jsdoc:
            v.append(Violation(
                rule    = 'Component Documentation — JSDoc Missing',
                message = (
                    f'Exported component "{export_match.group(1)}" has no JSDoc block. '
                    f'Add a /** … */ block describing its purpose, behaviour, and props.'
                ),
                ref = REF['jsdoc'],
            ))

        # §4.2 — All props must be documented (type, required, default)
        has_props_type = bool(re.search(
            r'(interface|type)\s+\w*(?:Props|Properties)\w*\s*[={]', content,
        ))
        if has_props_type:
            # Acceptable: JSDoc above the interface OR inline // comments per field
            has_jsdoc_on_props = bool(re.search(
                r'/\*\*[\s\S]{0,300}?\*/([\s\n\r]*)(interface|type)\s+\w*(?:Props)',
                content,
            ))
            has_inline_prop_comments = bool(re.search(
                r'(interface|type)\s+\w*Props[\s\S]{0,800}//',
                content,
            ))
            if not has_jsdoc_on_props and not has_inline_prop_comments:
                v.append(Violation(
                    rule    = 'Component Documentation — Props Undocumented',
                    message = (
                        'A Props interface/type is defined but its fields lack documentation. '
                        'Add a JSDoc block above the interface, or inline // comments on each '
                        'field showing type, required status, and default value.'
                    ),
                    ref = REF['jsdoc'],
                ))

    if is_hook:
        # §4.2 — Hooks must have JSDoc with @param and @returns
        hook_fn = re.search(
            r'export\s+(?:default\s+)?(?:function|const)\s+(use[A-Z]\w*)',
            content,
        )
        if hook_fn:
            hook_name   = hook_fn.group(1)
            has_jsdoc   = bool(re.search(r'/\*\*',     content))
            has_param   = bool(re.search(r'@param\b',  content))
            has_returns = bool(re.search(r'@returns\b', content))

            if not has_jsdoc:
                v.append(Violation(
                    rule    = 'Hook Documentation — JSDoc Missing',
                    message = (
                        f'"{hook_name}" must have a /** … */ JSDoc block. '
                        f'Include @param for every parameter and @returns describing the return value.'
                    ),
                    ref = REF['jsdoc'],
                ))
            else:
                # Check @param presence if the hook accepts arguments
                hook_signature = re.search(
                    rf'{re.escape(hook_name)}\s*\(([^)]+)\)',
                    content,
                )
                has_args = bool(
                    hook_signature and hook_signature.group(1).strip() not in {'', 'void'}
                )
                if has_args and not has_param:
                    v.append(Violation(
                        rule    = 'Hook Documentation — @param Missing',
                        message = (
                            f'"{hook_name}" accepts parameters but has no @param JSDoc tag(s). '
                            f'Document each parameter with @param {{type}} name - description.'
                        ),
                        ref = REF['jsdoc'],
                    ))
                if not has_returns:
                    v.append(Violation(
                        rule    = 'Hook Documentation — @returns Missing',
                        message = (
                            f'"{hook_name}" is missing a @returns JSDoc tag. '
                            f'Describe the shape of the returned value or object.'
                        ),
                        ref = REF['jsdoc'],
                    ))

    if is_service:
        # §4.2 — Service modules must document the API endpoints they interact with
        makes_http_calls = bool(re.search(
            r'(axios|httpClient|fetch)\s*[.(]|'
            r'\.(get|post|put|patch|delete|head)\s*\(',
            content,
        ))
        has_endpoint_doc = bool(re.search(
            r'(//\s*(GET|POST|PUT|PATCH|DELETE|HEAD)\s+/|'
            r'@endpoint|@api\b|'
            r'/\*\*[\s\S]{0,200}?(GET|POST|PUT|PATCH|DELETE))',
            content,
            re.IGNORECASE,
        ))
        if makes_http_calls and not has_endpoint_doc:
            v.append(Violation(
                rule    = 'Service Documentation — Endpoint Comments Missing',
                message = (
                    'Service makes HTTP calls but does not document the endpoints. '
                    'Add a comment above each call showing the method and path, '
                    'e.g.  // GET /api/users/:id  or a JSDoc @api tag.'
                ),
                ref = REF['jsdoc'],
            ))

    return v

# ─────────────────────────────────────────────────────────────────────────────
# VALIDATOR  §2.1 / §2.3  —  Content-level rules
# ─────────────────────────────────────────────────────────────────────────────

def validate_content_rules(path: Path, content: str) -> List[Violation]:
    v: List[Violation] = []

    # §2.1 — Max line length: 100 characters (ignoring URLs and import paths)
    long_lines = []
    for i, line in enumerate(content.splitlines(), 1):
        stripped = line.strip()
        # Exempt: pure comment lines carrying long URLs, import/require statements
        if stripped.startswith('//') and ('http' in stripped or 'https' in stripped):
            continue
        if stripped.startswith('import ') or stripped.startswith('} from '):
            continue
        if len(line.rstrip()) > 100:
            long_lines.append((i, len(line.rstrip())))

    if long_lines:
        sample     = long_lines[:3]
        sample_str = ', '.join(f'line {ln} ({length} chars)' for ln, length in sample)
        tail       = f' (+{len(long_lines) - 3} more)' if len(long_lines) > 3 else ''
        v.append(Violation(
            rule    = 'Line Length — Exceeds 100-Character Limit',
            message = f'Lines over 100 chars: {sample_str}{tail}. Wrap or refactor.',
            ref     = REF['naming'],
        ))

    # §1.4 / §2.3 — No direct API calls in component or page files
    parts = list(path.parts)
    in_component_or_page = any(p in {'components', 'pages'} for p in parts)
    if in_component_or_page and path.suffix in COMPONENT_EXTS:
        direct_api = re.search(
            r'(?<!//)(?<!\*\s)'          # not inside a comment
            r'(axios\.(get|post|put|patch|delete)\('
            r'|fetch\((?![^)]*import))',  # fetch() but not import('…')
            content,
        )
        if direct_api:
            v.append(Violation(
                rule    = 'Separation of Concerns — Direct API Call in Component',
                message = (
                    'Direct API call detected inside a component or page file. '
                    'Move HTTP calls to src/services/ (Axios) or define an RTK Query '
                    'endpoint in src/store/api/. Components must not call APIs directly.'
                ),
                ref = REF['structure'],
            ))

    return v

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def should_skip(path: Path) -> bool:
    """Return True if the file is outside the scope of this hook."""
    if path.suffix not in REACT_EXTS:
        return True
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    if path.stem in SKIP_STEMS or any(path.name.startswith(s) for s in SKIP_STEMS):
        return True
    return False


def is_test_file(path: Path) -> bool:
    return '.test.' in path.name or '.spec.' in path.name or '__tests__' in path.parts


def read_content(path: Path, tool_input: dict) -> str:
    """Read actual file content from disk; fall back to tool payload."""
    try:
        if path.exists():
            return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        pass
    return tool_input.get('content', '')

# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input    = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')

    if not file_path_str:
        return [], ''

    path = Path(file_path_str)

    if should_skip(path):
        return [], file_path_str

    is_test = is_test_file(path)
    content  = read_content(path, tool_input)
    stem     = path.stem
    ext      = path.suffix

    category = _category_from_path(path) or _category_from_name(stem, ext)

    all_violations: List[Violation] = []

    # 1. Naming conventions — §2.1, §3.1, §3.2
    if category:
        all_violations += validate_naming(stem, ext, category)

    # 2. Folder structure — §2.2, §2.3
    all_violations += validate_structure(path)

    # 3. Documentation — §4.1, §4.2  (relaxed for test files)
    if not is_test:
        all_violations += validate_documentation(path, content, category)
        all_violations += validate_content_rules(path, content)

    return all_violations, file_path_str


def main() -> None:
    try:
        raw     = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, Exception):
        sys.exit(0)   # Malformed payload — skip silently

    violations, file_path = run(payload)

    if not violations:
        sys.exit(0)   # Clean — no output needed

    # ── Format feedback for Claude ────────────────────────────────────────────
    width    = 70
    divider  = '─' * width
    header   = f'⚠️  React Coding Standards — {len(violations)} violation(s) in: {file_path}'

    lines = [
        '',
        header,
        divider,
        '',
    ]

    for i, viol in enumerate(violations, 1):
        lines += [
            f'  [{i}]  {viol.rule}',
            f'       Ref : {viol.ref}',
            f'       {viol.message}',
            '',
        ]

    lines += [
        divider,
        'Action required: address every violation listed above before',
        'considering this file complete. Re-write or edit the file to comply.',
        '',
    ]

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)   # Exit 2 → Claude receives stdout as feedback and must act on it


if __name__ == '__main__':
    main()
