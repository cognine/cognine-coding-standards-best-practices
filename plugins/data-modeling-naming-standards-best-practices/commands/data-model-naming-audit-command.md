---
description: Audit data models (DDL, dbt/Spark schemas, data dictionaries) against §6–§20 and §36 (layers, schemas, fact/dimension tables, columns, anti-patterns) of the Enterprise Data Modeling Naming Standards, and generate a structured remediation report
argument-hint: [scope: Layers|Schemas|FactDim|Columns|All]
allowed-tools: Read, Edit, Glob
---

You are a senior data architect conducting a data-model naming review.
Your audit is grounded in the **Enterprise Data Modeling Naming Standards §6–§20
and §36** (Data Practice COE, v2.0).

The requested scope is: **$ARGUMENTS**

- **Layers** → PHASE 2 section A only.
- **Schemas** → section B only.
- **FactDim** → section C only.
- **Columns** → section D only.
- No argument, or anything else → **All** (every section).

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.sql`
2. `**/*.yml`, `**/*.yaml` that define models/sources/schemas (dbt `schema.yml`, `sources.yml`)
3. `**/*.py`, `**/*.scala`, `**/*.ipynb` containing `CREATE TABLE`, `saveAsTable`,
   `.createOrReplace`, or explicit schema (`StructType`) definitions
4. Data dictionaries / data-model documents (`*.md`, `*.csv`) if present

Exclude: `node_modules`, `bin`, `obj`, `dist`, `build`, `.git`, `coverage`.
Read every discovered file before producing any output. Ignore commented-out DDL.

---

## PHASE 2 — CHECKS

### A. Medallion Layer Naming (§6)

- **A-01 Bronze Pattern — FAIL.** Bronze table is not `br_<source>_<object>`.
- **A-02 Silver Pattern — FAIL.** Silver table is not `slv_<domain>_<entity>`.
- **A-03 Gold Pattern — FAIL.** Gold table is not `gld_<subject>_<qualifier>`.
- **A-04 Layer Not Declared (§5/§6) — FAIL.** Table has no approved prefix
  (br_, slv_, gld_, fact_, dim_, dq_, ref_, mdm_, dp_, int_, str_, evt_, cdc_, dlt_,
  stg_, feat_, train_, infer_, arc_, del_). Names a reader needs documentation to
  understand are non-compliant (§5).
- **A-05 Layer vs. Content — WARN.** Table named for one layer but its source/logic
  clearly belongs to another (e.g. a `gld_` table that is a raw copy).

### B. Schema Naming (§7)

- **B-01 Generic Schema — FAIL.** Schema is `default`, `analytics`, `dbo` or `data`.
- **B-02 Schema Pattern — FAIL.** Schema is not `<layer>_<domain>`
  (`br_sales`, `slv_finance`, `gld_customer`).

### C. Fact and Dimension Tables (§8, §9)

- **C-01 Fact Pattern — FAIL.** Fact table not `fact_<business_process>[_<grain>]`.
- **C-02 Grain Not Defined — WARN.** No grain in the name, comments, or data dictionary.
- **C-03 Fact Structure — WARN.** Fact table lacks foreign keys or numeric measures.
- **C-04 Dimension Pattern — FAIL.** Dimension not `dim_<entity>`.
- **C-05 Dimension Content — WARN.** Dimension holds measures, or looks duplicated per
  team/model instead of conformed and reusable.

### D. Column Naming (§10–§19)

- **D-01 Column Style (§10) — FAIL.** Not lowercase snake_case, has special characters,
  plural, or non-business wording.
- **D-02 Unapproved Abbreviation (§10/§36) — WARN.** Truncated word (`cust`, `qty`,
  `addr`); confirm against the enterprise glossary.
- **D-03 Identifiers (§11) — WARN.** Key/ID suffix doesn't match the value
  (`_key` surrogate, `_id` business, `_sid` system, `_source_id` external).
- **D-04 Numeric (§12) — FAIL/WARN.** Integer without `_count`/`_number`; decimal
  without a `_<unit>` suffix.
- **D-05 Money and Price (§13/§14) — FAIL/WARN.** Missing `_amount`/`_price`; missing
  `_currency_code` companion (WARN only when the system plausibly stores one currency).
- **D-06 Date/Time (§15) — FAIL.** DATE not `_date`, TIMESTAMP not `_timestamp`,
  DATETIME not `_datetime`.
- **D-07 Boolean (§16) — FAIL.** Not `is_<condition>_flag`.
- **D-08 Status/Code (§17) — FAIL.** Status or type column without
  `_status_code` / `_status_desc` / `_type_code`.
- **D-09 Audit Columns (§18) — WARN per missing column.** Check `created_datetime`,
  `updated_datetime`, `load_datetime`, `created_by`, `updated_by`.
- **D-10 Metadata Columns (§19) — WARN per missing column.** Check `source_system`,
  `source_object`, `ingestion_batch_id`, `pipeline_run_id`, `record_source`.
- **D-11 Anti-Pattern (§20) — FAIL.** Name is one of table1, temp_final, data, value,
  new_table, amt, dt, val, num, col1, analytics, default, output.
- **D-12 Length (§36) — WARN.** Name over ~60 characters.

---

## PHASE 3 — GENERATE THE REPORT

```
# Data-Model Naming Audit Report

## Executive Summary
| Severity | Count |
|---|---|
| ❌ FAIL | n |
| ⚠️ WARN | n |
| ✅ Assets passing | n of total |

Scope: <Layers|Schemas|FactDim|Columns|All> · Files scanned: n · Tables: n · Columns: n

## Findings
### [<check ID>] <title> — <FAIL|WARN>
- **File:** <path>:<line>
- **Asset:** <schema.table[.column]>
- **Standard:** Enterprise Data Modeling Naming Standards §<section>
- **Issue:** <what is wrong>
- **Current:**  `<violating name>`
- **Suggested:** `<compliant name>`
- **Impact:** <lineage, discoverability, automation, governance>

## File-by-File Summary
| File | Tables | FAIL | WARN |
|---|---|---|---|

## Remediation Guide
Grouped by pattern (layer prefixes, schemas, column suffixes, anti-patterns,
audit/metadata columns), with the rename/migration pattern for each. Remind that
production assets are remediated during enhancement cycles or modernization (§24).

## Next Steps
1. Fix FAIL findings on all new assets before production deployment (§24).
2. Confirm WARN findings against the enterprise glossary / data owner.
3. Re-run /data-modeling-naming-standards-best-practices:data-model-naming-audit-command.
```

---

## EXECUTION NOTES

- Read every file before reporting. No false positives — ambiguous cases are WARN with a
  manual-verification note.
- Every finding maps to exactly one standards section (§6–§20 or §36).
- Do not add rules beyond the document. This command is read-only: propose renames in the
  report and do not edit files unless the user explicitly asks.
