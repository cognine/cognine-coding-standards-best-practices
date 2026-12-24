#!/usr/bin/env python3
"""
data-model-ddl-naming-validator.py
Hook lifecycle : PreToolUse — Write | Edit | MultiEdit

Blocks table, schema and column names in .sql DDL Claude is about to write or edit
against the Enterprise Data Modeling Naming Standards, covering:
  §5   Naming philosophy       — a name must communicate layer / type
  §6   Medallion layer naming  — br_<source>_<object>, slv_<domain>_<entity>, gld_<object>
  §7   Schema naming           — generic schemas (default, analytics, dbo, data) prohibited
  §8   Fact tables             — fact_<business_process>[_<grain>]
  §9   Dimensions              — dim_<entity>
  §10  Column naming rules     — lowercase, underscore separated, no special characters
  §15  Date and time           — _date / _timestamp / _datetime suffix by column type
  §16  Boolean fields          — is_<condition>_flag
  §17  Status & code fields    — <entity>_status_code / _status_desc / _type_code
  §20  Anti-patterns           — table1, temp_final, data, value, amt, dt, ...
  §26-§33 Asset type prefixes  — dq_, ref_, mdm_, dp_, int_, str_, evt_, cdc_, dlt_,
                                 stg_, feat_, train_, infer_, arc_, del_
  §36  Length policy           — max length ~60 characters

Exit codes
  0  All validations passed (or file is outside scope — skip silently)
  2  Violations found; the tool call is blocked and stderr is returned to Claude
"""
import sys, json, re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

SKIP_DIRS = {'node_modules', 'dist', 'build', 'bin', 'obj', '.git', 'coverage', '.cache'}

# §6, §8, §9, §26–§33 — approved table prefixes
TABLE_PREFIXES = (
    'br_', 'slv_', 'gld_', 'fact_', 'dim_',
    'dq_', 'ref_', 'mdm_', 'dp_', 'int_', 'str_', 'evt_', 'cdc_',
    'dlt_', 'stg_', 'feat_', 'train_', 'infer_', 'arc_', 'del_',
)
# §6 — patterns that need at least <prefix>_<a>_<b>
THREE_PART_PREFIXES = ('br_', 'slv_', 'gld_')
# §26–§33 — asset prefixes that also need two parts after the prefix
ASSET_SHAPES = {
    'dq_': ('dq_<kind>_<detail>', 'dq_rule_customer'),
    'dp_': ('dp_<entity>_<purpose>', 'dp_customer_churn'),
    'int_': ('int_<entity>_<purpose>', 'int_customer_billing'),
    'str_': ('str_<source>_<entity>', 'str_iot_meter_reading'),
    'train_': ('train_<model>_<version>', 'train_churn_v1'),
    'arc_': ('arc_<entity>_<year>', 'arc_customer_2023'),
}

# §7 — prohibited generic schema names
GENERIC_SCHEMAS = {'default', 'analytics', 'dbo', 'data'}

# §20 — prohibited anti-pattern names
ANTI_PATTERNS = {
    'table1', 'temp_final', 'data', 'value', 'new_table', 'amt', 'dt',
    'val', 'num', 'col1', 'analytics', 'default', 'output',
}
ANTI_PATTERN_RE = re.compile(r'^(table|col|column)\d+$')

# §18 — mandatory audit columns (exempt from the §15 type-suffix check)
AUDIT_COLUMNS = {'created_datetime', 'updated_datetime', 'load_datetime',
                 'created_by', 'updated_by'}

SCHEMA_LAYER_RE = re.compile(r'^(?:br|slv|gld)_[a-z0-9]+(?:_[a-z0-9]+)*$')  # §7 <layer>_<domain>
# Common SQL data types, used to spot a column name that contains a space
KNOWN_TYPES = {
    'bigint', 'int', 'integer', 'smallint', 'tinyint', 'decimal', 'numeric', 'float', 'double',
    'real', 'money', 'bit', 'boolean', 'bool', 'char', 'varchar', 'nchar', 'nvarchar', 'string',
    'text', 'binary', 'varbinary', 'date', 'time', 'datetime', 'datetime2', 'smalldatetime',
    'timestamp', 'timestamp_ntz', 'timestamp_ltz', 'uniqueidentifier', 'uuid', 'json', 'xml',
    'array', 'map', 'struct', 'long', 'number', 'serial', 'bigserial', 'smallserial',
    'character', 'nvarchar2', 'varchar2', 'clob', 'nclob', 'blob', 'bytea', 'bytes', 'raw',
    'image', 'ntext', 'tinytext', 'mediumtext', 'longtext', 'tinyblob', 'mediumblob',
    'longblob', 'mediumint', 'smallmoney', 'jsonb', 'variant', 'object', 'interval', 'year',
    'enum', 'set', 'geography', 'geometry', 'inet', 'cidr', 'macaddr', 'oid', 'datetimeoffset',
    'timestamptz', 'timetz', 'int2', 'int4', 'int8', 'int64', 'float4', 'float8', 'float64',
    'bignumeric', 'sql_variant', 'hierarchyid', 'rowversion', 'void',
}
# §17 — <entity>_status_code / <entity>_status_desc / <entity>_type_code
STATUS_TYPE_RE = re.compile(r'^[a-z0-9]+(?:_[a-z0-9]+)*_(?:status_code|status_desc|type_code)$')
SNAKE_RE = re.compile(r'^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$')
MAX_LENGTH = 60  # §36 — "Max length ~60 characters"

CREATE_TABLE_RE = re.compile(
    r'\bCREATE\s+(?:OR\s+(?:REPLACE|REFRESH)\s+)?'
    r'(?:(?:GLOBAL\s+|LOCAL\s+)?(?:TEMPORARY|TEMP|EXTERNAL|UNLOGGED|TRANSIENT|STREAMING|LIVE)\s+)?'
    r'(?:TABLE|MATERIALIZED\s+VIEW)\s+(?:IF\s+NOT\s+EXISTS\s+)?'
    r'((?:`[^`]+`|\[[^\]]+\]|"[^"]+"|[\w$#@]+)(?:\s*\.\s*(?:`[^`]+`|\[[^\]]+\]|"[^"]+"|[\w$#@]+))*)',
    re.IGNORECASE)
CREATE_SCHEMA_RE = re.compile(
    r'\bCREATE\s+(?:SCHEMA|DATABASE)\s+(?:IF\s+NOT\s+EXISTS\s+)?'
    r'(`[^`]+`|\[[^\]]+\]|"[^"]+"|[\w$]+)',
    re.IGNORECASE)

# ALTER TABLE ... ADD COLUMN / RENAME COLUMN ... TO / RENAME TO (checks the NEW names only)
_IDENT = r'(?:`[^`]+`|\[[^\]]+\]|"[^"]+"|[\w$#@]+)'
_ALTER_HEAD = r'\bALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?' + _IDENT + r'(?:\s*\.\s*' + _IDENT + r')*\s+'
ALTER_ADD_RE = re.compile(
    _ALTER_HEAD + r'ADD\s+(?:COLUMNS?\s+)?(?:IF\s+NOT\s+EXISTS\s+)?', re.IGNORECASE)
ALTER_RENAME_COLUMN_RE = re.compile(
    _ALTER_HEAD + r'RENAME\s+COLUMN\s+' + _IDENT + r'\s+TO\s+(' + _IDENT + r')', re.IGNORECASE)
ALTER_RENAME_TO_RE = re.compile(
    _ALTER_HEAD + r'RENAME\s+TO\s+(' + _IDENT + r'(?:\s*\.\s*' + _IDENT + r')*)', re.IGNORECASE)

CONSTRAINT_STARTS = ('constraint', 'primary', 'foreign', 'unique', 'check', 'index', 'key', 'partition')

BOOLEAN_TYPES = {'bit', 'boolean', 'bool'}
DATE_TYPES = {'date'}
TIMESTAMP_TYPES = {'timestamp', 'timestamp_ntz', 'timestamp_ltz'}
DATETIME_TYPES = {'datetime', 'datetime2', 'smalldatetime'}


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def should_skip(path: Path) -> bool:
    if path.suffix.lower() != '.sql':
        return True
    return any(part in SKIP_DIRS for part in path.parts)


def strip_comments(sql: str) -> str:
    def blank(m):
        return re.sub(r'[^\n]', ' ', m.group(0))
    sql = re.sub(r'/\*.*?\*/', blank, sql, flags=re.DOTALL)
    return re.sub(r'--[^\n]*', blank, sql)


def unquote(ident: str) -> str:
    ident = ident.strip()
    if len(ident) >= 2 and ident[0] in '`["' and ident[-1] in '`]"':
        return ident[1:-1]
    return ident


def split_qualified(raw: str) -> List[str]:
    return [unquote(p) for p in re.findall(r'`[^`]+`|\[[^\]]+\]|"[^"]+"|[^.\s]+', raw)]


def top_level_body(sql: str, open_idx: int) -> str:
    depth = 0
    for i in range(open_idx, len(sql)):
        if sql[i] == '(':
            depth += 1
        elif sql[i] == ')':
            depth -= 1
            if depth == 0:
                return sql[open_idx + 1:i]
    return sql[open_idx + 1:]


def split_columns(body: str) -> List[str]:
    parts, depth, cur = [], 0, []
    for ch in body:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(''.join(cur)); cur = []
        else:
            cur.append(ch)
    if ''.join(cur).strip():
        parts.append(''.join(cur))
    return parts


def validate_table(name: str) -> List[Violation]:
    out: List[Violation] = []
    if name.startswith(('#', '@')):
        return out  # temp tables / table variables are out of scope
    if not SNAKE_RE.match(name):
        out.append(Violation(
            'Table name is not lowercase snake_case',
            f"'{name}' — use lowercase letters, digits and single underscores only.",
            'Standards §5 / §6'))
        return out
    if name in ANTI_PATTERNS or ANTI_PATTERN_RE.match(name):
        out.append(Violation(
            'Prohibited anti-pattern table name',
            f"'{name}' is a prohibited name — names without clear meaning are non-compliant.",
            'Standards §20'))
        return out
    prefix = next((p for p in TABLE_PREFIXES if name.startswith(p)), None)
    if prefix is None:
        out.append(Violation(
            'Table name does not declare its layer / type',
            f"'{name}' — start with a standard prefix: br_/slv_/gld_ (layer), fact_/dim_, "
            "or an approved asset prefix (dq_, ref_, mdm_, dp_, int_, str_, evt_, cdc_, "
            "dlt_, stg_, feat_, train_, infer_, arc_, del_).",
            'Standards §5 / §6 / §8 / §9'))
        return out
    segments = name.split('_')
    if prefix in THREE_PART_PREFIXES and len(segments) < 3:
        shape, example = {
            'br_': ('br_<source>_<object>', 'br_api_customer'),
            'slv_': ('slv_<domain>_<entity>', 'slv_customer_profile'),
            'gld_': ('gld_<subject>_<qualifier>', 'gld_customer_summary'),        }[prefix]
        out.append(Violation(
            f'{prefix}* table does not follow its layer pattern',
            f"'{name}' — expected {shape} (e.g. {example}).",
            'Standards §6'))
    elif len(segments) < 2 or not segments[1]:
        out.append(Violation(
            'Table name has no business entity after the prefix',
            f"'{name}' — add the object / entity / business process after '{prefix}'.",
            'Standards §6 / §8 / §9'))
    if prefix in ASSET_SHAPES and len(segments) < 3:
        shape, example = ASSET_SHAPES[prefix]
        out.append(Violation(
            f'{prefix}* table does not follow its asset pattern',
            f"'{name}' — expected {shape} (e.g. {example}).",
            'Standards §26–§33'))
    if len(name) > MAX_LENGTH:
        out.append(Violation(
            'Table name is too long',
            f"'{name}' is {len(name)} characters — keep names to about {MAX_LENGTH}.",
            'Standards §36'))
    return out


def validate_column(name: str, col_type: str) -> List[Violation]:
    out: List[Violation] = []
    if not SNAKE_RE.match(name):
        out.append(Violation(
            'Column name is not lowercase snake_case',
            f"'{name}' — columns must be lowercase, underscore separated, with no special characters.",
            'Standards §10'))
        return out
    if name in ANTI_PATTERNS or ANTI_PATTERN_RE.match(name):
        out.append(Violation(
            'Prohibited anti-pattern column name',
            f"'{name}' is a prohibited name — use a business-meaningful name "
            "(e.g. payment_amount, transaction_date).",
            'Standards §20'))
        return out
    if len(name) > MAX_LENGTH:
        out.append(Violation(
            'Column name is too long',
            f"'{name}' is {len(name)} characters — keep names to about {MAX_LENGTH}.",
            'Standards §36'))

    t = col_type.lower()
    if t in BOOLEAN_TYPES and not re.match(r'^is_[a-z0-9]+(?:_[a-z0-9]+)*_flag$', name):
        out.append(Violation(
            'Boolean column does not follow is_<condition>_flag',
            f"'{name}' ({col_type}) — e.g. is_active_flag, is_deleted_flag.",
            'Standards §16'))
    elif name.startswith('is_') and not name.endswith('_flag'):
        out.append(Violation(
            'Boolean-style column does not end in _flag',
            f"'{name}' — use is_<condition>_flag (e.g. is_active_flag).",
            'Standards §16'))

    if name not in AUDIT_COLUMNS:
        expected = None
        if t in DATE_TYPES:
            expected = '_date'
        elif t in TIMESTAMP_TYPES:
            expected = '_timestamp'
        elif t in DATETIME_TYPES:
            expected = '_datetime'
        if expected and not name.endswith(expected):
            out.append(Violation(
                f'{col_type.upper()} column does not end in {expected}',
                f"'{name}' — date → <event>_date, timestamp → <event>_timestamp, "
                "datetime → <event>_datetime (e.g. service_date, load_timestamp).",
                'Standards §15'))

    last_words = name.split('_')[-2:]
    if ('status' in last_words or 'type' in last_words) and not STATUS_TYPE_RE.match(name):
        out.append(Violation(
            'Status / type column does not follow its approved form',
            f"'{name}' — use <entity>_status_code, <entity>_status_desc or "
            "<entity>_type_code, e.g. customer_status_code, transaction_type_code.",
            'Standards §17'))
    return out


def validate_column_shape(col_def: str, raw_name: str, second_token: str) -> List[Violation]:
    """Flag an unquoted column name that contains spaces, e.g. 'customer id BIGINT'."""
    if raw_name[0] in '`["' or second_token.lower() in KNOWN_TYPES:
        return []
    later = re.findall(r'[A-Za-z_0-9]+', col_def[len(raw_name):])[1:]
    if any(tok.lower() in KNOWN_TYPES for tok in later):
        return [Violation(
            'Column name contains a space',
            f"'{raw_name} {second_token}' — column names must be a single lowercase "
            "snake_case word group; use underscores (e.g. customer_id).",
            'Standards §10')]
    return [Violation(
        'Column has no recognised data type',
        f"'{raw_name} {second_token}' — expected '<column_name> <data_type>'. If the name "
        "has two words, join them with an underscore (e.g. customer_id BIGINT).",
        'Standards §10')]


def validate_schema(name: str) -> List[Violation]:
    if name.lower() in GENERIC_SCHEMAS:
        return [Violation(
            'Generic schema name is prohibited',
            f"'{name}' — use <layer>_<domain> (e.g. br_sales, slv_finance, gld_customer). "
            "default, analytics, dbo and data are not allowed.",
            'Standards §7')]
    if not SCHEMA_LAYER_RE.match(name):
        return [Violation(
            'Schema name does not follow <layer>_<domain>',
            f"'{name}' — start with br_/slv_/gld_ followed by the domain "
            "(e.g. br_sales, slv_finance, gld_customer).",
            'Standards §7')]
    return []


def incoming_content(tool_name: str, tool_input: dict) -> str:
    """Text the tool call is ABOUT to write (PreToolUse: nothing is on disk yet)."""
    if tool_name == 'Write':
        return tool_input.get('content', '') or ''
    if tool_name == 'Edit':
        return tool_input.get('new_string', '') or ''
    if tool_name == 'MultiEdit':
        return ' '.join((e.get('new_string', '') or '') for e in tool_input.get('edits', []))
    return ''


def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')
    if not file_path_str:
        return [], ''
    path = Path(file_path_str)
    if should_skip(path):
        return [], file_path_str
    content = incoming_content(payload.get('tool_name', ''), tool_input)
    sql = strip_comments(content)

    violations: List[Violation] = []

    for m in CREATE_SCHEMA_RE.finditer(sql):
        violations += validate_schema(unquote(m.group(1)))

    for m in CREATE_TABLE_RE.finditer(sql):
        parts = split_qualified(m.group(1))
        if not parts:
            continue
        table = parts[-1]
        if len(parts) >= 2:
            violations += validate_schema(parts[-2])
        violations += validate_table(table)

        rest = sql[m.end():]
        stripped = rest.lstrip()
        if not stripped.startswith('('):
            continue
        open_idx = m.end() + (len(rest) - len(stripped))
        for col_def in split_columns(top_level_body(sql, open_idx)):
            col_def = col_def.strip()
            if not col_def or col_def.lower().startswith(CONSTRAINT_STARTS):
                continue
            tokens = re.match(r'(`[^`]+`|\[[^\]]+\]|"[^"]+"|[^\s]+)\s+([A-Za-z_0-9]+)', col_def)
            if not tokens:
                continue
            violations += validate_column_shape(col_def, tokens.group(1), tokens.group(2))
            violations += validate_column(unquote(tokens.group(1)), tokens.group(2))

    for m in ALTER_ADD_RE.finditer(sql):
        rest = sql[m.end():]
        if rest.lstrip().startswith('('):
            open_idx = m.end() + (len(rest) - len(rest.lstrip()))
            col_defs = split_columns(top_level_body(sql, open_idx))
        else:
            col_defs = [rest.split(';', 1)[0]]
        for col_def in col_defs:
            col_def = col_def.strip()
            if not col_def or col_def.lower().startswith(CONSTRAINT_STARTS):
                continue
            tokens = re.match(r'(`[^`]+`|\[[^\]]+\]|"[^"]+"|[^\s]+)\s+([A-Za-z_0-9]+)', col_def)
            if not tokens:
                continue
            violations += validate_column_shape(col_def, tokens.group(1), tokens.group(2))
            violations += validate_column(unquote(tokens.group(1)), tokens.group(2))

    for m in ALTER_RENAME_COLUMN_RE.finditer(sql):
        violations += validate_column(unquote(m.group(1)), '')

    for m in ALTER_RENAME_TO_RE.finditer(sql):
        parts = split_qualified(m.group(1))
        if parts:
            if len(parts) >= 2:
                violations += validate_schema(parts[-2])
            violations += validate_table(parts[-1])
    return violations, file_path_str


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)
    violations, file_path = run(payload)
    if not violations:
        sys.exit(0)
    lines = ['', f'BLOCKED — data-model naming violation(s) in proposed change to: {file_path}', '-' * 70, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}] {v.rule}', f'      Ref: {v.ref}', f'      {v.message}', '']
    lines += ['This operation was blocked before it ran. Fix the name(s) and retry.', '']
    report = '\n'.join(lines)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
