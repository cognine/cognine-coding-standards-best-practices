# sql-naming-standards-best-practices

> Claude Code Plugin — SQL Naming Standards: Stored Procedures and Functions
> Version 1.0.0

A Claude Code plugin that enforces the **SQL Naming Standards (Stored Procedures and
Functions)** document through a continuously-active PreToolUse hook and an on-demand
audit command. All 6 components are derived from the official standards document and
organised into a single installable Claude Code plugin, distributed via the Cognine
plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 3 skills, 1 hook (PreToolUse blocker),
  1 slash command, generated from
  `Coding Standards - Sql Naming Standards  Stored Procedures And Functions.docx` by
  the `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 3 | sql-general-naming-principles, sql-stored-procedure-naming, sql-function-naming |
| 🔗 Hooks | 1 | sql-naming-pretool-validator (PreToolUse) |
| ⚡ Commands | 1 | sql-naming-audit-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| sql-general-naming-principles | §2 (2.1–2.6) |
| sql-stored-procedure-naming | §3 (3.1–3.4) |
| sql-function-naming | §4 (4.1–4.3) |
| sql-naming-pretool-validator.py | §2.1, §2.3, §2.4, §2.5, §3.1, §3.2, §3.3, §4.1, §4.2, §4.3 |
| sql-naming-audit-command | §2, §3, §4 |

Rules that need judgment (§2.2 abbreviations, §2.6 singular/plural, action-vs-behavior,
business alignment) are covered by the skills and the audit command, not by the hook.

---

## Plugin directory structure

```
sql-naming-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                        ← Plugin manifest
├── README.md                              ← This file
│
├── skills/                                ← 3 skill files (Claude consults these automatically)
│   ├── sql-general-naming-principles/SKILL.md
│   ├── sql-stored-procedure-naming/SKILL.md
│   └── sql-function-naming/SKILL.md
│
├── hooks/                                 ← PreToolUse hook (Python 3.8+)
│   ├── hooks.json
│   ├── sql-naming-pretool-validator.py    ← blocks bad names BEFORE they are written/run
│   └── sql_naming_rules.py                ← shared rule engine (§2–§4)
│
└── commands/                              ← 1 slash command definition
    └── sql-naming-audit-command.md
```

---

## Installation

This plugin is distributed through the **Cognine plugin marketplace**
(`cognine-plugin-marketplace`, defined in `.claude-plugin/marketplace.json` at
the repo root). Requires Python 3.8+ on PATH for the hook script.

**1. Add the marketplace** (once per machine):
```bash
/plugin marketplace add C:\path\to\cognine-coe-coding-standards
```

**2. Install the plugin:**
```bash
/plugin install sql-naming-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To update, pull the latest changes into the marketplace repo and reinstall; to
remove, `/plugin uninstall sql-naming-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically

| Hook | Lifecycle | Triggers on | Effect |
|---|---|---|---|
| sql-naming-pretool-validator | PreToolUse (`Write\|Edit\|MultiEdit\|Bash`) | `.sql` files, and shell commands containing `CREATE/ALTER PROCEDURE/FUNCTION` | **Blocks** the tool call (exit 2) and tells Claude which name to fix; nothing is written or executed |

The hook runs the following checks:

| Hook | Triggers on | Checks |
|---|---|---|
| both | `.sql` and shell SQL | Approved prefixes usp/etl/val/rpt (§3.3), `<prefix>_<Action>_<BusinessEntity>` format (§3.1), standardized action keywords (§3.2), `ufn_`/`tvf_` prefix by return type and `<Action><Entity>` format (§4.1, §4.2), no implementation details or generic function names (§4.3), PascalCase (§2.1), no generic/temporary names (§2.3, §2.4), no spaces/special characters (§2.5) |

Notes on the hook's interpretation of the document:
- `Check` is tolerated as a procedure action because the §3.3 example
  `val_Check_NullCustomer` uses it, even though §3.2 does not list it.
- Where §2 examples show `usp_GetCustomer` but §3.1 and all §3.4 examples show
  `usp_Get_Customer`, the procedure-specific §3.1 format is enforced.

### Slash commands — invoke on demand

```bash
# Full naming audit (procedures + functions)
/sql-naming-standards-best-practices:sql-naming-audit-command

# Scoped audits
/sql-naming-standards-best-practices:sql-naming-audit-command General
/sql-naming-standards-best-practices:sql-naming-audit-command StoredProcedures
/sql-naming-standards-best-practices:sql-naming-audit-command Functions
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm the `.md` file is flat under `commands/` (not in a subfolder) and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/sql-naming-pretool-validator.py` and check stderr |
| No violations reported for a `.sql` file | The hook only inspects `CREATE`/`ALTER PROCEDURE` and `CREATE`/`ALTER FUNCTION` statements outside comments |
| Skills not being used | Skills are only loaded when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills (Claude reads automatically when relevant)

| Skill | Trigger conditions |
|---|---|
| sql-general-naming-principles | PascalCase, abbreviations, meaningful names, generic/temporary names, special characters, singular vs. plural |
| sql-stored-procedure-naming | usp/etl/val/rpt prefixes, `<Action>_<BusinessEntity>` format, standardized action keywords |
| sql-function-naming | `ufn_` scalar and `tvf_` table-valued functions, function naming rules |

### Hooks (PreToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| sql-naming-pretool-validator.py (PreToolUse) | No violations — tool call proceeds | Violations found — tool call is blocked; Claude resubmits with a compliant name |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| sql-naming-audit-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
