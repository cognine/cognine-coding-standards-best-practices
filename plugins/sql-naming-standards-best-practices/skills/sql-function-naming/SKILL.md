---
name: sql-function-naming
description: >
  Apply this skill whenever working on SQL Server / T-SQL user-defined functions that
  need naming guidance. Use this when a user asks how to name a scalar function or a
  table-valued function, whether to use the ufn_ or tvf_ prefix, what the
  ufn_<Action><Entity> format means, whether a function name may include
  implementation details such as a version number, or whether names like ufn_Data or
  ufn_Test are acceptable. Also trigger when reviewing CREATE FUNCTION statements for
  naming compliance.
---

# SQL Function Naming

Covers: scalar function format, table-valued function format, and the four function
naming rules — mapped to §4 (4.1–4.3) of *SQL Naming Standards — Stored Procedures and
Functions*. General rules in §2 apply on top of these.

---

## §4.1 Scalar functions

```
ufn_<Action><Entity>
```

Action and entity are joined in one PascalCase token — no underscore between them
(unlike stored procedures).

| ✅ Examples |
|---|
| `ufn_GetAgeFromDOB` |
| `ufn_FormatPhoneNumber` |
| `ufn_CalculateTax` |

---

## §4.2 Table-valued functions

```
tvf_<Action><Entity>
```

| ✅ Examples |
|---|
| `tvf_GetActiveCustomers` |
| `tvf_GetOrdersByDate` |

Decide the prefix by what the function returns: `RETURNS TABLE` / `RETURNS @t TABLE`
→ `tvf_`; any single value → `ufn_`.

```sql
-- ❌ table-valued function with the scalar prefix
CREATE FUNCTION ufn_GetActiveCustomers() RETURNS TABLE AS RETURN (...);

-- ✅
CREATE FUNCTION tvf_GetActiveCustomers() RETURNS TABLE AS RETURN (...);
```

---

## §4.3 Function naming rules

### Rule 1 — Clearly describe the output

The name says what comes back.

```sql
-- ❌
ufn_Data
-- ✅
ufn_GetAgeFromDOB
```

### Rule 2 — No implementation details

Don't leak versions, algorithms or technique words into the name.

```sql
-- ❌
ufn_CalculateTaxUsingLogicV2
-- ✅
ufn_CalculateTax
```

### Rule 3 — Avoid generic names

`ufn_Data` and `ufn_Test` (and the like) are not allowed.

### Rule 4 — Reflect business logic

When the function implements a business rule, the name states the business purpose.

```sql
-- ✅
ufn_CalculateWildfireRiskScore
ufn_DeriveAssetStatus
```

---

### Function Naming Checklist (per PR)

| Check | Status |
|---|---|
| Scalar function is named `ufn_<Action><Entity>` — §4.1 | ☐ |
| Table-valued function is named `tvf_<Action><Entity>` — §4.2 | ☐ |
| Prefix matches the return type (scalar → ufn, table → tvf) — §4.1, §4.2 | ☐ |
| Name clearly describes the output — §4.3 Rule 1 | ☐ |
| No implementation details (versions, techniques) in the name — §4.3 Rule 2 | ☐ |
| Not generic (ufn_Data, ufn_Test) — §4.3 Rule 3 | ☐ |
| Business-rule functions are named for the business purpose — §4.3 Rule 4 | ☐ |
| General naming principles (§2) satisfied | ☐ |
