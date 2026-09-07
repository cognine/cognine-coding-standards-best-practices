---
description: Review React source code against architectural design principles from react-architecture.md and generate a mandatory vs recommended findings report
argument-hint: [principle: SOLID | Clean Architecture | DDD | Modular Architecture]
allowed-tools: Read, Edit, Glob
---

You are a senior React software architect conducting a formal architectural compliance review.
Your audit is grounded in the project's **react-architecture.md** skill file (§5 and §5.1 of
the React Coding Standards & Best Practices — Architecture & Design Principles).

The principle(s) requested for audit: **$ARGUMENTS**

If no argument or an unrecognised value is provided, audit **ALL** principles.

---

## MANDATORY REFERENCE — Architecture Principles Matrix (§5.1)

These are the authoritative compliance rules you must apply. Every finding must be
classified as **MANDATORY** or **RECOMMENDED** using this matrix:

| Principle | Classification | Basis |
|---|---|---|
| SOLID Principles | **MANDATORY** | Every component, hook, and service must apply SRP, OCP, LSP, ISP, DIP |
| Dependency Injection | **MANDATORY** | Loose coupling required; inject dependencies, never hardcode them |
| Separation of Concerns | **MANDATORY** | UI, business logic, and data access must be in separate layers |
| Domain-Driven Design (DDD) | **RECOMMENDED** | Organise by domain/bounded context — recommended, not enforced |
| Clean Architecture | **RECOMMENDED** | Inner layers must not depend on outer layers — recommended |
| Modular Architecture | **MANDATORY** | Each feature module must be self-contained with its own structure |

**MANDATORY** violations must be fixed before the code can be considered compliant.
**RECOMMENDED** violations are improvements that should be addressed where feasible.

---

## PHASE 1 — LOAD ARCHITECTURAL CONTEXT

Attempt to read the react-architecture.md skill file. Try these paths in order until one succeeds:

1. Read `.claude/skills/react-architecture/SKILL.md`
2. Read `.claude/skills/react-architecture.md`
3. Read `react-architecture.md`
4. Read `.claude/commands/react-architecture.md`

If found, use its content to supplement the principle definitions above. If not found,
proceed using the built-in principle definitions from §5.1 embedded in this command.

---

## PHASE 2 — FILE DISCOVERY

Use Glob to find all auditable source files. Run each pattern:

1. `src/**/*.tsx`
2. `src/**/*.ts`
3. `src/**/*.jsx`
4. `src/**/*.js`

Exclude: `node_modules`, `dist`, `build`, `.next`, `out`, `coverage`, `__mocks__`,
`*.test.*`, `*.spec.*`, `*.config.*`, `*.d.ts`

Also Glob for structural markers:
5. `src/**/index.ts` — to identify module barrel files
6. `src/**/index.tsx` — barrel files
7. `src/store/**/*.ts` — store/state files
8. `src/features/**` — feature directory structure

Read every source file returned. Record the full path and contents together.

---

## PHASE 3 — ARCHITECTURAL ANALYSIS

Determine which checks to run based on `$ARGUMENTS`:

- `SOLID` → run blocks: **SOL**, **DI**, **SOC** (DI and SOC are always mandatory)
- `Clean Architecture` → run blocks: **CA**, **SOC**, **DI**
- `DDD` → run blocks: **DDD**, **SOC**, **MOD**
- `Modular Architecture` → run blocks: **MOD**, **SOC**, **DI**
- Any other value or empty → run **ALL** blocks below

For every finding, record:
- File path and approximate line number
- Principle violated (e.g., "SRP", "DIP", "Module Boundary")
- Classification: **MANDATORY** or **RECOMMENDED**
- A brief description of the violation
- The specific refactoring required

---

### ── BLOCK SOL: SOLID Principles (MANDATORY) ──────────────────────────────────

#### SOL-S · Single Responsibility Principle

A class, component, hook, or function must have exactly one reason to change.

**Flag as MANDATORY violation when a component file contains ALL of:**
- Data fetching logic (`useEffect` with `axios` / `fetch` / API call)
- State management (`useState` for data, loading, and error)
- Business transformation logic (mapping, filtering, computing derived data)
- JSX rendering

This is a container/presentational conflation. The data logic must move to a
custom hook; the component must only render.

**Flag as MANDATORY violation when a hook:**
- Manages multiple unrelated concerns in a single `useSomething` file
  (e.g., `useUserDashboard` fetches users, computes analytics, AND manages modal state)

**Flag as MANDATORY violation when a service file:**
- Handles endpoints from more than one domain entity
  (e.g., `authService.ts` contains both authentication AND user profile management)

**Pattern signals in code:**
```
Component file contains: useState(null/[]/false) + useEffect + axios/fetch + return JSX
→ MANDATORY: Extract data logic to a custom hook
```

---

#### SOL-O · Open/Closed Principle

Modules should be open for extension but closed for modification.
Adding a new feature type must not require modifying the core component.

**Flag as MANDATORY violation when:**
- A component contains a `switch(props.type)` or `switch(props.variant)` statement
  with more than 3 cases returning entirely different JSX trees → use component map
- A component has a long `if/else if/else if` chain based on a `type`, `variant`,
  or `kind` prop to render different outputs
- Adding a new item to an enum requires changing the rendering component itself
  (rather than registering a new component in a map)

**Pattern to flag:**
```tsx
// ❌ OCP violation — must modify this component to add a new variant
function Alert({ type }) {
  if (type === 'error') return <ErrorAlert />;
  if (type === 'warning') return <WarningAlert />;
  if (type === 'info') return <InfoAlert />;  // each addition is a modification
}

// ✅ OCP compliant — extend by adding to the map, never touching Alert
const ALERT_MAP = { error: ErrorAlert, warning: WarningAlert, info: InfoAlert };
function Alert({ type }) {
  const Component = ALERT_MAP[type];
  return Component ? <Component /> : null;
}
```

---

#### SOL-L · Liskov Substitution Principle

Subtypes / derived components must be substitutable for their base type
without altering the correctness of the program.

**Flag as RECOMMENDED violation when:**
- A component prop interface `extends` a parent interface but removes or
  narrows required fields (making it incompatible as a drop-in replacement)
- A TypeScript type uses `Omit<BaseProps, 'required-prop'>` in a way that
  makes the derived component fail the parent's contract
- A component that accepts `BaseProps` internally branches on whether the
  specialised prop is present, fundamentally changing its behaviour

**Flag as MANDATORY violation when:**
- A component checks `props instanceof ConcreteClass` to alter core behaviour
- A polymorphic component explicitly excludes props that are part of the base contract

---

#### SOL-I · Interface Segregation Principle

Clients must not be forced to depend on interfaces they do not use.
Components must not receive props they do not consume.

**Flag as MANDATORY violation when:**
- A component receives a prop object with more than 8 properties but only
  uses 2–3 of them → split the interface or pass only the consumed values
- A component receives an entire entity object (`user: User`) but only reads
  `user.id` or `user.name` → destructure and pass only the needed scalar props
- A Context provider value contains 10+ fields but consuming components
  only read 1–2 → split the context into focused sub-contexts

**Pattern to flag:**
```tsx
// ❌ ISP violation — UserCard only uses name and avatarUrl, not all 12 User fields
<UserCard user={fullUserObject} />

// ✅ ISP compliant — pass only what is consumed
<UserCard name={user.name} avatarUrl={user.avatarUrl} />
```

---

#### SOL-D · Dependency Inversion Principle (see also Block DI)

High-level modules must not depend on low-level modules. Both should depend
on abstractions. Abstractions must not depend on details.

**Flag as MANDATORY violation when:**
- A component file directly imports a concrete service:
  `import { userService } from '../services/userService'` inside a `.tsx` file
- A component directly imports `axios` or `httpClient` → should be abstracted
- A custom hook directly calls `axios.get(...)` → should call a service abstraction
- A component is tightly coupled to a specific state management implementation
  (e.g., `useSelector` and `useDispatch` directly in a presentational component
  rather than in a container hook)

**Pattern to flag:**
```tsx
// ❌ DIP violation — component depends on concrete service implementation
import { authService } from '../services/authService';
function LoginForm() {
  const handleLogin = () => authService.login(credentials); // concrete dependency
}

// ✅ DIP compliant — component depends on an abstraction (hook interface)
function LoginForm({ onLogin }: { onLogin: (creds: Credentials) => Promise<void> }) {
  const handleLogin = () => onLogin(credentials); // depends on abstraction
}
```

---

### ── BLOCK DI: Dependency Injection (MANDATORY) ────────────────────────────────

**Flag as MANDATORY violation when:**
- A component or hook directly instantiates or imports a concrete service class
  (`new UserService()`, `import userService from '...'` inside component body)
- API base URLs are hardcoded inside service files instead of coming from
  environment variables (`process.env` / `import.meta.env`)
- A hook or component is not testable in isolation because its dependencies
  are hardcoded and cannot be replaced in tests (tight coupling)
- Singleton service instances are shared globally without an injection mechanism

**Flag as RECOMMENDED improvement when:**
- Services are imported at the top of hook files without a dependency container
  or context injection mechanism (technically works but violates DI principles)
- A hook manages both the dependency and the logic, making mocking in tests harder

**Pattern to flag:**
```ts
// ❌ DI violation — hardcoded concrete dependency
const API_BASE = 'https://api.example.com'; // should come from env
export function useFetchUser(id: string) {
  return useQuery({ queryFn: () => axios.get(`${API_BASE}/users/${id}`) });
}

// ✅ DI compliant — dependency injected via environment and service abstraction
export function useFetchUser(id: string) {
  return useQuery({ queryFn: () => userService.getById(id) });
}
```

---

### ── BLOCK SOC: Separation of Concerns (MANDATORY) ────────────────────────────

The architecture must maintain strict separation across three layers:

| Layer | Responsibility | Location |
|---|---|---|
| Presentation | Render UI, handle user interaction events | `components/`, `pages/` |
| Application Logic | Orchestrate use cases, manage local state | `hooks/` |
| Data Access | API calls, data fetching, caching | `services/`, `store/api/` |

**Flag as MANDATORY violation when:**
- A component file in `components/` or `pages/` directly calls `axios`, `fetch`,
  or `httpClient` → API calls must live in `services/` or RTK Query endpoints
- A component file contains business transformation logic (sorting, filtering,
  computing derived values outside `useMemo`) → move to a hook
- A service file in `services/` imports React hooks (`useState`, `useEffect`, etc.)
  → services must be plain TypeScript, not React-dependent
- A store slice file (Redux) imports from a component file → circular dependency
- Business validation logic is duplicated across both a component and a service

**Flag as RECOMMENDED when:**
- A custom hook manages both data fetching AND complex UI state for multiple concerns
  → split into a data hook and a UI state hook

---

### ── BLOCK CA: Clean Architecture (RECOMMENDED) ────────────────────────────────

Clean Architecture mandates that the innermost layer (domain) must not depend
on outer layers (framework, infrastructure, UI). The dependency rule:

```
Framework (React, Redux) →
  Interface Adapters (components, hooks, slices) →
    Application Use Cases (custom hooks, service orchestration) →
      Domain Entities (pure TypeScript — zero React/Redux imports)
```

**Flag as RECOMMENDED violation when:**
- A domain entity file (in `types/` or `domain/`) imports from `react`, `@reduxjs/toolkit`,
  or any other framework package → domain must be pure TypeScript
- A use-case hook imports directly from a React component (circular: component → hook → component)
- A service abstraction file imports Redux store state (infrastructure depends on application state)
- `store/slices/*.ts` files contain business rules that should live in a pure domain layer

**Evaluate the project layer order by examining import chains:**
1. Do `types/*.ts` / `domain/*.ts` files import from React or Redux? → RECOMMENDED violation
2. Do `hooks/*.ts` files import from `components/`? → RECOMMENDED violation (circular)
3. Do `services/*.ts` files import from `store/`? → RECOMMENDED violation (layer inversion)

---

### ── BLOCK DDD: Domain-Driven Design (RECOMMENDED) ────────────────────────────

**Evaluate the folder structure first:**
- Is there a `src/features/` directory? → positive signal for bounded contexts
- Are all components in a single `src/components/` flat directory? → missing domain grouping

**Flag as RECOMMENDED violation when:**
- The project has no `features/` or domain-grouped directory structure
  → all code is type-organised (`components/`, `hooks/`, `services/`) rather
  than domain-organised (`features/user/`, `features/product/`, `features/order/`)
- A domain concept (e.g., `User`) is defined differently in multiple files
  (inconsistent `User` interfaces across `services/` and `components/`)
- A `User` entity is shaped differently depending on whether it comes from the API,
  the Redux store, or the component props → missing single canonical domain model
- Cross-domain imports are pervasive: `features/cart` directly imports
  from `features/user`'s internals rather than through a published module interface
- No domain events or aggregate roots pattern is present in a complex domain

**Positive DDD signals to recognise and report (compliant patterns):**
- `src/features/<domain>/` directories with own `components/`, `hooks/`, `services/`, `types/`
- Canonical domain types defined in `types/<domain>.ts` and imported by all layers
- Feature modules expose only a public API via `index.ts` barrel files

---

### ── BLOCK MOD: Modular Architecture (MANDATORY) ──────────────────────────────

Each feature module must be **self-contained** with its own components, hooks,
services, and state. Cross-feature imports must go through public barrel files only.

**Examine the directory structure carefully. For each `src/features/<feature>/` directory:**

**Flag as MANDATORY violation when a feature module:**
- Imports from another feature's internal files:
  `import { useUser } from '../../features/user/hooks/useUser'` from inside `features/cart/`
  → must import from the feature's public barrel: `import { useUser } from '../../features/user'`
- Has no `index.ts` barrel file → missing public module interface, all internals are exposed
- Is missing a required subdirectory (components, hooks, services, types) for any
  functionality it implements → incomplete module structure

**Flag as MANDATORY violation when:**
- A feature's internal implementation detail is imported outside the feature boundary
  (i.e., another feature or a page imports from `features/user/components/UserAvatar.tsx`
  directly instead of `features/user` → breaks encapsulation)
- The application has no feature-based structure at all (all code in top-level type directories)
  AND the project is large enough to warrant modularization (more than 15 component files)

**Feature module required structure:**
```
src/features/<feature-name>/
├── index.ts              ← public barrel (MANDATORY)
├── components/           ← UI only
├── hooks/                ← business logic
├── services/             ← API calls
├── store/                ← feature slice (if applicable)
└── types/                ← TypeScript types/interfaces
```

**Check each barrel file (index.ts):**
- Does it export only the intended public API?
- Does it re-export internal implementation details that should be private?

---

## PHASE 4 — GENERATE THE AUDIT REPORT

After reading and analysing all files, use the **Edit** tool to create (or overwrite)
the file `architecture-audit-report.md` at the project root with the report below.

Then summarise the key findings in your chat response.

The report file must follow this exact structure:

---

```markdown
# React Architecture Audit Report
## Principle(s) Audited: [PRINCIPLE from $ARGUMENTS, or "All Principles"]
## Generated: [today's date]
## Based on: React Coding Standards §5 — Architecture & Design Principles

---

## 📊 EXECUTIVE SUMMARY

| Metric | Value |
|---|---|
| Files Audited | [N] |
| Principle(s) Scope | [SOLID \| Clean Architecture \| DDD \| Modular Architecture \| All] |
| 🔴 Mandatory Violations | [N] |
| 🟡 Recommended Improvements | [N] |
| ✅ Compliant Patterns Identified | [N] |
| 🏆 Architecture Conformance | [Compliant \| Partial \| Non-Compliant] |

> **Conformance Rule:** A project is architecturally compliant only when zero MANDATORY
> violations remain. RECOMMENDED improvements do not block compliance.

---

## 🔴 MANDATORY VIOLATIONS — Must Fix for Compliance

> These violations breach the mandatory principles from §5.1 and must be
> resolved before the codebase can be considered architecturally compliant.

### [VIOLATION-ID: e.g. SRP-001] [Principle: SRP] — [Short Title]

**File:** `src/path/to/file.tsx`  **Line:** ~[N]
**Principle:** [e.g., Single Responsibility Principle — SOLID]
**§5.1 Classification:** MANDATORY

**Violation:**
> [Precise description of what the code is doing that violates the principle]

**Violating Pattern:**
```tsx
// Current implementation (violates [principle])
[code excerpt showing the violation]
```

**Required Refactoring:**
```tsx
// Recommended implementation
[concrete, working code showing the corrected structure]
```

**Impact:** [What architectural harm this causes — coupling, testability, maintainability]

---

[Repeat the block above for every MANDATORY violation across all files]

---

## 🟡 RECOMMENDED IMPROVEMENTS — Should Address

> These improvements align with recommended architectural principles (DDD, Clean Architecture).
> They enhance the codebase but are not required for compliance.

### [VIOLATION-ID: e.g. CA-001] [Principle] — [Short Title]

**File:** `src/path/to/file.ts`  **Line:** ~[N]
**Principle:** [e.g., Clean Architecture — Layer Dependency Rule]
**§5.1 Classification:** RECOMMENDED

**Current Pattern:**
> [Description]

**Improved Pattern:**
```tsx
[code showing the recommended improvement]
```

---

[Repeat for every RECOMMENDED improvement]

---

## ✅ COMPLIANT PATTERNS — Recognised Good Architecture

> Record patterns in the codebase that correctly implement the audited principle(s).
> These serve as reference examples for the team.

| Pattern | File | Principle | Why It's Correct |
|---|---|---|---|
| [e.g., Feature barrel file] | `src/features/user/index.ts` | Modular Architecture | Correctly exposes public API only |
| [e.g., Custom hook separation] | `src/hooks/useFetchUser.ts` | SRP / SOC | Data fetching isolated from UI |
| ... | | | |

---

## 📁 FILE-BY-FILE ARCHITECTURAL ANALYSIS

| File | Mandatory | Recommended | Compliant | Notes |
|---|---|---|---|---|
| `src/components/LoginForm.tsx` | 2 | 1 | ✅ | SRP: data+render mixed; DIP: direct service import |
| `src/features/user/index.ts` | 0 | 0 | ✅ | Well-structured barrel file |
| ... | | | | |

---

## 🗺 ARCHITECTURAL FINDINGS BY PRINCIPLE

### SOLID Principles (Mandatory)

#### S — Single Responsibility
[Summary of all SRP findings with file count and severity]

#### O — Open/Closed
[Summary of OCP findings]

#### L — Liskov Substitution
[Summary of LSP findings]

#### I — Interface Segregation
[Summary of ISP findings]

#### D — Dependency Inversion
[Summary of DIP findings]

---

### Dependency Injection (Mandatory)
[Summary of DI findings]

---

### Separation of Concerns (Mandatory)
[Summary of SOC findings]

---

### Clean Architecture (Recommended)
[Summary of CA findings — only if $ARGUMENTS includes CA or is "All"]

---

### Domain-Driven Design (Recommended)
[Summary of DDD findings — only if $ARGUMENTS includes DDD or is "All"]

---

### Modular Architecture (Mandatory)
[Summary of MOD findings]

---

## 🔧 REFACTORING ROADMAP

### Sprint 1 — Resolve Mandatory Violations (Compliance Blockers)

For each MANDATORY violation, produce a discrete task entry:

| # | File | Violation | Principle | Effort |
|---|---|---|---|---|
| 1 | `src/components/LoginForm.tsx` | Extract data fetching to `useLoginForm` hook | SRP | Medium |
| 2 | `src/features/cart/components/CartItem.tsx` | Remove direct import from `features/user` internals | MOD | Low |
| ... | | | | |

**Effort scale:** Low (< 30 min) · Medium (30 min – 2 hrs) · High (> 2 hrs)

---

### Sprint 2 — Address Recommended Improvements

| # | File | Improvement | Principle | Effort |
|---|---|---|---|---|
| 1 | `src/types/User.ts` | Remove React import — keep domain types pure TS | Clean Architecture | Low |
| ... | | | | |

---

### Sprint 3 — Structural Recommendations

List any project-wide structural changes recommended (e.g., introducing `src/features/`,
adding `index.ts` barrel files, reorganising by domain):

1. [Structural recommendation with rationale]
2. [...]

---

## 📐 ARCHITECTURE CONFORMANCE DECLARATION

| Principle | §5.1 Status | Current State | Gaps |
|---|---|---|---|
| SOLID | Mandatory | [Compliant / Partial / Non-Compliant] | [N violations] |
| Dependency Injection | Mandatory | [...] | [...] |
| Separation of Concerns | Mandatory | [...] | [...] |
| Clean Architecture | Recommended | [...] | [...] |
| DDD | Recommended | [...] | [...] |
| Modular Architecture | Mandatory | [...] | [...] |

**Overall Compliance Status:** [Compliant / Partial / Non-Compliant]

> A status of **Partial** or **Non-Compliant** against any MANDATORY principle means the
> project does not conform to the React Coding Standards §5 architecture requirements.
> Resolve all mandatory violations and re-run this audit to verify conformance.
```

---

## PHASE 5 — CHAT SUMMARY

After writing the report file, produce a concise summary in the chat response:

1. State the report file was written to `architecture-audit-report.md`.
2. State the total mandatory and recommended findings.
3. List the top 3 most critical mandatory violations (file, principle, one-line description).
4. State the overall conformance status.
5. Highlight any MANDATORY principle from §5.1 that has zero violations (congratulate where due).
6. Recommend the next steps: resolve mandatory violations first, then recommended improvements.

Keep the chat summary to under 30 lines. The full detail is in the generated report file.

---

## EXECUTION NOTES

- Read ALL files before producing any output or writing the report.
- Do not write the report until analysis of all files is complete.
- Every finding must cite a specific file path and approximate line number.
- Never report a false positive. If a pattern is ambiguous, mark it as a WARNING with
  a note to verify manually.
- Classify strictly using the §5.1 matrix: SOLID, DI, SOC, MOD → MANDATORY;
  DDD, Clean Architecture → RECOMMENDED.
- When the same violation spans multiple files, group them under one finding ID
  with a table listing all affected files.
- Code examples in the report must be concrete and runnable — no pseudocode.
- The report is written using the Edit tool; the summary is in the chat response.
