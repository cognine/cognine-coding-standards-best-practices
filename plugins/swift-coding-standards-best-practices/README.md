# swift-coding-standards-best-practices

> Claude Code Plugin — SwiftUI Coding Standards
> Version 1.0.0

A Claude Code plugin that enforces the **SwiftUI Coding Standards** document
through continuously-active hooks and on-demand audit commands. All 15
components are derived from the official standards document and organised into
a single installable Claude Code plugin, distributed via the Cognine plugin
marketplace.

---

## Changelog

### 1.0.0
- Initial release: 10 skills, 2 hooks, 3 slash commands, generated from
  `Swift_UI_coding_standards 1 1.docx` by the `best-practices-to-plugin` skill.

---

## What's included

| Type | Count | Components |
|---|---|---|
| 📚 Skills | 10 | swift-engineering-principles, swift-naming-and-file-structure, swift-view-composition-layout, swift-state-lifecycle-mvvm, swift-performance-memory, swift-security-error-handling, swift-accessibility, swift-commenting-documentation, swift-dependency-governance, swift-review-testing-compliance |
| 🔗 Hooks | 2 | swift-view-architecture-validator, swift-security-quality-validator |
| ⚡ Commands | 3 | swift-architecture-audit-command, swift-security-audit-command, swift-compliance-checklist-command |

---

## Standards coverage

| Plugin Component | Standards Sections |
|---|---|
| swift-engineering-principles | §1.3, §1.4, §1.5 |
| swift-naming-and-file-structure | §2 (2.1–2.3) |
| swift-view-composition-layout | §3, §5.1, §5.4, §5.9, §6 |
| swift-state-lifecycle-mvvm | §5.2, §5.5, §5.10 |
| swift-performance-memory | §5.3, §5.6 |
| swift-security-error-handling | §5.7, §5.8 |
| swift-accessibility | §7 |
| swift-commenting-documentation | §4 (4.1–4.3) |
| swift-dependency-governance | §8, §9 |
| swift-review-testing-compliance | §10, §11, §12 |
| swift-view-architecture-validator.py | §1.4(a–d), §2.1, §3, §5.1, §5.2, §5.4, §5.10, §6 |
| swift-security-quality-validator.py | §1.4(g), §4.1, §5.7, §5.8, §7 |
| swift-architecture-audit-command | §2.3, §5.1–§5.6, §5.10, §6 |
| swift-security-audit-command | §5.7, §5.8 |
| swift-compliance-checklist-command | §12 (with §10, §11) |

---

## Plugin directory structure

```
swift-coding-standards-best-practices/
├── .claude-plugin/
│   └── plugin.json
├── README.md
├── skills/
│   ├── swift-engineering-principles/SKILL.md
│   ├── swift-naming-and-file-structure/SKILL.md
│   ├── swift-view-composition-layout/SKILL.md
│   ├── swift-state-lifecycle-mvvm/SKILL.md
│   ├── swift-performance-memory/SKILL.md
│   ├── swift-security-error-handling/SKILL.md
│   ├── swift-accessibility/SKILL.md
│   ├── swift-commenting-documentation/SKILL.md
│   ├── swift-dependency-governance/SKILL.md
│   └── swift-review-testing-compliance/SKILL.md
├── hooks/
│   ├── hooks.json
│   ├── swift-view-architecture-validator.py
│   └── swift-security-quality-validator.py
└── commands/
    ├── swift-architecture-audit-command.md
    ├── swift-security-audit-command.md
    └── swift-compliance-checklist-command.md
```

---

## Installation

```bash
# once per machine
/plugin marketplace add /path/to/cognine-coe-coding-standards

# install
/plugin install swift-coding-standards-best-practices@cognine-plugin-marketplace

# validate
/plugin validate .
```

---

## Using the plugin

### Hooks — run automatically on every Write/Edit

| Hook | Triggers on | Checks |
|---|---|---|
| swift-view-architecture-validator | `*.swift` | AnyView (§1.4a/§5.1), logic in `init()` (§1.4b/§5.2), network calls in Views (§1.4c/§5.10), `.onAppear` async (§1.4d/§5.2), root `GeometryReader` (§5.4), global `.animation()` (§6), ViewModel suffix (§2.1) |
| swift-security-quality-validator | `*.swift` | Force unwrap (§5.7/§5.8), sensitive data in UserDefaults (§5.7), non-HTTPS URLs (§5.7), hardcoded keys (§5.7), commented-out code (§4.1), icon-only button labels (§7) |

### Slash commands — invoke on demand

```bash
/swift-coding-standards-best-practices:swift-architecture-audit-command All
/swift-coding-standards-best-practices:swift-architecture-audit-command Lifecycle
/swift-coding-standards-best-practices:swift-security-audit-command Storage
/swift-coding-standards-best-practices:swift-compliance-checklist-command
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| Hooks not firing | Run `/plugin validate .` to confirm `hooks/hooks.json` is well-formed and the plugin is installed; check Python 3.8+ is on PATH |
| `python3: command not found` | Install Python 3.8+, or alias `python` to `python3`; on Windows, `hooks/hooks.json` may need `python` instead of `python3` |
| Slash commands not showing | Confirm `.md` files are flat under `commands/` and the plugin shows as installed via `/plugin list` |
| Hook exits with code 1 (crash) | Run the script directly: `echo '{}' \| python3 hooks/swift-view-architecture-validator.py` and check stderr |
| Skills not being used | Skills load only when Claude identifies a relevant task; no configuration needed |

---

## Component reference

### Skills

| Skill | Trigger conditions |
|---|---|
| swift-engineering-principles | Standards overview, mandatory vs recommended |
| swift-naming-and-file-structure | Naming Views/ViewModels, folder placement |
| swift-view-composition-layout | View bodies, AnyView, layout, animation, previews |
| swift-state-lifecycle-mvvm | Property wrappers, `.task`/`.onAppear`, MVVM |
| swift-performance-memory | Re-renders, retain cycles, large lists |
| swift-security-error-handling | Keychain, HTTPS, force unwrap, do-catch |
| swift-accessibility | Labels, Dynamic Type, VoiceOver |
| swift-commenting-documentation | Comments, `///`, project docs |
| swift-dependency-governance | Adding libraries, UIKit mixing |
| swift-review-testing-compliance | Pre-PR/release gates, testing, compliance |

### Hooks (PostToolUse — exit 0 = pass / exit 2 = violations returned to Claude)

| Script | Exit 0 | Exit 2 |
|---|---|---|
| swift-view-architecture-validator.py | No violations / non-Swift file | Architecture violations listed with §refs |
| swift-security-quality-validator.py | No violations / non-Swift file | Security/quality violations listed with §refs |

### Commands

| Command | Output | Report file |
|---|---|---|
| swift-architecture-audit-command | Architecture audit report in chat | None |
| swift-security-audit-command | Security & error-handling audit report | None |
| swift-compliance-checklist-command | §12 pass/fail checklist report | None |

---

## License

MIT — free to use, modify, and distribute within Cognine.
