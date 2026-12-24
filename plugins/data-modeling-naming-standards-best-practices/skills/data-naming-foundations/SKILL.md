---
name: data-naming-foundations
description: >
  Apply this skill whenever working on enterprise data platform assets (data
  warehouse, lake, lakehouse, marts, semantic models, ML platforms, streaming,
  data products) that need guidance on naming philosophy and governance. Use this
  when a user asks why naming standards matter, what information a name must
  communicate, which names are prohibited anti-patterns (table1, temp_final, data,
  value, amt, dt, val, num, col1, output), how long a name may be, whether an
  abbreviation is allowed, what the naming validation checklist is, how naming is
  enforced, or when non-compliant assets must be fixed. Also trigger when reviewing
  any new data asset name for general compliance.
---

# Data Naming Foundations

Covers: architecture principles, naming philosophy, prohibited anti-patterns, length
and abbreviation policy, validation checklist, governance enforcement and compliance
— mapped to §1–§5, §20–§25 and §36 of *Enterprise Data Modeling Naming Standards*
(v2.0, Data Practice COE).

---

## §4 Naming is an architecture contract

Names are not developer preference. Every team follows them regardless of platform,
language or ingestion method. A name describes **business meaning, not technical
origin**, and must be machine-parseable so automation, lineage tools and governance
checks can rely on it. These standards cover every enterprise platform in §3: data
warehouse, lake, lakehouse, data mart, semantic models, ML platforms, APIs, streaming
systems and data products.

---

## §5 What every name must communicate

Design each name so a reader can tell:

| Aspect | Where it usually shows up |
|---|---|
| Layer | `br_` / `slv_` / `gld_` prefix, schema |
| Domain | `<domain>` segment |
| Entity | `<entity>` segment |
| Object type | `fact_`, `dim_`, `ref_`, `dq_` … prefix |
| Granularity | optional grain suffix, e.g. `_daily` |
| Business meaning | the words themselves |

**If a name needs separate documentation to be understood, it is non-compliant.**

```sql
-- ❌ origin-driven, meaningless
CREATE TABLE export_v2_final (...);

-- ✅ layer + domain + entity
CREATE TABLE slv_customer_profile (...);
```

---

## §20 Prohibited anti-patterns

Never use these names for tables, columns, schemas or outputs:

`table1` · `temp_final` · `data` · `value` · `new_table` · `amt` · `dt` · `val` ·
`num` · `col1` · `analytics` · `default` · `output`

Any name without clear meaning is non-compliant.

```sql
-- ❌
CREATE TABLE table1 (col1 INT, amt DECIMAL(10,2));
-- ✅
CREATE TABLE fact_transaction (customer_id INT, payment_amount DECIMAL(10,2));
```

---

## §36 Length and abbreviation policy

| Rule | Detail |
|---|---|
| Length | Keep names to roughly 60 characters at most |
| Abbreviations | Only glossary-approved abbreviations are allowed |
| Acronyms | Governed — no team-specific shortcuts |

Columns must also align with the enterprise glossary (§10). If a word is not in the
glossary, spell it out.

---

## §21 Validation checklist (before release)

Grain defined · naming compliant · keys standardized · dimensions reusable · data
dictionary provided · metadata columns included. (The compliance command in this
plugin runs exactly this list.)

---

## §22 Governance enforcement

The standard is enforced through automated validation scripts, CI/CD checks, schema
rules engines, architecture review boards, metadata scanning tools and data-catalog
compliance checks. Write names so these automated checks can pass without exceptions.

---

## §24 Compliance requirement

All **new** enterprise data assets must comply before production deployment.
Non-compliant existing assets are remediated during enhancement cycles or platform
modernization — do not rename production assets ad hoc; plan the remediation.

---

### Foundations Checklist (per asset / PR)

| Check | Status |
|---|---|
| Name conveys layer, domain, entity, object type, grain, business meaning — §5 | ☐ |
| Name describes business meaning, not technical origin — §4 | ☐ |
| No prohibited anti-pattern name — §20 | ☐ |
| Name ≈60 characters or fewer; only glossary-approved abbreviations — §36 | ☐ |
| §21 validation checklist items satisfied | ☐ |
| Asset complies before production deployment — §24 | ☐ |
