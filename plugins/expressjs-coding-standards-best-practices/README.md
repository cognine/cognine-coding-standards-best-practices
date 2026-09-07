# expressjs-coding-standards-best-practices

> Claude Code Plugin — Coding Standards & Best Practices (Express Js)
> Version 1.0.0

A Claude Code plugin that enforces the **Coding Standards & Best Practices
(Express Js)** document through continuously-active hooks and on-demand audit
commands. All 14 components are derived from the official standards document
and organised into a single installable Claude Code plugin, distributed via the
Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 8 skills, 3 hooks, 3 slash commands, generated from
  `Coding_Standards_OpenSource_ExpressJS.docx` by the `best-practices-to-plugin`
  skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 8 | expressjs-engineering-principles, expressjs-naming-and-file-structure, expressjs-commenting-documentation, expressjs-architecture-security, expressjs-dependency-governance, expressjs-linting-formatting, expressjs-code-review-quality-gates, expressjs-testing-standards |
| 🔗 Hooks | 3 | expressjs-os-naming-structure-validator, expressjs-os-commenting-quality-validator, expressjs-os-security-validator |
| ⚡ Commands | 3 | expressjs-os-naming-structure-audit-command, expressjs-os-security-audit-command, expressjs-os-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| expressjs-engineering-principles | §1.3, §1.4, §1.5 |
| expressjs-naming-and-file-structure | §2 (2.1–2.3), §3 (3.1–3.2) |
| expressjs-commenting-documentation | §4 (4.1–4.3) |
| expressjs-architecture-security | §5.1, §5.2 |
| expressjs-dependency-governance | §6 (incl. 6.1), §7 |
| expressjs-linting-formatting | §8 (8.1–8.4) |
| expressjs-code-review-quality-gates | §9 (9.1–9.3) |
| expressjs-testing-standards | §10 (10.1–10.2) |
| expressjs-os-naming-structure-validator.py | §2.1, §2.3, §3.2 |
| expressjs-os-commenting-quality-validator.py | §4.1, §4.2, §8.2 |
| expressjs-os-security-validator.py | §5.2 |
| expressjs-os-naming-structure-audit-command | §2, §3 |
| expressjs-os-security-audit-command | §5.2 |
| expressjs-os-compliance-checklist-command | §11 |

---

## Plugin directory structure

```
expressjs-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                        ← Plugin manifest
├── README.md                              ← This file
│
├── skills/                                ← 8 skill files (Claude consults these automatically)
│   ├── expressjs-engineering-principles/SKILL.md
│   ├── expressjs-naming-and-file-structure/SKILL.md
│   ├── expressjs-commenting-documentation/SKILL.md
│   ├── expressjs-architecture-security/SKILL.md
│   ├── expressjs-dependency-governance/SKILL.md
│   ├── expressjs-linting-formatting/SKILL.md
│   ├── expressjs-code-review-quality-gates/SKILL.md
│   └── expressjs-testing-standards/SKILL.md
│
├── hooks/                                 ← PostToolUse hooks (Python 3.8+)
│   ├── hooks.json
│   ├── expressjs-os-naming-structure-validator.py
│   ├── expressjs-os-commenting-quality-validator.py
│   └── expressjs-os-security-validator.py
│
└── commands/                              ← 3 slash command definitions
    ├── expressjs-os-naming-structure-audit-command.md
    ├── expressjs-os-security-audit-command.md
    └── expressjs-os-compliance-checklist-command.md
```

---

## Installation

This plugin is distributed through the **Cognine plugin marketplace**
(`cognine-plugin-marketplace`, defined in `.claude-plugin/marketplace.json` at
the repo root). Requires Python 3.8+ on PATH for the hook scripts.

**1. Add the marketplace** (once per machine):
```bash
/plugin marketplace add C:\coding-standards-plugin\Plugins\cognine-coe-coding-standards
```

**2. Install the plugin:**
```bash
/plugin install expressjs-coding-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To update, pull the latest changes into the marketplace repo and reinstall; to
remove, `/plugin uninstall expressjs-coding-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| expressjs-os-naming-structure-validator | `.js`, `.ts` | kebab-case files, PascalCase classes, layer separation (routes/controllers must not touch the DB, services must not reference req/res/next), file-suffix/folder agreement (§2.1, §2.3, §3.2) |
| expressjs-os-commenting-quality-validator | `.js`, `.ts` | Missing JSDoc on exported functions/classes, unticketed TODO/FIX, deprecated code missing `@deprecated`, empty catch blocks (§4.1, §4.2, §8.2) |
| expressjs-os-security-validator | `.js`, `.ts` | Hardcoded credentials, SQL built via string concatenation, sensitive data in logs, error responses leaking internals, missing helmet/rate-limit/CORS on the entry point (§5.2) |

### Slash commands — invoke on demand

```bash
# Naming & structure review
/expressjs-coding-standards-best-practices:expressjs-os-naming-structure-audit-command
/expressjs-coding-standards-best-practices:expressjs-os-naming-structure-audit-command Naming
/expressjs-coding-standards-best-practices:expressjs-os-naming-structure-audit-command Structure

# Security review — credentials, input validation, headers
/expressjs-coding-standards-best-practices:expressjs-os-security-audit-command
/expressjs-coding-standards-best-practices:expressjs-os-security-audit-command Credentials
/expressjs-coding-standards-best-practices:expressjs-os-security-audit-command Headers

# Full pre-release compliance checklist (mirrors §11 exactly)
/expressjs-coding-standards-best-practices:expressjs-os-compliance-checklist-command
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` (not in subfolders) and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/<script>.py` and check stderr |
| Skills not being used | Skills are only loaded when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills (Claude reads automatically when relevant)

| Skill | Trigger conditions |
|---|---|
| expressjs-engineering-principles | Baseline code quality — readability, naming, exception handling, DRY, SoC |
| expressjs-naming-and-file-structure | Variable/function/class/file naming, folder placement, layer separation |
| expressjs-commenting-documentation | Inline comments, JSDoc, TODO tickets, required project docs |
| expressjs-architecture-security | SOLID/DI/SoC, credentials, authN/authZ, input validation, headers |
| expressjs-dependency-governance | Library selection, approved/avoided libraries, npm audit |
| expressjs-linting-formatting | ESLint/Prettier config, npm scripts, pre-commit hooks |
| expressjs-code-review-quality-gates | PR size/reviewers, CI/CD gates, coverage thresholds, review process |
| expressjs-testing-standards | Unit/integration/API/E2E test conventions |

### Hooks (PostToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| expressjs-os-naming-structure-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| expressjs-os-commenting-quality-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| expressjs-os-security-validator.py | No violations | Violations found — Claude receives feedback and fixes |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| expressjs-os-naming-structure-audit-command | Chat summary | None (read-only audit) |
| expressjs-os-security-audit-command | Chat summary | None (read-only audit) |
| expressjs-os-compliance-checklist-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
