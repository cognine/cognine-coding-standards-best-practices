# angular-coding-standards-best-practices

> Claude Code Plugin — Coding Standards & Best Practices (Angular)
> Version 1.0.0

A Claude Code plugin that enforces the **Coding Standards & Best Practices
(Angular)** document through continuously-active hooks and on-demand audit
commands. All 14 components are derived from the official standards document
and organised into a single installable Claude Code plugin, distributed via
the Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 8 skills, 3 hooks, 3 slash commands, generated from
  `Coding_Standards_OpenSource_Angular_Framework.docx` by the
  `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 8 | angular-engineering-principles, angular-naming-and-file-structure, angular-commenting-documentation, angular-architecture-security-performance, angular-dependency-governance, angular-linting-formatting, angular-code-review-quality-gates, angular-testing-standards |
| 🔗 Hooks | 3 | angular-naming-structure-validator, angular-code-quality-validator, angular-security-validator |
| ⚡ Commands | 3 | angular-architecture-audit-command, angular-security-audit-command, angular-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| angular-engineering-principles | §1.3, §1.4 (incl. Angular Specific Coding Standards, Angular 17-20.x updates), §1.5 |
| angular-naming-and-file-structure | §2 (2.1–2.3), §3 (3.1–3.2) |
| angular-commenting-documentation | §4 (4.1–4.3) |
| angular-architecture-security-performance | §5.1, §5.2, §5.3 |
| angular-dependency-governance | §6, §7 |
| angular-linting-formatting | §8 (8.1) |
| angular-code-review-quality-gates | §9 (9.1–9.3) |
| angular-testing-standards | §10 (10.1–10.2) |
| angular-naming-structure-validator.py | §2.1, §2.3, §3.2 |
| angular-code-quality-validator.py | §1.4, §5.3 |
| angular-security-validator.py | §5.2 |
| angular-architecture-audit-command | §2.3, §5.1, §5.3 |
| angular-security-audit-command | §5.2 |
| angular-compliance-checklist-command | §11 |

---

## Plugin directory structure

```
angular-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                        ← Plugin manifest
├── README.md                              ← This file
│
├── skills/                                ← 8 skill files (Claude consults these automatically)
│   ├── angular-engineering-principles/SKILL.md
│   ├── angular-naming-and-file-structure/SKILL.md
│   ├── angular-commenting-documentation/SKILL.md
│   ├── angular-architecture-security-performance/SKILL.md
│   ├── angular-dependency-governance/SKILL.md
│   ├── angular-linting-formatting/SKILL.md
│   ├── angular-code-review-quality-gates/SKILL.md
│   └── angular-testing-standards/SKILL.md
│
├── hooks/                                 ← PostToolUse hooks (Python 3.8+)
│   ├── hooks.json
│   ├── angular-naming-structure-validator.py
│   ├── angular-code-quality-validator.py
│   └── angular-security-validator.py
│
└── commands/                              ← 3 slash command definitions
    ├── angular-architecture-audit-command.md
    ├── angular-security-audit-command.md
    └── angular-compliance-checklist-command.md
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
/plugin install angular-coding-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To update, pull the latest changes into the marketplace repo and reinstall; to
remove, `/plugin uninstall angular-coding-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| angular-naming-structure-validator | `.ts` | kebab-case files, PascalCase classes/interfaces, component selector naming, suffix/decorator agreement, no direct HttpClient calls in components (§2.1, §2.3, §3.2) |
| angular-code-quality-validator | `.ts` | Wildcard imports, `any` usage, missing subscription cleanup, file length, missing OnPush, `*ngFor` without trackBy (§1.4, §5.3) |
| angular-security-validator | `.ts` | Hardcoded credentials, `innerHTML` without `DomSanitizer`, sensitive tokens in `localStorage` (§5.2) |

### Slash commands — invoke on demand

```bash
# Architecture & performance review
/angular-coding-standards-best-practices:angular-architecture-audit-command
/angular-coding-standards-best-practices:angular-architecture-audit-command Architecture
/angular-coding-standards-best-practices:angular-architecture-audit-command Performance

# Security review
/angular-coding-standards-best-practices:angular-security-audit-command
/angular-coding-standards-best-practices:angular-security-audit-command Credentials
/angular-coding-standards-best-practices:angular-security-audit-command AngularSpecific

# Full pre-release compliance checklist (mirrors §11 exactly)
/angular-coding-standards-best-practices:angular-compliance-checklist-command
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
| angular-engineering-principles | Baseline style, Angular-specific conventions, modern Angular 17-20.x patterns |
| angular-naming-and-file-structure | Naming, folder placement, file-type suffixes, layer separation |
| angular-commenting-documentation | Inline comments, JSDoc, @Input/@Output docs, required project docs |
| angular-architecture-security-performance | SOLID/DI/SoC, credentials, DOM sanitization, token storage, OnPush, trackBy |
| angular-dependency-governance | Library selection, approved/avoided libraries |
| angular-linting-formatting | ESLint/Prettier/static analysis/security scan/bundle analysis tooling |
| angular-code-review-quality-gates | PR size/reviewers, CI/CD gates, coverage thresholds, review process |
| angular-testing-standards | Unit/component/API/E2E test conventions |

### Hooks (PostToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| angular-naming-structure-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| angular-code-quality-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| angular-security-validator.py | No violations | Violations found — Claude receives feedback and fixes |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| angular-architecture-audit-command | Chat summary | None (read-only audit) |
| angular-security-audit-command | Chat summary | None (read-only audit) |
| angular-compliance-checklist-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
