# Cognine Plugin Marketplace

Internal Claude Code plugin marketplace for Cognine. This repo is both the marketplace
catalog (`.claude-plugin/marketplace.json`) and the home for the plugins it lists —
each plugin lives in its own folder under `plugins/`.

## Structure

```
cognine-coe-coding-standards/
├── .claude-plugin/
│   └── marketplace.json
└── plugins/
    ├── react-coding-standards-best-practices/
    │   ├── .claude-plugin/plugin.json
    │   ├── skills/
    │   ├── commands/
    │   ├── hooks/
    │   └── README.md
    ├── expressjs-coding-standards-best-practices/
    │   ├── .claude-plugin/plugin.json
    │   ├── skills/
    │   ├── commands/
    │   ├── hooks/
    │   └── README.md
    ├── angular-coding-standards-best-practices/
    │   ├── .claude-plugin/plugin.json
    │   ├── skills/
    │   ├── commands/
    │   ├── hooks/
    │   └── README.md
    ├── java-springboot-coding-standards-best-practices/
    │   ├── .claude-plugin/plugin.json
    │   ├── skills/
    │   ├── commands/
    │   ├── hooks/
    │   └── README.md
    └── vuejs-coding-standards-best-practices/
        ├── .claude-plugin/plugin.json
        ├── skills/
        ├── commands/
        ├── hooks/
        └── README.md
```

## Available plugins

| Plugin | Description |
|---|---|
| [react-coding-standards-best-practices](plugins/react-coding-standards-best-practices/README.md) | React coding standards & best practices — skills, PostToolUse hooks, and audit slash commands |
| [expressjs-coding-standards-best-practices](plugins/expressjs-coding-standards-best-practices/README.md) | Express.js coding standards & best practices — skills, PostToolUse hooks, and audit slash commands |
| [angular-coding-standards-best-practices](plugins/angular-coding-standards-best-practices/README.md) | Angular coding standards & best practices — skills, PostToolUse hooks, and audit slash commands |
| [java-springboot-coding-standards-best-practices](plugins/java-springboot-coding-standards-best-practices/README.md) | Java and Spring Boot coding standards & best practices — skills, PostToolUse hooks, and audit slash commands |
| [vuejs-coding-standards-best-practices](plugins/vuejs-coding-standards-best-practices/README.md) | Vue.js coding standards & best practices — skills, PostToolUse hooks, and audit slash commands |

## Using this marketplace

**Add it** (local path shown; a git remote URL works the same way):
```bash
/plugin marketplace add /path/to/cognine-coe-coding-standards
```

**Install a plugin from it:**
```bash
/plugin install react-coding-standards-best-practices@cognine-plugin-marketplace
/plugin install expressjs-coding-standards-best-practices@cognine-plugin-marketplace
/plugin install angular-coding-standards-best-practices@cognine-plugin-marketplace
/plugin install java-springboot-coding-standards-best-practices@cognine-plugin-marketplace
/plugin install vuejs-coding-standards-best-practices@cognine-plugin-marketplace
```

**Validate before publishing changes:**
```bash
/plugin validate .
```

## Adding a new plugin

1. Create a new folder under `plugins/<plugin-name>/` with its own `.claude-plugin/plugin.json`
   and the standard `skills/`, `commands/`, `agents/`, `hooks/` subfolders it needs.
2. Add an entry for it to the `plugins` array in `.claude-plugin/marketplace.json`
   (`name` + `source: "./plugins/<plugin-name>"` at minimum).
3. Run `/plugin validate .` from the repo root before pushing.

## Windows note

Hook `command` entries in this repo currently invoke `python3`. If a hook silently
doesn't fire on a Windows machine, `python3` likely isn't on PATH there — change the
affected plugin's `hooks/hooks.json` to call `python` instead (or add a small
cross-platform launcher script referenced via `${CLAUDE_PLUGIN_ROOT}`).
