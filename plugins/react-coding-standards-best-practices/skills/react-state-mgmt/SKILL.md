---
name: react-state-mgmt
description: >
  Apply this skill whenever working on React.js projects that require guidance on state
  management strategy. Use this when a user asks about whether to use Redux, Zustand, or
  React Context; how to organize Redux slices or store structure; the difference between
  UI state, server state, and domain state; when to use RTK Query vs Redux for server
  data; how to avoid unnecessary global state; or how to migrate away from legacy Redux
  patterns. Also trigger when reviewing React code for state management anti-patterns,
  overuse of global state, or mixing server state into Redux unnecessarily.
---

# React State Management Guidelines

Covers: Library choices, state categorization, server vs client state separation,
and Redux store organization.

---

## 5.5 State Management Guidelines

State management decisions have significant impact on performance, maintainability, and
testability. Follow these guidelines to keep state predictable, minimal, and
correctly scoped.

---

### Library Selection

| Scenario | Recommended Library | Notes |
|---|---|---|
| Complex global state, large apps | **Redux Toolkit (RTK)** | Only RTK — legacy Redux (`createStore`, hand-written reducers) is not permitted |
| Lightweight apps, simpler global state | **Zustand** | Simpler API, less boilerplate than RTK |
| Server/remote state | **RTK Query** (or TanStack Query) | Keep server state out of Redux slices entirely |
| Local component state | **`useState` / `useReducer`** | Don't elevate to global unless genuinely shared |

> **Rule:** Use **Redux Toolkit only** — avoid legacy Redux (`createStore`, `combineReducers`,
> hand-written action creators). Legacy Redux patterns are prohibited.

---

### State Categorization

All state in a React application falls into one of three categories. Each category
should be managed with the appropriate tool and should never be mixed.

```
┌─────────────────────────────────────────────────────────────┐
│                        STATE TYPES                          │
├──────────────────┬──────────────────┬───────────────────────┤
│   UI State       │  Server State    │   Domain State        │
├──────────────────┼──────────────────┼───────────────────────┤
│ Modal open/close │ API responses    │ Business entities     │
│ Tab selection    │ Cached data      │ (users, orders, etc.) │
│ Form dirty state │ Loading/error    │ Derived business      │
│ Sidebar toggle   │ Pagination       │ logic & relationships │
├──────────────────┼──────────────────┼───────────────────────┤
│ useState /       │ RTK Query /      │ Redux Toolkit slice / │
│ local component  │ TanStack Query   │ Zustand store         │
└──────────────────┴──────────────────┴───────────────────────┘
```

**Clearly separate these three types — never collapse them into a single store.**

---

### Server State — Keep It Out of Redux

Server state (data fetched from APIs) must **not** be stored in Redux slices.
Use **RTK Query** or **TanStack Query** instead. These libraries handle:

- Caching and cache invalidation
- Loading and error states automatically
- Background refetching and polling
- Deduplication of in-flight requests

```ts
// ✅ Server state — use RTK Query, not a Redux slice
// store/api/userApi.ts
import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react';

export const userApi = createApi({
  reducerPath: 'userApi',
  baseQuery: fetchBaseQuery({ baseUrl: '/api' }),
  endpoints: (builder) => ({
    getUsers: builder.query<User[], void>({
      query: () => '/users',
    }),
    getUserById: builder.query<User, string>({
      query: (id) => `/users/${id}`,
    }),
  }),
});

export const { useGetUsersQuery, useGetUserByIdQuery } = userApi;
```

```tsx
// ✅ Component consumes server state via RTK Query hook
function UserList() {
  const { data: users, isLoading, isError } = useGetUsersQuery();
  if (isLoading) return <Spinner />;
  if (isError)   return <ErrorMessage />;
  return <ul>{users?.map(u => <li key={u.id}>{u.name}</li>)}</ul>;
}
```

---

### Avoiding Unnecessary Global State

Global state has a real cost — it increases coupling, makes components harder to test,
and can cause unexpected re-renders across the tree.

**Before promoting state to global, ask:**
1. Is this state needed by more than two unrelated components?
2. Does it need to persist across route changes?
3. Is it impossible to co-locate it closer to where it's used?

If the answer to all three is **no**, keep it local.

```ts
// ❌ Anti-pattern — global state for local UI concern
dispatch(setModalOpen(true));

// ✅ Local state for local concern
const [isModalOpen, setIsModalOpen] = useState(false);
```

---

### Redux Toolkit Store Structure

Organize Redux store by feature/domain, not by entity type:

```
src/store/
├── index.ts              // configureStore — root store setup
├── api/
│   └── userApi.ts        // RTK Query API slices
├── slices/
│   ├── userSlice.ts      // Domain state: user list, selected user
│   ├── cartSlice.ts      // Domain state: cart items
│   └── uiSlice.ts        // Global UI state (if unavoidable)
└── selectors/
    └── userSelectors.ts  // Memoized selectors (createSelector)
```

```ts
// store/index.ts
import { configureStore } from '@reduxjs/toolkit';
import { userApi } from './api/userApi';
import userReducer from './slices/userSlice';

export const store = configureStore({
  reducer: {
    users: userReducer,
    [userApi.reducerPath]: userApi.reducer,
  },
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware().concat(userApi.middleware),
});

export type RootState   = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
```

---

### State Management Decision Flowchart

```
Is the state needed by multiple unrelated components?
         │
        No ──→ Use useState / useReducer (local)
         │
        Yes
         │
Is it data fetched from an API?
         │
        Yes ──→ Use RTK Query / TanStack Query (server state)
         │
        No
         │
Is the app large/complex?
         │
        Yes ──→ Use Redux Toolkit (RTK)
         │
        No ──→ Use Zustand
```

---

### State Management Checklist (per PR)

| Check | Status |
|---|---|
| Legacy Redux (`createStore`) not used | ☐ |
| Server state managed by RTK Query, not Redux slices | ☐ |
| UI state kept local unless truly shared globally | ☐ |
| UI state, server state, and domain state clearly separated | ☐ |
| Zustand used for lightweight apps instead of RTK | ☐ |
| Redux selectors memoized with `createSelector` | ☐ |
| Store organized by feature/domain | ☐ |
