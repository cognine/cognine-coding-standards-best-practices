---
name: sql-stored-procedure-naming
description: >
  Apply this skill whenever working on SQL Server / T-SQL stored procedures that need
  naming guidance. Use this when a user asks how to name a stored procedure, which
  prefix to use (usp, etl, val, rpt), which action keyword to use (Get, GetAll,
  Insert, Update, Delete, Load, Merge, Validate, Process, Refresh), what the
  usp_<Action>_<BusinessEntity> format means, or whether a procedure name such as
  sp1 or TestProc is acceptable. Also trigger when reviewing CREATE PROCEDURE
  statements or SQL migration scripts for naming compliance.
---

# SQL Stored Procedure Naming

Covers: standard format, action keywords, prefixes, correct/incorrect examples —
mapped to §3 (3.1–3.4) of *SQL Naming Standards — Stored Procedures and Functions*.
General rules in §2 (PascalCase, no abbreviations, no special characters, …) apply
on top of these.

---

## §3.1 Standard format

```
<prefix>_<Action>_<BusinessEntity>
```

Three underscore-separated parts: type prefix, standardized action, business entity.

```sql
-- ❌ no separator between action and entity
CREATE PROCEDURE usp_GetCustomer ...

-- ✅
CREATE PROCEDURE usp_Get_Customer ...
CREATE PROCEDURE usp_Insert_Order ...
```

> Note: the §2 examples in the source document write `usp_GetCustomer`, but §3.1
> (the procedure-specific rule) and every §3.4 example use the underscore form above.
> Follow §3.1 for stored procedures.

---

## §3.2 Standardized action keywords

Use these keywords — and only these — consistently as the `<Action>` part.

| Action | Usage |
|---|---|
| `Get` | Retrieve a single record |
| `GetAll` | Retrieve multiple records |
| `Insert` | Insert a new record |
| `Update` | Update an existing record |
| `Delete` | Delete a record |
| `Load` | ETL data load |
| `Merge` | Insert or update (upsert logic) |
| `Validate` | Perform validation checks |
| `Process` | Execute business logic |
| `Refresh` | Refresh derived or aggregated data |

Pick the keyword by what the procedure does, not by taste: a procedure that returns
many rows is `GetAll`, not `Get`; an upsert is `Merge`, not `Update`.

```sql
-- ❌ non-standard verb
CREATE PROCEDURE usp_Fetch_Customer ...

-- ✅ standardized verb
CREATE PROCEDURE usp_Get_Customer ...
```

> Note: the §3.3 table's example `val_Check_NullCustomer` uses `Check`, which is not in
> the §3.2 keyword table. The bundled hook tolerates `Check`, but prefer `Validate`
> for new validation procedures.

---

## §3.3 Prefix standards

| Type | Prefix | Example |
|---|---|---|
| User stored procedure | `usp` | `usp_Get_Customer` |
| ETL procedure | `etl` | `etl_Load_DimCustomer` |
| Validation procedure | `val` | `val_Check_NullCustomer` |
| Reporting procedure | `rpt` | `rpt_GetAll_SalesSummary` |

Choose the prefix by the procedure's role. Do not use `sp_` or any other prefix — it
is not an approved type.

---

## §3.4 Examples

| ✅ Correct | ❌ Incorrect |
|---|---|
| `usp_Get_Customer` | `sp1` |
| `usp_GetAll_Customers` | `TestProc` |
| `usp_Insert_Order` | `CustomerData - Load1` |
| `etl_Load_DimCustomer` | |
| `etl_Merge_FactSales` | |
| `val_Validate_AssetData` | |
| `rpt_GetAll_SalesSummary` | |

---

### Stored Procedure Naming Checklist (per PR)

| Check | Status |
|---|---|
| Name follows `<prefix>_<Action>_<BusinessEntity>` — §3.1 | ☐ |
| Action is one of the ten standardized keywords — §3.2 | ☐ |
| Action matches the procedure's behavior (Get vs. GetAll, Insert vs. Merge) — §3.2 | ☐ |
| Prefix is usp / etl / val / rpt and matches the procedure's role — §3.3 | ☐ |
| Not a generic/temporary name (sp1, TestProc) — §3.4, §2.4 | ☐ |
| General naming principles (§2) satisfied | ☐ |
