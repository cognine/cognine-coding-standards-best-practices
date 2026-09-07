#!/usr/bin/env python3
"""
react-coding-quality-check-validator.py
Hook lifecycle : PostToolUse — Write | Edit | MultiEdit

Detects React Hook violations, effect issues, prohibited patterns, and
performance concerns per the React Coding Standards & Best Practices document:

  §5.3  Performance Guidelines      — memoization, virtualization, key props, lazy loading
  §5.4  React 18 & Modern Patterns  — Suspense, Error Boundaries, class components
  §5.5  State Management            — legacy Redux, manual server state, state separation

Check categories
  HOOK     Rules of Hooks violations, bad effect patterns, missing cleanup,
           and a heuristic exhaustive-deps check (useState/useReducer values
           used in an effect but missing from its dependency array)
  PATTERN  Prohibited patterns (class components, lazy without Suspense, async effects)
  STATE    State management anti-patterns (legacy Redux, manual server state)
  PERF     Performance concerns (index as key, inline objects, missing memoization)

Exit codes
  0  All checks passed (or file is out of scope — skip silently)
  2  Violations found; stdout returned to Claude as required corrections
"""

import sys
import json
import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# ─────────────────────────────────────────────────────────────────────────────
# Data model
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Violation:
    category: str           # HOOK | PATTERN | STATE | PERF
    rule:     str
    message:  str
    ref:      str
    line:     Optional[int] = None

REF = {
    'perf':   'Standards §5.3 — Performance Guidelines',
    'modern': 'Standards §5.4 — React 18 & Modern Patterns',
    'state':  'Standards §5.5 — State Management Guidelines',
}

HOOK_NAMES = (
    'useState', 'useEffect', 'useLayoutEffect', 'useMemo', 'useCallback',
    'useRef', 'useContext', 'useReducer', 'useId', 'useTransition',
    'useDeferredValue', 'useSelector', 'useDispatch',
)

# ─────────────────────────────────────────────────────────────────────────────
# Scope guards
# ─────────────────────────────────────────────────────────────────────────────

REACT_EXTS  = {'.tsx', '.ts', '.jsx', '.js'}
SKIP_DIRS   = {
    'node_modules', 'dist', 'build', '.next', 'out',
    'coverage', '__mocks__', '.cache', '.turbo',
}
SKIP_STEMS  = {
    'vite.config', 'jest.config', 'tailwind.config', 'next.config',
    'babel.config', 'eslint.config', 'prettier.config', 'rollup.config',
    'webpack.config', 'postcss.config', 'tsconfig',
}


def should_skip(path: Path) -> bool:
    if path.suffix not in REACT_EXTS:
        return True
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    if path.stem in SKIP_STEMS or any(path.name.startswith(s) for s in SKIP_STEMS):
        return True
    return False


def is_test_file(path: Path) -> bool:
    return (
        '.test.' in path.name
        or '.spec.' in path.name
        or '__tests__' in path.parts
    )


# ─────────────────────────────────────────────────────────────────────────────
# Source pre-processing helpers
# ─────────────────────────────────────────────────────────────────────────────

def strip_strings_and_comments(src: str) -> str:
    """
    Replace string literals and comments with spaces (preserving newlines
    so line numbers remain accurate). Used to prevent false positives when
    pattern-matching source code.
    """
    out = list(src)
    i = 0
    while i < len(src):
        c = src[i]

        # Single-line comment  // …
        if c == '/' and i + 1 < len(src) and src[i + 1] == '/':
            while i < len(src) and src[i] != '\n':
                out[i] = ' '
                i += 1
            continue

        # Block comment  /* … */
        if c == '/' and i + 1 < len(src) and src[i + 1] == '*':
            out[i] = out[i + 1] = ' '
            i += 2
            while i < len(src) - 1:
                if src[i] == '*' and src[i + 1] == '/':
                    out[i] = out[i + 1] = ' '
                    i += 2
                    break
                if src[i] != '\n':
                    out[i] = ' '
                i += 1
            continue

        # Single / double quoted strings (single-line)
        if c in ('"', "'"):
            q = c
            out[i] = ' '
            i += 1
            while i < len(src):
                if src[i] == '\\' and i + 1 < len(src):
                    out[i] = out[i + 1] = ' '
                    i += 2
                    continue
                if src[i] == '\n' or src[i] == q:
                    if src[i] == q:
                        out[i] = ' '
                        i += 1
                    break
                out[i] = ' '
                i += 1
            continue

        # Template literals  ` … ` (skip ${...} content too)
        if c == '`':
            out[i] = ' '
            i += 1
            depth = 0
            while i < len(src):
                if src[i] == '\\' and i + 1 < len(src):
                    out[i] = out[i + 1] = ' '
                    i += 2
                    continue
                if src[i] == '$' and i + 1 < len(src) and src[i + 1] == '{':
                    depth += 1
                    i += 2
                    continue
                if src[i] == '{' and depth > 0:
                    depth += 1
                elif src[i] == '}' and depth > 0:
                    depth -= 1
                elif src[i] == '`' and depth == 0:
                    out[i] = ' '
                    i += 1
                    break
                if src[i] != '\n' and depth == 0:
                    out[i] = ' '
                i += 1
            continue

        i += 1

    return ''.join(out)


def line_of(src: str, pos: int) -> int:
    """Return 1-based line number for character position pos."""
    return src[:pos].count('\n') + 1


def find_close(src: str, open_pos: int, open_ch: str = '(', close_ch: str = ')') -> int:
    """
    Bracket-match from open_pos. Returns position of the matching close char,
    or -1. Call on stripped source to ignore brackets inside strings/comments.
    """
    depth = 0
    for i in range(open_pos, len(src)):
        if src[i] == open_ch:
            depth += 1
        elif src[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def extract_state_vars(stripped: str) -> set:
    """
    Return the set of reactive state-variable names declared via useState/useReducer
    in this file (setter/dispatch names are intentionally excluded — they are stable
    across renders and never belong in a dependency array).
    """
    names = set()
    for m in re.finditer(
        r'\bconst\s*\[\s*([a-zA-Z_$][\w$]*)\s*,\s*[a-zA-Z_$][\w$]*\s*\]\s*=\s*use(?:State|Reducer)\s*\(',
        stripped,
    ):
        names.add(m.group(1))
    return names


def extract_identifiers(body: str) -> set:
    """Bare identifiers referenced in body, excluding property-access right-hand sides."""
    return set(re.findall(r'(?<!\.)\b[a-zA-Z_$][\w$]*\b', body))


def extract_locally_declared(body: str) -> set:
    """
    Names declared inside the effect body itself (const/let/var, including simple
    destructuring) — these shadow any outer state variable of the same name and
    must not be flagged as missing dependencies.
    """
    names = set(re.findall(r'\b(?:const|let|var)\s+([a-zA-Z_$][\w$]*)\s*[=;]', body))
    for m in re.finditer(r'\b(?:const|let|var)\s*[\{\[]([^}\]]+)[\}\]]', body):
        for part in m.group(1).split(','):
            part = part.split(':')[-1].strip()  # handle {a: renamed} destructuring
            ident = re.match(r'[a-zA-Z_$][\w$]*', part)
            if ident:
                names.add(ident.group(0))
    return names


def extract_dep_array_identifiers(after_callback: str) -> Optional[set]:
    """Parse the bare identifiers listed inside a useEffect's dependency array literal."""
    bracket_start = after_callback.find('[')
    if bracket_start == -1:
        return None
    bracket_end = find_close(after_callback, bracket_start, '[', ']')
    if bracket_end == -1:
        return None
    content = after_callback[bracket_start + 1: bracket_end]
    return {
        ident.group(0)
        for part in content.split(',')
        if part.strip()
        for ident in [re.match(r'\s*([a-zA-Z_$][\w$]*)', part)]
        if ident
    }


def extract_use_effect_bodies(stripped: str) -> List[Tuple[int, str]]:
    """
    Return list of (start_pos, callback_body) for every useEffect/useLayoutEffect call.
    callback_body is the text inside the outermost { … } of the effect callback.
    """
    results = []
    pattern = re.compile(r'\buse(?:Layout)?Effect\s*\(')

    for m in pattern.finditer(stripped):
        call_open = m.end() - 1           # position of '('
        call_close = find_close(stripped, call_open)
        if call_close == -1:
            continue
        call_body = stripped[call_open + 1: call_close]

        # Find the opening '{' of the callback function body
        brace_match = re.search(r'\{', call_body)
        if not brace_match:
            continue
        brace_open_in_body = brace_match.start()
        brace_open_abs     = call_open + 1 + brace_open_in_body

        brace_close_abs = find_close(stripped, brace_open_abs, '{', '}')
        if brace_close_abs == -1:
            continue

        callback_body = stripped[brace_open_abs + 1: brace_close_abs]

        # Second argument: everything after the closing '}' of the callback
        after_callback = stripped[brace_close_abs + 1: call_close].strip()

        results.append((m.start(), callback_body, after_callback))

    return results


# ─────────────────────────────────────────────────────────────────────────────
# HOOK — React Rules of Hooks & effect issues                          (§5.4)
# ─────────────────────────────────────────────────────────────────────────────

def validate_hook_rules(src: str, stripped: str) -> List[Violation]:
    v: List[Violation] = []

    hook_pattern = re.compile(
        r'\b(' + '|'.join(HOOK_NAMES) + r')\s*\('
    )

    # ── H1: Hook inside conditional block ────────────────────────────────────
    # Detect lines that are inside an if/else/ternary and call a hook.
    # Heuristic: a line that starts with an if( or else{ block and the next
    # non-blank lines contain a hook call before a closing }.
    cond_block = re.compile(
        r'\bif\s*\([^)]*\)\s*\{[^}]*\b(' + '|'.join(HOOK_NAMES) + r')\s*\(',
        re.DOTALL,
    )
    for m in cond_block.finditer(stripped):
        v.append(Violation(
            category = 'HOOK',
            rule     = 'Rules of Hooks — Hook Inside Conditional',
            message  = (
                f'"{m.group(1)}" is called inside an if-block. '
                f'Hooks must be called unconditionally at the top level of a '
                f'component or custom hook — never inside if/else, ternaries, or try/catch.'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    # ── H2: Hook inside loop ──────────────────────────────────────────────────
    loop_block = re.compile(
        r'\b(?:for|while)\s*\([^)]*\)\s*\{[^}]*\b(' + '|'.join(HOOK_NAMES) + r')\s*\(',
        re.DOTALL,
    )
    for m in loop_block.finditer(stripped):
        v.append(Violation(
            category = 'HOOK',
            rule     = 'Rules of Hooks — Hook Inside Loop',
            message  = (
                f'"{m.group(1)}" is called inside a loop. '
                f'Hooks must always be called in the same order. '
                f'Never call hooks inside for/while loops or .forEach().'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    # ── H3: forEach with hook inside ─────────────────────────────────────────
    foreach_hook = re.compile(
        r'\.forEach\s*\([^)]*\)\s*\{[^}]*\b(' + '|'.join(HOOK_NAMES) + r')\s*\(',
        re.DOTALL,
    )
    for m in foreach_hook.finditer(stripped):
        v.append(Violation(
            category = 'HOOK',
            rule     = 'Rules of Hooks — Hook Inside .forEach()',
            message  = (
                f'"{m.group(1)}" is called inside a .forEach() callback. '
                f'Hooks cannot be used inside callbacks, array methods, or event handlers.'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    # ── H4: useEffect with async callback directly ────────────────────────────
    # useEffect(async () => { … }) — the returned Promise is ignored by React
    async_effect = re.compile(r'\buse(?:Layout)?Effect\s*\(\s*async\s*(?:\([^)]*\)|\w+)\s*=>')
    for m in async_effect.finditer(stripped):
        v.append(Violation(
            category = 'HOOK',
            rule     = 'useEffect — Async Callback Directly',
            message  = (
                'useEffect receives an async function directly. '
                'React ignores the returned Promise and this causes subtle bugs. '
                'Define an inner async function inside the effect and call it:\n'
                '  useEffect(() => { async function load() { … } load(); }, [deps])'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    # ── H5 / H6 / H7 / H8: useEffect body analysis ───────────────────────────
    state_vars = extract_state_vars(stripped)
    for (call_pos, callback_body, after_callback) in extract_use_effect_bodies(stripped):
        ln = line_of(src, call_pos)

        # H5: Missing dependency array
        # after_callback is everything between the closing } of the callback and the
        # closing ) of useEffect. If it's blank (or just whitespace/semicolons) → no deps.
        after_stripped = re.sub(r'[\s;]', '', after_callback)
        if not after_stripped:
            v.append(Violation(
                category = 'HOOK',
                rule     = 'useEffect — Missing Dependency Array',
                message  = (
                    'useEffect is called without a dependency array. '
                    'This effect runs after every render, which is almost always unintentional. '
                    'Add an explicit dependency array:\n'
                    '  useEffect(() => { … }, []);         // run once\n'
                    '  useEffect(() => { … }, [dep1, dep2]); // run when deps change'
                ),
                ref  = REF['perf'],
                line = ln,
            ))
        else:
            # H6: Object/array literal in deps array (new reference every render)
            # e.g. useEffect(() => { ... }, [{ id: 1 }]) or useEffect(..., [[1,2]])
            literal_in_deps = re.search(r',\s*\[\s*(?:\{|\[)', after_callback)
            if literal_in_deps:
                v.append(Violation(
                    category = 'HOOK',
                    rule     = 'useEffect — Object/Array Literal in Dependency Array',
                    message  = (
                        'An object or array literal is used directly in the useEffect '
                        'dependency array. Literals create a new reference on every render, '
                        'causing the effect to re-run infinitely. '
                        'Extract the value to a useMemo or useState and reference it instead.'
                    ),
                    ref  = REF['perf'],
                    line = ln,
                ))

            # H8: State variable used in effect body but missing from deps array
            # (heuristic exhaustive-deps check — only tracks useState/useReducer
            # values; setters/dispatch are stable and correctly excluded)
            dep_idents = extract_dep_array_identifiers(after_callback) or set()
            local_decls = extract_locally_declared(callback_body)
            used = extract_identifiers(callback_body)
            missing = (used & state_vars) - dep_idents - local_decls
            if missing:
                names = ', '.join(sorted(missing))
                v.append(Violation(
                    category = 'HOOK',
                    rule     = 'useEffect — Possibly Missing Dependency (Exhaustive Deps)',
                    message  = (
                        f'"{names}" is used inside this effect but not listed in its '
                        f'dependency array. The effect will keep seeing a stale value from '
                        f'the render it was created in ("stale closure"), and may not '
                        f're-run when it should. Add it to the dependency array:\n'
                        f'  useEffect(() => {{ … }}, [{", ".join(sorted(dep_idents | missing))}]);\n'
                        f'(Heuristic check — verify manually; only useState/useReducer '
                        f'values are tracked, not props or outer function references.)'
                    ),
                    ref  = REF['perf'],
                    line = ln,
                ))

        # H7: Subscription/timer without cleanup return
        subscription_patterns = [
            (re.compile(r'\bsetInterval\s*\('),   'setInterval',    'clearInterval(id)'),
            (re.compile(r'\bsetTimeout\s*\('),    'setTimeout',     'clearTimeout(id)'),
            (re.compile(r'\.addEventListener\s*\('), 'addEventListener', 'removeEventListener(...)'),
            (re.compile(r'\.subscribe\s*\('),      '.subscribe()',   'subscription.unsubscribe()'),
            (re.compile(r'\.on\s*\(\s*["\']'),     '.on() listener', '.off(...)'),
        ]
        for sub_pattern, label, cleanup_hint in subscription_patterns:
            if sub_pattern.search(callback_body):
                has_return = bool(re.search(r'\breturn\b', callback_body))
                if not has_return:
                    v.append(Violation(
                        category = 'HOOK',
                        rule     = f'useEffect — Missing Cleanup for {label}',
                        message  = (
                            f'useEffect uses "{label}" but has no cleanup return function. '
                            f'This causes memory leaks and stale callbacks when the component unmounts. '
                            f'Return a cleanup function:\n'
                            f'  useEffect(() => {{\n'
                            f'    const id = {label}(handler, ...);\n'
                            f'    return () => {cleanup_hint};\n'
                            f'  }}, [deps]);'
                        ),
                        ref  = REF['modern'],
                        line = ln,
                    ))
                break  # one violation per useEffect for cleanup

    return v


# ─────────────────────────────────────────────────────────────────────────────
# PATTERN — Prohibited patterns                                        (§5.4)
# ─────────────────────────────────────────────────────────────────────────────

def validate_prohibited_patterns(src: str, stripped: str, path: Path) -> List[Violation]:
    v: List[Violation] = []

    # ── P1: Class component ───────────────────────────────────────────────────
    class_component = re.compile(
        r'\bclass\s+\w+\s+extends\s+(?:React\.Component|React\.PureComponent|Component|PureComponent)\b'
    )
    for m in class_component.finditer(stripped):
        cls_name = re.search(r'class\s+(\w+)', m.group(0))
        name = cls_name.group(1) if cls_name else 'unknown'
        v.append(Violation(
            category = 'PATTERN',
            rule     = 'Prohibited Pattern — Class Component',
            message  = (
                f'"{name}" is a class component (extends React.Component). '
                f'The coding standards mandate functional components only. '
                f'Rewrite as a function component using hooks for state and lifecycle needs.'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    # ── P2: React.lazy without <Suspense> in same file ────────────────────────
    has_lazy    = bool(re.search(r'\bReact\.lazy\s*\(', stripped))
    has_suspense = bool(re.search(r'<\s*Suspense\b', src))  # JSX, check original src
    if has_lazy and not has_suspense:
        lazy_match = re.search(r'\bReact\.lazy\s*\(', stripped)
        v.append(Violation(
            category = 'PATTERN',
            rule     = 'Prohibited Pattern — React.lazy Without <Suspense>',
            message  = (
                'React.lazy() is used but no <Suspense> wrapper was found in this file. '
                'Every lazily-loaded component must be wrapped in <Suspense fallback={…}>:\n'
                '  const Dashboard = React.lazy(() => import("./Dashboard"));\n'
                '  <Suspense fallback={<Spinner />}><Dashboard /></Suspense>'
            ),
            ref  = REF['modern'],
            line = line_of(src, lazy_match.start()) if lazy_match else None,
        ))

    # ── P3: componentDidMount / componentDidUpdate / componentWillUnmount ─────
    legacy_lifecycle = re.compile(
        r'\b(componentDidMount|componentDidUpdate|componentWillUnmount|'
        r'componentWillReceiveProps|shouldComponentUpdate|getDerivedStateFromProps)\s*\('
    )
    for m in legacy_lifecycle.finditer(stripped):
        v.append(Violation(
            category = 'PATTERN',
            rule     = 'Prohibited Pattern — Legacy Lifecycle Method',
            message  = (
                f'Legacy class lifecycle method "{m.group(1)}" detected. '
                f'Use functional components with hooks instead:\n'
                f'  componentDidMount / componentWillUnmount → useEffect(() => {{ … }}, [])\n'
                f'  componentDidUpdate → useEffect(() => {{ … }}, [dep])\n'
                f'  shouldComponentUpdate → React.memo'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    # ── P4: setState (class-style) in a non-class context ────────────────────
    # Detect this.setState( outside a class body — common copy-paste error
    this_set_state = re.compile(r'\bthis\.setState\s*\(')
    for m in this_set_state.finditer(stripped):
        v.append(Violation(
            category = 'PATTERN',
            rule     = 'Prohibited Pattern — this.setState() in Functional Context',
            message  = (
                'this.setState() is a class component pattern. '
                'Use the useState hook: const [state, setState] = useState(initialValue);'
            ),
            ref  = REF['modern'],
            line = line_of(src, m.start()),
        ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# STATE — State management anti-patterns                               (§5.5)
# ─────────────────────────────────────────────────────────────────────────────

def validate_state_management(src: str, stripped: str, path: Path) -> List[Violation]:
    v: List[Violation] = []

    # ── S1: Legacy Redux — createStore ───────────────────────────────────────
    legacy_create_store = re.compile(
        r'(?:import\s+\{[^}]*\bcreateStore\b[^}]*\}\s+from\s+|'  # import { createStore } from
        r'\bcreateStore\s*\()'                                      # or direct call
    )
    for m in legacy_create_store.finditer(stripped):
        v.append(Violation(
            category = 'STATE',
            rule     = 'State Management — Legacy Redux: createStore',
            message  = (
                '"createStore" from Redux is prohibited. '
                'Use configureStore from Redux Toolkit:\n'
                '  import { configureStore } from "@reduxjs/toolkit";\n'
                '  export const store = configureStore({ reducer: rootReducer });'
            ),
            ref  = REF['state'],
            line = line_of(src, m.start()),
        ))

    # ── S2: Legacy Redux — combineReducers (standalone, not from RTK) ─────────
    combine_reducers = re.compile(
        r"import\s+\{[^}]*\bcombineReducers\b[^}]*\}\s+from\s+['\"]redux['\"]"
    )
    for m in combine_reducers.finditer(stripped):
        v.append(Violation(
            category = 'STATE',
            rule     = 'State Management — Legacy Redux: combineReducers',
            message  = (
                '"combineReducers" imported from "redux" is a legacy pattern. '
                'Use configureStore from Redux Toolkit, which handles reducer combination:\n'
                '  import { configureStore } from "@reduxjs/toolkit";\n'
                '  configureStore({ reducer: { users: userReducer, cart: cartReducer } })'
            ),
            ref  = REF['state'],
            line = line_of(src, m.start()),
        ))

    # ── S3: Legacy Redux — hand-written action creators ───────────────────────
    # Pattern: const ACTION_TYPE = 'SOME/ACTION'; export const someAction = (payload) => ({type: ACTION_TYPE, payload})
    hand_action_creator = re.compile(
        r'=\s*\([^)]*\)\s*=>\s*\(\s*\{[^}]*\btype\s*:\s*\w+[^}]*\bpayload\b[^}]*\}\s*\)'
    )
    for m in hand_action_creator.finditer(stripped):
        v.append(Violation(
            category = 'STATE',
            rule     = 'State Management — Legacy Redux: Hand-Written Action Creator',
            message  = (
                'A hand-written action creator pattern is detected (returns {type, payload}). '
                'Use createSlice from Redux Toolkit instead — it auto-generates action creators:\n'
                '  const userSlice = createSlice({ name: "user", initialState, reducers: { … } });\n'
                '  export const { setUser, clearUser } = userSlice.actions;'
            ),
            ref  = REF['state'],
            line = line_of(src, m.start()),
        ))

    # ── S4: Manual server state — useState + useEffect + fetch/axios ──────────
    # Heuristic: file has useState for data AND useEffect AND an HTTP call
    has_use_state_data = bool(re.search(
        r'\buseState\s*\(\s*(?:null|undefined|\[\]|\{\})\s*\)', stripped
    ))
    has_use_effect = bool(re.search(r'\buseEffect\s*\(', stripped))
    has_http_call  = bool(re.search(
        r'\b(?:axios|fetch|httpClient)\s*(?:\.\s*(?:get|post|put|patch|delete)\s*\(|\s*\()',
        stripped,
    ))
    if has_use_state_data and has_use_effect and has_http_call:
        v.append(Violation(
            category = 'STATE',
            rule     = 'State Management — Manual Server State (use RTK Query instead)',
            message  = (
                'This file uses useState + useEffect + fetch/axios to manage server data. '
                'This is a prohibited pattern per §5.5. '
                'Use RTK Query or TanStack Query instead — they handle caching, '
                'loading state, error state, and background refetching automatically:\n'
                '  const { data, isLoading, isError } = useGetUsersQuery();'
            ),
            ref  = REF['state'],
        ))

    # ── S5: Manual loading/error state alongside API call ─────────────────────
    manual_loading = re.compile(
        r'\buseState\s*\(\s*(?:false|true)\s*\)'   # useState(false) / useState(true)
    )
    if manual_loading.search(stripped) and has_http_call:
        v.append(Violation(
            category = 'STATE',
            rule     = 'State Management — Manual Loading/Error State',
            message  = (
                'Manual loading/error state (useState(false) alongside API calls) detected. '
                'Per §5.5, avoid manual loading and error state handling. '
                'RTK Query provides isLoading, isFetching, isError, and error automatically:\n'
                '  const { data, isLoading, isError, error } = useGetUsersQuery();'
            ),
            ref  = REF['state'],
        ))

    # ── S6: useSelector with inline derived computation ───────────────────────
    selector_derived = re.compile(
        r'\buseSelector\s*\(\s*(?:state|s)\s*=>\s*(?:state|s)\.\w+\s*\.'
        r'(?:filter|map|reduce|find|flatMap|sort)\s*\('
    )
    for m in selector_derived.finditer(stripped):
        v.append(Violation(
            category = 'STATE',
            rule     = 'State Management — Unmemoized Derived Selector',
            message  = (
                'useSelector is computing derived data inline (.filter/.map/.reduce) '
                'without memoization. This creates a new reference on every render, '
                'forcing unnecessary re-renders of any component using this selector. '
                'Use createSelector from Redux Toolkit (reselect):\n'
                '  export const selectActiveUsers = createSelector(\n'
                '    state => state.users.list,\n'
                '    (users) => users.filter(u => u.isActive)\n'
                '  );'
            ),
            ref  = REF['state'],
            line = line_of(src, m.start()),
        ))

    # ── S7: Server state stored in Redux slice ────────────────────────────────
    # Heuristic: a slice file (name ends in Slice.ts) defines fulfilled/pending
    # handlers manually instead of using RTK Query
    if path.stem.endswith('Slice') or path.stem.endswith('slice'):
        manual_fulfilled = re.compile(
            r'\b(?:addCase|builder\.addCase)\s*\([^,]+\.\s*(?:fulfilled|pending|rejected)\b'
        )
        if manual_fulfilled.search(stripped):
            # Check that it's not paired with RTK Query (which generates these too)
            is_rtk_query = bool(re.search(r'createApi|fetchBaseQuery', stripped))
            if not is_rtk_query:
                v.append(Violation(
                    category = 'STATE',
                    rule     = 'State Management — Server State in Redux Slice',
                    message  = (
                        'This Redux slice handles fulfilled/pending/rejected cases manually, '
                        'which suggests server state is stored in Redux. '
                        'Per §5.5, keep server state outside Redux — use RTK Query instead:\n'
                        '  export const userApi = createApi({\n'
                        '    endpoints: (builder) => ({ getUsers: builder.query(…) })\n'
                        '  });'
                    ),
                    ref  = REF['state'],
                ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# PERF — Performance concerns                                          (§5.3)
# ─────────────────────────────────────────────────────────────────────────────

def validate_performance(src: str, stripped: str, path: Path) -> List[Violation]:
    v: List[Violation] = []

    # ── R1: Array index used as React key ─────────────────────────────────────
    # Reliable pattern: .map with an index parameter followed by key={<same var>}
    index_key_simple = re.compile(
        r'\.map\s*\([^=]{0,60}(?:index|idx|\bi\b)\s*\)[^;]{0,120}'
        r'key\s*=\s*\{[^}]*(?:index|idx|\bi\b)[^}]*\}',
        re.DOTALL,
    )
    for m in index_key_simple.finditer(stripped):
        v.append(Violation(
            category = 'PERF',
            rule     = 'Performance — Index Used as React key',
            message  = (
                'Array index is used as the React key prop in a .map() call. '
                'This causes incorrect component identity during reordering, insertion, or deletion, '
                'leading to subtle UI bugs and degraded performance. '
                'Use a stable, unique identifier from the data:\n'
                '  {items.map((item) => <Item key={item.id} {...item} />)}'
            ),
            ref  = REF['perf'],
            line = line_of(src, m.start()),
        ))

    # ── R2: Inline object literal in JSX prop ─────────────────────────────────
    # e.g. <Component style={{ margin: 8 }} />  or  <Component config={{ a: 1 }} />
    inline_obj_prop = re.compile(
        r'<\s*[A-Z]\w*[^>]{0,200}\w+\s*=\s*\{\s*\{',   # <Component prop={{ …
    )
    for m in inline_obj_prop.finditer(stripped):
        v.append(Violation(
            category = 'PERF',
            rule     = 'Performance — Inline Object Literal in JSX Prop',
            message  = (
                'An object literal is created inline inside JSX props '
                '(e.g. style={{ margin: 8 }} or config={{ key: value }}). '
                'This produces a new object reference on every render, breaking '
                'React.memo and useMemo optimizations on the receiving component. '
                'Extract to a constant or useMemo outside the JSX:\n'
                '  const cardStyle = { margin: 8 };\n'
                '  <Card style={cardStyle} />'
            ),
            ref  = REF['perf'],
            line = line_of(src, m.start()),
        ))

    # ── R3: Inline array literal in JSX prop ──────────────────────────────────
    # e.g. <Component options={['a', 'b']} />  or  <Component tabs={[…]} />
    inline_arr_prop = re.compile(
        r'<\s*[A-Z]\w*[^>]{0,200}\w+\s*=\s*\{\s*\['
    )
    for m in inline_arr_prop.finditer(stripped):
        v.append(Violation(
            category = 'PERF',
            rule     = 'Performance — Inline Array Literal in JSX Prop',
            message  = (
                'An array literal is created inline inside JSX props '
                '(e.g. options={["a", "b"]} or tabs={[...]}). '
                'This creates a new array reference on every render. '
                'Extract to a constant (if static) or useMemo (if dynamic):\n'
                '  const OPTIONS = ["a", "b"]; // static\n'
                '  const tabs = useMemo(() => [...], [dep]); // dynamic'
            ),
            ref  = REF['perf'],
            line = line_of(src, m.start()),
        ))

    # ── R4: Inline arrow function passed to memoized-looking component ─────────
    # e.g. <Button onClick={() => handleClick(id)} />
    # This breaks React.memo because the function ref changes on every render.
    inline_fn_prop = re.compile(
        r'<\s*[A-Z]\w*[^>]{0,200}\b(?:onClick|onChange|onSubmit|onBlur|onFocus|'
        r'onKeyDown|onKeyUp|onMouseEnter|onMouseLeave)\s*=\s*\{\s*\([^)]*\)\s*=>'
    )
    for m in inline_fn_prop.finditer(stripped):
        v.append(Violation(
            category = 'PERF',
            rule     = 'Performance — Inline Arrow Function as Event Handler Prop',
            message  = (
                'An inline arrow function is passed as an event handler prop to a component. '
                'This creates a new function reference on every parent render, breaking '
                'React.memo on child components. '
                'Wrap the handler with useCallback:\n'
                '  const handleClick = useCallback((id) => { … }, [dep]);\n'
                '  <Button onClick={handleClick} />'
            ),
            ref  = REF['perf'],
            line = line_of(src, m.start()),
        ))

    # ── R5: Large list rendered without virtualization ────────────────────────
    # Heuristic: a .map() rendering JSX without any import from react-window/react-virtualized
    has_map_render = bool(re.search(
        r'\.\bmap\b\s*\([^)]+\)\s*(?:=>|{)[^;]{0,500}<\s*[A-Za-z]',
        stripped,
        re.DOTALL,
    ))
    has_virtualization = bool(re.search(
        r'(?:react-window|react-virtualized|FixedSizeList|VariableSizeList|'
        r'AutoSizer|VirtualizedList|List\s+from)',
        src,
    ))
    if has_map_render and not has_virtualization:
        # Only warn if the component file is not obviously small/simple
        line_count = src.count('\n')
        if line_count > 40:
            v.append(Violation(
                category = 'PERF',
                rule     = 'Performance — Large List Without Virtualization',
                message  = (
                    'This file renders a list via .map() but does not import a '
                    'virtualization library (react-window or react-virtualized). '
                    'Rendering large lists (100+ items) without virtualization causes '
                    'significant DOM bloat and scroll lag. '
                    'If this list can be long, use FixedSizeList or VariableSizeList:\n'
                    '  import { FixedSizeList } from "react-window";\n'
                    '  <FixedSizeList height={600} itemCount={items.length} itemSize={60}>\n'
                    '    {({ index, style }) => <Row item={items[index]} style={style} />}\n'
                    '  </FixedSizeList>'
                ),
                ref = REF['perf'],
            ))

    # ── R6: Missing useMemo for expensive computations ────────────────────────
    # Heuristic: .sort() or .filter().map() chain inside a component body but
    # not wrapped in useMemo
    expensive_compute = re.compile(
        r'(?:const|let)\s+\w+\s*=\s*\w+\s*\.'
        r'(?:filter\s*\([^;]{5,}\)\s*\.\s*(?:map|sort|reduce)|'
        r'sort\s*\([^;]{5,}\)\s*\.)'
    )
    for m in expensive_compute.finditer(stripped):
        # Check it's not already inside a useMemo call
        preceding = stripped[max(0, m.start() - 200): m.start()]
        if 'useMemo' not in preceding:
            v.append(Violation(
                category = 'PERF',
                rule     = 'Performance — Expensive Computation Not Memoized',
                message  = (
                    'An expensive derived value (.filter().map() / .sort()) is computed '
                    'outside useMemo. This recomputes on every render regardless of whether '
                    'the source data changed. Wrap in useMemo:\n'
                    '  const sortedUsers = useMemo(\n'
                    '    () => users.slice().sort((a, b) => a.name.localeCompare(b.name)),\n'
                    '    [users]\n'
                    '  );'
                ),
                ref  = REF['perf'],
                line = line_of(src, m.start()),
            ))
            break  # one hint per file to avoid noise

    # ── R7: React.memo not used on exported components ────────────────────────
    # Heuristic: functional component file where no React.memo appears,
    # but the component receives props.
    in_component_dir = any(p in {'components', 'features'} for p in path.parts)
    if in_component_dir and path.suffix in {'.tsx', '.jsx'}:
        has_memo = bool(re.search(r'\bReact\.memo\b|\bmemo\s*\(', stripped))
        has_export_fn = bool(re.search(
            r'export\s+(?:default\s+)?(?:function|const)\s+[A-Z]\w*', stripped
        ))
        has_props = bool(re.search(r'\bProps\b|\b\w+Props\b|\{\s*\w+\s*\}', stripped))
        if has_export_fn and has_props and not has_memo:
            v.append(Violation(
                category = 'PERF',
                rule     = 'Performance — Exported Component Not Wrapped in React.memo',
                message  = (
                    'This component receives props but is not wrapped in React.memo. '
                    'Without memoization, it re-renders every time the parent renders, '
                    'even when its own props are unchanged. '
                    'Wrap reusable UI components in React.memo:\n'
                    '  export const UserCard = React.memo(function UserCard({ user }) {\n'
                    '    return <div>{user.name}</div>;\n'
                    '  });'
                ),
                ref  = REF['perf'],
            ))

    return v


# ─────────────────────────────────────────────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────────────────────────────────────────────

def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input    = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')

    if not file_path_str:
        return [], ''

    path = Path(file_path_str)

    if should_skip(path):
        return [], file_path_str

    # Read actual file from disk (reliable for both Write and Edit)
    src = ''
    try:
        if path.exists():
            src = path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        src = tool_input.get('content', '')

    if not src.strip():
        return [], file_path_str

    stripped = strip_strings_and_comments(src)

    all_violations: List[Violation] = []

    # Run each validator — test files get relaxed PERF checks
    all_violations += validate_hook_rules(src, stripped)
    all_violations += validate_prohibited_patterns(src, stripped, path)

    if not is_test_file(path):
        all_violations += validate_state_management(src, stripped, path)
        all_violations += validate_performance(src, stripped, path)

    return all_violations, file_path_str


def main() -> None:
    try:
        raw     = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, Exception):
        sys.exit(0)

    violations, file_path = run(payload)

    if not violations:
        sys.exit(0)

    # ── Format structured report for Claude ───────────────────────────────────
    width   = 72
    divider = '─' * width

    # Group by category for readability
    by_cat: dict = {}
    for viol in violations:
        by_cat.setdefault(viol.category, []).append(viol)

    cat_labels = {
        'HOOK':    '⚡ HOOK VIOLATIONS',
        'PATTERN': '🚫 PROHIBITED PATTERNS',
        'STATE':   '🗄  STATE MANAGEMENT',
        'PERF':    '🐢 PERFORMANCE',
    }

    lines = [
        '',
        f'⚠️  React Quality Check — {len(violations)} violation(s) in: {file_path}',
        divider,
        '',
    ]

    n = 1
    for cat in ('HOOK', 'PATTERN', 'STATE', 'PERF'):
        if cat not in by_cat:
            continue
        lines.append(f'  {cat_labels[cat]}')
        lines.append('')
        for viol in by_cat[cat]:
            loc = f'  line {viol.line}' if viol.line else ''
            lines += [
                f'  [{n}]  {viol.rule}{loc}',
                f'       Ref : {viol.ref}',
            ]
            for msg_line in viol.message.splitlines():
                lines.append(f'       {msg_line}')
            lines.append('')
            n += 1

    lines += [
        divider,
        'Action required: fix every violation above before this file is complete.',
        '',
    ]

    report = '\n'.join(lines)
    print(report)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
