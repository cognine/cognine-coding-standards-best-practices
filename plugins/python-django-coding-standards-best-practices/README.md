# dj

Short Claude Code plugin for Python and Django standards.

It includes six standards skills, three on-demand commands, and three automatic
`PostToolUse` validators. The standards are based on the supplied Python and Django
documents.

## Commands

| Command | Purpose | Arguments |
|---|---|---|
| `/dj:a` | Full coding-standards audit | `naming`, `architecture`, `security`, `all` |
| `/dj:api` | Django REST Framework design review | `viewset`, `serializer`, `permission`, `routing`, `all` |
| `/dj:q` | Quality and release gate | `local`, `ci`, `release` |

Examples:

```text
/dj:a all
/dj:api serializer
/dj:q release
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
