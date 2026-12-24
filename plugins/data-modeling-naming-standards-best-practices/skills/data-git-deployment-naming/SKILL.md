---
name: data-git-deployment-naming
description: >
  Apply this skill whenever working on Git repositories, CI/CD pipelines, workflow
  files or release tags that deploy enterprise data-platform capabilities. Use this
  when a user asks how to name a deployment repository (<capability>-<platform>-
  deployments), a dev / stage / dark-production / production pipeline
  (deploy_dev_, deploy_stage_, deploy_prod_dark_, deploy_prod_), a GitHub workflow
  file (deploy-<env>-<capability>.yml), or a release tag
  (release_<yyyy>_<mm>_<dd>_<capability>_<purpose>). Also trigger when reviewing
  .github/workflows files, pipeline definitions or release tags for naming.
---

# Git & Deployment Naming

Covers: Git repository, dev/stage/dark-prod/prod pipeline, workflow file and release
tag naming, plus the end-to-end example — mapped to §37–§44 of *Enterprise Data
Modeling Naming Standards* ("Enterprise Git Deployment Naming"). Goal: a name says
**what business capability** is deployed and **where**.

---

## §37 Repository naming

Reflect business capability + platform, **not team names**.

Pattern: `<capability>-<platform>-deployments`
Examples: `customer-data-databricks-deployments`, `metering-platform-deployments`,
`usage-processing-deployments`, `billing-analytics-deployments`.
A single unified repo: `utility-data-platform-deployments`.

## §38–§41 Deployment pipeline names

| § | Environment | Pattern | Meaning |
|---|---|---|---|
| 38 | Dev | `deploy_dev_<capability>` | Safe environment; engineering validation; not business-visible |
| 39 | Stage | `deploy_stage_<capability>` | Near-production config; QA/business testing |
| 40 | Dark production | `deploy_prod_dark_<capability>` | Production infra, hidden from dashboards/APIs; performance validation |
| 41 | Production | `deploy_prod_<capability>` | Official release; business-visible; schedules and consumers enabled |

Capabilities in the examples: `customer`, `metering`, `usage_processing`, `billing`,
`payment`, `service_ops`.

```text
# ❌
deploy-prod-usage     (hyphens for a pipeline name)
usage_prod_deploy     (environment not in the prescribed position)

# ✅
deploy_dev_usage_processing
deploy_stage_usage_processing
deploy_prod_dark_usage_processing
deploy_prod_usage_processing
```

## §42 Workflow file naming (inside the repo)

Pattern: `deploy-<env>-<capability>.yml` — env is `dev`, `stage`, `prod-dark` or
`prod` (hyphens in file names, unlike the underscore pipeline names).
Examples: `deploy-dev-customer.yml`, `deploy-prod-dark-usage.yml`,
`deploy-prod-usage.yml`. This keeps CI logs readable and searchable.

```text
# ❌ deploy_dev_usage.yml   deployProdUsage.yml
# ✅ deploy-dev-usage.yml
```

## §43 Release tags

Pattern: `release_<yyyy>_<mm>_<dd>_<capability>_<purpose>`
Examples: `release_2026_02_25_customer_model_upgrade`,
`release_2026_03_18_billing_aggregation_fix`. Tags must match deployment logs and
release notes.

## §44 Full chain (reference example)

| Item | Name |
|---|---|
| Repo | `utility-data-platform-deployments` |
| Pipelines | `deploy_dev_usage_processing` → `deploy_stage_usage_processing` → `deploy_prod_dark_usage_processing` → `deploy_prod_usage_processing` |
| Workflows | `deploy-dev-usage.yml`, `deploy-stage-usage.yml`, `deploy-prod-dark-usage.yml`, `deploy-prod-usage.yml` |
| Tag | `release_2026_02_25_usage_pipeline_upgrade` |

---

### Git & Deployment Naming Checklist (per PR)

| Check | Status |
|---|---|
| Repo is `<capability>-<platform>-deployments` (no team names) — §37 | ☐ |
| Dev pipeline `deploy_dev_<capability>` — §38 | ☐ |
| Stage pipeline `deploy_stage_<capability>` — §39 | ☐ |
| Dark-prod pipeline `deploy_prod_dark_<capability>` — §40 | ☐ |
| Prod pipeline `deploy_prod_<capability>` — §41 | ☐ |
| Workflow file `deploy-<env>-<capability>.yml` — §42 | ☐ |
| Release tag `release_<yyyy>_<mm>_<dd>_<capability>_<purpose>` and matches release notes — §43 | ☐ |
