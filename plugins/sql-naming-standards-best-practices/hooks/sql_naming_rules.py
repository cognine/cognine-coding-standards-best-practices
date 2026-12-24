"""
sql_naming_rules.py
Shared rule engine for the PreToolUse SQL naming hook.

Implements the SQL Naming Standards — Stored Procedures and Functions:
  §2.1  PascalCase naming style        — every name segment starts upper-case
  §2.3  Business-aligned names         — a bare 'Data' entity is not meaningful
  §2.4  Generic / temporary names      — TestSP, TempFunction, Proc1, sp1 ...
  §2.5  Spaces / special characters    — only letters, digits and '_' allowed
  §3.1  Stored procedure format        — <prefix>_<Action>_<BusinessEntity>
  §3.2  Standardized action keywords   — Get, GetAll, Insert, Update, ...
  §3.3  Stored procedure prefixes      — usp, etl, val, rpt
  §4.1  Scalar function format         — ufn_<Action><Entity>
  §4.2  Table-valued function format   — tvf_<Action><Entity>
  §4.3  Function naming rules          — no implementation details, no generic names

Rules that need judgment (§2.2 abbreviations, §2.6 singular/plural, action vs.
behavior, business alignment beyond a bare 'Data') are intentionally not enforced here.
"""
import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional, Tuple

SKIP_DIRS = set()  # no folder is exempt: SQL in every folder is checked

# §3.2 — standardized action keywords.
# 'Check' is not in the §3.2 table but is used by the §3.3 example val_Check_NullCustomer,
# so it is tolerated rather than flagged.
SP_ACTIONS = {
    'Get', 'GetAll', 'Insert', 'Update', 'Delete', 'Load',
    'Merge', 'Validate', 'Process', 'Refresh', 'Check',
}
# §3.3 — stored procedure prefixes
SP_PREFIXES = {'usp', 'etl', 'val', 'rpt'}

# §2.4 / §4.3 Rule 3 — generic or temporary name fragments
# TEMP CHANGE (testing): only scratch-style names match, so real words such as
# Temperature / Template / Testimonial are no longer flagged.
# ORIGINAL: r'^(sp\d*|proc\d*|test\w*|temp\w*|tmp\w*|new\w*proc\w*)$'
GENERIC_RE = re.compile(
    r'^(sp\d*|proc\d*|(test|temp|tmp)(sp|proc|procedure|func|function)?\d*|new\w*proc\w*)$',
    re.IGNORECASE)
GENERIC_ENTITIES = {'data', 'test', 'temp', 'tmp', 'function', 'proc', 'procedure', 'sp'}

# TEMP CHANGE (testing) — §2.2 unapproved abbreviations: whole PascalCase words only,
# mapped to the word that must be spelled out. Edit this table to approve/ban words.
UNAPPROVED_ABBREVIATIONS = {
    'cust': 'Customer', 'cstmr': 'Customer', 'custmr': 'Customer',
    'ord': 'Order', 'ordr': 'Order', 'qty': 'Quantity', 'addr': 'Address',
    'amt': 'Amount', 'acct': 'Account', 'acc': 'Account', 'emp': 'Employee',
    'empl': 'Employee', 'dept': 'Department', 'mgr': 'Manager', 'txn': 'Transaction',
    'inv': 'Invoice', 'prod': 'Product', 'prd': 'Product', 'pymt': 'Payment',
    'pmt': 'Payment', 'desc': 'Description', 'descr': 'Description', 'num': 'Number',
    'nbr': 'Number', 'usr': 'User', 'org': 'Organization', 'sup': 'Supplier',
    'supp': 'Supplier', 'vend': 'Vendor', 'tel': 'Telephone', 'dt': 'Date',
    'tm': 'Time', 'cnt': 'Count', 'tot': 'Total', 'bal': 'Balance', 'cfg': 'Configuration',
    'prm': 'Parameter', 'param': 'Parameter', 'msg': 'Message', 'svc': 'Service',
    'srv': 'Service', 'perm': 'Permission', 'avg': 'Average', 'curr': 'Current',
    'hist': 'History', 'notif': 'Notification', 'env': 'Environment', 'yr': 'Year',
    'mnth': 'Month', 'wk': 'Week', 'cat': 'Category', 'reg': 'Region', 'sku': 'StockKeepingUnit',
}
# TEMP CHANGE (testing) — §2.3 names that are not business-aligned when they are the
# WHOLE entity (e.g. usp_Get_Info). A real entity such as AssetData is still allowed.
VAGUE_ENTITIES = {
    'info', 'information', 'details', 'detail', 'misc', 'miscellaneous', 'stuff',
    'thing', 'things', 'object', 'objects', 'record', 'records', 'value', 'values',
    'result', 'results', 'item', 'items', 'general', 'common', 'other', 'all', 'main',
    'sample', 'demo', 'dummy', 'foo', 'bar', 'abc', 'xyz', 'new', 'old', 'my',
}

# §4.3 Rule 2 — implementation details (version suffix, "Using<Technique>")
IMPL_DETAIL_RE = re.compile(r'(V\d+$|Using[A-Z]|^[A-Z][a-z]+Logic$|(?:Cursor|Loop|Recursive)$)')

# §4.1 / §4.2 — function names must be <Action><Entity>: any action word followed by
# an entity word, i.e. at least two PascalCase words (a single word like Banana fails).
FUNCTION_ACTION_RE = re.compile(r'^[A-Z][a-z0-9]*[A-Z]')

_IDENT = r'(?:\[[^\]]+\]|[\w]+)'
_OBJECT = rf'({_IDENT}(?:\s*\.\s*{_IDENT})?)'
CREATE_RE = re.compile(
    rf'\bCREATE\s+(?:OR\s+ALTER\s+)?(PROC(?:EDURE)?|FUNCTION)\s+{_OBJECT}', re.IGNORECASE)
ALTER_RE = re.compile(
    rf'\bALTER\s+(PROC(?:EDURE)?|FUNCTION)\s+{_OBJECT}', re.IGNORECASE)


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def is_sql_path(path: Path) -> bool:
    """Return True for a '.sql' file outside the skipped build/vendor directories.

    Request: a filesystem Path. Response: bool. No errors are raised.
    """
    if path.suffix.lower() != '.sql':
        return False
    return not any(part in SKIP_DIRS for part in path.parts)


def strip_comments(sql: str) -> str:
    """Blank out comments (keeping offsets stable) so commented-out DDL is ignored."""
    def blank(m):
        return re.sub(r'[^\n]', ' ', m.group(0))
    sql = re.sub(r'/\*.*?\*/', blank, sql, flags=re.DOTALL)
    return re.sub(r'--[^\n]*', blank, sql)


def split_object_name(raw: str) -> str:
    """Return the object name without schema qualifier or brackets."""
    last = [p.strip() for p in raw.split('.')][-1]
    if last.startswith('[') and last.endswith(']'):
        return last[1:-1]
    return last


def validate_common(name: str, kind: str) -> List[Violation]:
    """Check the rules shared by every object name (§2.5 spaces/special characters).

    Request: the bare object name and a label such as 'Stored procedure'.
    Response: a list of Violation, empty when the name is valid. No errors are raised.
    """
    out: List[Violation] = []
    if re.search(r'[^A-Za-z0-9_]', name):
        out.append(Violation(
            f'{kind} name contains spaces or special characters',
            f"'{name}' — use only letters, digits and '_' (no spaces, hyphens or symbols).",
            'Standards §2.5'))
    return out


def check_vocabulary(name: str, words: str, kind: str) -> List[Violation]:
    """TEMP CHANGE (testing): flag §2.2 abbreviations and §2.3 vague whole-entity names."""
    out: List[Violation] = []
    tokens = re.findall(r'[A-Z][a-z0-9]*|[A-Z]+(?![a-z])|[a-z0-9]+', words)
    abbr = [(t, UNAPPROVED_ABBREVIATIONS[t.lower()])
            for t in tokens if t.lower() in UNAPPROVED_ABBREVIATIONS]
    if abbr:
        fixes = ', '.join(f"'{a}' -> '{full}'" for a, full in abbr)
        out.append(Violation(
            f'{kind} name uses an unapproved abbreviation',
            f"'{name}' — spell the word out: {fixes}.",
            'Standards §2.2'))
    if words.lower() in VAGUE_ENTITIES:
        out.append(Violation(
            f'{kind} name is not business-aligned',
            f"'{name}' — '{words}' does not name a business entity; use the real one "
            "(e.g. usp_Get_AssetDetails).",
            'Standards §2.3'))
    return out


def validate_procedure(name: str) -> List[Violation]:
    """Validate a stored procedure name against §2 and §3 (<prefix>_<Action>_<Entity>).

    Request: the bare procedure name. Response: a list of Violation, empty when the
    name complies. Returns early on an invalid identifier, prefix or structure; no
    errors are raised.
    """
    out = validate_common(name, 'Stored procedure')
    if out:
        return out  # structure checks are meaningless on an invalid identifier

    segments = name.split('_')
    prefix = segments[0]

    if prefix not in SP_PREFIXES:
        out.append(Violation(
            'Stored procedure prefix not approved',
            f"'{name}' — prefix '{prefix}' is not one of usp (user), etl (ETL), "
            "val (validation), rpt (reporting).",
            'Standards §3.3'))
        return out

    if len(segments) < 3 or any(s == '' for s in segments):
        out.append(Violation(
            'Stored procedure does not follow <prefix>_<Action>_<BusinessEntity>',
            f"'{name}' — expected e.g. '{prefix}_Get_Customer' with the action and the "
            "business entity separated by underscores.",
            'Standards §3.1'))
        return out

    action, entity = segments[1], ''.join(segments[2:])

    if action not in SP_ACTIONS:
        out.append(Violation(
            'Stored procedure action keyword not standardized',
            f"'{name}' — action '{action}' is not one of Get, GetAll, Insert, Update, "
            "Delete, Load, Merge, Validate, Process, Refresh.",
            'Standards §3.2'))

    if GENERIC_RE.match(action) or GENERIC_RE.match(entity) or entity.lower() in GENERIC_ENTITIES:
        out.append(Violation(
            'Generic or temporary stored procedure name',
            f"'{name}' — avoid names such as TestSP, Proc1 or a bare 'Data'; "
            "name the real business entity (e.g. usp_Get_AssetDetails).",
            'Standards §2.3 / §2.4'))

    out.extend(check_vocabulary(name, entity, 'Stored procedure'))

    bad = [s for s in segments[1:] if not s[:1].isupper()]
    if bad:
        out.append(Violation(
            'Stored procedure name segments are not PascalCase',
            f"'{name}' — segment(s) {bad} must start with an upper-case letter "
            "(usp_Get_Customer, not usp_get_customer).",
            'Standards §2.1'))
    return out


def validate_function(name: str, is_table_valued: bool) -> List[Violation]:
    """Validate a function name against §2 and §4 (ufn_/tvf_<Action><Entity>).

    Request: the bare function name and whether it returns a table. Response: a list
    of Violation, empty when the name complies. Returns early on an invalid
    identifier, prefix or structure; no errors are raised.
    """
    kind = 'Table-valued function' if is_table_valued else 'Scalar function'
    out = validate_common(name, kind)
    if out:
        return out

    expected = 'tvf' if is_table_valued else 'ufn'
    ref = 'Standards §4.2' if is_table_valued else 'Standards §4.1'
    prefix, _, rest = name.partition('_')

    if prefix != expected:
        out.append(Violation(
            f'{kind} prefix incorrect',
            f"'{name}' — {kind.lower()}s must be named {expected}_<Action><Entity> "
            f"(e.g. {expected}_{'GetActiveCustomers' if is_table_valued else 'CalculateTax'}).",
            ref))
        return out

    if not rest or '_' in rest or not rest[0].isupper():
        out.append(Violation(
            f'{kind} does not follow {expected}_<Action><Entity>',
            f"'{name}' — after '{expected}_' use a single PascalCase token with no "
            "further underscores (e.g. ufn_CalculateTax).",
            f'{ref} / §2.1'))
        return out

    if rest.lower() in GENERIC_ENTITIES or GENERIC_RE.match(rest):
        out.append(Violation(
            'Generic function name',
            f"'{name}' — names such as ufn_Data or ufn_Test do not describe the output.",
            'Standards §4.3 Rule 1 / Rule 3'))
    elif not FUNCTION_ACTION_RE.match(rest):
        out.append(Violation(
            f'{kind} name has no action verb',
            f"'{name}' — after '{expected}_' use an action verb followed by the entity "
            f"(e.g. {expected}_CalculateTax).",
            f'{ref}'))

    out.extend(check_vocabulary(name, rest, kind))

    if IMPL_DETAIL_RE.search(rest):
        out.append(Violation(
            'Function name exposes implementation details',
            f"'{name}' — drop version/technique words (e.g. ufn_CalculateTax, "
            "not ufn_CalculateTaxUsingLogicV2).",
            'Standards §4.3 Rule 2'))
    return out


def _is_table_valued(sql: str, start: int) -> bool:
    """Look at the RETURNS clause that follows the function header."""
    m = re.search(r'\bRETURNS\s+(@\w+\s+TABLE|TABLE)\b', sql[start:], re.IGNORECASE)
    if not m:
        return False
    nxt = re.search(r'\b(CREATE|ALTER)\s+(OR\s+ALTER\s+)?(PROC|FUNCTION)', sql[start:], re.IGNORECASE)
    return not nxt or m.start() < nxt.start()


# Shell commands that only talk ABOUT SQL (commit messages, searches) are not DDL.
SHELL_SKIP_RE = re.compile(r'^\s*(?:git|grep|egrep|fgrep|rg|ag|findstr|man|help)\b', re.IGNORECASE)
# In a shell command the object name must be followed by something DDL-like, so prose
# such as "create procedure naming standards" is not mistaken for a definition.
SHELL_CONTINUATION_RE = re.compile(r'\s*(?:\(|@|;|$|["\'\\]|\r?\n|(?:AS|WITH|BEGIN|RETURNS)\b)', re.IGNORECASE)


def validate_sql_text(text: str, shell: bool = False) -> List[Violation]:
    """Validate every procedure/function definition found in a block of SQL text.

    With shell=True the text is a shell command: commands that merely search or
    describe SQL are skipped and only DDL-shaped matches are checked.
    """
    if shell and SHELL_SKIP_RE.match(text):
        return []
    sql = strip_comments(text)
    violations: List[Violation] = []
    seen = set()
    for regex in (CREATE_RE, ALTER_RE):
        for m in regex.finditer(sql):
            if shell and not SHELL_CONTINUATION_RE.match(sql, m.end()):
                continue
            obj_type = m.group(1).upper()
            name = split_object_name(m.group(2))
            key = (obj_type[:4], name.lower())
            if key in seen:
                continue
            seen.add(key)
            if obj_type.startswith('PROC'):
                violations += validate_procedure(name)
            else:
                violations += validate_function(name, _is_table_valued(sql, m.end()))
    return violations


def read_text(path: Path, fallback: str = '') -> str:
    """Read a file as UTF-8, falling back to UTF-16 when the bytes do not decode.

    Request: a Path and a fallback string. Response: the file text, or the fallback
    when the file does not exist. Undecodable UTF-16 bytes are replaced, not raised.
    """
    try:
        return path.read_text(encoding='utf-8') if path.exists() else fallback
    except UnicodeDecodeError:
        return path.read_text(encoding='utf-16', errors='replace')


def incoming_texts(tool_name: str, tool_input: dict) -> List[str]:
    """SQL text a tool call is ABOUT to write (used by the PreToolUse hook)."""
    if tool_name == 'Write':
        return [tool_input.get('content', '')]
    if tool_name == 'Edit':
        return [tool_input.get('new_string', '')]
    if tool_name == 'MultiEdit':
        return [e.get('new_string', '') for e in tool_input.get('edits', [])]
    if tool_name == 'Bash':
        return [tool_input.get('command', '')]
    return []


def resulting_text(tool_name: str, tool_input: dict, path: Path) -> Optional[str]:
    """File text after an Edit/MultiEdit is applied, so edits that touch only a name are seen.

    Request: the tool name, its input and the target Path. Response: the edited text, or
    None when it cannot be worked out (missing file, or an old_string that is not found,
    in which case the edit fails on its own). No errors are raised.
    """
    if not path.exists():
        return None
    text = read_text(path)
    edits = [tool_input] if tool_name == 'Edit' else (tool_input.get('edits') or [])
    for e in edits:
        old, new = e.get('old_string', ''), e.get('new_string', '')
        if not old or old not in text:
            return None
        text = text.replace(old, new) if e.get('replace_all') else text.replace(old, new, 1)
    return text


def format_report(title: str, target: str, violations: List[Violation], footer: str = '') -> str:
    """Render violations as the numbered text block shown in a hook message.

    Request: a title, the target file, the violations and an optional footer.
    Response: the formatted report string. No errors are raised.
    """
    lines = ['', f'{title}: {target}', '-' * 70, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}] {v.rule}', f'      Ref: {v.ref}', f'      {v.message}', '']
    if footer:
        lines += [footer, '']
    return '\n'.join(lines)
