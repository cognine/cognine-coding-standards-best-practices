---
name: "deduplication-validation"
description: "Use when any QA artifacts must be checked for duplicates and quality, from supplied files only: requirements, user stories, acceptance criteria, specifications, test scenarios, test cases, test data, Playwright tests, UI designs or architecture diagrams, in any supported format (XLSX, CSV, DOCX, PDF, JSON, TXT, Markdown, images, UI links). Compare one artifact with itself or a chosen source against a chosen target. Finds exact and near duplicates, overlapping coverage, conflicting content, redundant scenarios, duplicate data and equivalent automation scripts with evidence, and recommends Retain / Merge / Edit / Investigate. Review only: nothing is changed without explicit approval. Needs no earlier skill."
---

# Deduplication Validation

## Output formats (applies before everything below)
**A skill's only output is ONE canonical JSON file; the plugin writes every other file.** Write no Excel, CSV, Markdown, HTML or other per-skill file and no separate report: put everything in the JSON (results, assumptions, gaps and an `openQuestions` array whose items carry `id`, `question`, `kind`, `askWho`, `status`, `source`; empty when there are none). The JSON is always written, whatever formats were chosen: it is the authoritative artifact, the file that is approved and handed on. When the start message selected other formats ("Output formats: ..."), the backend writes, as soon as this skill completes, ONE readable file of this skill's result per chosen format (CSV: the skill's records as one table; Markdown and Word: its sections and tables), beside the JSON. They are derived representations of the JSON: they carry its source ids, the skill and the JSON's checksum, are listed with it by `workflow handoff`, and are never approved on their own; with no format chosen none is written. The backend also builds the ONE run report (Excel by default) from `workflow complete --summary/--facts/--validation` and the JSON. Never ask the user again which formats they want.

## Mode
**Mode.** This skill has no Refine/Validate modes: the prerequisite check never answers `NEEDS CLARIFICATION` for it. Input that does not fit is `BLOCKED` (named in the answer) rather than silently processed; say which skill fits instead.

## Contract
| | |
|---|---|
| **Input** | a **source** artifact and, optionally, a **target** artifact: the user chooses both independently (for example `Requirements.docx` vs `UserStories.xlsx`; `TestCases.xlsx` vs `ExistingTestCases.csv`; `TestData.xlsx` vs `TestCases.xlsx`; Playwright tests vs test cases; a Figma/mockup vs UI requirements; an architecture diagram vs its documentation). With only a source, it is compared within itself. Mixed artifact types are allowed. |
| **Required validation** | each chosen input resolved with usable records; a URL that was not opened/extracted or an un-analysed image is reported as not yet usable, with alternatives. If detection of the artifact type is wrong, the user states it (`path::type`). |
| **Optional** | baseline approved artifact (read-only), validation rules the user states, legacy files (`spec.json`, `testcases.json`) in their old format: usable as inputs, never required. |
| **Output** | `dedup-validation_<timestamp>.json` (findings with IDs `DF-nnn`), in the run's output folder. Dataset review also writes the separate `DuplicateDatasetList_...json` (see "Dataset review mode"). All review artifacts are unapproved. |
| **Approval** | required before anything is applied. Ask which findings by ID with the Approve button; the backend records the session user (no name is asked for or typed). The engine never applies anything (`apply_approved` refuses on purpose: normalised records are a lossy copy of the source). Applying means writing a **new copy** of the source artifact with every field kept (acceptance-criterion, feature and requirement links, preconditions, data), the source and target untouched; "apply all" is not a decision. |
| **Errors** | unreadable input: report the limitation and alternatives; if the review is partial, say what stayed unreviewed. |
| **Preservation** | the reviewed artifacts, approved files and earlier reports are never overwritten. |

Read `${CLAUDE_PLUGIN_ROOT}/scripts/INPUT-RESOLVER.md` first (resolver, URL/browser protocol, evidence classes, output and approval rules).

## Steps
1. **Select** the source and target with the user (skip the question when the request names them). Resolve them with `qa_core.py resolve` and show one line each (name, type, extraction status).
2. **Run the engine:** `python "${CLAUDE_PLUGIN_ROOT}/scripts/qa_core.py" dedup --source <file>[::type] [--target <file>[::type]] --out <artifacts folder>`. It detects `exact-duplicate`, `near-duplicate`, `overlapping-coverage` and `conflicting-content` (same subject, opposite or different outcome), duplicate IDs, and empty or incomplete records. Each finding carries similarity, `severity` (High for conflicts, Medium for exact and near duplicates, Low for overlaps), the compared references, differing values and a recommendation with rationale. A scenario is never compared with the test case derived from it, a scenario is not compared with the cases of its own file, and valid/invalid twin tests (the same rule with a different input condition and the opposite outcome) are correct coverage, not a conflict. Test scenarios and cases are compared on meaning (synonyms and paraphrases, template wording ignored); step numbers and ids are not "differing values".
3. **Judge each finding, do not trust similarity alone:** keep records that differ in a business value, boundary, role, state, entry path or outcome (`Retain`); `Merge` only true duplicates (keep every requirement/AC/coverage reference of the retired item); `Edit` near duplicates that should be reworded or have a value fixed; `Investigate` conflicts and overlaps the sources cannot decide. UI/design artifacts: compare labels, controls and screens; architecture: compare components and relationships; never treat a mockup or a visual connection as a business rule.
4. **Report concisely:** counts by category and recommendation, the findings that need a decision, the artifact paths. Semantic duplicates with different wording that the engine cannot see are added as `Investigate` candidates, labelled as your judgement with your evidence.
5. **Apply only after explicit approval** of named findings: write a new copy of the source artifact (same schema, every field kept) with the approved Merge findings applied, together with the retired-to-surviving ID map (the engine's `merge_map` lists it and refuses a record whose id is missing or shared by another record), and report anything that could not be applied safely. Promoting that file is the user's decision, not this skill's.

## Inputs in legacy format
The pipeline files (`testcases.json`, `spec.json`, `rtm.json`, `testdata*.json`) are optional inputs in their legacy format, never prerequisites. The rules on what this skill must never do are in "Guardrails" at the end.

# Detailed methodology (retained from the earlier skill; written for scenarios and test cases, and the model for other artifact types)
The finding format, severities, ID map and approval model below stay valid. File names such as `testcases.json`, `spec.json` and `testcases.approved.json` are only examples of supplied inputs: use the user's files, and never block because one of these names is missing. The optional structural scripts apply only when the legacy JSON files are supplied.

## 1. Structural checks first (do not repeat them)
Check, on the files supplied: unique IDs, every case maps to one existing criterion and scenario, valid techniques and types, specific expected results, exact duplicates (same criterion, data and expected result), `[ASSUMPTION]` flags and a complete coverage matrix. For files in the pipeline's own shape you may run the plugin's `qa_core.py guardrails` and `qa_core.py trace` commands read-only; never point their output at an existing `rtm.json` or `coverage-summary.json`. Report what they say as the structural findings, and say so if a check could not be run.

## 2. What this skill adds (the review)
Work AC by AC; compare within one AC first, and across ACs only for identical wording. Cite IDs and quoted fields as evidence.

**A. Duplicates (scenarios and test cases).** Compare purpose, AC, role/state, preconditions, test data, steps and the observable expected result. Classify:
- `Exact duplicate`: same intent, conditions and outcome.
- `Near duplicate`: same intent, small differences that may add no coverage.
- `Distinct coverage`: similar text, meaningful difference (different field, role, state, boundary, entry path, recovery path or observable result). Keep. Count these, list only borderline ones.
- `Uncertain`: the requirements do not decide it. Ask.
Shared wording, an identical expected message, or similar titles are never proof of duplication.

**B. Mapping validity beyond the guardrail.** Scenario `featureId` matches the Feature that owns its AC in the supplied requirements/specification (when one was supplied; otherwise skip this check and say so); TC `featureId` and `scenarioType` match their scenario; each TC actually tests its stated AC (flag a probable wrong AC, do not remap by guesswork); no AC is covered only by `[ASSUMPTION]` cases. Report orphans or gaps that the scripts reported, without restating the method.

**C. Coverage gaps.** Where an AC states a rule, range, role, error text or state that no TC exercises. A technique marked N/A with a reason that contradicts the AC text. Do not demand a boundary case where the AC gives no limit; record a requirement gap instead.

**D. Executability and consistency.** Steps, test data and expected result agree with each other and with the title; preconditions are achievable; one TC does not bundle independent validations; counts in `coverage` match the detailed records; workbook and JSON agree (if both supplied).

**E. Requirement support.** Each assertion traces to an AC, rule or supplied requirements content. Unsupported behaviour, conflicts and missing information become questions (`Needs clarification`), never invented rules, limits, roles or data.

## 3. Findings
Each finding: ID (`DF-001`… as the engine writes them), severity (Blocker: artifact unsafe to use; High: coverage-undermining duplicate/gap or non-executable TC; Medium: weak data/steps/expected, near duplicate, limited inconsistency; Low: wording/format; the engine sets High / Medium / Low from the category), category (A-E), affected IDs, evidence, why it matters, recommendation, disposition (`Keep`, `Propose merge`, `Propose removal`, `Propose edit`, `Needs clarification`), approval status `Pending`.
For every proposed merge or removal give the surviving ID and a retired-ID → surviving-ID map. A merge must keep every AC, Feature and coverage-matrix reference of the retired item (the survivor's `coverage.tcIds` and the scenario/TC pairing must still satisfy the guardrail). Never reuse or renumber an ID. A change to a case whose Review Status is Approved also needs re-approval through requirements-traceability afterwards.

## 4. Output (review only)
Write to the run's output folder (not over or inside the reviewed file's folder); `vN` is the review round (v1 first):
- `dedup-validation_<timestamp>.json` (the only file, named by the engine; the review round `vN`, v1 first, is a field inside it, `reviewRound`): metadata and source paths with the baseline version; review complete or partial and what could not be validated; summary counts (scenarios, TCs, findings by severity, duplicate groups by class, distinct pairs kept); findings by category; requirement gaps and questions; proposed changes with the ID map; approval status; `baselineChanged: false`. No separate report file is written.
Do not overwrite or edit `testcases.json`, `testcases.approved.json`, `spec.json`, the workbooks or `rtm.json` during review. Tell the user the review is unapproved and what they must decide.

## 5. Approval and applying changes
Present findings and ask the user which to approve, by finding ID. Approval is the Approve button only: no name is asked for or typed (the backend records the session user and the real date); never approve on the user's behalf, and never treat silence or "continue" as approval.
After explicit approval of specific findings only:
1. No script applies changes today: write the revised cases by hand, from the approved finding IDs only, to a **new file** `testcases.dedup-vN.json` (`vN` = the review round) (and the ID map in the review JSON of that round); leave the baseline files unchanged.
2. Re-run `python "${CLAUDE_PLUGIN_ROOT}/scripts/qa_core.py" guardrails --cases <the new file> --spec <the requirements-side file>` on the new file. Report failures and any approved change that could not be applied safely; do not paper over them.
3. Say that promoting `testcases.dedup-vN.json` to the working `testcases.json`, and the re-approval of changed cases, happen through requirements-traceability (the user chooses to run it) and need the user's decision. Do not do it here.
"Auto-fix" permits only mechanical, non-destructive edits whose correct value is unambiguous in the source. Deletions, merges, ID changes, behaviour changes and expected-result changes always need explicit approval.

## 6. Dataset review mode (test datasets)
Only when the user asks for a review of test data, or test-data-generation hands off a draft: read `references/dataset-review.md` (in this skill's folder) first and follow it in full; it is the complete section 6 (inputs, checks A-F, classifications, output files, Duplicate Dataset List, approval and applying changes). Sections 3-5 apply to it unchanged. For a case/scenario review you do not need it.

## Guardrails
- Review, do not regenerate; do not add scenarios, test cases or datasets. A missing-coverage finding describes the gap and the AC; the user routes it to test-scenario-design or to test-case-generation to regenerate.
- Do not drop distinct coverage to reduce counts; do not fabricate business logic, data, limits or expected results.
- The Duplicate Dataset List is a review artifact, not authorization: never delete, merge, overwrite or reuse Data IDs, or approve a group, on its basis alone.
- Do not invoke other skills automatically; missing prerequisites are reported to the user.
- Do not execute tests or contact client systems.
- If artifacts are incomplete, review what is supported and list what stays unreviewed.

## Reporting (shared by all ten skills)
**Duplicate check (all ten skills, automatic).** When this skill completes, the backend runs `dupcheck` on the files it produced. It is review-only (it never changes a file and never fails the skill); its result is stored in the run record and one line of it is added to the validation text of the run report. By hand: `qa_core.py dupcheck --skill <id> --file <output>`. Do not repeat it in chat and do not delete or merge what it finds: a finding is a candidate to Retain, Merge, Edit or Investigate for a person to decide.
**Input-fidelity check (all ten skills, automatic).** When this skill completes, and again when its output is approved, the backend compares the output with the run's inputs and the other skills' outputs. Text it quotes must appear in them, and so must an id it cites when the inputs use that kind of id (FR-99 next to FR-01..FR-10); otherwise the output cannot be approved: correct it in a new file. An id of a kind no input uses, and a number with a unit that no input states, are listed to confirm. Questions, notes and reasoning fields are not checked. The result is stored in the run record and one line of it is added to the validation text of the run report.
Inside a QA workflow run (a run folder with `run.json`) the backend builds ONE run report from the run record: do not write another. When you complete the phase give a short `--summary`, the counts (`--facts`) and register the JSON response with `--artifacts`. Outside a run this skill behaves exactly as described above.

**Upstream output (automatic where a run exists).** Before reading raw input run `qa_core.py workflow handoff --file <run file> --skill <this skill's id>`: it returns the latest output of every earlier skill of the run, its decision, and whether the file still matches the registered checksum. Use that output as the primary input (canonical `requirementIds`, `referenceIndex`, actors, features, rules, decided answers, open questions) and keep the raw sources as evidence only. Never ask again what an approved output or a recorded answer already states; carry unresolved questions forward with the same id and origin skill. A draft upstream output is used but reported as draft; a missing or changed upstream file is reported, never silently replaced by re-reading the sources. With no upstream output, work from the raw input. Chain: requirements-discovery -> specification-analysis -> user-story-generation (`--handoff <discovery file>`; the run's Specification Analysis output is read automatically) -> test-scenario-design -> test-case-generation -> test-data-generation -> playwright-generation -> test-failure-analysis; requirements-traceability and deduplication-validation relate whichever two outputs they are given.