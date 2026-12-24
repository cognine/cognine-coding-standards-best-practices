---
name: sql-general-naming-principles
description: >
  Apply this skill whenever working on SQL / T-SQL code that creates or renames
  database objects (stored procedures, functions) and needs guidance on general
  naming principles. Use this when a user asks about PascalCase vs. lowercase names,
  whether an abbreviation like "Cust" is allowed, how to make an object name
  meaningful or business-aligned, why names like TestSP / TempFunction / Proc1 are
  banned, whether spaces or special characters are allowed in names, or when to use
  singular vs. plural. Also trigger when reviewing SQL scripts for naming issues.
---

# SQL General Naming Principles

Covers: naming style, abbreviations, meaningful names, generic/temporary names,
special characters, singular vs. plural — mapped to §2 (2.1–2.6) of *SQL Naming
Standards — Stored Procedures and Functions*. These principles apply to **all** SQL
objects; the procedure- and function-specific formats build on them.

---

## §2.1 Naming convention style

Use **PascalCase** for the words of an object name (preferred). If the organization
already has an established convention, follow that one consistently instead — never mix.

```sql
-- ❌ all lower-case words
CREATE PROCEDURE usp_Get_customer ...

-- ✅ PascalCase words
CREATE PROCEDURE usp_Get_Customer ...
```

---

## §2.2 Avoid unapproved abbreviations

Spell words out. An abbreviation is only acceptable when it has been officially
approved. (Prefixes such as `usp`, `etl`, `val`, `rpt`, `ufn`, `tvf` are the approved
type prefixes from §3.3 / §4 and are not "abbreviations" in this sense.)

```sql
-- ❌ unapproved abbreviation
CREATE PROCEDURE usp_Get_Cust ...

-- ✅ complete word
CREATE PROCEDURE usp_Get_Customer ...
```

---

## §2.3 Meaningful, self-explanatory, business-aligned names

A reader should know what the object does from the name alone, in business terms.

| Rule | ❌ Incorrect | ✅ Correct |
|---|---|---|
| Names the business concept | `usp_Get_Data` | `usp_Get_AssetDetails` |

---

## §2.4 Avoid generic or temporary names

Never ship names that look like scratch work: `TestSP`, `TempFunction`, `Proc1`,
`sp1`. Rename before committing.

---

## §2.5 No spaces or special characters

Names contain only letters, digits and underscores (as separators required by the
formats in §3 / §4). Bracket-quoting a name to smuggle in spaces or symbols is still a
violation.

```sql
-- ❌
CREATE PROCEDURE [usp Get Customer] ...

-- ✅
CREATE PROCEDURE usp_Get_Customer ...
```

---

## §2.6 Singular vs. plural

Default to the **singular** entity. Use the plural only when the object intentionally
works with a collection (typically with the `GetAll` action).

| Intent | ✅ Name |
|---|---|
| One record | `usp_Get_Customer` |
| Collection | `usp_GetAll_Customers` |

---

### General Naming Checklist (per PR)

| Check | Status |
|---|---|
| PascalCase (or the organization's existing convention, applied consistently) — §2.1 | ☐ |
| No unapproved abbreviations — §2.2 | ☐ |
| Name is meaningful and business-aligned — §2.3 | ☐ |
| No generic/temporary names (TestSP, TempFunction, Proc1) — §2.4 | ☐ |
| No spaces or special characters — §2.5 | ☐ |
| Singular unless intentionally a collection — §2.6 | ☐ |
