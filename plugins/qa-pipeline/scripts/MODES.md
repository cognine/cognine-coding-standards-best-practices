# Skill modes: review and give feedback, or generate

Applies to the six skills that produce a QA artifact: Specification Analysis, User Story Finalization, Test Scenario Design, Test Case Generation,
Test Data Generation, Playwright Generation. (Deduplication Validation is itself the duplicate check; Discovery, Traceability and Failure Analysis
have no modes.)

## When the question is asked
The prerequisite check (`qa_core.py workflow prereq --skill <id>`) answers `NEEDS CLARIFICATION` with an `ask` block when **any** usable input is
already the kind of artifact the skill produces, **alone or together with other sources**. Examples: test cases supplied with requirements and
Test Case Generation invoked; a Playwright suite supplied and Playwright Generation invoked; stories supplied and User Story Finalization invoked.
Input that is only source material (requirements for Test Case Generation) is never asked: the skill simply runs.

## The question (always ONE selectable question, header `Mode`, options exactly as in `ask.options`)
| Key | Label | What the skill does |
|---|---|---|
| `validate` | Review and give feedback | Checks what the user supplied against its sources and the skill's own criteria. Writes ONE `review_<timestamp>.json`. Regenerates nothing and changes no supplied file. |
| `refine` | Refine or complete | Expands or finishes the supplied material, keeping its IDs. Never invents a rule, limit or message. |
| `generate` | Generate new | Ignores the supplied output and produces new material from the sources, as the skill normally does. |
| `review` | Duplicate check only | The skill does not regenerate, but it runs the duplicate check on the supplied material (`qa_core.py dupcheck-review`, the Deduplication Validation engine) and writes ONE `review_<timestamp>.json` in the review format below. |

Never assume an answer. Record it with
`qa_core.py workflow mode --file <wf> --skill <id> --skill-mode <key> --answer "<label>"`, then check the prerequisite again:
- `NEEDS INPUT` after `validate` means the skill needs a source to check against (listed in the answer). Ask for it; do not review without one
  when one is required. Specification Analysis and User Story Finalization review the supplied material on its own quality and need no extra source.
- A changed input asks again (the answer is tied to the inputs it was given for).

## Review output (`validate`)
ONE JSON file, `review_<yyyy-mm-dd_HH-MM-SS>.json`, registered with `--artifacts` like any other output:
```json
{
  "mode": "validate",
  "skill": "<skill id>",
  "review": {
    "verdict": "PASS | PASS WITH FINDINGS | FAIL",
    "summary": "one or two sentences",
    "checkedAgainst": ["file or ID of each source used"],
    "counts": {"checked": 0, "passed": 0, "withFindings": 0},
    "findings": [
      {"id": "F-001", "severity": "high | medium | low", "item": "ID of the supplied item",
       "issue": "what is wrong or missing, in plain words", "source": "where the evidence is (file, row, page, requirement ID)",
       "recommendation": "the smallest change that would fix it"}
    ]
  },
  "openQuestions": []
}
```
Rules: every finding names the supplied item and an evidence source; a finding with no evidence is an open question, not a finding; the verdict
is `FAIL` when any `high` finding exists, `PASS` only with no findings. Do not rewrite the supplied artifact; a fix is offered as a `recommendation` and
applied only if the user then chooses Refine.

## What the run report shows (built by the backend, nothing extra to write)
- Run Metadata sheet, part B: row **Skill modes chosen**, one line per such skill: the **mode chosen** and the **outcome of the mode** (review: verdict and number of findings, nothing
  regenerated; refine or generate: the file produced). The Summary page does not repeat it: it holds the project and the QA outcome (Batch 2, RPT-09).
- Conversation History sheet: the Mode question and the user's answer.
- Facts: pass `--facts reviewFindings=<n>` for a review; the backend checks it against the file.
