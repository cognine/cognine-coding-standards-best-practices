---
name: data-platform-asset-naming
description: >
  Apply this skill whenever working on modern data-platform assets beyond core
  warehouse tables that need naming guidance. Use this when a user asks how to name
  data-quality assets (dq_rule_, dq_result_, dq_score_), reference or master data
  (ref_, mdm_), data products (dp_, int_), streaming assets (str_, evt_, cdc_,
  str_agg_), Delta Live Tables / pipeline objects (dlt_, stg_, dlt_vw_), storage
  volumes (vol_raw_bronze …), feature-store and ML datasets (feat_, train_, infer_),
  archive and soft-delete assets (arc_, del_), deployment pipeline object names,
  per-environment suffixes (_dev, _stage, _prod_dark, _prod), or the length and
  abbreviation policy. Also trigger when reviewing platform objects for naming.
---

# Data Platform Asset Naming

Covers: data quality, reference/master data, data products, streaming, DLT/pipelines,
storage volumes, feature store/ML, lifecycle/archive, DevOps deployment objects,
runtime environment suffixes, length/abbreviation policy — mapped to §26–§36 of
*Enterprise Data Modeling Naming Standards*. The patterns below are the document's
example rules; apply them as the naming contract for each asset type.

---

## Asset-type patterns

| § | Asset type | Why it exists | Patterns |
|---|---|---|---|
| 26 | Data quality (validation rules, expectation configs, profiling outputs, anomaly results) | Treat DQ as first-class; keep rules out of ad-hoc pipeline code | `dq_rule_<entity>`, `dq_result_<entity>`, `dq_score_<entity>_<grain>`, `dq_pipeline_<purpose>` |
| 27 | Reference & master data (controlled vocabularies, code tables, master entities) | Stops dimensions being misused as reference tables | `ref_<entity>`, `mdm_<entity>` |
| 28 | Data products / published datasets | Curated, shareable datasets for other teams | `dp_<entity>_<purpose>`, `int_<entity>_<purpose>` |
| 29 | Streaming (raw streams, event tables, CDC feeds, streaming aggregates) | Streaming must not look like batch | `str_<source>_<entity>`, `evt_<entity>`, `cdc_<entity>`, `str_agg_<entity>_<grain>` |
| 30 | Delta Live Tables / pipelines (pipelines, live tables, transformation outputs) | Consistent across incremental stages | `dlt_<purpose>`, `stg_<entity>`, `dlt_vw_<entity>_<purpose>` |
| 31 | Storage volumes / external data (ingestion, external, archive, sandbox) | Prevents storage naming chaos | `vol_raw_bronze`, `vol_external_bronze`, `vol_archive_gold`, `vol_sandbox_shared` |
| 32 | Feature store & ML (feature tables, training/inference datasets) | ML must integrate with the platform naming | `feat_<entity>_<purpose>`, `train_<model>_<version>`, `infer_<model>` |
| 33 | Lifecycle / archive (archived data, soft-deleted storage, retention snapshots) | Compliance + cost governance | `arc_<entity>_<year>`, `del_<entity>` |
| 34 | DevOps deployment (pipelines, runtime environments, release ids) | Reflect release maturity, not developer activity | `dev_validation_pipeline`, `stage_deployment_process`, `production_deployment_process_dark`, `production_deployment_process` |
| 35 | Runtime environment suffixes | Prevent dev/stage/prod confusion | `<object>_dev`, `<object>_stage`, `<object>_prod_dark`, `<object>_prod` |

```sql
-- ❌ streaming table named like a batch table; reference data posing as a dimension
CREATE TABLE meter_events (...);
CREATE TABLE dim_country_codes (...);

-- ✅
CREATE TABLE evt_meter_reading (...);
CREATE TABLE ref_country (...);
```

> Note: §34's deployment examples (`dev_validation_pipeline`, …) use different words
> than the Git pipeline names in §38–§41 (`deploy_dev_<capability>`, …). For Git /
> CI-CD pipelines follow the more specific §38–§41 patterns (see the
> deployment-naming skill); use §34/§35 for the runtime object names and per-environment
> suffixes.

---

## §36 Length and abbreviation policy

Max length about 60 characters · only glossary-approved abbreviations · no
team-specific shortcuts.

---

### Platform Asset Naming Checklist (per PR)

| Check | Status |
|---|---|
| DQ assets use `dq_rule_/dq_result_/dq_score_/dq_pipeline_` — §26 | ☐ |
| Reference tables `ref_<entity>`; master data `mdm_<entity>`; not modeled as dimensions — §27 | ☐ |
| Published datasets `dp_<entity>_<purpose>` / `int_<entity>_<purpose>` — §28 | ☐ |
| Streaming assets use `str_`, `evt_`, `cdc_`, `str_agg_` — §29 | ☐ |
| DLT objects use `dlt_`, `stg_`, `dlt_vw_` — §30 | ☐ |
| Storage volumes `vol_<purpose>_<layer>` — §31 | ☐ |
| ML assets `feat_`, `train_<model>_<version>`, `infer_<model>` — §32 | ☐ |
| Archive `arc_<entity>_<year>`; soft-deleted `del_<entity>` — §33 | ☐ |
| Deployment object names reflect release maturity — §34 | ☐ |
| Environment suffix `_dev/_stage/_prod_dark/_prod` where used — §35 | ☐ |
| Length and abbreviation policy respected — §36 | ☐ |
