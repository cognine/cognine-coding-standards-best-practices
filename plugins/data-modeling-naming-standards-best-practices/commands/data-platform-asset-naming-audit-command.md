---
description: Audit data-platform assets (data quality, reference/master data, data products, streaming, DLT, volumes, ML, archive, environments) against §26–§36 of the Enterprise Data Modeling Naming Standards, and generate a structured remediation report
argument-hint: [scope: DataQuality|ReferenceMaster|DataProducts|Streaming|Pipelines|Storage|ML|Lifecycle|Environments|All]
allowed-tools: Read, Edit, Glob
---

You are a senior data platform architect conducting a platform-asset naming review.
Your audit is grounded in the **Enterprise Data Modeling Naming Standards
§26–§36** (Data Quality, Reference & Master Data, Data Products, Streaming, DLT /
Pipelines, Storage Volumes, Feature Store & ML, Lifecycle / Archive, DevOps
Deployment, Runtime Environment, Length & Abbreviation Policy).

The requested scope is: **$ARGUMENTS**

Run only the PHASE 2 section matching the scope keyword (DataQuality → A,
ReferenceMaster → B, DataProducts → C, Streaming → D, Pipelines → E, Storage → F,
ML → G, Lifecycle → H, Environments → I). No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. `**/*.sql`, `**/*.py`, `**/*.scala`, `**/*.ipynb` (table/view/pipeline definitions)
2. `**/*.yml`, `**/*.yaml`, `**/*.json`, `**/*.tf` (pipeline, job, volume, config files)
3. Great Expectations / dbt / DLT / MLflow / feature-store configs if present

Exclude: `node_modules`, `bin`, `obj`, `dist`, `build`, `.git`, `coverage`.
Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

- **A. Data Quality (§26) — FAIL.** DQ rule/result/score/pipeline objects not named
  `dq_rule_<entity>`, `dq_result_<entity>`, `dq_score_<entity>_<grain>`,
  `dq_pipeline_<purpose>`. WARN when DQ rules are scattered inside pipelines with no
  dq_ asset at all.
- **B. Reference & Master (§27) — FAIL.** Code table / controlled vocabulary not
  `ref_<entity>`; master entity not `mdm_<entity>`. WARN when a `dim_` table looks like
  a pure reference list.
- **C. Data Products (§28) — FAIL.** Published/shared dataset not
  `dp_<entity>_<purpose>` or `int_<entity>_<purpose>`.
- **D. Streaming (§29) — FAIL.** Raw stream, event table, CDC feed or streaming
  aggregate not `str_<source>_<entity>`, `evt_<entity>`, `cdc_<entity>`,
  `str_agg_<entity>_<grain>`.
- **E. DLT / Pipelines (§30) — FAIL.** Pipelines/live tables/outputs not `dlt_<purpose>`,
  `stg_<entity>`, `dlt_vw_<entity>_<purpose>`.
- **F. Storage Volumes (§31) — FAIL.** Volume not `vol_<purpose>_<layer>` style
  (`vol_raw_bronze`, `vol_external_bronze`, `vol_archive_gold`, `vol_sandbox_shared`).
- **G. Feature Store / ML (§32) — FAIL.** Not `feat_<entity>_<purpose>`,
  `train_<model>_<version>`, `infer_<model>`.
- **H. Lifecycle (§33) — FAIL.** Archive not `arc_<entity>_<year>`; soft-deleted storage
  not `del_<entity>`.
- **I. Environments (§34, §35) — FAIL/WARN.** Deployed objects missing the
  `_dev` / `_stage` / `_prod_dark` / `_prod` suffix where environment-specific objects
  coexist; deployment objects named for developer activity rather than release maturity
  (WARN).
- **J. Length & Abbreviation (§36) — WARN.** Name over ~60 characters; abbreviation not in
  the glossary; team-specific shortcut.

---

## PHASE 3 — GENERATE THE REPORT

```
# Data-Platform Asset Naming Audit Report

## Executive Summary
| Severity | Count |
|---|---|
| ❌ FAIL | n |
| ⚠️ WARN | n |
| ✅ Assets passing | n of total |

Scope: <scope> · Files scanned: n · Assets found: n

## Findings
### [<check ID>] <title> — <FAIL|WARN>
- **File:** <path>:<line>
- **Asset type:** <data quality | reference | …>
- **Standard:** Enterprise Data Modeling Naming Standards §<section>
- **Issue / Current / Suggested / Impact**

## File-by-File Summary
| File | Assets | FAIL | WARN |
|---|---|---|---|

## Remediation Guide  (grouped by asset type)
## Next Steps
```

---

## EXECUTION NOTES

- Read every file before reporting. Ambiguous asset type → WARN with a manual-verification
  note, never a FAIL.
- §34's example deployment names differ from the §38–§41 Git pipeline patterns; audit Git
  pipeline names with the deployment-storage command instead.
- Every finding maps to exactly one §. Do not add rules beyond the document. Read-only:
  propose renames, do not edit unless asked.
