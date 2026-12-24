---
name: flutter-security-dependencies-tooling
description: >
  Apply this skill when working on Flutter app security, choosing packages, or
  configuring linting/formatting/CI tooling. Use it when a user asks where to
  store tokens or API keys, how to configure environment values, whether a
  package is approved (dio, riverpod, go_router, freezed...), which libraries to
  avoid, how to set up flutter_lints/analysis_options.yaml, or which scanning and
  crash-reporting tools to use. Also trigger when reviewing pubspec.yaml changes.
---

# Flutter Security, Dependencies & Tooling

Covers: approved/avoided libraries, linting & tooling, security practices —
mapped to the unnumbered "Commonly Used & Approved Libraries/Dependencies"
section, §11, §12 (12.1) and §13 of the Flutter Coding Standards document.

---

## Approved libraries (unnumbered section before §11)

| Category | Library |
|---|---|
| DI / Service Locator | riverpod / get_it |
| Networking | dio / http |
| JSON | json_serializable / freezed |
| Async / Reactive | rxdart |
| Local Storage | shared_preferences / isar |
| Navigation | go_router |

Libraries must come from trusted repositories, be actively maintained, and pass
vulnerability scans.

## Libraries to avoid (§11)

Deprecated Android APIs, heavy reflection-based libraries, blocking IO libraries.

## Linting & tooling (§12.1, mandatory)

| Category | Tool |
|---|---|
| Linting | `flutter_lints` (or `very_good_analysis`) |
| Formatting | `dart format` |
| Static analysis | `dart analyze` |
| Security scanning | `dart pub audit` |
| Dependency management | `dart pub` |
| Profiling | Flutter DevTools |
| Environment control | `fvm` |
| CI | GitHub Actions / Codemagic |
| Error tracking | Sentry / Firebase Crashlytics |

## Security practices (§13)

| Rule | How |
|---|---|
| No secrets in VCS | keys/tokens/credentials never committed |
| Config | `--dart-define` or git-ignored `.env` |
| Tokens & PII | `flutter_secure_storage` |
| Reverse engineering | `--obfuscate` in production builds |
| MITM | SSL pinning |
| Device integrity | check root/jailbreak before sensitive features |
| Permissions | request the absolute minimum in platform config |

```dart
// ❌
const apiKey = 'sk_live_abcdef123456';
await prefs.setString('token', jwt);
// ✅
const apiKey = String.fromEnvironment('API_KEY');
await const FlutterSecureStorage().write(key: 'token', value: jwt);
```

---

### Security / Dependency / Tooling Checklist (per PR)

| Check | Status |
|---|---|
| No credentials committed; `--dart-define`/`.env` used (§13) | ☐ |
| Tokens/PII in `flutter_secure_storage` (§13) | ☐ |
| `--obfuscate` on production builds (§13) | ☐ |
| SSL pinning implemented (§13) | ☐ |
| Root/jailbreak check before sensitive features (§13) | ☐ |
| Minimal platform permissions (§13) | ☐ |
| New packages are on the approved list and vulnerability-scanned | ☐ |
| No avoided library types (§11) | ☐ |
| `flutter_lints` configured; `dart format`/`dart analyze` clean (§12.1) | ☐ |
| `dart pub audit` run (§12.1) | ☐ |
