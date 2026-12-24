---
name: data-layer-and-table-naming
description: >
  Apply this skill whenever working on medallion-architecture data models that need
  naming guidance for layers, schemas, fact tables or dimension tables. Use this when
  a user asks how to name a bronze, silver or gold table (br_, slv_, gld_), how to
  name a schema, whether dbo / default / analytics schemas are allowed, how to name a
  fact table or declare its grain, how to name a dimension (dim_), or whether a
  dimension should be conformed and reusable. Also trigger when reviewing CREATE
  TABLE / CREATE SCHEMA statements or data-model diagrams for naming compliance.
---

# Data Layer, Schema, Fact & Dimension Naming

Covers: medallion layer naming, schema naming, fact tables, dimensions — mapped to
§6, §7, §8 and §9 of *Enterprise Data Modeling Naming Standards*.

---

## §6 Medallion layer naming

| Layer | Pattern | Examples | Purpose |
|---|---|---|---|
| Bronze | `br_<source>_<object>` | `br_api_customer`, `br_file_transaction` | Preserve source lineage |
| Silver | `slv_<domain>_<entity>` | `slv_customer_profile`, `slv_finance_invoice` | Standardized business entities |
| Gold | `gld_<subject>_<qualifier>` | `gld_customer_summary`, `gld_revenue_dashboard` | Analytics-ready semantic models |

```sql
-- ❌ no layer, no source/domain
CREATE TABLE customer (...);
CREATE TABLE br_customer (...);          -- bronze needs <source>_<object>
CREATE TABLE gld_revenue (...);          -- gold needs <subject>_<qualifier>

-- ✅
CREATE TABLE br_api_customer (...);
CREATE TABLE slv_customer_profile (...);
CREATE TABLE gld_customer_summary (...);
```

---

## §7 Schema naming

Pattern: `<layer>_<domain>` — e.g. `br_sales`, `slv_finance`, `gld_customer`.

Generic schemas **`default`, `analytics`, `dbo`, `data` are prohibited.**

```sql
-- ❌
CREATE TABLE dbo.slv_finance_invoice (...);
-- ✅
CREATE TABLE slv_finance.slv_finance_invoice (...);
```

---

## §8 Fact tables

Pattern: `fact_<business_process>`, optionally with grain: `fact_<process>_<grain>`.
Examples: `fact_transaction`, `fact_usage_event`, `fact_sales_daily`.

A fact table must:
- represent a measurable event,
- define its grain (in the name when helpful, always in the documentation),
- contain foreign keys,
- store numeric measures.

```sql
-- ❌ no business process, grain unknowable
CREATE TABLE sales_data (...);
-- ✅
CREATE TABLE fact_sales_daily (customer_key BIGINT, product_key BIGINT, order_count INT, sales_amount DECIMAL(18,2));
```

---

## §9 Dimension tables

Pattern: `dim_<entity>` — e.g. `dim_customer`, `dim_product`, `dim_device`, `dim_date`.

A dimension holds descriptive attributes only, is reusable across models and is
conformed across domains. Do not stuff measures into it, and do not create
near-duplicate per-team copies (a controlled vocabulary belongs in a `ref_` table —
see the platform-asset skill, §27).

---

### Layer / Table Naming Checklist (per PR)

| Check | Status |
|---|---|
| Bronze tables are `br_<source>_<object>` — §6 | ☐ |
| Silver tables are `slv_<domain>_<entity>` — §6 | ☐ |
| Gold tables are `gld_<subject>_<qualifier>` — §6 | ☐ |
| Schemas are `<layer>_<domain>`; no default/analytics/dbo/data — §7 | ☐ |
| Fact tables are `fact_<process>[_<grain>]`, grain defined — §8 | ☐ |
| Fact tables hold foreign keys and numeric measures — §8 | ☐ |
| Dimensions are `dim_<entity>`, descriptive only, reusable and conformed — §9 | ☐ |
