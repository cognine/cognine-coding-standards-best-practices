# typescript-coding-standards-best-practices

> Claude Code Plugin — TypeScript Coding Standards
> Version 1.0.0

A Claude Code plugin that enforces the **TypeScript Coding Standards** document
through a continuously-active hook and an on-demand audit command. All 4
components are derived from the official standards document and organised into a
single installable Claude Code plugin, distributed via the Cognine plugin
marketplace.

---

## Changelog

### 1.0.0
- Initial release: 2 skills, 1 hook, 1 slash command, generated from
  `Typescript Coding Sandards.docx` by the `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 2 | typescript-type-safety, typescript-code-style |
| 🔗 Hooks | 1 | typescript-standards-validator |
| ⚡ Commands | 1 | typescript-standards-audit-command |

---

## Standards coverage

The source document is a list of rules without section numbers; components cite the
rule headings.

| Plugin Component | Standards Headings |
|---|---|
| typescript-type-safety | Avoid using any; Use unknown instead of any when possible; Define function return types; Use interfaces for object structures; Use generics for reusable functions; Use strict TypeScript mode |
| typescript-code-style | Use const instead of let when values don't change; Prefer arrow functions; Avoid deep nesting; Use destructuring; Avoid magic numbers; Use async/await instead of then |
| typescript-standards-validator.py | Avoid using any; Use const instead of let; Define function return types; Use interfaces for object structures; Prefer arrow functions; Use destructuring; Avoid magic numbers; Use async/await instead of then; Use strict TypeScript mode |
| typescript-standards-audit-command | All twelve headings above (deep audit) |

---

## Plugin directory structure

```
typescript-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                          ← Plugin manifest
├── README.md                                ← This file
├── skills/
│   ├── typescript-type-safety/SKILL.md
│   └── typescript-code-style/SKILL.md
├── hooks/
│   ├── hooks.json
│   └── typescript-standards-validator.py
└── commands/
    └── typescript-standards-audit-command.md
```

---

## Installation

```bash
/plugin marketplace add /path/to/cognine-coe-coding-standards
/plugin install typescript-coding-standards-best-practices@cognine-plugin-marketplace
/plugin validate .
```

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| typescript-standards-validator | `.ts`, `.tsx`, `tsconfig*.json` | `any`; never-reassigned `let`; missing return types; inline object types; `function` declarations; `const x = obj.x`; magic numbers in `if`/`while`; `.then(`; missing `"strict": true` |

### Slash commands — invoke on demand

```bash
/typescript-coding-standards-best-practices:typescript-standards-audit-command
/typescript-coding-standards-best-practices:typescript-standards-audit-command TypeSafety
/typescript-coding-standards-best-practices:typescript-standards-audit-command CodeStyle
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm the `.md` file is flat under `commands/` and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/typescript-standards-validator.py` and check stderr |
| Skills not being used | Skills are only loaded when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills

| Skill | Triggers when |
|---|---|
| typescript-type-safety | Typing values, choosing `any` vs `unknown`, return types, interfaces, generics, tsconfig strict |
| typescript-code-style | `const`/`let`, arrow functions, nesting, destructuring, magic numbers, async/await |

### Hooks (PostToolUse)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| typescript-standards-validator.py | No violations / out-of-scope file | Violations listed with the standards heading |

### Commands

| Command | Output | Report file |
|---|---|---|
| typescript-standards-audit-command | Structured remediation report in chat | None |

---

## License

MIT — free to use, modify, and distribute within Cognine.
