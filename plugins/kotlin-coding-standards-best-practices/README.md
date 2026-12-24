# kotlin-coding-standards-best-practices

> Claude Code Plugin — Kotlin Coding Standards
> Version 1.0.0

A Claude Code plugin that enforces the **Kotlin Coding Standards** document through
continuously-active hooks and on-demand audit commands. All 13 components are derived
from the official standards document and organised into a single installable Claude
Code plugin, distributed via the Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 8 skills, 2 hooks, 3 slash commands, generated from
  `Kotlin_Coding_Standards 1 1.docx` by the `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 8 | kotlin-engineering-principles, kotlin-naming-and-file-structure, kotlin-commenting-documentation, kotlin-null-safety-error-handling, kotlin-concurrency-state, kotlin-dependency-governance, kotlin-collections-memory-performance, kotlin-tooling-quality-gates |
| 🔗 Hooks | 2 | kotlin-safety-concurrency-validator, kotlin-naming-docs-validator |
| ⚡ Commands | 3 | kotlin-null-safety-concurrency-audit-command, kotlin-architecture-audit-command, kotlin-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| kotlin-engineering-principles | §1.3, §1.4, §1.5, §3, §6, §7 |
| kotlin-naming-and-file-structure | §2 (2.1–2.3) |
| kotlin-commenting-documentation | §4 (4.1–4.3) |
| kotlin-null-safety-error-handling | §1.4(b), §5 |
| kotlin-concurrency-state | §1.4(d)(e)(g), §9, §14 |
| kotlin-dependency-governance | Approved Libraries, §11, §13 |
| kotlin-collections-memory-performance | §8, §10, §15 |
| kotlin-tooling-quality-gates | §12, §16, §17, §18 |
| kotlin-safety-concurrency-validator.py | §1.4(a)(b)(d)(e), §3, §5, §9, §13, §14 |
| kotlin-naming-docs-validator.py | §2.1, §4.1, §4.2 |
| kotlin-null-safety-concurrency-audit-command | §1.4, §5, §9, §14 |
| kotlin-architecture-audit-command | §2, §7, §8, §10, §15 |
| kotlin-compliance-checklist-command | §18 (+ §12, §13, §16, §17) |

---

## Plugin directory structure

```
kotlin-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                              ← Plugin manifest
├── README.md                                    ← This file
├── skills/
│   ├── kotlin-engineering-principles/SKILL.md
│   ├── kotlin-naming-and-file-structure/SKILL.md
│   ├── kotlin-commenting-documentation/SKILL.md
│   ├── kotlin-null-safety-error-handling/SKILL.md
│   ├── kotlin-concurrency-state/SKILL.md
│   ├── kotlin-dependency-governance/SKILL.md
│   ├── kotlin-collections-memory-performance/SKILL.md
│   └── kotlin-tooling-quality-gates/SKILL.md
├── hooks/
│   ├── hooks.json
│   ├── kotlin-safety-concurrency-validator.py
│   └── kotlin-naming-docs-validator.py
└── commands/
    ├── kotlin-null-safety-concurrency-audit-command.md
    ├── kotlin-architecture-audit-command.md
    └── kotlin-compliance-checklist-command.md
```

---

## Installation

Add the marketplace once per machine, then install:

```bash
/plugin marketplace add /path/to/cognine-coe-coding-standards
/plugin install kotlin-coding-standards-best-practices@cognine-plugin-marketplace
/plugin validate .
```

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| kotlin-safety-concurrency-validator | `.kt` | `!!` (§1.4b, §5), `GlobalScope` (§1.4e, §9), raw threads (§1.4d), never-reassigned `var` (§1.4a), string concatenation (§3), hardcoded secrets (§13), public `MutableStateFlow` (§14) |
| kotlin-naming-docs-validator | `.kt` | PascalCase classes, camelCase variables, `is`-prefixed booleans (§2.1), commented-out code (§4.1), missing KDoc on public APIs (§4.2) |

### Slash commands — invoke on demand

```bash
/kotlin-coding-standards-best-practices:kotlin-null-safety-concurrency-audit-command
/kotlin-coding-standards-best-practices:kotlin-null-safety-concurrency-audit-command Concurrency
/kotlin-coding-standards-best-practices:kotlin-architecture-audit-command Structure
/kotlin-coding-standards-best-practices:kotlin-compliance-checklist-command
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` (not in subfolders) and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/kotlin-safety-concurrency-validator.py` and check stderr |
| Skills not being used | Skills are only loaded when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills

| Skill | Loads when |
|---|---|
| kotlin-engineering-principles | val/var, data/value/sealed class, expression functions, `when`, mandatory rules |
| kotlin-naming-and-file-structure | naming a class/variable/boolean, placing files, layering |
| kotlin-commenting-documentation | comments, KDoc, README/project docs |
| kotlin-null-safety-error-handling | nullable values, `!!`, `runCatching` |
| kotlin-concurrency-state | coroutines, GlobalScope, Flow, StateFlow |
| kotlin-dependency-governance | library choice, secrets, libraries to avoid |
| kotlin-collections-memory-performance | sequences, scope functions, lazy, WeakReference |
| kotlin-tooling-quality-gates | ktlint/ktfmt, reviews, tests, release readiness |

### Hooks (PostToolUse)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| kotlin-safety-concurrency-validator.py | No violations / non-`.kt` file | Violations listed with §refs |
| kotlin-naming-docs-validator.py | No violations / non-`.kt` file | Violations listed with §refs |

### Commands

| Command | Output | Report file |
|---|---|---|
| kotlin-null-safety-concurrency-audit-command | Findings report (null safety, concurrency, state) | none (chat) |
| kotlin-architecture-audit-command | Findings report (naming, structure, classes, performance) | none (chat) |
| kotlin-compliance-checklist-command | §18 pass/fail table + release verdict | none (chat) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
