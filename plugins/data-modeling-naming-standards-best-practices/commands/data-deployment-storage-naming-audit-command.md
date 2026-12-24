---
description: Audit Git repositories, CI/CD pipelines, workflow files, release tags and ADLS storage paths against §37–§55 of the Enterprise Data Modeling Naming Standards, and generate a structured remediation report
argument-hint: [scope: Git|ADLS|All]
allowed-tools: Read, Edit, Glob
---

You are a senior data platform / DevOps engineer conducting a deployment and storage
naming review. Your audit is grounded in the **Enterprise Data Modeling Naming
Standards §37–§44 (Enterprise Git Deployment Naming) and §45–§55 (ADLS Storage Naming
Standards)**.

The requested scope is: **$ARGUMENTS**

- **Git** → PHASE 2 section A only.
- **ADLS** → section B only.
- No argument, or anything else → **All**.

---

## PHASE 1 — FILE DISCOVERY

1. Repository name: the directory name and the `origin` remote name found in
   `.git/config` (read-only).
2. `.github/workflows/*.yml`, `azure-pipelines*.yml`, `**/pipelines/**`, Databricks
   bundle/job files (`databricks.yml`, `resources/*.yml`)
3. Release notes / changelogs and tag references (`CHANGELOG*`, `RELEASE*`, `.git/refs/tags`)
4. For ADLS: `**/*.py`, `**/*.sql`, `**/*.scala`, `**/*.json`, `**/*.yml`, `**/*.tf`,
   `**/*.ipynb` containing `abfss://`, `abfs://`, `wasbs://`, `.dfs.core.windows.net`,
   `azurerm_storage_account`, `azurerm_storage_container`

Exclude: `node_modules`, `bin`, `obj`, `dist`, `build`, `coverage`.
Read every discovered file before producing any output.

---

## PHASE 2 — CHECKS

### A. Git Deployment Naming (§37–§44)

- **A-01 Repository Name (§37) — FAIL.** Not `<capability>-<platform>-deployments`
  (or `utility-data-platform-deployments` for a single unified repo); WARN if it names a
  team instead of a capability.
- **A-02 Dev Pipeline (§38) — FAIL.** Not `deploy_dev_<capability>`.
- **A-03 Stage Pipeline (§39) — FAIL.** Not `deploy_stage_<capability>`.
- **A-04 Dark Production Pipeline (§40) — FAIL.** Not `deploy_prod_dark_<capability>`.
- **A-05 Production Pipeline (§41) — FAIL.** Not `deploy_prod_<capability>`.
- **A-06 Workflow File (§42) — FAIL.** Not `deploy-<env>-<capability>.yml` with env in
  dev | stage | prod-dark | prod.
- **A-07 Release Tag (§43) — FAIL.** Not
  `release_<yyyy>_<mm>_<dd>_<capability>_<purpose>`; WARN when a tag does not appear in
  the release notes / deployment logs it must match.
- **A-08 Chain Consistency (§44) — WARN.** For a capability, pipelines, workflow files and
  the latest tag don't use the same capability token.

### B. ADLS Storage Naming (§45–§55)

- **B-01 Storage Account (§45) — FAIL.** Not `<org><platform><env>sa`, not lowercase
  alphanumeric, over 24 characters, or contains a project name.
- **B-02 Container (§46) — FAIL.** Not one of raw, curated, serving, sandbox, archive,
  external, or it names an entity/domain/project or an environment.
- **B-03 Folder Path (§47) — FAIL/WARN.** Path doesn't follow
  `<container>/<domain>/<entity>/<layer>/<yyyy>/<mm>/<dd>/`.
- **B-04 Layer Paths (§48–§50) — FAIL.** Bronze not under `raw/…/bronze/<yyyy>/<mm>/<dd>/`;
  silver not under `curated/…/silver/`; gold not under `serving/…/gold/`.
- **B-05 Streaming Path (§51) — FAIL.** Not `raw/<domain>/<entity>/stream/`.
- **B-06 Sandbox Path (§52) — FAIL.** Not `sandbox/<team>/<purpose>/`, or it mirrors a
  curated path.
- **B-07 Archive Path (§53) — FAIL.** Not `archive/<domain>/<entity>/<year>/`.
- **B-08 File Name (§54) — FAIL.** Not `<entity>_<source>_<yyyymmdd>_<batch>.<ext>`.
- **B-09 Partition Format (§55) — FAIL.** `2026-02-25`, `Feb2026` or `date=2026-02-25`
  instead of `yyyy/mm/dd`.

---

## PHASE 3 — GENERATE THE REPORT

```
# Deployment & Storage Naming Audit Report

## Executive Summary
| Severity | Count |
|---|---|
| ❌ FAIL | n |
| ⚠️ WARN | n |
| ✅ Items passing | n of total |

Scope: <Git|ADLS|All> · Files scanned: n

## Findings
### [<check ID>] <title> — <FAIL|WARN>
- **File:** <path>:<line>
- **Item:** <repo | pipeline | workflow | tag | path>
- **Standard:** Enterprise Data Modeling Naming Standards §<section>
- **Issue / Current / Suggested / Impact**

## File-by-File Summary
| File | Items | FAIL | WARN |
|---|---|---|---|

## Remediation Guide
## Next Steps
```

---

## EXECUTION NOTES

- Read every file before reporting. Skip paths/accounts built from variables
  (`${env}`, `{account}`) — report as WARN with a manual-verification note.
- Pipelines use underscores (§38–§41) and workflow files use hyphens (§42); do not flag
  that difference.
- Every finding maps to exactly one §. Do not add rules beyond the document. Read-only:
  suggest renames; do not edit unless asked.
