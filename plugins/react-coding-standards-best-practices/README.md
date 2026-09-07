# react-coding-standards-best-practices

> Claude Code Plugin — React OpenSource Coding Standards & Best Practices
> Version 1.0.3

A Claude Code plugin that enforces your team's **React Coding Standards & Best Practices**
through continuously-active hooks and on-demand audit commands. All 15 components are
derived from the official standards document and organised into a single installable
Claude Code plugin, distributed via the Cognine plugin marketplace.

---

## Changelog

### 1.0.3
- Migrated to the official Claude Code plugin-marketplace format (`.claude-plugin/marketplace.json` + `.claude-plugin/plugin.json`, flattened `commands/`, consolidated `hooks/hooks.json`). No longer installed via `install.ps1`/`install.sh` — see **Installation** below.
- `react-coding-quality-check-validator.py` gained a heuristic exhaustive-deps check: flags a `useState`/`useReducer` value that's read inside a `useEffect`/`useLayoutEffect` body but missing from its dependency array (the classic stale-closure bug). Setters/`dispatch` are correctly excluded (they're stable and never belong in deps), and locally-shadowed variables of the same name are excluded too. This is a regex heuristic, not full scope/AST analysis — it only tracks `useState`/`useReducer` values, not props or outer function references, so treat it as a hint to verify, not a guaranteed-complete check.

### 1.0.2
- Fixed `install.ps1`/`install.sh` silently reporting success while failing to merge hooks into a pre-existing `settings.json` that has a UTF-8 BOM — both now read/write settings.json and the fragment with explicit UTF-8 (BOM-tolerant) encoding, and report a real error (non-zero exit) instead of a false success banner if the merge fails
- Removed a dead, always-failing heredoc in `install.sh`'s Step 5 that caused the installer to crash on *every* run against a project with a pre-existing `settings.json`, on any OS — the merge now actually runs
- `uninstall.sh` now automatically removes this plugin's own hook entries from `settings.json` (matching by hook script filename, same as the installers' dedup check), leaving any other hooks/settings you have untouched, with a timestamped backup taken before any change; manual cleanup is only needed if the automatic attempt fails

### 1.0.1
- Fixed `import jsonf` typo in `react-coding-quality-check-validator.py` (was crashing the hook on every invocation)
- Hooks now read `tool_input.file_path` (falling back to `path`) instead of only `path`, matching the actual PostToolUse payload
- Hooks reconfigure stdout/stderr to UTF-8 and write their report to both, so violation output isn't lost or garbled on Windows terminals

### 1.0.0
- Initial release: 9 skills, 3 hooks, 3 slash commands

> Note: entries above referencing `install.ps1`/`install.sh`/`uninstall.sh` describe fixes
> made before this plugin was migrated to the official Claude Code plugin-marketplace
> format. Those scripts have since been removed — installation is now handled entirely
> by Claude Code itself (see **Installation** below).

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 9 | react-engineering-standards, react-architecture, react-security, react-performance, react-state-mgmt, react-accessibility, react-error-handling, react-dependency-governance, react-api-standards |
| 🔗 Hooks | 3 | react-coding-standards-validator, react-coding-quality-check-validator, react-coding-security-dependency-hook-validator |
| ⚡ Commands | 3 | react-coding-accessibility-audit-a11y, react-coding-architecture-audit-command, react-secure-coding-practices-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| react-engineering-standards | §2.1–2.3, §3.1–3.2, §4.1–4.3, §5.4 |
| react-architecture | §5, §5.1 |
| react-security | §5.2 |
| react-performance | §5.3 |
| react-state-mgmt | §5.5 |
| react-accessibility | §5.6 |
| react-error-handling | §5.7 |
| react-dependency-governance | §6, §7 |
| react-api-standards | §8 |

---

## Plugin directory structure

```
react-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                        ← Plugin manifest
├── README.md                              ← This file
│
├── skills/                                ← 9 skill files (Claude consults these automatically)
│   ├── react-engineering-standards/SKILL.md
│   ├── react-architecture/SKILL.md
│   ├── react-security/SKILL.md
│   ├── react-performance/SKILL.md
│   ├── react-state-mgmt/SKILL.md
│   ├── react-accessibility/SKILL.md
│   ├── react-error-handling/SKILL.md
│   ├── react-dependency-governance/SKILL.md
│   └── react-api-standards/SKILL.md
│
├── hooks/                                 ← PostToolUse hooks (Python 3.8+)
│   ├── hooks.json
│   ├── react-coding-standards-validator.py
│   ├── react-coding-quality-check-validator.py
│   └── react-coding-security-dependency-hook-validator.py
│
└── commands/                              ← 3 slash command definitions
    ├── react-coding-accessibility-audit-a11y.md
    ├── react-coding-architecture-audit-command.md
    └── react-secure-coding-practices-command.md
```

---

## Installation

This plugin is distributed through the **Cognine plugin marketplace**
(`cognine-plugin-marketplace`, defined in `.claude-plugin/marketplace.json` at the
repo root). Requires Python 3.8+ on PATH for the hook scripts.

**1. Add the marketplace** (once per machine — point at wherever this repo lives, a
local path or a git remote):
```bash
/plugin marketplace add /path/to/cognine-coe-coding-standards
```

**2. Install the plugin:**
```bash
/plugin install react-coding-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

That's it — no manual copying into `.claude/`, no hand-editing `settings.json`. Claude
Code loads the skills, hooks, and commands directly from the plugin's own directory.

To update, pull the latest changes into the marketplace repo and reinstall; to remove,
`/plugin uninstall react-coding-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

The three hooks activate whenever Claude writes or edits a React source file.
No action required — they run in the background and return violations to Claude
as feedback, which Claude then fixes before completing its response.

| Hook | Triggers on | Checks |
|---|---|---|
| react-coding-standards-validator | `.tsx`, `.ts`, `.jsx`, `.js` | Naming, structure, documentation (§2-§4) |
| react-coding-quality-check-validator | `.tsx`, `.ts`, `.jsx`, `.js` | Hook rules, effects, patterns, performance (§5.3-§5.5) |
| react-coding-security-dependency-hook-validator | `.tsx`, `.ts`, `.jsx`, `.js`, `package.json`, `.env` | Security, XSS, secrets, dependencies (§5.2, §6-§7) |

### Slash commands — invoke on demand

```bash
# Accessibility audit — WCAG 2.2 Level AA
/react-coding-standards-best-practices:react-coding-accessibility-audit-a11y AA

# Architecture review — all principles
/react-coding-standards-best-practices:react-coding-architecture-audit-command

# Architecture review — SOLID only
/react-coding-standards-best-practices:react-coding-architecture-audit-command SOLID

# Coding practices review — all domains
/react-coding-standards-best-practices:react-secure-coding-practices-command

# Coding practices review — security only
/react-coding-standards-best-practices:react-secure-coding-practices-command Security

# Coding practices review — performance only
/react-coding-standards-best-practices:react-secure-coding-practices-command Performance
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` — see repo root README |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` (not in subfolders) and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/<script>.py` and check stderr |
| Skills not being used | Skills are only loaded when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills (Claude reads automatically when relevant)

| Skill | Trigger conditions |
|---|---|
| react-engineering-standards | Naming, file structure, documentation tasks |
| react-architecture | Architecture review, SOLID patterns, module structure |
| react-security | Security, credentials, XSS prevention, RBAC |
| react-performance | Memoization, code splitting, virtualization, bundle size |
| react-state-mgmt | Redux, Zustand, RTK Query, state patterns |
| react-accessibility | ARIA, semantic HTML, WCAG, keyboard navigation |
| react-error-handling | Error Boundaries, error catching, logging, API errors |
| react-dependency-governance | Library selection, npm packages, dependency audit |
| react-api-standards | RTK Query, DTO pattern, service layer, API errors |

### Hooks (PostToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| react-coding-standards-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| react-coding-quality-check-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| react-coding-security-dependency-hook-validator.py | No violations | Violations found — Claude receives feedback and fixes |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| react-coding-accessibility-audit-a11y | Chat summary | None (read-only audit) |
| react-coding-architecture-audit-command | Chat summary | `architecture-audit-report.md` |
| react-secure-coding-practices-command | Chat summary | `coding-practices-review-report.md` |

---

## License

MIT — free to use, modify, and distribute within Cognine.
