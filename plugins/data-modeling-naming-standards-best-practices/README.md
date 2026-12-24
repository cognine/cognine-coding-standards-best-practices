# data-modeling-naming-standards-best-practices

> Claude Code Plugin — Enterprise Data Modeling Naming Standards (v2.0, Data Practice COE)
> Version 1.0.0

A Claude Code plugin that enforces the **Enterprise Data Modeling Naming Standards**
through continuously-active hooks and on-demand audit commands. All 12 components are
derived from the official standards document and organised into a single installable
Claude Code plugin, distributed via the Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 6 skills, 2 hooks, 4 slash commands, generated from
  `Enterprise Data Modeling Naming Standards.docx` by the `best-practices-to-plugin`
  skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 6 | data-naming-foundations, data-layer-and-table-naming, data-column-naming, data-platform-asset-naming, data-git-deployment-naming, data-adls-storage-naming |
| 🔗 Hooks | 2 | data-model-ddl-naming-validator, data-platform-path-naming-validator |
| ⚡ Commands | 4 | data-model-naming-audit-command, data-platform-asset-naming-audit-command, data-deployment-storage-naming-audit-command, data-naming-compliance-checklist-command |

---

## Standards coverage

Section numbers are the document's own numbering (§1–§55).

| Plugin Component | Standards Sections |
|---|---|
| data-naming-foundations | §1–§5, §20–§25, §36 |
| data-layer-and-table-naming | §6, §7, §8, §9 |
| data-column-naming | §10–§19 |
| data-platform-asset-naming | §26–§36 |
| data-git-deployment-naming | §37–§44 |
| data-adls-storage-naming | §45–§55 |
| data-model-ddl-naming-validator.py | §5, §6, §7, §8, §9, §10, §15, §16, §17, §20, §26–§33, §36 |
| data-platform-path-naming-validator.py | §38–§41, §42, §43, §45, §46, §55 |
| data-model-naming-audit-command | §6–§20, §36 |
| data-platform-asset-naming-audit-command | §26–§36 |
| data-deployment-storage-naming-audit-command | §37–§55 |
| data-naming-compliance-checklist-command | §21, §24 |

Sections §2, §3, §23 and §25 (objectives, scope, benefits, executive principle) are
context only and have no enforceable rule of their own; they are summarised in the
foundations skill. Rules that need judgment (grain, glossary approval, key semantics,
conformed dimensions, audit/metadata column completeness) are covered by skills and
commands, not hooks.

---

## Plugin directory structure

```
data-modeling-naming-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                         ← Plugin manifest
├── README.md                               ← This file
│
├── skills/                                 ← 6 skill files (Claude consults these automatically)
│   ├── data-naming-foundations/SKILL.md
│   ├── data-layer-and-table-naming/SKILL.md
│   ├── data-column-naming/SKILL.md
│   ├── data-platform-asset-naming/SKILL.md
│   ├── data-git-deployment-naming/SKILL.md
│   └── data-adls-storage-naming/SKILL.md
│
├── hooks/                                  ← PreToolUse hooks (Python 3.8+)
│   ├── hooks.json
│   ├── data-model-ddl-naming-validator.py
│   └── data-platform-path-naming-validator.py
│
└── commands/                               ← 4 slash command definitions
    ├── data-model-naming-audit-command.md
    ├── data-platform-asset-naming-audit-command.md
    ├── data-deployment-storage-naming-audit-command.md
    └── data-naming-compliance-checklist-command.md
```

---

## Installation

This plugin is distributed through the **Cognine plugin marketplace**
(`cognine-plugin-marketplace`, defined in `.claude-plugin/marketplace.json` at
the repo root). Requires Python 3.8+ on PATH for the hook scripts.

**1. Add the marketplace** (once per machine):
```bash
/plugin marketplace add C:\path\to\cognine-coe-coding-standards
```

**2. Install the plugin:**
```bash
/plugin install data-modeling-naming-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To update, run `/plugin marketplace update cognine-plugin-marketplace` and reinstall; to
remove, `/plugin uninstall data-modeling-naming-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| data-model-ddl-naming-validator | `.sql` | `CREATE TABLE` names: lowercase snake_case, approved layer/asset prefix, `br_<source>_<object>` / `slv_<domain>_<entity>` / `gld_<subject>_<qualifier>` shape (§5, §6, §8, §9, §26–§33); schema names must be `<layer>_<domain>`, and generic schemas `default`/`analytics`/`dbo`/`data` are blocked (§7); column names lowercase snake_case (§10); `_date`/`_timestamp`/`_datetime` by type (§15); `is_<condition>_flag` booleans (§16); `_status`/`_type` needing `_code`/`_desc` (§17); anti-pattern names (§20); ~60-character limit (§36) |
| data-platform-path-naming-validator | `.github/workflows/deploy*`, `.py` `.sql` `.scala` `.json` `.yml` `.yaml` `.tf` etc. | Pipeline names `deploy_<env>_<capability>` (§38–§41); workflow file `deploy-<env>-<capability>.yml` (§42); release tags `release_<yyyy>_<mm>_<dd>_<capability>_<purpose>` (§43); `abfss://`/`wasbs://` storage account `<org><platform><env>sa`, lowercase, ≤24 chars (§45); container in raw/curated/serving/sandbox/archive/external (§46); `yyyy/mm/dd` partitions (§55) |

Notes on how the hooks interpret the document:
- Tables are checked only in `CREATE TABLE` statements (temp `#`/`@` tables skipped);
  views and CTAS column lists aren't inspected.
- Audit columns (§18) are exempt from the §15 type-suffix check, since their mandatory
  names (`created_datetime`, …) may be stored as `TIMESTAMP`.
- URIs built from variables (`${env}`, `{account}`) are skipped.
- Paths and storage accounts that can't be judged statically (domain/entity, sandbox
  mirroring curated, file names) are left to the audit command.

### Slash commands — invoke on demand

```bash
# Tables, schemas, fact/dim, columns (§6–§20, §36)
/data-modeling-naming-standards-best-practices:data-model-naming-audit-command
/data-modeling-naming-standards-best-practices:data-model-naming-audit-command Columns
/data-modeling-naming-standards-best-practices:data-model-naming-audit-command Layers

# Data-quality, reference, streaming, DLT, volumes, ML, lifecycle assets (§26–§36)
/data-modeling-naming-standards-best-practices:data-platform-asset-naming-audit-command
/data-modeling-naming-standards-best-practices:data-platform-asset-naming-audit-command Streaming

# Git/CI-CD and ADLS storage naming (§37–§55)
/data-modeling-naming-standards-best-practices:data-deployment-storage-naming-audit-command
/data-modeling-naming-standards-best-practices:data-deployment-storage-naming-audit-command ADLS

# Pre-production checklist (§21, §24)
/data-modeling-naming-standards-best-practices:data-naming-compliance-checklist-command
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` (or `py`) instead of `python3` |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` (not in subfolders) and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/<script>.py` and check stderr |
| A legitimate table is flagged for missing prefix | The standard requires every table to declare its layer/type (§5, §6); use an approved prefix or raise a glossary exception with the Data Practice COE |
| Skills not being used | Skills are only loaded when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills (Claude reads automatically when relevant)

| Skill | Trigger conditions |
|---|---|
| data-naming-foundations | Naming philosophy, anti-patterns, length/abbreviation policy, validation checklist, governance |
| data-layer-and-table-naming | Bronze/silver/gold tables, schemas, fact and dimension tables |
| data-column-naming | Column style, keys, numeric/money/price, date/time, boolean, status/code, audit & metadata columns |
| data-platform-asset-naming | DQ, reference/master, data products, streaming, DLT, volumes, ML, archive, environment suffixes |
| data-git-deployment-naming | Repos, deploy pipelines, workflow files, release tags |
| data-adls-storage-naming | Storage accounts, containers, folder paths, file names, partitions |

### Hooks (PreToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| data-model-ddl-naming-validator.py | No violations — tool call proceeds | Violations found — tool call is blocked; Claude resubmits with a compliant name |
| data-platform-path-naming-validator.py | No violations — tool call proceeds | Violations found — tool call is blocked; Claude resubmits with a compliant name |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| data-model-naming-audit-command | Chat summary | None (read-only audit) |
| data-platform-asset-naming-audit-command | Chat summary | None (read-only audit) |
| data-deployment-storage-naming-audit-command | Chat summary | None (read-only audit) |
| data-naming-compliance-checklist-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
