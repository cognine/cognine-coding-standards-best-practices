# flutter-coding-standards-best-practices

> Claude Code Plugin — Flutter Coding Standards
> Version 1.0.0

A Claude Code plugin that enforces the **Flutter Coding Standards** document
through continuously-active hooks and on-demand audit commands. All 10 components
are derived from the official standards document and organised into a single
installable Claude Code plugin, distributed via the Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 5 skills, 2 hooks, 3 slash commands, generated from
  `Flutter_Coding_Standards (2) 1.docx` by the `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 5 | flutter-engineering-naming, flutter-null-safety-state-architecture, flutter-performance-memory-concurrency, flutter-security-dependencies-tooling, flutter-docs-review-testing |
| 🔗 Hooks | 2 | flutter-standards-validator, flutter-security-docs-validator |
| ⚡ Commands | 3 | flutter-architecture-performance-audit-command, flutter-security-audit-command, flutter-compliance-checklist-command |

---

## Standards coverage

Note: the source's "Mandatory Coding Standards" heading, the "Approved Libraries"
heading and the §12 heading have no/partial numbering; they are cited by name.

| Plugin Component | Standards Sections |
|---|---|
| flutter-engineering-naming | §1.3, Mandatory Coding Standards, §1.5, §2 (2.1–2.3), §3, §6 |
| flutter-null-safety-state-architecture | §5, §7, §14 |
| flutter-performance-memory-concurrency | §8, §9, §10, §15 |
| flutter-security-dependencies-tooling | Approved Libraries, §11, §12.1, §13 |
| flutter-docs-review-testing | §4 (4.1–4.3), §16, §17, §18 |
| flutter-standards-validator.py | §2.1, §5, §10, §15, Mandatory Coding Standards |
| flutter-security-docs-validator.py | §4.1, §4.2, §13 |
| flutter-architecture-performance-audit-command | §2, §7, §10, §14, §15 |
| flutter-security-audit-command | §13 |
| flutter-compliance-checklist-command | §18 (+ §12.1, §16, §17) |

---

## Plugin directory structure

```
flutter-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── skills/
│   ├── flutter-engineering-naming/SKILL.md
│   ├── flutter-null-safety-state-architecture/SKILL.md
│   ├── flutter-performance-memory-concurrency/SKILL.md
│   ├── flutter-security-dependencies-tooling/SKILL.md
│   └── flutter-docs-review-testing/SKILL.md
├── hooks/
│   ├── hooks.json
│   ├── flutter-standards-validator.py
│   └── flutter-security-docs-validator.py
└── commands/
    ├── flutter-architecture-performance-audit-command.md
    ├── flutter-security-audit-command.md
    └── flutter-compliance-checklist-command.md
```

---

## Installation

```bash
# once per machine
/plugin marketplace add /path/to/cognine-coe-coding-standards
/plugin install flutter-coding-standards-best-practices@cognine-plugin-marketplace
/plugin validate .
```

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| flutter-standards-validator | `.dart` (generated files and tests partly skipped) | `!` operator (§5), `is` booleans (§2.1), missing dispose (§10), missing const (§3/§15), ListView without builder (§15), impure `build()` (§15), hardcoded colors/strings, `.then()` (Mandatory) |
| flutter-security-docs-validator | `.dart` | hardcoded credentials and tokens in shared_preferences (§13), commented-out code (§4.1), missing `///` on classes (§4.2) |

### Slash commands — invoke on demand

```bash
/flutter-coding-standards-best-practices:flutter-architecture-performance-audit-command Performance
/flutter-coding-standards-best-practices:flutter-security-audit-command Secrets
/flutter-coding-standards-best-practices:flutter-compliance-checklist-command
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run `echo '{}' \| python3 hooks/flutter-standards-validator.py` and check stderr |
| Skills not being used | Skills load only when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills

| Skill | Trigger conditions |
|---|---|
| flutter-engineering-naming | Naming, folder placement, final/const, formatting |
| flutter-null-safety-state-architecture | `!` operator, state modeling, copyWith, layering |
| flutter-performance-memory-concurrency | Rebuilds, long lists, Isolates, dispose, Futures |
| flutter-security-dependencies-tooling | Secrets, token storage, approved packages, lints |
| flutter-docs-review-testing | Comments, `///` docs, PR review, tests, release checklist |

### Hooks (PostToolUse — exit 0 pass / exit 2 violations)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| flutter-standards-validator.py | clean or out of scope | violations printed with §ref |
| flutter-security-docs-validator.py | clean or out of scope | violations printed with §ref |

### Commands

| Command | Output |
|---|---|
| flutter-architecture-performance-audit-command | Structured report in chat (no file) |
| flutter-security-audit-command | Structured report in chat (no file) |
| flutter-compliance-checklist-command | Pass/fail per §18 category in chat |

---

## License

MIT — free to use, modify, and distribute within Cognine.
