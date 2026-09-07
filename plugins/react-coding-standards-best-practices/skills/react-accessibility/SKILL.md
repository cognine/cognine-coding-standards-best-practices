---
name: react-accessibility
description: >
  Apply this skill whenever working on React.js projects that require guidance on
  accessibility (a11y) standards and implementation. Use this when a user asks about
  semantic HTML usage, ARIA roles and attributes, keyboard navigation support, heading
  hierarchy, alt text for images, accessible form IDs, or general WCAG compliance in
  React. Also trigger when reviewing React components for accessibility issues, when
  auditing UI code for screen reader compatibility, or when a user asks how to make a
  component or page more accessible. Trigger even if the user says "a11y" instead of
  "accessibility".
---

# React Accessibility Standards

Covers: Semantic HTML, ARIA roles, keyboard navigation, accessible IDs, image alt text,
and heading hierarchy — mapped to section 5.6 of the React Coding Standards.

---

## 5.6 Accessibility Standards

Accessibility must be treated as a first-class concern, not a post-release audit item.
All React components and pages must meet the standards below. These align with WCAG 2.1
Level AA requirements.

---

### Semantic HTML

Use native HTML landmark and sectioning elements to give pages meaningful structure that
assistive technologies can interpret. Do not substitute generic `<div>` and `<span>`
elements where a semantic element exists.

| Use | Instead of |
|---|---|
| `<main>` | `<div id="main">` |
| `<nav>` | `<div class="nav">` |
| `<section>` | `<div class="section">` |
| `<article>` | `<div class="post">` |
| `<header>` / `<footer>` | `<div class="header">` |
| `<button>` | `<div onClick={…}>` |
| `<a href="…">` | `<span onClick={…}>` |

```tsx
// ❌ No semantic structure
<div className="layout">
  <div className="nav">…</div>
  <div className="content">…</div>
</div>

// ✅ Semantic HTML
<>
  <header>…</header>
  <nav aria-label="Main navigation">…</nav>
  <main>
    <section aria-labelledby="section-heading">
      <h2 id="section-heading">Overview</h2>
      …
    </section>
  </main>
  <footer>…</footer>
</>
```

---

### Image Alt Text

Every `<img>` element must include an `alt` attribute.

| Image Type | Rule | Example |
|---|---|---|
| Informative image | Describe the content or function | `alt="Bar chart showing Q3 revenue by region"` |
| Decorative image | Empty string (hides from screen readers) | `alt=""` |
| Icon button | Describe the action | `alt="Close dialog"` |
| Logo | Name of the brand/product | `alt="Acme Corp logo"` |

```tsx
// ❌ Missing alt
<img src="/charts/q3-revenue.png" />

// ✅ Informative alt
<img src="/charts/q3-revenue.png" alt="Bar chart showing Q3 revenue by region" />

// ✅ Decorative — explicitly hidden from screen readers
<img src="/decorations/wave.svg" alt="" aria-hidden="true" />
```

---

### ARIA Roles and Attributes

Use ARIA roles only when a native semantic HTML element cannot achieve the desired
result. **Prefer native HTML first** — no ARIA is better than incorrect ARIA.

Common, correct ARIA patterns for React:

```tsx
// Dialog / modal
<div role="dialog" aria-modal="true" aria-labelledby="dialog-title">
  <h2 id="dialog-title">Confirm Deletion</h2>
  …
</div>

// Live region — announces dynamic content to screen readers
<div aria-live="polite" aria-atomic="true">
  {statusMessage}
</div>

// Custom toggle button
<button
  aria-pressed={isActive}
  onClick={() => setIsActive(prev => !prev)}
>
  {isActive ? 'On' : 'Off'}
</button>

// Progress indicator
<div role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
  {progress}%
</div>
```

**ARIA anti-patterns to avoid:**

```tsx
// ❌ Redundant ARIA — the role is already implied by the element
<button role="button">Submit</button>
<nav role="navigation">…</nav>

// ❌ ARIA on non-interactive element without keyboard support
<div role="button" onClick={handleClick}>Click me</div>
// ✅ Use a real <button> instead
```

---

### Keyboard Navigation

All interactive elements must be fully operable via keyboard without requiring a mouse.

- **Tab order must be logical** — follows the visual reading order of the page
- **Avoid `tabIndex` greater than 0** — it disrupts the natural tab order
- **Custom interactive components** (dropdowns, modals, comboboxes) must implement
  keyboard event handlers for `Enter`, `Space`, `Escape`, and arrow keys as appropriate
- **Focus must be visible** — never suppress the default focus ring entirely; style it
  instead

```tsx
// ✅ Accessible custom dropdown — handles keyboard
function Dropdown({ options, onSelect }: DropdownProps) {
  const handleKeyDown = (e: React.KeyboardEvent, value: string) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelect(value);
    }
  };

  return (
    <ul role="listbox" aria-label="Options">
      {options.map((opt) => (
        <li
          key={opt.value}
          role="option"
          tabIndex={0}
          onKeyDown={(e) => handleKeyDown(e, opt.value)}
          onClick={() => onSelect(opt.value)}
        >
          {opt.label}
        </li>
      ))}
    </ul>
  );
}
```

**Modal focus trap:** When a modal opens, focus must move into the modal and be trapped
there until it closes. Use a library like `focus-trap-react` to handle this correctly.

```tsx
import FocusTrap from 'focus-trap-react';

<FocusTrap active={isModalOpen}>
  <div role="dialog" aria-modal="true" aria-labelledby="modal-title">
    …
    <button onClick={closeModal}>Close</button>
  </div>
</FocusTrap>
```

---

### Accessible IDs with `useId`

Programmatic associations between labels and inputs (via `htmlFor`/`id` or
`aria-labelledby`/`id`) require unique IDs. In React, hardcoded IDs break when a
component is rendered more than once on the same page.

Use **`useId`** (React 18+) to generate stable, unique, per-instance IDs automatically.

```tsx
// ❌ Hardcoded ID breaks with multiple instances
function EmailField() {
  return (
    <>
      <label htmlFor="email">Email</label>
      <input id="email" type="email" />
    </>
  );
}

// ✅ useId generates a unique ID per instance
function EmailField() {
  const id = useId();
  return (
    <>
      <label htmlFor={id}>Email</label>
      <input id={id} type="email" />
    </>
  );
}
```

---

### Heading Hierarchy

Headings (`<h1>`–`<h6>`) communicate page structure to screen readers and must form a
logical, unbroken hierarchy.

**Rules:**
- Every page must have exactly **one `<h1>`** — the primary page title
- Do not **skip levels** (e.g., `<h1>` → `<h3>` with no `<h2>`)
- Use heading level to convey **document structure**, not visual size — use CSS for sizing
- Do not use headings solely to make text appear larger or bold

```tsx
// ❌ Skipped level and multiple h1s
<h1>Dashboard</h1>
<h1>Revenue</h1>      {/* second h1 */}
<h3>By Region</h3>   {/* skipped h2 */}

// ✅ Logical, unbroken hierarchy
<h1>Dashboard</h1>
  <h2>Revenue</h2>
    <h3>By Region</h3>
    <h3>By Product</h3>
  <h2>User Activity</h2>
```

---

### Accessibility Checklist (per component / PR)

| Check | Status |
|---|---|
| Semantic HTML elements used (no `div`/`span` for interactive elements) | ☐ |
| All `<img>` elements have `alt` attributes | ☐ |
| ARIA roles used only where native HTML is insufficient | ☐ |
| All interactive elements reachable and operable by keyboard | ☐ |
| Focus ring visible on all focusable elements | ☐ |
| Modal/dialog traps focus while open | ☐ |
| `useId` used for label–input associations | ☐ |
| Page has exactly one `<h1>`; heading levels are sequential | ☐ |
| Dynamic content updates announced via `aria-live` | ☐ |
