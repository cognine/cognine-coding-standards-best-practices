# java-springboot-coding-standards-best-practices

> Claude Code Plugin — Coding Standards & Best Practices (Java and Spring Boot)
> Version 1.0.0

A Claude Code plugin that enforces the **Coding Standards & Best Practices
(Java and Spring Boot)** document through continuously-active hooks and
on-demand audit commands. All 16 components are derived from the official
standards document and organised into a single installable Claude Code
plugin, distributed via the Cognine plugin marketplace.

---

## Changelog

### 1.0.0
- Initial release: 10 skills, 3 hooks, 3 slash commands, generated from
  `Coding_Standards_OpenSource_Java_and_Springboot.docx` by the
  `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 10 | java-springboot-engineering-principles, java-springboot-naming-and-file-structure, java-springboot-commenting-documentation, java-springboot-architecture-and-layers, java-springboot-rest-api-design, java-springboot-security, java-springboot-dependency-governance, java-springboot-linting-formatting, java-springboot-code-review-quality-gates, java-springboot-testing-standards |
| 🔗 Hooks | 3 | java-springboot-naming-structure-validator, java-springboot-code-quality-validator, java-springboot-security-validator |
| ⚡ Commands | 3 | java-springboot-architecture-audit-command, java-springboot-security-audit-command, java-springboot-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| java-springboot-engineering-principles | §1.3, §1.4 (incl. Java Specific Coding Standards), §1.5 (incl. Spring Boot Recommended Practices) |
| java-springboot-naming-and-file-structure | §2 (2.1–2.3), §3 (3.1–3.2) |
| java-springboot-commenting-documentation | §4 (4.1–4.3) |
| java-springboot-architecture-and-layers | §5.1, §5.2, §5.3 |
| java-springboot-rest-api-design | §5.4 |
| java-springboot-security | §5.5 |
| java-springboot-dependency-governance | §6, §7 |
| java-springboot-linting-formatting | §8.1 |
| java-springboot-code-review-quality-gates | §9 (9.1–9.3) |
| java-springboot-testing-standards | §10 (10.1–10.2) |
| java-springboot-naming-structure-validator.py | §2.1, §2.3, §3.1, §3.2 |
| java-springboot-code-quality-validator.py | §1.4, §5.2 |
| java-springboot-security-validator.py | §5.5 |
| java-springboot-architecture-audit-command | §2.3, §5.1, §5.2, §5.3 |
| java-springboot-security-audit-command | §5.5 |
| java-springboot-compliance-checklist-command | §11 |

---

## Plugin directory structure

```
java-springboot-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json                        ← Plugin manifest
├── README.md                              ← This file
│
├── skills/                                ← 10 skill files (Claude consults these automatically)
│   ├── java-springboot-engineering-principles/SKILL.md
│   ├── java-springboot-naming-and-file-structure/SKILL.md
│   ├── java-springboot-commenting-documentation/SKILL.md
│   ├── java-springboot-architecture-and-layers/SKILL.md
│   ├── java-springboot-rest-api-design/SKILL.md
│   ├── java-springboot-security/SKILL.md
│   ├── java-springboot-dependency-governance/SKILL.md
│   ├── java-springboot-linting-formatting/SKILL.md
│   ├── java-springboot-code-review-quality-gates/SKILL.md
│   └── java-springboot-testing-standards/SKILL.md
│
├── hooks/                                 ← PostToolUse hooks (Python 3.8+)
│   ├── hooks.json
│   ├── java-springboot-naming-structure-validator.py
│   ├── java-springboot-code-quality-validator.py
│   └── java-springboot-security-validator.py
│
└── commands/                              ← 3 slash command definitions
    ├── java-springboot-architecture-audit-command.md
    ├── java-springboot-security-audit-command.md
    └── java-springboot-compliance-checklist-command.md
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
/plugin install java-springboot-coding-standards-best-practices@cognine-plugin-marketplace
```

**3. Verify:**
```bash
/plugin validate .
```

To update, pull the latest changes into the marketplace repo and reinstall;
to remove, `/plugin uninstall java-springboot-coding-standards-best-practices`.

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| java-springboot-naming-structure-validator | `.java` | File name matches public class, PascalCase classes, suffix/annotation agreement, controllers must not call repositories directly (§2.1, §2.3, §3.1, §3.2) |
| java-springboot-code-quality-validator | `.java` | Wildcard imports, empty catch blocks, file length, field injection (`@Autowired` on fields), `@Lazy` circular-dependency workarounds (§1.4, §5.2) |
| java-springboot-security-validator | `.java` | Hardcoded credentials, SQL built via string concatenation, wildcard CORS, `@RequestBody` missing `@Valid` (§5.5) |

### Slash commands — invoke on demand

```bash
# Architecture, DI & layering review
/java-springboot-coding-standards-best-practices:java-springboot-architecture-audit-command
/java-springboot-coding-standards-best-practices:java-springboot-architecture-audit-command DependencyInjection
/java-springboot-coding-standards-best-practices:java-springboot-architecture-audit-command Layering

# Security review
/java-springboot-coding-standards-best-practices:java-springboot-security-audit-command
/java-springboot-coding-standards-best-practices:java-springboot-security-audit-command Credentials
/java-springboot-coding-standards-best-practices:java-springboot-security-audit-command AuthNAuthZ

# Full pre-release compliance checklist (mirrors §11 exactly)
/java-springboot-coding-standards-best-practices:java-springboot-compliance-checklist-command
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
| java-springboot-engineering-principles | Baseline style, Java-specific conventions, Spring Boot recommended patterns |
| java-springboot-naming-and-file-structure | Naming, package placement, file-type suffixes, layer separation |
| java-springboot-commenting-documentation | Javadoc, endpoint docs, package-info.java, required project docs |
| java-springboot-architecture-and-layers | SOLID/DI, constructor vs. field injection, layer responsibilities |
| java-springboot-rest-api-design | HTTP methods, URI naming, versioning, response codes/envelope, pagination |
| java-springboot-security | Credentials, Spring Security, JWT, password storage, CORS/CSRF, input validation |
| java-springboot-dependency-governance | Library selection, approved/avoided libraries |
| java-springboot-linting-formatting | Checkstyle/SpotBugs/SonarQube/ArchUnit tooling |
| java-springboot-code-review-quality-gates | PR size/reviewers/branch strategy, CI/CD gates, coverage thresholds |
| java-springboot-testing-standards | Unit/integration/contract/E2E/mutation test conventions |

### Hooks (PostToolUse — fire automatically)

| Hook | Exit 0 | Exit 2 |
|---|---|---|
| java-springboot-naming-structure-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| java-springboot-code-quality-validator.py | No violations | Violations found — Claude receives feedback and fixes |
| java-springboot-security-validator.py | No violations | Violations found — Claude receives feedback and fixes |

### Slash commands (on-demand)

| Command | Output | Report file |
|---|---|---|
| java-springboot-architecture-audit-command | Chat summary | None (read-only audit) |
| java-springboot-security-audit-command | Chat summary | None (read-only audit) |
| java-springboot-compliance-checklist-command | Chat summary | None (read-only audit) |

---

## License

MIT — free to use, modify, and distribute within Cognine.
