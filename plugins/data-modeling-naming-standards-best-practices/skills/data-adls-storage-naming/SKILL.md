---
name: data-adls-storage-naming
description: >
  Apply this skill whenever working on Azure Data Lake Storage (ADLS) for an
  enterprise data platform and naming is in question. Use this when a user asks how to
  name a storage account (<org><platform><env>sa), which containers to create (raw,
  curated, serving, sandbox, archive, external), how to lay out folder paths
  (<container>/<domain>/<entity>/<layer>/<yyyy>/<mm>/<dd>/), how to name bronze,
  silver, gold, streaming, sandbox or archive paths, how to name data files
  (<entity>_<source>_<yyyymmdd>_<batch>.parquet), or how to name date partitions.
  Also trigger when reviewing abfss:// paths, ingestion code or Terraform for
  storage naming.
---

# ADLS Storage Naming

Covers: storage account, container, folder path, per-layer paths, streaming, sandbox,
archive, file naming and partition naming — mapped to §45–§55 of *Enterprise Data
Modeling Naming Standards* ("ADLS Storage Naming Standards"). Applies to all
ingestion, curated, sandbox, archive and external zones.

---

## §45 Storage account

Pattern `<org><platform><env>sa` — e.g. `cogdataedlsa`, `coglakeprodsa`,
`utilitylakeprdsa`. Lowercase only, no special characters, at most 24 characters
(Azure limit), no project names, stable long-term.

## §46 Containers

Containers represent **data zones** (lifecycle stage), never business entities:
`raw`, `curated`, `serving`, `sandbox`, `archive`, `external`. They are
environment-independent and contain no entity names.

```text
# ❌ customerdata   finance   files   projectx
# ✅ raw   curated   serving
```

## §47 Master folder path

```
<container>/<domain>/<entity>/<layer>/<yyyy>/<mm>/<dd>/
```

## §48–§50 Layer paths

| § | Layer | Pattern / examples | Date folders |
|---|---|---|---|
| 48 | Bronze | `raw/customer/customer_profile/bronze/2026/02/25/` · `raw/metering/meter_reading/bronze/2026/02/25/` | ingestion date |
| 49 | Silver | `curated/customer/customer_profile/silver/` · `curated/usage/usage_event/silver/` | only if snapshot-based |
| 50 | Gold | `serving/customer/customer_summary/gold/` · `serving/billing/revenue_summary/gold/` | analytics-ready, none shown |

Domain = business area (customer, metering, usage); entity = table name.

## §51–§53 Streaming, sandbox, archive

| § | Zone | Pattern | Example |
|---|---|---|---|
| 51 | Streaming | `raw/<domain>/<entity>/stream/` | `raw/metering/meter_event/stream/` |
| 52 | Sandbox | `sandbox/<team>/<purpose>/` | `sandbox/data_science/model_testing/` |
| 53 | Archive | `archive/<domain>/<entity>/<year>/` | `archive/customer/customer_profile/2023/` |

Sandbox paths must **never mirror curated paths**.

## §54 File names

Pattern `<entity>_<source>_<yyyymmdd>_<batch>.<ext>` —
`customer_profile_crm_20260225_001.parquet`, `usage_event_iot_20260225_002.json`,
`meter_reading_device_20260225_003.csv`.

## §55 Partition naming

Always `yyyy/mm/dd` folders. Never `2026-02-25`, `Feb2026` or `date=2026-02-25` —
`yyyy/mm/dd` is easier to automate, consistent across tools and avoids parsing issues.

```python
# ❌
path = "abfss://raw@coglakeprodsa.dfs.core.windows.net/usage/usage_event/bronze/date=2026-02-25/"
# ✅
path = "abfss://raw@coglakeprodsa.dfs.core.windows.net/usage/usage_event/bronze/2026/02/25/"
```

---

### ADLS Naming Checklist (per PR)

| Check | Status |
|---|---|
| Account `<org><platform><env>sa`, lowercase, ≤24 chars, no project name — §45 | ☐ |
| Container is a data zone (raw/curated/serving/sandbox/archive/external) — §46 | ☐ |
| Path follows `<container>/<domain>/<entity>/<layer>/<yyyy>/<mm>/<dd>/` — §47 | ☐ |
| Bronze/silver/gold paths follow their patterns — §48–§50 | ☐ |
| Streaming path `raw/<domain>/<entity>/stream/` — §51 | ☐ |
| Sandbox `sandbox/<team>/<purpose>/` and does not mirror curated — §52 | ☐ |
| Archive `archive/<domain>/<entity>/<year>/` — §53 | ☐ |
| Files `<entity>_<source>_<yyyymmdd>_<batch>.<ext>` — §54 | ☐ |
| Partitions are `yyyy/mm/dd` — §55 | ☐ |
