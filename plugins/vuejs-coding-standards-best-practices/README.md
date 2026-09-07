# vuejs-coding-standards-best-practices

> Claude Code Plugin — Coding Standards & Best Practices (Vue.js)
> Version 1.0.0

A Claude Code plugin that enforces the **Coding Standards & Best Practices
(Vue.js)** document through continuously-active hooks and on-demand audit
commands. All 14 components are derived from the official standards document
and organised into a single installable Claude Code plugin, distributed via
the Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 8 skills, 3 hooks, 3 slash commands, generated from
  `Coding_Standards_OpenSource_VueJS.docx` by the `best-practices-to-plugin`
  skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 8 | vuejs-engineering-principles, vuejs-naming-and-file-structure, vuejs-commenting-documentation, vuejs-architecture-security-performance, vuejs-dependency-governance, vuejs-linting-formatting, vuejs-code-review-quality-gates, vuejs-testing-standards |
| 🔗 Hooks | 3 | vuejs-naming-structure-validator, vuejs-documentation-validator, vuejs-security-validator |
| ⚡ Commands | 3 | vuejs-architecture-audit-command, vuejs-security-audit-command, vuejs-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| vuejs-engineering-principles | §1.3, §1.4, §1.5 |
| vuejs-naming-and-file-structure | §2 (2.1–2.3), §3 (3.1–3.2) |
| vuejs-commenting-documentation | §4 (4.1–4.3) |
| vuejs-architecture-security-performance | §5.1, §5.2, §5.3 |
| vuejs-dependency-governance | §6, §7 |
| vuejs-linting-formatting | §8.1 |
| vuejs-code-review-quality-gates | §9 (9.1–9.3) |
| vuejs-testing-standards | §10.1 |
| vuejs-naming-structure-validator.py | §2.1, §2.3, §3.1, §3.2 |
| vuejs-documentation-validator.py | §4.2 |
| vuejs-security-validator.py | §5.2 |
| vuejs-architecture-audit-command | §2.3, §5.1, §5.3 |
| vuejs-security-audit-command | §5.2 |
| vuejs-compliance-checklist-command | §11 |

---

## Plugin directory structure

```
vuejs-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                        ← Plugin manifest
├── README.md                              ← This file
│
├── skills/                                ← 8 skill files (Claude consults these automatically)
│   ├── vuejs-engineering-principles/SKILL.md
│   ├── vuejs-naming-and-file-structure/SKILL.md
│   ├── vuejs-commenting-documentation/SKILL.md
│   ├── vuejs-architecture-security-performance/SKILL.md
│   ├── vuejs-dependency-governance/SKILL.md
│   ├── vuejs-linting-formatting/SKILL.md
│   ├── vuejs-code-review-quality-gates/SKILL.md
│   └── vuejs-testing-standards/SKILL.md
│
├── hooks/                                 ← PostToolUse hooks (Python 3.8+)
│   ├── hooks.json
│   ├── vuejs-naming-structure-validator.py
│   ├── vuejs-documentation-validator.py
│   └── vuejs-security-validator.py
│
└── commands/                              ← 3 slash command definitions
    ├── vuejs-architecture-audit-command.md
    ├── vuejs-security-audit-command.md
    └── vuejs-compliance-checklist-command.md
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
/plugin install vuejs-coding-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To update, pull the latest changes into the marketplace repo and reinstall;
to remove, `/plugin uninstall vuejs-coding-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| vuejs-naming-structure-validator | `.vue`, `.js`, `.ts` | PascalCase components, camelCase composables prefixed `use`, camelCase services/store/utils/constants, no direct API calls in components (§2.1, §2.3, §3.1, §3.2) |
| vuejs-documentation-validator | `.vue`, `.js`, `.ts` | Missing component description, composables missing JSDoc `@param`/`@returns`, service modules missing endpoint documentation (§4.2) |
| vuejs-security-validator | `.vue`, `.js`, `.ts` | Hardcoded credentials, sensitive data in `localStorage`, unsanitized `v-html` (§5.2) |

### Slash commands — invoke on demand

```bash
# Architecture & performance review
/vuejs-coding-standards-best-practices:vuejs-architecture-audit-command
/vuejs-coding-standards-best-practices:vuejs-architecture-audit-command Architecture
/vuejs-coding-standards-best-practices:vuejs-architecture-audit-command Performance

# Security review
/vuejs-coding-standards-best-practices:vuejs-security-audit-command
/vuejs-coding-standards-best-practices:vuejs-security-audit-command Credentials
/vuejs-coding-standards-best-practices:vuejs-security-audit-command VueSpecific

# Full pre-release compliance checklist (mirrors §11 exactly)
/vuejs-coding-standards-best-practices:vuejs-compliance-checklist-command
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
| vuejs-engineering-principles | Baseline style, Composition API/composables usage |
| vuejs-naming-and-file-structure | Naming, folder placement, file-type conventions, layer separation |
| vuejs-commenting-documentation | Inline comments, component/prop/event docs, composable JSDoc |
| vuejs-architecture-security-performance | SOLID/DI/SoC, credentials, localStorage, v-html, lazy loading, computed vs. watch |
| vuejs-dependency-governance | Library selection, approved/avoided libraries |
| vuejs-linting-formatting | ESLint/Prettier/static analysis/security scan tooling |
| vuejs-code-review-quality-gates | PR size/reviewers, CI/CD gates, coverage thresholds, review process |
| vuejs-testing-standards | Unit/component/API/E2E test conventions |

### Hooks (PostToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| vuejs-naming-structure-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| vuejs-documentation-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| vuejs-security-validator.py | No violations | Violations found — Claude receives feedback and fixes |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| vuejs-architecture-audit-command | Chat summary | None (read-only audit) |
| vuejs-security-audit-command | Chat summary | None (read-only audit) |
| vuejs-compliance-checklist-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
