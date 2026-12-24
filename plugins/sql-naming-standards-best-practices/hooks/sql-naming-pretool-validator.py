#!/usr/bin/env python3
"""
sql-naming-pretool-validator.py
Hook lifecycle : PreToolUse — Write | Edit | MultiEdit | Bash

Inspects the SQL Claude is ABOUT to write (Write content, Edit/MultiEdit new_string,
or a shell command such as sqlcmd/psql defining a procedure or function) and BLOCKS the
tool call when a stored procedure or function name breaks the SQL Naming Standards —
Stored Procedures and Functions (§2.1, §2.3, §2.4, §2.5, §3.1, §3.2, §3.3, §4.1, §4.2,
§4.3). Claude receives the reason on stderr and must resubmit with a compliant name.
Rule logic lives in sql_naming_rules.py.

Exit codes
  0  Allow the tool call (no violations, or out of scope)
  2  Block the tool call; stderr is returned to Claude as the reason
"""
import sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_naming_rules import (  # noqa: E402
    is_sql_path, incoming_texts, validate_sql_text, format_report, resulting_text, read_text,
)

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')


def run(payload: dict):
    tool_name = payload.get('tool_name', '')
    tool_input = payload.get('tool_input', {})

    if tool_name == 'Bash':
        target = 'shell command'
    else:
        file_path_str = tool_input.get('file_path') or tool_input.get('path', '')
        if not file_path_str:  # every file type is checked, not only .sql
            return [], ''
        target = file_path_str

    violations = []
    for text in incoming_texts(tool_name, tool_input):
        violations += validate_sql_text(text or '', shell=(tool_name == 'Bash'))

    # An edit may change only a name token (no CREATE in new_string), so also check the
    # whole file as it will be after the edit and keep only violations the edit introduces.
    if tool_name in ('Edit', 'MultiEdit'):
        after = resulting_text(tool_name, tool_input, Path(target))
        if after is not None:
            before = {(v.rule, v.message) for v in validate_sql_text(read_text(Path(target)))}
            seen = {(v.rule, v.message) for v in violations}
            violations += [v for v in validate_sql_text(after)
                           if (v.rule, v.message) not in before
                           and (v.rule, v.message) not in seen]
    return violations, target


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)
    violations, target = run(payload)
    if not violations:
        sys.exit(0)
    report = format_report('BLOCKED — SQL naming violation(s) in proposed change to', target,
                           violations,
                           'This operation was blocked before it ran. Fix the name(s) and retry.')
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
