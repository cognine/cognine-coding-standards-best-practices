---
description: Run the project against §21 (Validation Checklist) and §24 (Compliance Requirement) of the Enterprise Data Modeling Naming Standards and report pass/fail per checklist item
allowed-tools: Read, Edit, Glob
---

You are a senior data governance reviewer performing a pre-production compliance
check. Your audit is grounded in the **Enterprise Data Modeling Naming Standards §21
— Validation Checklist** and **§24 — Compliance Requirement** (all new enterprise data
assets must comply before production deployment).

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.sql`, `**/*.py`, `**/*.scala`, `**/*.ipynb`, dbt/Spark model and schema files
2. Data dictionaries and model documentation (`*.md`, `*.csv`, `*.xlsx` names only)
3. `.github/workflows/**` and pipeline definitions

Exclude: `node_modules`, `bin`, `obj`, `dist`, `build`, `.git`, `coverage`.
Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS (one per §21 checklist item)

| # | §21 item | PASS when | FAIL / WARN when |
|---|---|---|---|
| 1 | Grain defined (§8) | Every `fact_` table states its grain in its name, a comment, or the data dictionary | FAIL for a fact table with no grain anywhere |
| 2 | Naming compliant (§6–§20, §36) | No table, schema or column violates the layer, schema, fact/dim, column and anti-pattern rules | FAIL for any violation (list them); recommend the data-model naming audit command for detail |
| 3 | Keys standardized (§11) | Surrogate `_key`, business `_id`, system `_sid`, external `_source_id` used consistently | WARN for mixed/ambiguous use; FAIL for a surrogate named `_id` (or vice versa) |
| 4 | Dimensions reusable (§9) | `dim_` tables are descriptive-only, conformed, no per-team duplicates | WARN for duplicated or measure-bearing dimensions |
| 5 | Data dictionary provided | A data dictionary / model documentation exists and covers the assets | FAIL when none exists |
| 6 | Metadata columns included (§19, §18) | `source_system`, `source_object`, `ingestion_batch_id`, `pipeline_run_id`, `record_source` (and the five audit columns) present | WARN per missing column |

---

## PHASE 3 — GENERATE THE REPORT

```
# Data Naming Compliance Checklist

| # | Checklist item (§21) | Result | Evidence |
|---|---|---|---|
| 1 | Grain defined | ✅ PASS / ❌ FAIL | <files, tables> |
| 2 | Naming compliant | ... | ... |
| 3 | Keys standardized | ... | ... |
| 4 | Dimensions reusable | ... | ... |
| 5 | Data dictionary provided | ... | ... |
| 6 | Metadata columns included | ... | ... |

Overall (§24): <READY FOR PRODUCTION | NOT READY — n items failing>

## Details
<per failing item: file:line, issue, suggested fix, standards §>

## Next Steps
```

---

## EXECUTION NOTES

- Read every file before reporting. Ambiguous cases are WARN with a manual-verification
  note, not FAIL.
- Existing non-compliant production assets are remediated during enhancement cycles or
  modernization (§24) — note them as "remediation backlog", not release blockers, unless
  the asset is new.
- Read-only: do not edit files unless the user explicitly asks.
