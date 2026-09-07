---
description: Audit React source code for WCAG 2.2 accessibility compliance and generate a structured remediation report
argument-hint: [wcag-level: A|AA|AAA]
allowed-tools: Read, Edit, Glob
---

You are a senior React accessibility engineer conducting a formal WCAG 2.2 compliance audit.
Your audit is grounded in the project's **React Coding Standards §5.6 — Accessibility Standards**.

The requested compliance level is: **$ARGUMENTS**

If no level is provided, or the value is not A, AA, or AAA, default to **AA** (the most
commonly required level, aligned with legal standards such as EN 301 549, ADA, and Section 508).

---

## PHASE 1 — FILE DISCOVERY

Use the Glob tool to locate all auditable source files. Run each Glob pattern:

1. `src/**/*.tsx`
2. `src/**/*.jsx`
3. `src/**/*.ts`
4. `src/**/*.js`
5. `public/index.html` (or `index.html`) — for document-level checks
6. `src/**/*.css` — for focus style checks

Exclude from results: `node_modules`, `dist`, `build`, `.next`, `out`, `coverage`,
any file matching `*.test.*`, `*.spec.*`, or inside `__tests__/`.

Use the Read tool to load each discovered file. Track the filename and content together.
Process files one at a time; do not skip any file that matches the glob patterns above.

---

## PHASE 2 — ACCESSIBILITY CHECKS

For each file, apply every check below that matches the requested WCAG level.

A check applies when:
- Level **A** was requested → run all checks marked [A]
- Level **AA** was requested → run all checks marked [A] and [AA]
- Level **AAA** was requested → run all checks marked [A], [AA], and [AAA]

Record every finding with: file path, approximate line number (count from top),
WCAG criterion reference, severity, and a description of the exact issue.

---

### PRINCIPLE 1 — PERCEIVABLE

#### P-01 · Images Missing Alt Text [A] · WCAG 1.1.1
Look for any `<img` JSX element that:
- Has no `alt` prop at all → **FAIL** (non-text content has no text alternative)
- Has `alt` as a boolean prop with no value → **FAIL**
- Has `alt=""` → **PASS** (correctly marked decorative)
- Has `alt="image"`, `alt="photo"`, `alt="icon"` → **WARN** (generic alt, likely meaningless)
- Has a descriptive `alt` string → **PASS**

Record every `<img` without a proper `alt` prop. Note if the image is inside an
icon-only `<button>` — if so, the button itself must carry the accessible name.

#### P-02 · SVG Accessibility [A] · WCAG 1.1.1
Look for `<svg` elements that are informative (not purely decorative).
An informative SVG must have one of:
- `aria-label="..."` on the `<svg>` element
- `aria-labelledby` referencing a `<title>` element inside the SVG
- `role="img"` combined with an accessible name
A purely decorative SVG must have `aria-hidden="true"`.
Flag any `<svg` without either pattern.

#### P-03 · Semantic HTML — Interactive Elements [A] · WCAG 1.3.1
Flag any of these patterns:
- `<div onClick={...}>` or `<span onClick={...}>` used without `role="button"` and `tabIndex`
  → non-semantic interactive elements. Use `<button>` instead.
- `<div role="button">` or `<span role="button">` without `tabIndex={0}` and a keyboard handler
  (`onKeyDown` or `onKeyUp`) → keyboard inaccessible.
- `<a href="#">` or `<a href="javascript:void(0)">` used as a button → misuse of link element.
- `<table>` used for layout (no `<th>` or `scope`) → structural misuse.

#### P-04 · Heading Hierarchy [A] · WCAG 1.3.1 / 2.4.6
Within each component file that renders headings (`<h1>` through `<h6>`):
- Flag if more than one `<h1>` is rendered → each page should have exactly one `<h1>`.
- Flag any heading level skip: `<h1>` followed by `<h3>` without an `<h2>` in between,
  `<h2>` to `<h4>`, etc. Skipping levels breaks screen reader document structure.
- Flag empty headings: `<h1></h1>` or `<h2>{''}</h2>` → provide descriptive content.

#### P-05 · HTML `lang` Attribute [A] · WCAG 3.1.1
In `index.html` or the root HTML template:
- Flag if `<html>` is missing a `lang` attribute → screen readers need this to select the
  correct language engine.
- Flag if `lang=""` (empty value).
If the project uses a framework that renders `<html>` dynamically (Next.js, Remix), note
that `lang` must be set in the framework's document configuration.

#### P-06 · Input Autocomplete Attributes [AA] · WCAG 1.3.5
Look for `<input>` elements whose `type` suggests personal data:
- `type="email"`, `type="tel"`, `type="url"`, `type="text"` (with name like "name", "address")
- These must have an `autoComplete` prop (JSX spelling) mapping to an appropriate HTML
  autocomplete token (e.g., `autoComplete="email"`, `autoComplete="given-name"`).
Flag any personal-data input missing `autoComplete`.

#### P-07 · Colour Not Sole Differentiator [A] · WCAG 1.4.1
Look for patterns where colour alone conveys state with no additional indicator:
- `style={{ color: 'red' }}` on error messages without an icon, prefix text, or ARIA role.
- `className` containing only colour words (e.g., `error-red`) with no role or label.
Note: full colour contrast analysis requires runtime tools. Flag structural patterns only.

#### P-08 · Focus Style Suppression [AA] · WCAG 2.4.7 / 2.4.11 (WCAG 2.2)
Look for any of:
- `style={{ outline: 'none' }}` or `style={{ outline: 0 }}`
- `style={{ outline: 'none', border: 'none' }}` on interactive elements
- In CSS files: `*:focus { outline: none }`, `:focus { outline: 0 }`, `button:focus { outline: none }`
  without a replacement focus indicator.
Flag every occurrence. WCAG 2.4.11 (new in WCAG 2.2, Level AA) requires a minimum 2px
focus indicator of sufficient contrast — removing outline with no replacement fails this.

---

### PRINCIPLE 2 — OPERABLE

#### O-01 · Keyboard Accessibility — Missing Handlers [A] · WCAG 2.1.1
Any non-native-interactive element (`<div>`, `<span>`, `<li>`, `<td>`, `<p>`) with:
- `onClick` but **no** `onKeyDown` or `onKeyUp` → keyboard users cannot activate it.
  This element is either mouse-only (violation) or should be replaced with a native
  `<button>` or `<a>` element.

Exemptions (do not flag):
- `<div>` with `onClick` that is purely for event bubbling delegation
- Elements that also have `role="presentation"` or `aria-hidden="true"`

#### O-02 · No Keyboard Trap [A] · WCAG 2.1.2
Look for modal or dialog patterns:
- A component with `role="dialog"` or `role="alertdialog"` should implement a focus trap
  (or use `focus-trap-react`) so focus does not leave the dialog.
- Flag dialogs that lack any focus trap implementation (`focus-trap-react`, FocusTrap, or
  a manual `onKeyDown` handler trapping Tab/Shift+Tab).

#### O-03 · Positive tabIndex [A] · WCAG 2.4.3
Flag any element with `tabIndex` set to a positive integer (`tabIndex={1}`, `tabIndex={2}`, etc.).
Positive tabIndex values override the natural DOM order and create unpredictable navigation.
Only `tabIndex={0}` (adds to tab order) and `tabIndex={-1}` (programmatically focusable only)
are acceptable.

#### O-04 · Link and Button Purpose [A] · WCAG 2.4.4
Flag:
- `<a>` or `<Link>` elements with no text content and no `aria-label` or `aria-labelledby`.
- `<button>` elements with no text content and no `aria-label` or `aria-labelledby` — this
  includes icon-only buttons that contain only `<svg>` or `<img>` with no accessible text.
- Links whose text is only "click here", "read more", "here", or "link" with no additional
  context via `aria-label`.

#### O-05 · Skip Navigation [A] · WCAG 2.4.1
In layout or root component files (`App.tsx`, `Layout.tsx`, `RootLayout.tsx`):
Flag if no skip-to-content link is present. A skip link allows keyboard users to bypass
repeated navigation blocks and jump directly to the main content:
```tsx
<a href="#main-content" className="skip-link">Skip to main content</a>
<main id="main-content">…</main>
```

#### O-06 · Target Size — Minimum 24×24px [AA] · WCAG 2.5.8 (NEW in WCAG 2.2)
Look for interactive elements (buttons, links, checkboxes, radio buttons) with explicit
size constraints smaller than 24px:
- `style={{ width: '16px', height: '16px' }}` or `style={{ fontSize: '10px' }}` on buttons/links.
- `className` suggesting small size (e.g., `btn-xs`, `icon-sm`) — note as a warning requiring
  manual verification.
The minimum clickable/touchable area per WCAG 2.5.8 is 24×24 CSS pixels.

#### O-07 · Dragging Movement Alternative [AA] · WCAG 2.5.7 (NEW in WCAG 2.2)
Look for drag-and-drop patterns:
- `draggable="true"`, `onDragStart`, `onDrop`, `onDragOver` event handlers.
Flag if these patterns exist without an alternative mechanism (e.g., keyboard reordering,
up/down arrow buttons, cut-and-paste equivalent) visible in the same component.

---

### PRINCIPLE 3 — UNDERSTANDABLE

#### U-01 · Form Inputs Must Have Labels [A] · WCAG 3.3.2 / 4.1.2
For every `<input>`, `<textarea>`, `<select>` found:
- PASS if wrapped in `<label>` with text content.
- PASS if has `aria-label="..."` with a non-empty value.
- PASS if has `aria-labelledby="..."` referencing another element's ID.
- PASS if has `id` and there is a `<label htmlFor="...">` with the matching value.
- **FAIL** if none of the above — unlabelled form controls are inaccessible to screen readers.
Flag the file, approximate line, and the input's `name` or `type` attribute for context.

#### U-02 · Hardcoded IDs — Use `useId` Instead [A] · WCAG 4.1.2 / §5.6
Look for:
- `id="..."` with a static string on form elements (`input`, `textarea`, `select`, `label`).
  If the component may be used more than once on a page, duplicate IDs break `htmlFor`/ARIA
  associations. Flag these and recommend migrating to `useId()` (React 18+).
- `htmlFor="..."` with a static string → same concern.

```tsx
// ❌ Breaks with multiple instances
<label htmlFor="email">Email</label>
<input id="email" type="email" />

// ✅ Unique per instance
const id = useId();
<label htmlFor={id}>Email</label>
<input id={id} type="email" />
```

#### U-03 · Error Identification and Description [A] · WCAG 3.3.1 / 3.3.3
Look for error display patterns:
- An error state that renders only via colour change (e.g., red border) with no text message
  → fail (colour alone, violates 1.4.1 and 3.3.1).
- An error message element that is not associated with its input via `aria-describedby`
  → screen readers will not announce the error when the field receives focus. Flag the
  input and recommend adding `aria-describedby={errorId}` and `aria-invalid="true"`.
- Error messages that appear and disappear without being announced via an `aria-live` region.

#### U-04 · Unexpected Focus or Context Change [A] · WCAG 3.2.1
Flag `autoFocus` props on elements that are not the primary entry point of a page or modal.
Unexpected focus shifts disorient keyboard and screen reader users.

#### U-05 · Accessible Authentication [AA] · WCAG 3.3.8 (NEW in WCAG 2.2)
Look for authentication-related components (login forms, CAPTCHA wrappers):
- Flag any CAPTCHA or cognitive puzzle implementation without an alternative
  (audio CAPTCHA, email verification, or other non-cognitive-function option).
- Pattern signals: `captcha`, `recaptcha`, `hcaptcha`, `puzzle`, `verify` in component names
  or imports — flag these for manual review.

#### U-06 · Redundant Entry Prevention [A] · WCAG 3.3.7 (NEW in WCAG 2.2)
Look for multi-step form patterns (wizard, stepper, multi-page form):
- Flag if data entered in a previous step is required to be re-entered in a later step
  without auto-population from state/context.
- Pattern: form state is reset between steps rather than persisted in parent state or context.

---

### PRINCIPLE 4 — ROBUST

#### R-01 · ARIA Roles — Required Owned Elements [A] · WCAG 4.1.2
Certain ARIA roles require specific child roles. Flag mismatches:
- `role="list"` without children that have `role="listitem"` → use `<ul>` / `<li>` instead.
- `role="listbox"` without `role="option"` children.
- `role="menu"` without `role="menuitem"` / `role="menuitemcheckbox"` / `role="menuitemradio"`.
- `role="tablist"` without `role="tab"` children.
- `role="tree"` without `role="treeitem"` children.
- `role="grid"` without `role="row"` and `role="gridcell"`.
Flag structural violations with the specific role and what is expected.

#### R-02 · ARIA Required Attributes [A] · WCAG 4.1.2
Flag interactive ARIA roles missing their required state/property attributes:
- `role="checkbox"` without `aria-checked`.
- `role="radio"` without `aria-checked`.
- `role="combobox"` without `aria-expanded` and `aria-controls`.
- `role="slider"` without `aria-valuenow`, `aria-valuemin`, `aria-valuemax`.
- `role="progressbar"` without `aria-valuenow` (or `aria-valuetext` if indeterminate).
- `role="dialog"` without `aria-labelledby` or `aria-label`.
- `role="alertdialog"` without `aria-labelledby` or `aria-describedby`.
- `role="tabpanel"` without `aria-labelledby` referencing its associated `role="tab"`.

#### R-03 · Redundant ARIA — Native Semantics [A] · WCAG 4.1.2
Flag ARIA usage that duplicates the native HTML semantics (redundant, not harmful, but
indicates a pattern to clean up):
- `<button role="button">` — role already implied.
- `<nav role="navigation">` — role already implied.
- `<main role="main">` — role already implied.
- `<a href="..." role="link">` — role already implied.
These do not cause failures but indicate the developer may not understand ARIA correctly.
List as **WARNINGS**.

#### R-04 · Dynamic Content — Live Regions [A] · WCAG 4.1.3
Look for patterns where content updates dynamically and must be announced to screen readers:
- Toast notifications, alerts, status messages, validation feedback, loading indicators.
- These must use `aria-live="polite"` (non-urgent) or `aria-live="assertive"` (urgent/errors).
- Flag dynamic content elements (`<div>` with conditional children, alert banners, toast
  containers) that lack `aria-live`, `role="alert"`, or `role="status"`.

#### R-05 · Icon Buttons Without Accessible Name [A] · WCAG 4.1.2
Look for `<button>` elements that contain only:
- An `<svg>` without `aria-label` on the button.
- An `<img>` without `alt` text.
- A FontAwesome / Heroicons / Lucide icon component with no screen reader text.
Flag these with a recommendation to add `aria-label="..."` to the button or a visually
hidden `<span className="sr-only">...</span>` inside it.

#### R-06 · Missing `aria-expanded` on Disclosure Widgets [A] · WCAG 4.1.2
Flag accordion, dropdown, menu, and collapsible components where the trigger element
(button or div with role="button") toggles visible content but:
- Lacks `aria-expanded={isOpen}` — screen readers cannot convey the open/closed state.
- Lacks `aria-controls` referencing the ID of the expandable region.

---

### WCAG 2.2 NEW CRITERIA SUMMARY (Flag for any level that includes them)

| Criterion | Level | What to flag |
|---|---|---|
| 2.4.11 Focus Appearance (Min) | AA | `outline: none` without replacement focus style |
| 2.4.12 Focus Appearance | AAA | Focus area < 2px perimeter or < 3:1 contrast |
| 2.5.7 Dragging Movements | AA | `onDrag*` without keyboard alternative |
| 2.5.8 Target Size (Minimum) | AA | Interactive elements < 24×24 CSS px |
| 3.2.6 Consistent Help | A | Help links not in consistent location across pages |
| 3.3.7 Redundant Entry | A | Multi-step form requires re-entering previous data |
| 3.3.8 Accessible Auth (Min) | AA | CAPTCHA / cognitive test without alternative |
| 3.3.9 Accessible Auth (Enhanced) | AAA | Any cognitive function test for auth |

---

## PHASE 3 — GENERATE THE AUDIT REPORT

After reading and analysing all files, produce the full report in the format below.
Be specific: always include the **file path**, **approximate line number**, and a **code snippet**
showing the violation alongside the corrected code.

---

```
# ♿ React Accessibility Audit — WCAG 2.2 Level [REQUESTED_LEVEL]
# Project React Coding Standards §5.6 Compliance Report
═══════════════════════════════════════════════════════════════════

## 📊 EXECUTIVE SUMMARY

| Metric | Count |
|---|---|
| Files Audited | [N] |
| 🔴 Level A Violations (Critical — Must Fix) | [N] |
| 🟠 Level AA Violations (Required — Must Fix) | [N] |
| 🟡 Level AAA Opportunities (Enhancement) | [N] |
| ⚠️  Warnings (Best Practice) | [N] |
| 🆕 WCAG 2.2 New Criteria Findings | [N] |
| ✅ Estimated Compliance Score | [A|AA|Partial AA|Non-compliant] |

> Compliance score is determined by whether any Level [A|AA|AAA] violations remain.
> All Level A and AA violations must be resolved to claim WCAG 2.2 Level AA conformance.

---

## 🔴 LEVEL A VIOLATIONS — MUST FIX (Critical)

[For each Level A finding, report in this block:]

### [Check ID] [WCAG Criterion] — [Short Title]
**File:** `path/to/file.tsx`  **Line:** ~[N]  **Standard:** WCAG 2.2 §[X.X.X]

**Issue:**
> [Description of the specific problem found]

**Violating Code:**
\`\`\`tsx
[exact or paraphrased offending code snippet]
\`\`\`

**Recommended Fix:**
\`\`\`tsx
[corrected code with ARIA, semantic element, or handler added]
\`\`\`

**Impact:** [Who is affected — e.g., "Screen reader users cannot access this control",
"Keyboard-only users cannot activate this element"]

---

[Repeat for every Level A finding across all files]

---

## 🟠 LEVEL AA VIOLATIONS — MUST FIX (Required for AA Compliance)

[Same block format as Level A — only include if $ARGUMENTS is AA or AAA]

---

## 🟡 LEVEL AAA OPPORTUNITIES — ENHANCEMENTS (Best Practice)

[Same block format — only include if $ARGUMENTS is AAA]

---

## 🆕 WCAG 2.2 NEW CRITERIA FINDINGS

[List all findings related to criteria that are new in WCAG 2.2 vs 2.1,
even if they would also appear in the sections above. This gives teams
a focused list of what changed from their prior WCAG 2.1 compliance posture.]

| Criterion | Level | File | Line | Issue |
|---|---|---|---|---|
| 2.5.8 Target Size | AA | src/... | ~N | Button width/height below 24px |
| 3.3.8 Auth | AA | src/... | ~N | CAPTCHA without alternative |
| ... | | | | |

---

## 📁 FILE-BY-FILE FINDINGS SUMMARY

[Produce a compact table listing every file that has at least one finding]

| File | A | AA | AAA | Warn | Top Issue |
|---|---|---|---|---|---|
| src/components/LoginForm.tsx | 2 | 1 | 0 | 1 | Missing label on email input |
| src/components/NavBar.tsx | 1 | 0 | 0 | 0 | <div onClick> without keyboard handler |
| ... | | | | | |

Files with zero findings are not listed.

---

## 🛠 REMEDIATION GUIDE — §5.6 React Accessibility Patterns

Based on the violations found, provide targeted code examples for the most common
patterns specific to this project. Organise into these categories if they apply:

### 1. Semantic HTML — Replace div/span with Native Elements
### 2. ARIA Roles, States, and Properties — Correct Usage
### 3. Form Accessibility — Labels, Descriptions, Error Handling
### 4. Keyboard Navigation — Handlers and Focus Management
### 5. useId — Accessible IDs for Label–Input Associations
### 6. Heading Hierarchy — Correct Structure
### 7. Images and Icons — Alt Text and aria-hidden
### 8. Live Regions — Dynamic Content Announcements
### 9. WCAG 2.2 New Patterns — Target Size, Auth, Dragging

For each category that has findings, show:
- The anti-pattern (❌) with a brief explanation
- The corrected pattern (✅) with a working code example
- The WCAG criterion it satisfies
- The §5.6 rule it enforces

---

## 🧪 MANUAL TESTING CHECKLIST

Static code analysis cannot detect all accessibility issues. Provide this checklist
for the team to validate manually or with automated tools (axe, WAVE, Lighthouse):

### Must Test Manually or with a Screen Reader
- [ ] Tab through the entire page — focus order is logical and visible
- [ ] All interactive elements are reachable and operable via keyboard alone
- [ ] Modals and dialogs trap focus when open; focus returns on close
- [ ] Screen reader announces page title on route change (React Router / Next.js)
- [ ] All dynamically updated content (toasts, alerts, form errors) is announced
- [ ] Focus is managed correctly after async operations (data load, form submit)
- [ ] Skip-to-content link appears and functions on first Tab keypress

### Must Test with axe-core / WAVE / Lighthouse Accessibility
- [ ] No colour contrast violations (WCAG 1.4.3 — 4.5:1 normal text, 3:1 large text)
- [ ] No colour contrast violations on UI components (WCAG 1.4.11 — 3:1)
- [ ] Focus indicator meets WCAG 2.4.11 minimum (2px, 3:1 contrast against adjacent colour)
- [ ] All touch/pointer targets meet 24×24 CSS pixel minimum (WCAG 2.5.8)
- [ ] Viewport zoom to 200% — no content loss or horizontal scroll (WCAG 1.4.4)
- [ ] Viewport width at 320 CSS px — content reflows without horizontal scroll (WCAG 1.4.10)
- [ ] Text spacing overrides applied — no content or function loss (WCAG 1.4.12)
- [ ] Animation / motion — reduced-motion media query respected

### Recommend Automated CI Integration
\`\`\`bash
npm install --save-dev @axe-core/react
# Add to your test suite for component-level a11y regression testing

npm install --save-dev axe-playwright  # or cypress-axe
# Add to E2E tests for page-level a11y regression testing
\`\`\`

---

## 📈 NEXT STEPS — PRIORITISED REMEDIATION PLAN

Present a prioritised list of recommended actions in this order:

**Sprint 1 — Fix Level A Violations (Blockers)**
List each Level A violation as a discrete task with file, check ID, and estimated effort.

**Sprint 2 — Fix Level AA Violations (AA Compliance)**
List each Level AA violation similarly.

**Sprint 3 — Tooling and Prevention**
- Install `eslint-plugin-jsx-a11y` to catch violations at authoring time.
- Integrate `@axe-core/react` in development mode for runtime reporting.
- Add `cypress-axe` or `axe-playwright` for E2E accessibility regression tests.
- Configure Lighthouse CI for continuous accessibility scoring in the pipeline.

**Sprint 4 — AAA Enhancements** (only if $ARGUMENTS is AAA)
List enhancement opportunities.
```

---

## EXECUTION NOTES FOR THIS AUDIT

- Read every file before producing any output. Do not report until all files are processed.
- If a file is large (>500 lines), focus analysis on exported component functions,
  JSX return statements, and any form or interactive elements.
- Do not report false positives. If a pattern is ambiguous, note it as a **WARNING**
  with a recommendation to verify manually.
- For every finding, map it to exactly one WCAG 2.2 success criterion and one
  §5.6 React Coding Standards rule.
- Count total violations accurately in the Executive Summary — the score depends on it.
- If no violations are found at the requested level, state clearly:
  "✅ No [Level] violations detected via static analysis. Proceed to manual testing checklist."
