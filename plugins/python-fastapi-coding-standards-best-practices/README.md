# fa

Short Claude Code plugin for Python and FastAPI standards.

It includes six standards skills, three on-demand commands, and three automatic
`PostToolUse` validators. Python rules come from the supplied standards documents;
FastAPI-specific guidance is the matching engineering addendum.

## Commands

| Command | Purpose | Arguments |
|---|---|---|
| `/fa:a` | Full coding-standards audit | `naming`, `typing`, `docs`, `all` |
| `/fa:ar` | FastAPI architecture review | `routers`, `services`, `repositories`, `di`, `all` |
| `/fa:s` | Security and release review | `local`, `ci`, `release` |

Examples:

```text
/fa:a all
/fa:ar services
/fa:s release
```

The hooks run automatically after Claude writes or edits files. Python must be
available as `python` on `PATH`.

## Install

From the marketplace repository root in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\install-python-standards.ps1
```

Then run `/reload-plugins` in any Claude Code session that was already open.

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall-python-standards.ps1
```
