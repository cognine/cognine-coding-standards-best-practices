---
name: react-performance
description: >
  Apply this skill whenever working on React.js projects that require guidance on
  performance optimization. Use this when a user asks about reducing bundle size, avoiding
  unnecessary re-renders, memoizing components or selectors, implementing code splitting
  or lazy loading, optimizing large lists or tables, managing context performance, or
  choosing between React.memo, useMemo, and useCallback. Also trigger when reviewing
  React code for performance issues, sluggish rendering, large bundle warnings, or
  excessive component updates.
---

# React Performance Guidelines

Covers: Code splitting, memoization, rendering optimization, list virtualization,
context performance, and Suspense-based lazy loading.

---

## 5.3 Performance Guidelines

Performance must be considered from the start of development, not treated as an
afterthought. Apply these patterns proactively during component design and code review.

---

### Code Splitting & Bundle Size

**Split aggressively to reduce initial bundle size.**

- Use **`React.lazy`** to dynamically import route-level and heavy components
- Wrap lazy-loaded components with **`<Suspense>`** to handle loading states
- Aim for small, purpose-specific chunks rather than one monolithic bundle

```tsx
// Route-level code splitting
const Dashboard = React.lazy(() => import('./pages/DashboardPage'));
const Reports   = React.lazy(() => import('./pages/ReportsPage'));

function App() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <Routes>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/reports"   element={<Reports />} />
      </Routes>
    </Suspense>
  );
}
```

---

### Memoization

Use memoization to avoid redundant computations and re-renders, but only where there is
a measurable or clearly anticipated cost — premature memoization adds complexity without benefit.

| Hook / API | When to Use |
|---|---|
| `React.memo` | Wrap a component when its parent re-renders frequently and its own props rarely change |
| `useMemo` | Memoize expensive derived values (heavy computations, filtered/sorted arrays) |
| `useCallback` | Stabilize function references passed as props to memoized child components |
| Reselect / RTK selectors | Memoize Redux selectors to prevent derived-state recomputation |

```tsx
// ✅ useMemo — expensive computation
const sortedUsers = useMemo(
  () => users.slice().sort((a, b) => a.name.localeCompare(b.name)),
  [users]
);

// ✅ useCallback — stable reference for memoized child
const handleDelete = useCallback((id: string) => {
  dispatch(deleteUser(id));
}, [dispatch]);

// ✅ React.memo — skip re-render when props haven't changed
const UserCard = React.memo(({ user }: { user: User }) => (
  <div>{user.name}</div>
));
```

---

### Avoiding Unnecessary Re-renders

- **Avoid creating objects or arrays inline in JSX** — they produce new references on
  every render, breaking memoization
- **Avoid using array index as `key`** — use stable unique IDs to allow React to
  reconcile list changes correctly
- **Lift state up only when necessary** — local state that doesn't need to be shared
  should stay in the component that owns it
- Prefer **component composition** over deeply nested prop drilling, which forces
  intermediate components to re-render

```tsx
// ❌ New object reference on every render — breaks React.memo
<UserCard style={{ margin: 8 }} />

// ✅ Stable reference
const cardStyle = { margin: 8 };
<UserCard style={cardStyle} />

// ❌ Index as key — misleads React's reconciler
{items.map((item, i) => <Item key={i} {...item} />)}

// ✅ Stable unique key
{items.map((item) => <Item key={item.id} {...item} />)}
```

---

### Large List Optimization

Rendering thousands of DOM nodes kills scroll performance. Use virtualization to render
only what's visible in the viewport.

- Use **`react-window`** (lightweight) or **`react-virtualized`** (feature-rich) for
  long lists, tables, and infinite scroll scenarios
- Never render an unbounded list directly into the DOM

```tsx
import { FixedSizeList } from 'react-window';

<FixedSizeList
  height={600}
  width="100%"
  itemCount={users.length}
  itemSize={60}
>
  {({ index, style }) => (
    <div style={style}>
      <UserRow user={users[index]} />
    </div>
  )}
</FixedSizeList>
```

---

### Context Performance

React Context re-renders every consumer when the context value changes. Use it carefully
for values that change rarely (theme, locale, auth). For frequently changing state,
prefer Redux or Zustand.

- **Avoid unnecessary context re-renders** by splitting contexts — separate
  frequently-changing values from stable ones
- **Memoize context values** with `useMemo` to prevent consumers from re-rendering
  when the parent re-renders but the value hasn't changed

```tsx
// ✅ Memoized context value
const ThemeContext = createContext(null);

function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState('light');
  const value = useMemo(() => ({ theme, setTheme }), [theme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
```

---

### Redux Selector Memoization

- Use **reselect** or **RTK's `createSelector`** to memoize derived state from the
  Redux store
- Avoid computing derived data inside `useSelector` callbacks — they run on every render

```ts
// store/selectors/userSelectors.ts
import { createSelector } from '@reduxjs/toolkit';

const selectUsers = (state: RootState) => state.users.list;

export const selectActiveUsers = createSelector(
  selectUsers,
  (users) => users.filter((u) => u.isActive)
);
```

---

### Performance Checklist (per PR)

| Check | Status |
|---|---|
| Route-level code splitting implemented with `React.lazy` | ☐ |
| Lazy components wrapped in `<Suspense>` | ☐ |
| `React.memo` applied to components with stable props | ☐ |
| `useMemo` used for expensive computations | ☐ |
| `useCallback` used for functions passed to memoized children | ☐ |
| No array index used as `key` | ☐ |
| Large lists virtualized with `react-window` | ☐ |
| Context value memoized with `useMemo` | ☐ |
| Redux selectors memoized with `createSelector` | ☐ |
