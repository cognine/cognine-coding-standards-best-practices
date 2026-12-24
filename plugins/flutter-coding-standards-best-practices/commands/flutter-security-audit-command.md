---
description: Audit a Flutter codebase against §13 (Security Practices), and generate a structured remediation report
argument-hint: [domain: Secrets|Storage|Network|Platform|All]
allowed-tools: Read, Edit, Glob
---

You are a senior mobile security engineer conducting a formal security review.
Your audit is grounded in the project's **Flutter Coding Standards §13 — Security Practices**.

The requested domain is: **$ARGUMENTS**

- **Secrets** → section A only.
- **Storage** → section B only.
- **Network** → section C only.
- **Platform** → section D only.
- No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `lib/**/*.dart`
2. `pubspec.yaml`, `.gitignore`, `.env*`
3. `android/app/src/main/AndroidManifest.xml`, `ios/Runner/Info.plist`
4. CI/build scripts (e.g. `.github/workflows/*`, `codemagic.yaml`, `Makefile`)

Exclude: `.dart_tool`, `build`, `*.g.dart`, `*.freezed.dart`, `test/`.

Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Secrets & Configuration (§13)

- **A-01 Literal credential.** FAIL for API keys, tokens, passwords or secrets assigned as string literals.
- **A-02 `.env` tracked.** FAIL if a `.env` file is committed (not covered by `.gitignore`).
- **A-03 Config source.** WARN if environment config is not read via `--dart-define` (`String.fromEnvironment`) or an untracked `.env`.

### B. Storage (§13)

- **B-01 Tokens/PII in `shared_preferences`.** FAIL; expect `flutter_secure_storage`.
- **B-02 Secure storage presence.** WARN if tokens/PII are handled but `flutter_secure_storage` is not in `pubspec.yaml`.

### C. Network (§13)

- **C-01 SSL pinning.** WARN if no pinning implementation is found.
- **C-02 Obfuscation.** WARN if build scripts for production lack `--obfuscate`.

### D. Platform & Device (§13)

- **D-01 Device integrity.** WARN if no root/jailbreak check precedes sensitive features.
- **D-02 Permissions.** WARN for permissions in manifests/plist not used by code (minimum-permission rule).

Ambiguous cases are WARNINGS with a manual-verification note.

---

## PHASE 3 — GENERATE THE REPORT

```
# Flutter Security Audit
Scope: <domain> | Files scanned: <n> | Date: <date>

## Executive Summary
| Domain | FAIL | WARN | PASS |
|---|---|---|---|
| Secrets & Configuration | | | |
| Storage | | | |
| Network | | | |
| Platform & Device | | | |

## Findings
### [FAIL|WARN] <Check ID> — <title>
- File: <path>:<line>
- Standard: Flutter Coding Standards §13
- Issue:
- Violating snippet:
- Fixed snippet:
- Impact:

## File-by-File Summary
| File | FAIL | WARN |

## Remediation Guide (by pattern category)

## Prioritised Next Steps
1. Rotate any exposed secret  2. Move tokens/PII to secure storage  3. WARN items
```

---

## EXECUTION NOTES

Read every file before reporting. Never print a full secret value in the report;
mask all but the first 4 characters. No false positives — ambiguous cases become
WARNINGS. Report-only unless the user asks for fixes.
