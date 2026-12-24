---
name: data-column-naming
description: >
  Apply this skill whenever working on column definitions in data models that need
  naming guidance. Use this when a user asks how to name a column, which suffix to use
  for keys (_key, _id, _sid, _source_id), counts and measures (_count, _number, _kg),
  money (_amount, _currency_code), prices (_price), dates and timestamps (_date,
  _timestamp, _datetime), booleans (is_<condition>_flag), status or type codes
  (_status_code, _status_desc, _type_code), or which audit and metadata columns are
  mandatory (created_datetime, load_datetime, source_system, pipeline_run_id …).
  Also trigger when reviewing CREATE TABLE statements, dbt/Spark schemas or data
  dictionaries for column naming.
---

# Data Column Naming

Covers: general column rules, identifiers, numeric, monetary, price, date/time,
boolean, status/code fields, mandatory audit and metadata columns — mapped to §10–§19
of *Enterprise Data Modeling Naming Standards*.

---

## §10 General column rules

Lowercase only · underscore separated · business terminology only · singular naming ·
no special characters · no unapproved abbreviations · aligned with the enterprise
glossary.

```sql
-- ❌
CustomerID, "Payment Amt", amt, dt
-- ✅
customer_id, payment_amount, transaction_date
```

---

## §11 Identifiers

| Kind | Pattern | Example |
|---|---|---|
| Surrogate key | `<entity>_key` | `customer_key` |
| Business key | `<entity>_id` | `customer_id` |
| System ID | `<entity>_sid` | `customer_sid` |
| External ID | `<entity>_source_id` | `customer_source_id` |

Pick the suffix by what the value is, not by habit — a warehouse-generated surrogate is
`_key`, never `_id`.

---

## §12 Numeric fields

| Type | Pattern | Examples |
|---|---|---|
| Integer | `<metric>_count`, `<metric>_number` | `order_count` |
| Decimal | `<metric>_<unit>` | `weight_kg`, `temperature_celsius` |

---

## §13 Monetary fields

Preferred: `<metric>_amount` plus `<metric>_currency_code` — `payment_amount`,
`payment_currency_code`. The source document allows omitting the currency column
only when the system stores a single currency.

## §14 Price fields

`<item>_price` plus `<item>_currency_code` — `product_price`, `product_currency_code`.

---

## §15 Date and time

| Type | Pattern | Example |
|---|---|---|
| Date | `<event>_date` | `service_date` |
| Timestamp | `<event>_timestamp` | `load_timestamp` |
| Datetime | `<event>_datetime` | `created_datetime` |

```sql
-- ❌
birth DATE, event_time TIMESTAMP
-- ✅
birth_date DATE, event_timestamp TIMESTAMP
```

---

## §16 Boolean fields

Pattern: `is_<condition>_flag` — `is_active_flag`, `is_deleted_flag`, `is_valid_flag`.

```sql
-- ❌
active BIT, is_active BOOLEAN
-- ✅
is_active_flag BOOLEAN
```

---

## §17 Status and code fields

`<entity>_status_code`, `<entity>_status_desc`, `<entity>_type_code` —
`customer_status_code`, `transaction_type_code`.

---

## §18 Mandatory audit columns

`created_datetime`, `updated_datetime`, `load_datetime`, `created_by`, `updated_by`.

## §19 Mandatory metadata columns

`source_system`, `source_object`, `ingestion_batch_id`, `pipeline_run_id`,
`record_source`.

Include both sets in new data assets; the §21 validation checklist requires
"metadata columns included".

---

### Column Naming Checklist (per PR)

| Check | Status |
|---|---|
| Lowercase, underscore separated, singular, no special characters — §10 | ☐ |
| Business terminology and glossary-approved abbreviations only — §10 | ☐ |
| Identifiers use `_key` / `_id` / `_sid` / `_source_id` correctly — §11 | ☐ |
| Counts `_count`/`_number`; decimals `<metric>_<unit>` — §12 | ☐ |
| Money `_amount` (+ `_currency_code`) and price `_price` (+ `_currency_code`) — §13, §14 | ☐ |
| Dates `_date`, timestamps `_timestamp`, datetimes `_datetime` — §15 | ☐ |
| Booleans are `is_<condition>_flag` — §16 | ☐ |
| Status/type fields end `_status_code` / `_status_desc` / `_type_code` — §17 | ☐ |
| Audit columns present (5) — §18 | ☐ |
| Metadata columns present (5) — §19 | ☐ |
| No prohibited names (amt, dt, val, num, col1, value, data …) — §20 | ☐ |
