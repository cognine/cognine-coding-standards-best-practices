---
name: swift-accessibility
description: >
  Apply this skill when building or reviewing SwiftUI UI for accessibility:
  accessibility labels on buttons, semantic roles, combining accessibility
  elements, Dynamic Type. Trigger on "make this accessible", "VoiceOver",
  "icon-only button", "Dynamic Type support", or any SwiftUI UI review.
---

# SwiftUI Accessibility Standards

Covers: accessibility rules — mapped to §7 (and mandatory standard §1.4g,
quality gate §10) of the SwiftUI Coding Standards document. Accessibility is
mandatory.

---

## §7 Accessibility Standards

- Add accessibility labels to buttons.
- Use semantic roles.
- Combine accessibility elements.
- Support Dynamic Type.

```swift
// ❌
Button { close() } label: { Image(systemName: "xmark") }

// ✅
Button { close() } label: { Image(systemName: "xmark") }
    .accessibilityLabel("Close")

// ✅ combine related elements into one
VStack { Text(name); Text(role) }.accessibilityElement(children: .combine)

// ✅ Dynamic Type — use text styles, not fixed sizes
Text(title).font(.headline)
```

---

### Accessibility Checklist (per component / PR)

| Check | Status |
|---|---|
| Buttons (esp. icon-only) have accessibility labels (§7) | ☐ |
| Semantic roles/traits used (§7) | ☐ |
| Related elements combined (§7) | ☐ |
| Dynamic Type supported (§7) | ☐ |
