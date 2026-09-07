# Cognine C# Coding Standards — Claude Plugin

This plugin turns *C# Coding Standards & Best Practices Guide — Cognine, AzureApps Practice,
v1.0* into something Claude actively follows and enforces, instead of a PDF nobody re-reads.

It has two halves:

- **Skills** — guidance Claude consults *proactively* while writing, generating, or reviewing
  C# (naming, formatting, architecture, testing, docs, libraries, branching, security).
  Skills shape what Claude produces in the first place.
- **Hooks** — automated scripts that run on specific tool calls (`git commit`, `git branch`,
  `dotnet add package`, editing a `.cs`/`.csproj` file) and **block** the call outright when it
  violates Section 4 (Approved Libraries), Section 6 (Branching & Merging), or Section 8
  (Security Practices). Hooks are the backstop for the sections where a mistake is expensive
  and shouldn't rely on Claude remembering the rule every single time.

## Layout

```
cognine-csharp-coding-standards/
├── .claude-plugin/
│   └── plugin.json
├── skills/
│   ├── csharp-naming-conventions/SKILL.md
│   ├── csharp-syntax-formatting/SKILL.md
│   ├── csharp-folder-structure/SKILL.md
│   ├── csharp-comments-documentation/SKILL.md
│   ├── csharp-architecture-design/SKILL.md
│   ├── csharp-linting-ci/SKILL.md
│   ├── csharp-approved-libraries/SKILL.md
│   ├── csharp-unit-testing/SKILL.md
│   ├── csharp-branching-strategy/SKILL.md
│   └── csharp-security-practices/SKILL.md
├── hooks/
│   ├── hooks.json
│   └── scripts/
│       ├── check_git_commit_message.py
│       ├── check_branch_name.py
│       ├── check_approved_libraries.py
│       └── check_security_practices.py
├── commands/
│   ├── csharp-review.md      (/csharp-review — full standards audit of current changes)
│   └── csharp-scaffold.md    (/csharp-scaffold <SolutionName> — new Clean Architecture solution)
└── README.md
```

## Document section → plugin component map

| Standards doc section | Component | Type |
|---|---|---|
| 1.1–1.4 Naming Conventions | `csharp-naming-conventions` | Skill |
| 1.5 Syntax Formatting | `csharp-syntax-formatting` | Skill |
| 1.6 Folder & File Structure | `csharp-folder-structure` | Skill + `/csharp-scaffold` |
| 2. Commenting & Documentation | `csharp-comments-documentation` | Skill |
| 3. Architecture & Design Principles | `csharp-architecture-design` | Skill |
| 4. Approved Libraries | `csharp-approved-libraries` (skill) + `check_approved_libraries.py` | Skill + Hook |
| 5. Linting, Hinting & Automated Formatting | `csharp-linting-ci` | Skill |
| 6. Branching and Merging Standards | `csharp-branching-strategy` (skill) + `check_git_commit_message.py` + `check_branch_name.py` | Skill + Hooks |
| 7. Unit Testing Conventions | `csharp-unit-testing` | Skill |
| 8. Security Practices | `csharp-security-practices` (skill) + `check_security_practices.py` | Skill + Hook |
| Appendix A / general review | `/csharp-review` command | Command |

## What each hook actually does

| Hook script | Fires on | Blocks when |
|---|---|---|
| `check_git_commit_message.py` | `git commit` (Bash) | Message isn't Conventional Commits format, or is a placeholder like "wip"/"fixed stuff"/a bare ticket ID (Sec. 6.2). |
| `check_branch_name.py` | `git checkout -b` / `git switch -c` / `git branch <name>` (Bash) | Branch name doesn't match `feature\|bugfix\|hotfix/{TICKET}-{description}` or `release/{semver}` (Sec. 6.1). |
| `check_approved_libraries.py` | `dotnet add package ...` (Bash), or editing/writing a `.csproj` | Package is a known duplicate of an already-approved library (e.g. `Newtonsoft.Json` vs. `System.Text.Json`) (Sec. 4). Unknown-but-not-duplicate packages are allowed with an informational note, since Section 4's list isn't exhaustive of every legitimate NuGet package. |
| `check_security_practices.py` | Writing/editing a `.cs`/`.cshtml`/`.razor` file | The new content contains a likely hardcoded secret, or SQL built via string interpolation/concatenation instead of parameters (Sec. 8.1, 8.3). |

All hooks **fail open** on malformed/unexpected input (they exit 0 rather than blocking
something they can't parse), and all blocking messages explain exactly which standards-doc
section was violated and how to fix it, so Claude can immediately correct itself and retry —
you shouldn't need to intervene manually in the common case.

The security and library hooks are deliberately **heuristic**, not a replacement for real SAST
(Snyk/SonarQube per Sec. 8.5) — they catch the obvious, common mistakes fast and locally.

## Installing

1. Copy this `cognine-csharp-coding-standards/` folder into your Claude Code plugins directory
   (or add it to your team's internal plugin marketplace).
2. Enable the plugin for the C# repo(s) you want it applied to.
3. Skills load automatically when relevant; hooks run automatically on the matching tool calls
   — no extra configuration needed.
4. Optionally run `/csharp-review` on any branch to get a full standards audit, or
   `/csharp-scaffold MyApp` to start a brand-new solution with the folder structure and
   analyser settings already wired up.

## Maintaining this plugin

If Cognine's standards document is revised (new approved library, changed coverage
threshold, etc.), update the corresponding `SKILL.md` **and**, if the change affects an
automated check, the matching script in `hooks/scripts/`. The two are meant to stay in sync:
the skill is what Claude reads to do the right thing by default; the hook is what catches it
if that doesn't happen.
