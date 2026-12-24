# nextjs-coding-standards-best-practices

> Claude Code Plugin — Next.js Open Source Coding Standards
> Version 1.0.0

A Claude Code plugin that enforces the **Next.js Open Source Coding Standards**
through continuously-active hooks and on-demand audit commands. All 16
components are derived from the official standards document and organised into
a single installable Claude Code plugin, distributed via the Cognine plugin
marketplace.

---

## Changelog

### 1.0.0
- Initial release: 9 skills, 3 hooks, 4 slash commands, generated from
  `Next_Js_Open_Source_Coding_Standards.docx` by the `best-practices-to-plugin`
  skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 9 | nextjs-engineering-principles, nextjs-naming-and-file-structure, nextjs-commenting-documentation, nextjs-architecture-design, nextjs-security, nextjs-dependency-governance, nextjs-linting-formatting, nextjs-code-review-quality-gates, nextjs-testing-standards |
| 🔗 Hooks | 3 | nextjs-naming-structure-validator, nextjs-architecture-quality-validator, nextjs-security-validator |
| ⚡ Commands | 4 | nextjs-naming-structure-audit-command, nextjs-architecture-audit-command, nextjs-security-audit-command, nextjs-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| nextjs-engineering-principles | §1.3, §1.4, §1.5 |
| nextjs-naming-and-file-structure | §2 (2.1–2.3), §3 (3.1–3.2) |
| nextjs-commenting-documentation | §4 (4.1–4.3) |
| nextjs-architecture-design | §5.1, §5.2 |
| nextjs-security | §5.3, §1.4 |
| nextjs-dependency-governance | §6, §7 |
| nextjs-linting-formatting | §8 (8.1–8.2) |
| nextjs-code-review-quality-gates | §9 (9.1–9.4) |
| nextjs-testing-standards | §10 (10.1–10.2) |
| nextjs-naming-structure-validator.py | §2.1, §3.1, §3.2 |
| nextjs-architecture-quality-validator.py | §4.1, §5.2, §7, §8.2, §1.4 |
| nextjs-security-validator.py | §5.3, §1.4, §7 |
| nextjs-naming-structure-audit-command | §2, §3 |
| nextjs-architecture-audit-command | §5.1, §5.2 |
| nextjs-security-audit-command | §5.3, §1.4 |
| nextjs-compliance-checklist-command | §11 |

---

## Plugin directory structure

```
nextjs-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── skills/
│   ├── nextjs-engineering-principles/SKILL.md
│   ├── nextjs-naming-and-file-structure/SKILL.md
│   ├── nextjs-commenting-documentation/SKILL.md
│   ├── nextjs-architecture-design/SKILL.md
│   ├── nextjs-security/SKILL.md
│   ├── nextjs-dependency-governance/SKILL.md
│   ├── nextjs-linting-formatting/SKILL.md
│   ├── nextjs-code-review-quality-gates/SKILL.md
│   └── nextjs-testing-standards/SKILL.md
├── hooks/
│   ├── hooks.json
│   ├── nextjs-naming-structure-validator.py
│   ├── nextjs-architecture-quality-validator.py
│   └── nextjs-security-validator.py
└── commands/
    ├── nextjs-naming-structure-audit-command.md
    ├── nextjs-architecture-audit-command.md
    ├── nextjs-security-audit-command.md
    └── nextjs-compliance-checklist-command.md
```

---

## Installation

Distributed through the **Cognine plugin marketplace**
(`cognine-plugin-marketplace`, defined in `.claude-plugin/marketplace.json` at
the repo root). Requires Python 3.8+ on PATH for the hook scripts.

**1. Add the marketplace** (once per machine):
```bash
/plugin marketplace add E:\Plugins\cognine-coe-coding-standards
```

**2. Install the plugin:**
```bash
/plugin install nextjs-coding-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To remove: `/plugin uninstall nextjs-coding-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| nextjs-naming-structure-validator | `.ts`, `.tsx` | PascalCase component files matching component name, `use` prefix for hooks, PascalCase types, UPPER_SNAKE_CASE enum members, kebab-case API routes, `.test.ts(x)` naming (§2.1, §3.1, §3.2) |
| nextjs-architecture-quality-validator | `.ts`, `.tsx`, `.js`, `.jsx` | DB/third-party calls and missing Zod in route handlers, `new` dependencies in services, commented-out code and debug `console.log`, moment/Redux imports, eslint-disable without reason, `@ts-nocheck` (§1.4, §4.1, §5.2, §7, §8.2) |
| nextjs-security-validator | `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs` | Hardcoded credentials, secrets in `NEXT_PUBLIC_`, sensitive localStorage, unsanitized `dangerouslySetInnerHTML`, error/stack in API responses, JWT without expiry, `eval` (§1.4, §5.3) |

### Slash commands — invoke on demand

```bash
# Naming & structure review
/nextjs-coding-standards-best-practices:nextjs-naming-structure-audit-command
/nextjs-coding-standards-best-practices:nextjs-naming-structure-audit-command Naming

# Architecture review
/nextjs-coding-standards-best-practices:nextjs-architecture-audit-command

# Security review
/nextjs-coding-standards-best-practices:nextjs-security-audit-command
/nextjs-coding-standards-best-practices:nextjs-security-audit-command ClientExposure

# Full pre-release compliance checklist (mirrors §11)
/nextjs-coding-standards-best-practices:nextjs-compliance-checklist-command
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run directly: `echo '{}' \| python3 hooks/<script>.py` and check stderr |
| Skills not being used | Skills load only when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills

| Skill | Trigger conditions |
|---|---|
| nextjs-engineering-principles | Baseline principles, mandatory standards, TypeScript/services/repository rules |
| nextjs-naming-and-file-structure | Naming, folder placement, file naming by type, test file names |
| nextjs-commenting-documentation | Comments, JSDoc, required project docs |
| nextjs-architecture-design | Layering, SOLID/DI, thin routes, Zod, response format |
| nextjs-security | Secrets, auth, XSS, headers, NEXT_PUBLIC_, rate limiting |
| nextjs-dependency-governance | Library choice, approved/avoided libraries |
| nextjs-linting-formatting | ESLint/Prettier/tsconfig strict/Husky |
| nextjs-code-review-quality-gates | PR, CI gates, branching, review process |
| nextjs-testing-standards | Jest/RTL/MSW conventions, coverage |

### Hooks (PostToolUse)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| nextjs-naming-structure-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| nextjs-architecture-quality-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| nextjs-security-validator.py | No violations | Violations found — Claude receives feedback and fixes |

### Slash commands

| Command | Output | Report file |
|---|---|---|
| nextjs-naming-structure-audit-command | Chat summary | None (read-only audit) |
| nextjs-architecture-audit-command | Chat summary | None (read-only audit) |
| nextjs-security-audit-command | Chat summary | None (read-only audit) |
| nextjs-compliance-checklist-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
