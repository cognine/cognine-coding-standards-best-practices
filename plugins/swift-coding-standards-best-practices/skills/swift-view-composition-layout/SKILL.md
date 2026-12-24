---
name: swift-view-composition-layout
description: >
  Apply this skill when writing or reviewing SwiftUI view bodies: conditional
  views (if/else vs ZStack + opacity), AnyView, @ViewBuilder, view identity,
  layout (stacks, GeometryReader, LazyVStack, Spacer, modifier order), animation
  and gestures, or SwiftUI previews. Trigger on questions like "why does my
  view lose state?", "how should I lay this out?", "how do I animate this?",
  or "how should I write previews?".
---

# SwiftUI View Composition, Layout, Animation & Previews

Covers: view/UI composition, view identity, layout system, animation &
interaction, previews — mapped to §3, §5.1, §5.4, §5.9 and §6 of the SwiftUI
Coding Standards document.

---

## §3 / §5.1 View Composition & Identity

- Prefer `ZStack` + `opacity` over `if/else` to preserve state.
- Avoid `AnyView` — it breaks SwiftUI diffing optimisation.
- Use `@ViewBuilder` for multiple return types.
- Maintain stable identity for dynamic views.
- Keep Views lightweight.

```swift
// ❌
func content() -> AnyView { isOn ? AnyView(A()) : AnyView(B()) }

// ✅
@ViewBuilder func content() -> some View {
    if isOn { A() } else { B() }
}

// ✅ state-preserving toggle (§5.1)
ZStack { A().opacity(isOn ? 1 : 0); B().opacity(isOn ? 0 : 1) }
```

## §5.4 Layout System

| Rule | Example |
|---|---|
| Modifier order Outer → Inner | padding/frame/background arranged outside-in |
| No root-level `GeometryReader` | wrap only the small view that needs size |
| `LazyVStack`/`LazyHStack` for large lists | — |
| `.frame(maxWidth: .infinity)` over excessive `Spacer()` | — |
| Avoid deeply nested stacks | extract subviews |

```swift
// ❌
var body: some View { GeometryReader { g in Content(width: g.size.width) } }
// ✅
var body: some View { Content() }   // GeometryReader only on an inner, small view
```

## §6 Animation & Interaction

- Avoid global `.animation()`; use `withAnimation {}`.
- Use `.transition(.asymmetric())` for differing insert/remove transitions.
- Handle gestures properly.

```swift
// ❌ .animation(.easeIn)
// ✅ withAnimation(.easeIn) { isExpanded.toggle() }
```

## §5.9 SwiftUI Preview Guidelines

- Use `.constant()` for preview data (bindings).
- No API/network calls in previews; use mock data.
- Keep previews lightweight and fast.
- Cover multiple UI states.

```swift
#Preview { ToggleRow(isOn: .constant(true)) }
```

---

### View Composition Checklist (per component / PR)

| Check | Status |
|---|---|
| No `AnyView` (§5.1) | ☐ |
| `@ViewBuilder` used for multiple view types (§5.1) | ☐ |
| State preserved via ZStack + opacity where needed (§5.1) | ☐ |
| Stable identity for dynamic views (§5.1) | ☐ |
| No root `GeometryReader` (§5.4) | ☐ |
| Lazy stacks for large lists (§5.4) | ☐ |
| Frame/maxWidth used rather than excess Spacer (§5.4) | ☐ |
| No global `.animation()`; `withAnimation` used (§6) | ☐ |
| Previews use mock data, `.constant()`, cover states (§5.9) | ☐ |
