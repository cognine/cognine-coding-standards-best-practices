---
name: swift-security-error-handling
description: >
  Apply this skill when handling secrets, storage, networking security, input
  validation, force unwrapping, or errors in SwiftUI/iOS code. Trigger on
  "where do I store this token?", "UserDefaults or Keychain?", "can I use
  force unwrap?", "how should I handle API failure?", "http or https?", or when
  reviewing Swift code for security and error-handling issues.
---

# SwiftUI Secure Coding & Error Handling

Covers: secure coding expectations and error-handling standards — mapped to
§5.7 and §5.8 of the SwiftUI Coding Standards document.

---

## §5.7 Secure Coding Expectations

| Rule | Do |
|---|---|
| Sensitive data | Never in `UserDefaults`; use Keychain |
| API keys | Do not expose in the app |
| Network | HTTPS for all calls; handle secure communication properly |
| Input | Validate all user inputs |
| Optionals | Avoid force unwrapping (`!`) |

```swift
// ❌
UserDefaults.standard.set(token, forKey: "authToken")
let url = URL(string: "http://api.example.com")!
// ✅
try keychain.save(token, for: "authToken")
guard let url = URL(string: "https://api.example.com") else { throw APIError.invalidURL }
```

## §5.8 Error Handling Standards

- Avoid force unwrapping (`!`).
- Use `do-catch` for async operations.
- Handle API failures gracefully.
- Provide user-friendly error messages.
- Log errors for debugging and monitoring.

```swift
// ❌
let users = try! await service.fetchUsers()
// ✅
do { users = try await service.fetchUsers() }
catch { errorMessage = "Couldn't load users. Please try again."; logger.error("\(error)") }
```

---

### Security & Error Handling Checklist (per PR)

| Check | Status |
|---|---|
| No sensitive data in `UserDefaults`; Keychain used (§5.7) | ☐ |
| No API keys exposed in the app (§5.7) | ☐ |
| All network calls use HTTPS (§5.7) | ☐ |
| User input validated (§5.7) | ☐ |
| No force unwrapping (§5.7, §5.8) | ☐ |
| `do-catch` around async operations (§5.8) | ☐ |
| API failures handled gracefully (§5.8) | ☐ |
| User-friendly error messages (§5.8) | ☐ |
| Errors logged (§5.8) | ☐ |
