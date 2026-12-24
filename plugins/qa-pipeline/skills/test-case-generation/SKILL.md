---
name: "test-case-generation"
description: "Use when detailed test cases (steps, test data description, expected results, priority, automation candidate) must be written from supplied test scenarios, acceptance criteria, user stories, requirements, specifications, UI/mockup evidence or architecture diagrams, in any supported file or link, or from pasted text. Works directly on the supplied sources; test-scenario-design is optional. Never invents rules, limits, messages or expected results: gaps become open questions."
---

# Test Case Generation

## Output formats (applies before everything below)
**A skill's only output is ONE canonical JSON file; the plugin writes every other file.** Write no Excel, CSV, Markdown, HTML or other per-skill file and no separate report: put everything in the JSON (results, assumptions, gaps and an `openQuestions` array whose items carry `id`, `question`, `kind`, `askWho`, `status`, `source`; empty when there are none). The JSON is always written, whatever formats were chosen: it is the authoritative artifact, the file that is approved and handed on. When the start message selected other formats ("Output formats: ..."), the backend writes, as soon as this skill completes, ONE readable file of this skill's result per chosen format (CSV: the skill's records as one table; Markdown and Word: its sections and tables), beside the JSON. They are derived representations of the JSON: they carry its source ids, the skill and the JSON's checksum, are listed with it by `workflow handoff`, and are never approved on their own; with no format chosen none is written. The backend also builds the ONE run report (Excel by default) from `workflow complete --summary/--facts/--validation` and the JSON. Never ask the user again which formats they want.

## Mode
**Mode (applies when ANY usable input is already what this skill produces, alone or together with other sources).** The full flow, the review JSON and the run-report effect are in `${CLAUDE_PLUGIN_ROOT}/scripts/MODES.md`; read it. `qa_core.py workflow prereq` answers `NEEDS CLARIFICATION` with an `ask` block; never assume. Ask ONE selectable question (header `Mode`, options exactly as listed in `ask.options`), record the answer with `qa_core.py workflow mode --file <wf> --skill test-case-generation --skill-mode <key> --answer "<label>"`, then re-check. Input that is only source material is not asked.
- **Review and give feedback** (`validate`): check the supplied cases against the requirements, specification or stories: every expected result has a source, every requirement has a case, expected results that conflict with the source, steps that are not executable, missing preconditions or priority. Needs a source to check against.
- **Refine or complete** (`refine`): expand outline cases into detailed ones (steps, data description, expected result, priority); never invent a rule, limit or message.
- **Generate new** (`generate`): write new cases from the sources.
- **Duplicate check only** (`review`): the skill does not regenerate anything, but it DOES run the duplicate check on the supplied material: `python "${CLAUDE_PLUGIN_ROOT}/scripts/qa_core.py" dupcheck-review --skill <this skill id> --source <the supplied file> --out <outputs folder> --run '<run file>' --run-skill <this skill id>` (Deduplication Validation's engine: exact and near duplicates, overlapping coverage, conflicting content). It writes ONE `review_<timestamp>.json` in the review format of MODES.md, which is registered and approved like any other output. Nothing supplied is changed.
In review mode the only output is `review_<timestamp>.json` (shape in MODES.md); the run report then shows the mode, the verdict and every finding.

## Contract
| | |
|---|---|
| **Input** | scenarios, acceptance criteria, stories, requirements, specifications, UI/mockup evidence (URL that reached `UI_EXTRACTED`, screenshots analysed visually, HTML), architecture diagrams, pasted text; any mix, any supported format. Resolved by the shared resolver (`${CLAUDE_PLUGIN_ROOT}/scripts/INPUT-RESOLVER.md`). |
| **Required validation** | at least one source with testable statements. Statements that are not testable (vague, no observable outcome) are listed as open questions instead of producing guesses. |
| **Optional** | existing test cases (to avoid duplicating and to continue IDs), priority rules, project name. |
| **Output** | ONE JSON, `testcases_<timestamp>.json` (no workbook or CSV: the run report is built by the backend), status `DRAFT / NOT APPROVED`; each case carries its source ids (`acId`, `requirementIds`, `featureId`, `scenarioId`) exactly as the sources write them, because traceability links on them. The file always holds `testCases` (a file with scenarios only is `testscenarios_`, never `testcases_`). |
| **Approval** | generation never approves. Approval of a case set is the user's explicit decision (backend-recorded; no name is typed); approved sets are written as new files. |
| **Errors** | unreadable source: limitation and alternatives; contradictions: ask. |
| **Preservation** | sources and earlier case versions are never overwritten; IDs are never reused. |

## Steps
1. Resolve inputs (`qa_core.py resolve`); show one short line per input.
2. **Plan (code).** `python "${CLAUDE_PLUGIN_ROOT}/scripts/qa_core.py" testcase-plan <inputs> --plan-out <scratch>/plan.json`. Pass the most specific inputs you have (scenarios, then stories, then the Discovery or Specification Analysis output, else the raw documents). Write the plan to a scratch file, never to `outputs/`. It holds ONE condition per testable statement, with:
   - `conditionId`;
   - the source id, or Discovery's stable REQ-nn marked `idOrigin: generated` when the document has no ids;
   - the section and row;
   - the module;
   - the original wording;
   - `outcomeStated` and `proposed`;
   - the `techniques` its wording calls for.
   A statement with no observable outcome already has an open question in the plan. Show one line: conditions, modules, questions.
3. **Write the cases (you).** Write a draft JSON in a scratch file: `{"testCases": [...], "notApplicable": [...], "openQuestions": [...]}`. Use the ISTQB layout of the team's reference sheet:
   - `title` reads "Verify ...".
   - `steps` is a list of `{"step", "expected"}`: every step has its own expected result, taken from the condition's wording.
   - `preconditions` gives only the data or state this test needs. Never write "the application is available": a build handed over for testing is a given.
   - `testData` gives values the source states, or a dataset id.
   - Also give `technique`, `priority` (the source's, else leave it out), `automationCandidate` (Yes / No / Partial) and `scenarioId` when a scenario is supplied.
   - Every case cites `conditionIds` from the plan. Do not write ids, modules or source references: the build takes them from the plan.
   Write one case per behaviour and technique the condition calls for, or one `notApplicable` entry `{conditionId, technique ("*" for the whole condition), reason}`. The techniques to consider for each condition:
- Positive / happy path [Positive]
- Negative and invalid input [Negative]
- Boundary value analysis (min-1, min, min+1, max-1, max, max+1) [Boundary]
- Equivalence partitioning [Equivalence]
- Field validation (required, format, length, special characters, whitespace, unicode) [FieldValidation]
- Error handling and messages (exact text where it is specified) [ErrorHandling]
- State transitions and workflow order (back, refresh, double submit, session timeout) [StateWorkflow]
- Roles and permissions (each role that is allowed and not allowed) [RolesPermissions]
- Data combinations (pairwise when combinations explode) [DataCombinations]
- UI/usability, accessibility basics (keyboard, labels), and cross-browser where relevant [UiAccessibility]
- Security basics where relevant (auth bypass, injection in inputs, direct URL access) [Security]
- Non-functional, only when a source states a measurable target [NonFunctional]
- Edge cases (empty or maximum data, concurrency, time-window edges, unusual valid states) [EdgeCase]
4. **UI and mockup sources** supply screens, controls and navigation for steps. Their expected results use only `documented-ui-behavior` or confirmed requirements. Inferred or unconfirmed items become open questions, never expected results.
5. **Build and validate (code).** `python "${CLAUDE_PLUGIN_ROOT}/scripts/qa_core.py" testcase-build --plan <plan> --draft <draft> --out <output folder>`. It numbers the cases per module (`<MODULE>-TC-001`), copies the source ids and references from the plan and writes the coverage matrix. It writes ONE `testcases_<time>.json` ONLY when every check passes. Otherwise it exits 2 and lists every failure:
   - a case citing no condition, or one the plan does not hold;
   - a step with no action, or a case with no expected result;
   - an environment-only precondition;
   - placeholder wording, or a list literal;
   - test data that is only a description;
   - a condition, or a technique its wording calls for, with neither a case nor a reason;
   - a duplicate case;
   - quoted text no input states.
   Fix the draft and build again. Never edit the written file by hand. For a supplied test case file (validate or refine mode) run `qa_core.py guardrails --cases <file> --spec <requirements-side file> [--scenarios <file>] [--file <run file>]` instead (scenarios are optional: a case without `scenarioId` passes when it cites its requirement, story or acceptance criterion; never invent a scenario to pass). A source with no requirement ids is measured on Discovery's generated REQ-nn ids, and the result says so.
6. Present a short summary (counts, open questions, files); ask for changes or approval; offer the next step as a choice (`deduplication-validation`, `requirements-traceability`, `test-data-generation`).

## Guardrails
This skill owns detailed test cases: steps, concrete data and expected results. Scenarios (one-line ideas) come from test-scenario-design when supplied; they are an input, never rewritten here, and a case keeps its scenario id when it has one.
No invented business rules, limits, error messages, permissions, API behaviour or expected results. Every expected result quotes or paraphrases a statement of a supplied source and carries that source reference. Where the source states no observable outcome, write the case with the expected result `[OPEN: not stated in the sources]`, mark it `[ASSUMPTION]` in the title and raise an open question; never fill the gap with plausible behaviour, and never use a UI element or mockup label as a business rule. One case per behaviour. Coverage is reported with ONE denominator: cases-covered testable requirements and acceptance criteria over all testable requirements and acceptance criteria, both numbers shown (the same definition requirements-traceability uses). Do not run another skill; do not require one.

## Reporting (shared by all ten skills)
**Duplicate check (all ten skills, automatic).** When this skill completes, the backend runs `dupcheck` on the files it produced. It is review-only (it never changes a file and never fails the skill); its result is stored in the run record and one line of it is added to the validation text of the run report. By hand: `qa_core.py dupcheck --skill <id> --file <output>`. Do not repeat it in chat and do not delete or merge what it finds: a finding is a candidate to Retain, Merge, Edit or Investigate for a person to decide.
**Input-fidelity check (all ten skills, automatic).** When this skill completes, and again when its output is approved, the backend compares the output with the run's inputs and the other skills' outputs. Text it quotes must appear in them, and so must an id it cites when the inputs use that kind of id (FR-99 next to FR-01..FR-10); otherwise the output cannot be approved: correct it in a new file. An id of a kind no input uses, and a number with a unit that no input states, are listed to confirm. Questions, notes and reasoning fields are not checked. The result is stored in the run record and one line of it is added to the validation text of the run report.
Inside a QA workflow run (a run folder with `run.json`) the backend builds ONE run report from the run record: do not write another. When you complete the phase give a short `--summary`, the counts (`--facts`) and register the JSON response with `--artifacts`. Outside a run this skill behaves exactly as described above.

**Upstream output (automatic where a run exists).** Before reading raw input run `qa_core.py workflow handoff --file <run file> --skill <this skill's id>`: it returns the latest output of every earlier skill of the run, its decision, and whether the file still matches the registered checksum. Use that output as the primary input (canonical `requirementIds`, `referenceIndex`, actors, features, rules, decided answers, open questions) and keep the raw sources as evidence only. Never ask again what an approved output or a recorded answer already states; carry unresolved questions forward with the same id and origin skill. A draft upstream output is used but reported as draft; a missing or changed upstream file is reported, never silently replaced by re-reading the sources. With no upstream output, work from the raw input. Chain: requirements-discovery -> specification-analysis -> user-story-generation (`--handoff <discovery file>`; the run's Specification Analysis output is read automatically) -> test-scenario-design -> test-case-generation -> test-data-generation -> playwright-generation -> test-failure-analysis; requirements-traceability and deduplication-validation relate whichever two outputs they are given.

## Coverage depth (one case per behaviour, not per requirement)
Write one test case for EACH separate behaviour a requirement, acceptance criterion or business rule states: a requirement with several criteria gets several cases (for example approval and Done: approval allowed, approval blocked while comments are open, next stage activates, completion does not change delivery status; cancellation: permitted actor, other actor refused, permitted state, refused state). Every case carries its Test Case ID, title, requirement ID, user story ID, acceptance-criterion ID, preconditions, steps, test data, expected result, positive/negative type and priority, using the source IDs, never generated ones. Review open questions one by one: a missing exact error message may justify a question, but it must not stop cases for behaviour the source already specifies (write the expected result from the stated behaviour and note the message as open).
