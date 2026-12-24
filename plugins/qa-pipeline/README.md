# QA Pipeline (Claude Code plugin)
Ten independent QA skills, the QA Workflow Wizard pane, guard hooks and shared engines in one plugin (`.claude-plugin/plugin.json`).

## The ten skills
Each skill is self-contained: it needs no earlier skill, reads any supported input (files, folders, links, pasted text) and never invents rules, values or relationships: gaps become open questions. The canonical order below is a recommendation, not a requirement; it is defined in `scripts/skills_contract.json` (IDs, prerequisites, expected outputs, mandatory/optional, milestones).

| # |        Skill folder        |     Contract ID          | What it does                                                       |
|---|----------------------------|--------------------------|--------------------------------------------------------------------|
| 1 | `requirements-discovery`   | `requirements-discovery` | Extracts what the sources actually say into a requirement inventory| 
|   |                            |                          | and finds gaps, ambiguities, contradictions and open questions.    |
| 2 | `specification-analysis`   | `requirements-analysis`  | Analyses requirements for completeness, consistency, clarity and   |
|   |                            |                          | testability and builds a structured specification.                 |
| 3 | `user-story-generation` | `user-story-finalization` | Creates or refines user stories and acceptance criteria, checks INVEST and produces draft stories. |
| 4 | `test-scenario-design` | `test-scenario-design` | Turns requirements, stories or UI evidence into functional, negative, boundary and edge-case scenarios, checked by `qa_core.py guardrails`. |
| 5 | `test-case-generation` | `test-case-generation` | Writes detailed test cases (steps, test data description, expected results, priority, automation candidate). |
| 6 | `test-data-generation` | `test-data-generation` | Generates and validates test data mapped to test cases, only where constraints are stated. |
| 7 | `deduplication-validation` | `deduplication-validation` | Review-only duplicate and quality check of any QA artifacts (Retain / Merge / Edit / Investigate). |
| 8 | `playwright-generation` | `playwright-generation` | Builds a Playwright TypeScript suite from test cases, the application's screens, or both (smoke tests, executable tests for cases that map to verified elements, `test.fixme` stubs for the rest) with `run-tests.bat` and Allure reporting; selectors are verified, never invented. |
| 9 | `test-failure-analysis` | `test-failure-analysis` | Classifies each failure of real Playwright/Allure/JUnit results (application defect, automation defect, environment issue, spec mismatch) and records the results of every test. |
| 10 | `requirements-traceability` | `requirements-traceability` | Establishes traceability and coverage between any two QA artifacts (`qa_core.py trace`). |

The skills are invoked by their folder names; the backend accepts either spelling and records the contract ID. Mandatory phases in an E2E run: `requirements-analysis`, `test-scenario-design`, `test-case-generation`, `playwright-generation`, `test-failure-analysis`, `requirements-traceability`; the other four are optional.

## Outputs

Every skill except Playwright generation writes ONE JSON response file (with its `openQuestions`) and nothing else; Playwright generation delivers a suite zip with its traceability CSVs. The backend writes the ONE run report (`QA-Run-Report.xlsx`) from the run record and, when chosen in the wizard, CSV, Markdown or Word copies of each skill's output. Nothing is ever approved automatically: an output is approved only through the Approve step for that exact file (see `scripts/ORCHESTRATION-REFERENCE.md`, "Approval policy").

## The wizard pane

The QA Workflow Wizard is a pane registered by `hooks/register.tsx`. Open (or reopen) it with `/qa-pane`; it needs a terminal at least 144 columns wide. It offers two modes, never mixed:

- **E2E Workflow**: runs the approved phases in the canonical order, one skill at a time.
- **Individual Skill**: runs only the selected skill in a one-skill workflow.

The pane collects the inputs and output formats, draws the workflow and each skill's milestones, and shows only what the run record contains.

## How orchestration works

When the wizard starts a run, the model follows `scripts/ORCHESTRATION.md` (an internal entrypoint, not a skill). In short:

1. Resolve and validate the inputs (`qa_core.py check-inputs`, `workflow validate-inputs`; shared rules in `scripts/INPUT-RESOLVER.md`, `scripts/SOURCES.md` and `scripts/UI-AND-URLS.md`).
2. Create the run record (`qa_core.py workflow create`, a `run.json` in the run folder) and check each phase's prerequisite (`workflow prereq`); a mode question is asked only when a real choice exists (`scripts/MODES.md`).
3. For each phase: `workflow begin`, run the skill, record its activity and milestones, validate its JSON with `scripts/validate_artifact.py`, ask for approval, then `workflow complete`. Every user question is bracketed by `workflow ask` / `workflow go` so the pane can show it.
4. At the end, `workflow finish` and `workflow report` rebuild the run report.

Rarely needed rules (approval policy, stale runs, sign-in, traceability, time-outs and packaging) are in `scripts/ORCHESTRATION-REFERENCE.md`.

## Hooks

`hooks/hooks.json` holds narrow guard hooks: they protect approved artifacts and run records (Write/Edit and shell commands: `scripts/guard_artifacts.py`, `scripts/guard_bash.py`) and structurally check known QA JSON files (`scripts/validate_artifact.py`). None approves anything or runs a skill.

## Layout

- `skills/<skill>/SKILL.md`: the ten skills (some with `references/` or `scripts/`).
- `scripts/qa_core.py` and `scripts/lib/qa_core/`: the backend (run record, engines, report).
- `scripts/skills_contract.json`: the skill registry; `scripts/skill_shared_blocks.json`: the paragraphs every SKILL.md carries verbatim.
- Requirements: Python 3.11 or newer (the backend and hooks run with `python`, or `py -3` on Windows).
- `scripts/tests/`: the test suite. Run from `scripts`: `python -m pytest -q`.
