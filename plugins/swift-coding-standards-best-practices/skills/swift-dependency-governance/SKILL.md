---
name: swift-dependency-governance
description: >
  Apply this skill when adding, choosing or reviewing third-party libraries or
  Swift packages in a SwiftUI iOS project: networking, image loading, Combine,
  persistence, and what to avoid (deprecated packages, UIKit wrappers). Trigger
  on "which library should I use for networking/images/storage?", "can I add
  this package?", "can I mix UIKit in?".
---

# SwiftUI Dependency Governance

Covers: approved libraries and libraries to avoid — mapped to §8 and §9 of the
SwiftUI Coding Standards document.

---

## §8 Approved Libraries

| Category | Library | Purpose |
|---|---|---|
| Networking | URLSession / Alamofire | API calls |
| Image Loading | Kingfisher / SDWebImageSwiftUI | Async images |
| Combine | Combine Framework | Reactive streams |
| Persistence | CoreData / Realm | Local storage |

Libraries must come from trusted repositories, be actively maintained and have
passed vulnerability scans.

## §9 Libraries to Avoid

- Deprecated Swift packages.
- Large UI frameworks (UIKit wrappers used unnecessarily).
- Direct UIKit mixing unless required.

```swift
// ❌ unnecessary UIKit bridge for a plain label
struct LabelWrapper: UIViewRepresentable { ... }
// ✅
Text("Hello")
```

---

### Dependency Checklist (per PR)

| Check | Status |
|---|---|
| New library is on the approved list (§8) | ☐ |
| Library is from a trusted, maintained source and vulnerability-scanned (§8) | ☐ |
| Package is not deprecated (§9) | ☐ |
| No unnecessary UIKit wrapper or UIKit mixing (§9) | ☐ |
