---
name: react-api-standards
description: >
  Apply this skill whenever working on React.js projects that require guidance on API
  integration design. Use this when a user asks about how to fetch data in React, whether
  to use RTK Query or TanStack Query, how to centralize API logic, how to handle loading
  and error states from API calls, how to normalize API responses, how to implement the
  DTO pattern, or how to handle API errors consistently. Also trigger when reviewing
  React components that contain direct fetch or axios calls, manual loading/error state
  management, or inconsistent API error handling. Trigger when a user asks "where should
  API calls live in a React app" or "how do I handle server state".
---

# React API Design Guidelines

Covers: Server state libraries, service layer centralisation, DTO pattern, response
normalisation, and consistent error handling — mapped to section 8 of the React Coding
Standards.

---

## 8. API Design Guidelines

API integration must be consistent, centralized, and resilient. Components must never
manage raw HTTP calls, loading state, or error state manually — these concerns belong in
the data layer.

---

### Use RTK Query or TanStack Query for Server State

All server state (data fetched from APIs) must be managed by **RTK Query** or
**TanStack Query**. These libraries handle caching, loading states, error states,
background refetching, request deduplication, and cache invalidation automatically.

Do not store server state in Redux slices or `useState`.

```ts
// ✅ RTK Query — define endpoints in an API slice
// store/api/userApi.ts
import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react';
import type { User, CreateUserDto } from '../../types';

export const userApi = createApi({
  reducerPath: 'userApi',
  baseQuery: fetchBaseQuery({
    baseUrl: import.meta.env.VITE_API_BASE_URL,
    prepareHeaders: (headers) => {
      const token = getAuthToken();
      if (token) headers.set('Authorization', `Bearer ${token}`);
      return headers;
    },
  }),
  tagTypes: ['User'],
  endpoints: (builder) => ({
    getUsers:    builder.query<User[], void>({ query: () => '/users', providesTags: ['User'] }),
    getUserById: builder.query<User, string>({ query: (id) => `/users/${id}` }),
    createUser:  builder.mutation<User, CreateUserDto>({
      query: (body) => ({ url: '/users', method: 'POST', body }),
      invalidatesTags: ['User'],
    }),
    updateUser: builder.mutation<User, { id: string; body: Partial<User> }>({
      query: ({ id, body }) => ({ url: `/users/${id}`, method: 'PATCH', body }),
      invalidatesTags: ['User'],
    }),
  }),
});

export const {
  useGetUsersQuery,
  useGetUserByIdQuery,
  useCreateUserMutation,
  useUpdateUserMutation,
} = userApi;
```

```tsx
// ✅ Component — consumes server state through generated hooks, no manual state
function UserList() {
  const { data: users, isLoading, isError, refetch } = useGetUsersQuery();

  if (isLoading) return <Spinner aria-label="Loading users" />;
  if (isError)   return <ErrorMessage onRetry={refetch} />;

  return (
    <ul>
      {users?.map((user) => <UserCard key={user.id} user={user} />)}
    </ul>
  );
}
```

---

### Avoid Manual Loading & Error State Handling

Manual `useState`-based loading/error management is error-prone, repetitive, and leads
to inconsistent UX. RTK Query and TanStack Query eliminate this pattern entirely.

```tsx
// ❌ Manual — verbose, inconsistent, easy to get wrong
function UserList() {
  const [users, setUsers]     = useState<User[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    fetchUsers()
      .then(setUsers)
      .catch(() => setError('Failed to load users'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Spinner />;
  if (error)   return <p>{error}</p>;
  return <UserTable users={users} />;
}

// ✅ RTK Query — loading and error handled by the library
function UserList() {
  const { data: users, isLoading, isError } = useGetUsersQuery();
  if (isLoading) return <Spinner />;
  if (isError)   return <ErrorMessage />;
  return <UserTable users={users ?? []} />;
}
```

---

### Centralize API Logic in the Service Layer

No component or hook may import `axios` or call `fetch` directly. All HTTP logic must
live in the service layer (`src/services/`) or in RTK Query endpoint definitions
(`src/store/api/`).

**Service layer structure:**

```
src/
├── services/
│   ├── httpClient.ts       // Axios instance with interceptors
│   ├── userService.ts      // User-related API calls (non-RTK)
│   └── authService.ts      // Auth-related API calls
└── store/
    └── api/
        ├── userApi.ts      // RTK Query: user endpoints
        └── productApi.ts   // RTK Query: product endpoints
```

```ts
// services/httpClient.ts — shared Axios instance
import axios from 'axios';
import { normalizeError } from './errorNormalizer';

export const httpClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 10_000,
});

// Attach auth token to every request
httpClient.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Normalize error shape on every failed response
httpClient.interceptors.response.use(
  (response) => response,
  (error) => Promise.reject(normalizeError(error))
);
```

---

### Use the DTO Pattern for API Responses

Define **Data Transfer Objects (DTOs)** to represent the shape of data coming from and
going to the API. DTOs serve as the contract boundary between the API and the frontend
domain model. They prevent raw API shapes from leaking into component props.

```ts
// types/dto/UserDto.ts — shape the API actually returns
export interface UserDto {
  user_id:    string;
  first_name: string;
  last_name:  string;
  email_addr: string;
  is_active:  boolean;
  created_at: string; // ISO date string from API
}

// types/domain/User.ts — domain model used inside the app
export interface User {
  id:        string;
  firstName: string;
  lastName:  string;
  email:     string;
  isActive:  boolean;
  createdAt: Date;
}
```

```ts
// services/userService.ts — map DTO to domain model
import type { UserDto } from '../types/dto/UserDto';
import type { User }    from '../types/domain/User';

export function mapUserDtoToUser(dto: UserDto): User {
  return {
    id:        dto.user_id,
    firstName: dto.first_name,
    lastName:  dto.last_name,
    email:     dto.email_addr,
    isActive:  dto.is_active,
    createdAt: new Date(dto.created_at),
  };
}
```

When using RTK Query, apply the transformation in the `transformResponse` option:

```ts
getUsers: builder.query<User[], void>({
  query: () => '/users',
  transformResponse: (response: UserDto[]) => response.map(mapUserDtoToUser),
}),
```

---

### Normalize API Responses

Inconsistent API response structures cause defensive checks to proliferate across
components. Normalize all responses at the service/API layer so components always receive
a predictable shape.

```ts
// Wrap paginated list responses in a consistent envelope
export interface PaginatedResponse<T> {
  items:       T[];
  total:       number;
  page:        number;
  pageSize:    number;
  hasNextPage: boolean;
}

// utils/normalizeList.ts
export function normalizePaginatedResponse<T>(raw: {
  data: T[];
  meta: { total: number; page: number; per_page: number };
}): PaginatedResponse<T> {
  return {
    items:       raw.data,
    total:       raw.meta.total,
    page:        raw.meta.page,
    pageSize:    raw.meta.per_page,
    hasNextPage: raw.meta.page * raw.meta.per_page < raw.meta.total,
  };
}
```

---

### Handle API Errors Consistently

Refer to the **`react-error-handling`** skill for the full error normalization and
logging pattern. Summary of API-specific rules:

- Normalize all API errors to a consistent `ApiError` shape in the service layer
  (status, code, message, optional field)
- Never surface raw Axios or fetch error objects to components
- For RTK Query, use the `isError` + typed `error` fields from the generated hooks
- Display user-friendly messages and provide a retry mechanism
- Log all API errors to the centralized monitoring tool

```tsx
// ✅ Consistent error handling with RTK Query
const { isError, error } = useGetUsersQuery();

if (isError) {
  const apiError = error as ApiError;
  return (
    <ErrorAlert
      message={apiError.message ?? 'Failed to load users.'}
      onRetry={refetch}
    />
  );
}
```

---

### API Standards Checklist (per feature / PR)

| Check | Status |
|---|---|
| RTK Query or TanStack Query used for all server state | ☐ |
| No `useState`-based manual loading/error state for API calls | ☐ |
| No direct `axios` / `fetch` calls inside components or hooks | ☐ |
| API logic centralized in `services/` or `store/api/` | ☐ |
| DTOs defined for all API request and response shapes | ☐ |
| DTO-to-domain mapping applied before data reaches components | ☐ |
| API responses normalized to a consistent shape | ☐ |
| API errors normalized and user-friendly messages shown | ☐ |
| Auth token attached via interceptor, not per-call | ☐ |
| Cache invalidation tags configured for mutations | ☐ |
