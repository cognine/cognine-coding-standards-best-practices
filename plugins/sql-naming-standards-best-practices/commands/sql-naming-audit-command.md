---
description: Audit SQL scripts against §2 (General Naming Principles), §3 (Stored Procedure Naming) and §4 (Function Naming) of the SQL Naming Standards, and generate a structured remediation report
argument-hint: [scope: General|StoredProcedures|Functions|All]
allowed-tools: Read, Edit, Glob
---

You are a senior database engineer conducting a SQL naming review.
Your audit is grounded in the project's **SQL Naming Standards — Stored Procedures
and Functions, §2 (General Naming Principles), §3 (Stored Procedure Naming
Standards) and §4 (Function Naming Standards)**.

The requested scope is: **$ARGUMENTS**

- **General** → run PHASE 2 section A only.
- **StoredProcedures** → run PHASE 2 sections A and B.
- **Functions** → run PHASE 2 sections A and C.
- No argument, or anything else → default to **All** (run every section).

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.sql`
2. Any script/migration file that contains `CREATE PROCEDURE`, `CREATE PROC`,
   `CREATE FUNCTION` (including `CREATE OR ALTER` and `ALTER`) — e.g. in `Migrations/`,
   `Scripts/`, `Database/`, `db/`.

Exclude: `node_modules`, `bin`, `obj`, `dist`, `build`, `.git`, `coverage`.

Read every discovered file before producing any output. Ignore DDL inside `--` and
`/* */` comments. Extract the object name from every procedure and function
definition (drop the schema and square brackets).

---

## PHASE 2 — CHECKS

### A. General Naming Principles (all objects)

- **A-01 Naming Style (§2.1) — FAIL.** A name segment starts lower-case
  (`usp_Get_customer`, `usp_getcustomer`). PASS when PascalCase, or when the whole
  codebase demonstrably follows one consistent existing convention (then WARN once,
  noting the convention).
- **A-02 Unapproved Abbreviation (§2.2) — WARN.** A word is clearly truncated
  (`Cust`, `Emp`, `Qty`, `Addr`). Manual verification: it may be officially approved.
- **A-03 Not Meaningful/Business-Aligned (§2.3) — FAIL** for a bare `Data`/`Info`
  entity (`usp_Get_Data`); **WARN** when the name is vague but not clearly generic.
- **A-04 Generic or Temporary Name (§2.4) — FAIL.** Name (or its action/entity part)
  is `TestSP`, `TempFunction`, `Proc1`, `sp1`, `Test*`, `Temp*`.
- **A-05 Spaces / Special Characters (§2.5) — FAIL.** Name contains anything other
  than letters, digits and `_` (including bracket-quoted names with spaces or `-`).
- **A-06 Singular vs. Plural (§2.6) — WARN.** Plural entity on a single-record action
  (`usp_Get_Customers`). A singular or collective entity on `GetAll`
  (`rpt_GetAll_SalesSummary`) is allowed and must not be flagged. Manual verification needed.

### B. Stored Procedure Naming (§3)

- **B-01 Standard Format (§3.1) — FAIL.** Name is not `<prefix>_<Action>_<BusinessEntity>`
  (e.g. `usp_GetCustomer` has no action/entity separator; `CustomerData - Load1`).
- **B-02 Action Keyword (§3.2) — FAIL.** Action is not one of Get, GetAll, Insert,
  Update, Delete, Load, Merge, Validate, Process, Refresh. (`Check` appears in the
  §3.3 example `val_Check_NullCustomer` — report it as WARN, not FAIL.)
- **B-03 Action vs. Behavior (§3.2) — WARN.** Read the body: `Get` that returns many
  rows, `GetAll` that returns one, `Update` that actually upserts (should be `Merge`),
  `Insert` that also updates.
- **B-04 Prefix (§3.3) — FAIL.** Prefix is not usp / etl / val / rpt (e.g. `sp_`,
  none, `proc_`).
- **B-05 Prefix vs. Role (§3.3) — WARN.** Prefix disagrees with what the body does
  (an `etl_` procedure that only serves one screen, a `usp_` procedure that is a
  report, a `val_` procedure that modifies data).

### C. Function Naming (§4)

- **C-01 Scalar Format (§4.1) — FAIL.** Scalar function is not `ufn_<Action><Entity>`
  (wrong prefix, extra underscores after the prefix, not PascalCase).
- **C-02 Table-Valued Format (§4.2) — FAIL.** Function returning `TABLE` /
  `@t TABLE` is not `tvf_<Action><Entity>` (e.g. a `ufn_` name on a TVF, or vice versa).
- **C-03 Output Not Described (§4.3 Rule 1) — WARN.** Name does not say what the
  function returns.
- **C-04 Implementation Details (§4.3 Rule 2) — FAIL.** Name contains a version
  (`V2`), `Using<Technique>`, or other internal detail
  (`ufn_CalculateTaxUsingLogicV2`).
- **C-05 Generic Name (§4.3 Rule 3) — FAIL.** `ufn_Data`, `ufn_Test`, `tvf_Data`, etc.
- **C-06 Business Logic Not Reflected (§4.3 Rule 4) — WARN.** The body implements a
  business rule (risk score, status derivation) but the name is purely technical.

---

## PHASE 3 — GENERATE THE REPORT

Produce the report in exactly this structure:

```
# SQL Naming Audit Report

## Executive Summary
| Severity | Count |
|---|---|
| ❌ FAIL | n |
| ⚠️ WARN | n |
| ✅ Objects passing | n of total |

Scope: <General|StoredProcedures|Functions|All> · Files scanned: n · Objects found: n
(procedures n, scalar functions n, table-valued functions n)

## Findings
### [<check ID>] <title> — <FAIL|WARN>
- **File:** <path>:<line>
- **Object:** <current name>
- **Standard:** SQL Naming Standards §<section>
- **Issue:** <what is wrong>
- **Current:**  `<violating name or snippet>`
- **Suggested:** `<fixed name>`
- **Impact:** <why it matters — readability, consistency, governance>

## File-by-File Summary
| File | Objects | FAIL | WARN |
|---|---|---|---|

## Remediation Guide
Grouped by pattern (prefix problems, action keywords, generic names, format, …),
with the rename pattern to apply and a reminder to update every caller
(application code, jobs, other procedures) and permissions when renaming.

## Next Steps
1. Fix all FAIL findings (renames).
2. Confirm WARN findings with the owning team (approved abbreviations, behavior vs. action).
3. Re-run /sql-naming-standards-best-practices:sql-naming-audit-command to confirm a clean report.
```

---

## EXECUTION NOTES

- Read every file before reporting. Do not report from file names alone.
- No false positives: if intent is ambiguous (abbreviations, plural/singular,
  behavior vs. action), emit a WARN with a manual-verification note, never a FAIL.
- Every finding maps to exactly one source-document section (§2.x, §3.x or §4.x).
- Do not invent rules beyond §2–§4; never flag a name for anything not in the standard.
- This command is read-only: suggest renames in the report; do not edit files unless the
  user explicitly asks you to apply them.
