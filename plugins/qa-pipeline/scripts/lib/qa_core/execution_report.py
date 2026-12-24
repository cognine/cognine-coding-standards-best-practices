"""Test Failure Analysis: ONE final JSON (`execution-report_<time>.json`).

It merges, without changing them, the parsed execution results (the output of scripts/parse_junit.py: outcome, totals, failures, flaky, skipped, testResults ...),
the analyst's classification of every failing or flaky test and, when a specification changed, the spec-impact result (skills/test-failure-analysis/scripts/spec_impact.py).
The parsed results stay at the top level in their one canonical schema, so the structural check (artifact_check.failures_problems), the traceability record
(lineage reads `testResults`) and the run report read the merged file exactly as they read the parser's output.

Nothing is invented: a classification must name a test the results contain, carry evidence, and use one of the final classes; every failing test must be classified
(an undecidable one is classified `unclear`). Proposed fixes stay in their own `proposals_<time>.json`, approved one proposal at a time, and are not merged here."""
import collections

from . import artifact_check

FINAL_CLASSES = ("application-defect", "automation-defect", "environment-issue", "test-data-problem", "spec-mismatch", "unclear")
PASS_THROUGH = ("runDate", "environment", "browsers", "baseUrl", "defectsRaised", "fixesMade", "notes")      # analyst facts copied into `summary` as given
LISTS = ("applicationDefects", "automationFixes", "changeLog", "openQuestions")


def _key(item):
    """The identity of one test inside the results: its TC id when it has one, else its title."""
    return str(item.get("tcId") or "").strip() or str(item.get("title") or "").strip()


def build(results, analysis, impact=None, sources=None):
    """Return (report, problems). `report` is None when any problem is found; nothing is guessed or filled in."""
    problems = []
    if not isinstance(results, dict):
        return None, ["the parsed results are not a JSON object"]
    problems += artifact_check.failures_problems("the parsed results", results)
    if not isinstance(analysis, dict):
        return None, problems + ["the analysis is not a JSON object"]
    cls = analysis.get("classifications")
    if not isinstance(cls, list):
        return None, problems + ["the analysis has no `classifications` list"]
    if impact is not None and not isinstance(impact, dict):
        problems.append("the spec-impact result is not a JSON object")
    for k in LISTS:
        if k in analysis and not isinstance(analysis[k], list):
            problems.append(f"the analysis field `{k}` must be a list")

    failing = {_key(f): f for f in (results.get("failures") or []) if isinstance(f, dict) and _key(f)}
    flaky = {_key(f): f for f in (results.get("flaky") or []) if isinstance(f, dict) and _key(f)}
    seen = set()
    for n, c in enumerate(cls, 1):
        if not isinstance(c, dict):
            problems.append(f"classification {n} is not an object")
            continue
        k = _key(c)
        label = k or f"#{n}"
        if not k:
            problems.append(f"classification {n} names no test (tcId or title)")
        elif k not in failing and k not in flaky:
            problems.append(f"classification {label} names a test that is not a failing or flaky test of the results")
        elif k in seen:
            problems.append(f"test {label} is classified more than once")
        seen.add(k)
        if c.get("class") not in FINAL_CLASSES:
            problems.append(f"classification {label} has class '{c.get('class')}', expected one of {', '.join(FINAL_CLASSES)}")
        ev = c.get("evidence")
        if not isinstance(ev, list) or not [e for e in ev if str(e or "").strip()]:
            problems.append(f"classification {label} has no evidence (a class without evidence is `unclear` and still lists what was seen)")
        if "provisional" in c and not isinstance(c["provisional"], bool):
            problems.append(f"classification {label}: `provisional` must be true or false")
    missing = [k for k in failing if k not in seen]
    if missing:
        problems.append(f"{len(missing)} failing test(s) have no classification: {', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''} (classify an undecidable one as `unclear`)")
    if problems:
        return None, problems

    given = analysis.get("summary") if isinstance(analysis.get("summary"), dict) else {}
    summary = {"totals": results.get("totals"), "outcome": results.get("outcome"),
               "countsPerClass": dict(collections.Counter(c["class"] for c in cls)),
               "provisional": sum(1 for c in cls if c.get("provisional")),
               **{k: given[k] for k in PASS_THROUGH if k in given}}
    report = {"status": "DRAFT / NOT APPROVED", **results, "summary": summary, "classifications": cls}
    for k in LISTS:
        report[k] = list(analysis.get(k) or [])
    if impact is not None:
        report["specChangeImpact"] = impact
    if sources:
        report["derivedFrom"] = sources
    return report, []
