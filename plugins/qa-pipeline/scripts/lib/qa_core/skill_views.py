"""Skill-specific readable views of a skill's canonical JSON output, for the optional CSV / Markdown / Word representations.

A view is {"title", "summary": [[label, value]], "sections": [{"heading", "paragraphs", "table"}], "records": {"name", "table"}, "omitted": [key]}:
- `sections` are what a reader of THIS skill needs (requirements and questions for Discovery, stories and criteria for User Story Generation, scenarios and the
  coverage matrix for Test Scenario Design, ...), never a recursive dump of the JSON;
- `records` is the skill's primary record list as ONE table with its ids and relationships (the CSV);
- `omitted` names every top-level field of the JSON that the view does not show, so a reader is told what stays in the JSON only (nothing is dropped silently).
An output whose shape no builder knows gets the labelled `generic` view (its top-level fields and each top-level list of records). Nothing here is project-specific.
"""
import json

from . import casesteps, storytrace


def _t(v):
    """Any JSON value as one line of text: lists joined with "; ", small objects as "key: value" pairs, whitespace collapsed."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return " ".join(v.split())
    if isinstance(v, list):
        return "; ".join(x for x in (_t(i) for i in v) if x)
    if isinstance(v, dict):
        for k in ("text", "title", "name", "statement", "id"):         # a reference object reads as its own words
            if isinstance(v.get(k), str) and v[k].strip() and len(v) <= 4:
                return " ".join(v[k].split()) + (f" ({_t(v.get('ref'))})" if v.get("ref") and k != "id" else "")
        return "; ".join(f"{k}: {_t(x)}" for k, x in v.items() if _t(x))
    return str(v)


def _steps(v):
    """Test steps as numbered lines (a list, or text that already holds them)."""
    return casesteps.steps_text(v)


def _get(rec, *keys):
    for k in keys:
        if isinstance(rec, dict) and rec.get(k) not in (None, "", [], {}):
            return rec[k]
    return None


def _table(recs, cols):
    """[header] + one row per record; cols = [(header, key | (keys...) | callable)]."""
    rows = [[h for h, _ in cols]]
    for r in recs:
        if not isinstance(r, dict):
            continue
        row = []
        for _, how in cols:
            if callable(how):
                v = how(r)
            else:
                v = _get(r, *(how if isinstance(how, tuple) else (how,)))
            row.append(v if isinstance(v, str) and "\n" in v else _t(v))
        rows.append(row)
    return rows


def _list(data, *path):
    v = data
    for k in path:
        v = v.get(k) if isinstance(v, dict) else None
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _scalars(d, skip=()):
    return [[_human(k), _t(v)] for k, v in (d or {}).items() if k not in skip and not isinstance(v, (dict, list)) and _t(v)] if isinstance(d, dict) else []


def _human(k):
    s = "".join(" " + c.lower() if c.isupper() else c for c in str(k)).replace("_", " ").strip()
    return s[:1].upper() + s[1:]


def _section(heading, table=None, paragraphs=None, empty=None):
    rows = table if table and len(table) > 1 else None
    paras = [p for p in (paragraphs or []) if p]
    if rows is None and not paras:
        paras = [empty] if empty else []
    return {"heading": heading, "table": rows, "paragraphs": paras} if (rows or paras) else None


QUESTION_COLS = [("ID", ("id", "questionId")), ("Priority", "priority"), ("Question", "question"), ("Ask", "askWho"), ("Status", "status"),
                 ("Related IDs", ("relatedRequirementIds", "relatedRequirements", "aboutIds", "relatedIds")), ("Source", "source")]


def _questions(data):
    qs = _list(data, "openQuestions") or _list(data, "clarification", "openQuestions")
    return _section("Open questions", _table(qs, QUESTION_COLS), empty="No open questions.")


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def discovery(d):
    reqs = _list(d, "requirements")
    feats = _list(d, "features")
    qg = d.get("qualityGate") if isinstance(d.get("qualityGate"), dict) else {}
    summary = [["Status", _t(d.get("status"))], ["Outcome", _t(d.get("outcome"))], ["Requirements", str(len(reqs))], ["Features", str(len(feats))],
               ["Actors", str(len(_list(d, "actors")))], ["Business rules", str(len(_list(d, "businessRules")))], ["Open questions", str(len(_list(d, "openQuestions")))],
               ["Conflicts", str(len(_list(d, "conflicts")))], ["Quality gate passed", _t(qg.get("passed"))]]
    req_cols = [("Requirement ID", "id"), ("Parent ID", "parentId"), ("Feature ID", "featureId"), ("Class", "primaryClass"), ("Actor", "actor"),
                ("Statement", ("statement", "originalText", "text")), ("Expected outcome", "expectedOutcome"), ("Priority", "priority"),
                ("Evidence class", "evidenceClass"), ("Verification", "verificationStatus"), ("Source", ("source", "sourceRef")), ("Reference", "ref")]
    if reqs:
        records = {"name": "Requirements", "table": _table(reqs, req_cols)}
    else:                                                                # an output written before the canonical model: its inventory is the record list
        records = {"name": "Inventory", "table": _table(_list(d, "inventory"), [("ID", "id"), ("Source ID", "bizId"), ("Category", "category"),
                                                                                 ("Statement", ("originalText", "text")), ("Source", "source"), ("Reference", "ref")])}
    sections = [
        _section("Features", _table(feats, [("Feature ID", "id"), ("Feature", "name"), ("Purpose", "purpose"), ("Actors", "actors"),
                                             ("Requirement IDs", "requirementIds"), ("Question IDs", "questionIds")])),
        _section(records["name"], records["table"], empty="No requirement was found."),
        _section("Business rules", _table(_list(d, "businessRules"), [("Requirement ID", "requirementId"), ("Feature ID", "featureId"), ("Rule", "statement"),
                                                                       ("Evidence class", "evidenceClass"), ("Verification", "verificationStatus")])),
        _section("Actors", _table(_list(d, "actors"), [("Actor ID", "id"), ("Actor", "name"), ("Responsibilities", "responsibilities"),
                                                        ("Requirement IDs", "requirementIds"), ("Source", "source")])),
        _section("Assumed actors (unconfirmed)", _table(_list(d, "assumedActors"), [("ID", "id"), ("Actor", "name"), ("Basis", "basis"), ("Status", "status"),
                                                                                     ("Requirement IDs", "requirementIds"), ("Question ID", "questionId")])),
        _questions(d),
        _section("Conflicts", _table(_list(d, "conflicts"), [("Kind", "kind"), ("Status", "status"), ("One side", "left"), ("Other side", "right"),
                                                              ("Differing values", "differingValues")])),
        _section("Limitations", paragraphs=[_t(x) for x in d.get("limitations") or []]),
        _section("Quality gate", [["Check", "Result"]] + _scalars(qg)),
    ]
    shown = {"status", "outcome", "requirements", "features", "businessRules", "actors", "assumedActors", "openQuestions", "conflicts", "limitations", "qualityGate",
             "inventory" if not reqs else "requirements"}
    return "Requirements Discovery", summary, sections, records, shown


def analysis(d):
    spec = d.get("specification") if isinstance(d.get("specification"), dict) else {}
    an = d.get("analysis") if isinstance(d.get("analysis"), dict) else {}
    reqs = _list(spec, "requirements")
    summary = [["Status", _t(spec.get("status") or d.get("status"))], ["Outcome", _t(d.get("outcome"))], ["Requirements", str(len(reqs))]] + _scalars(an.get("summary"))
    records = {"name": "Specification", "table": _table(reqs, [
        ("Requirement ID", ("canonicalId", "id")), ("Source ID", "bizId"), ("Class", ("class", "type")), ("Requirement", "text"), ("Business rule", "businessRule"),
        ("Depends on", "dependsOn"), ("Acceptance criteria", "acceptanceCriteria"), ("Testable", "testable"), ("Testability needs", ("testabilityNeeds", "testabilityGaps")),
        ("Obligation", "obligation"), ("Assumption", "assumption"), ("Source", "source"), ("Reference", "ref")])}
    sections = [
        _section("Specification", records["table"], empty="No requirement was analysed."),
        _section("Findings", _table(_list(an, "issues"), [("Finding ID", "id"), ("Requirement ID", "requirementId"), ("Type", "kind"), ("Sub-type", "subKind"),
                                                          ("Finding", "detail"), ("Needs", "needs"), ("Source", "source"), ("Reference", "ref")]), empty="No findings."),
        _section("Conflicts", _table(_list(an, "conflicts"), [("Kind", "kind"), ("Status", "status"), ("One side", ("leftSide", "left")), ("Other side", ("rightSide", "right")),
                                                              ("Why", ("rationale", "why")), ("References", lambda r: " / ".join(x for x in (_t(r.get("leftRef")), _t(r.get("rightRef"))) if x))])),
        _section("Technical analysis", [["Item", "Value"]] + [[_human(k), _t(v) if not isinstance(v, (list, dict)) else (f"{len(v)} item(s)")] for k, v in (an.get("technical") or {}).items()]
                 if isinstance(an.get("technical"), dict) else None),
        _section("Actors", _table(_list(d, "actors"), [("Actor ID", "id"), ("Actor", "name"), ("Responsibilities", "responsibilities"), ("Source", "source")])),
        _questions(d),
    ]
    return "Specification Analysis", summary, sections, records, {"specification", "analysis", "actors", "openQuestions", "status", "outcome"}


def stories(d):
    st = _list(d, "stories")

    def criteria(s):
        items = [x for x in s.get("acceptanceCriteriaItems") or [] if isinstance(x, dict)]
        if items:
            return "\n".join(f"{x.get('id', '')}: {_t(x.get('text'))}".strip(": ") for x in items)
        return _t(s.get("acceptanceCriteria"))
    cols = [("Story ID", "id"), ("Title", "title"), ("Story", "story"), ("Feature", ("feature", "epic")), ("Priority", "priority"),
            ("Acceptance criteria", criteria), ("Requirement IDs", lambda s: ", ".join(storytrace.shown_ids(s)) if storytrace.shown_ids(s) is not None else _t(s.get("requirementIds") or s.get("forRequirements"))), ("Source references", "sourceRefs"),
            ("INVEST", lambda s: _t((s.get("invest") or {}).get("overall")) if isinstance(s.get("invest"), dict) else _t(s.get("invest"))),
            ("Missing", "missing"), ("Development ready", lambda s: _t(s.get("readiness") or s.get("developmentReady"))), ("Status", "status")]
    records = {"name": "User stories", "table": _table(st, cols)}
    sm = d.get("summary") if isinstance(d.get("summary"), dict) else {}
    summary = [["Status", _t(d.get("status"))], ["Outcome", _t(d.get("outcome"))]] + _scalars(sm)
    sections = [
        _section("User stories", records["table"], empty="No story was written."),
        _section("Requirements without a story", _table(_list(d, "unmappedRequirements"), [("Requirement ID", "id"), ("Requirement", "text"), ("Reason", "reason")])),
        _section("Stories without a requirement", _table(_list(d, "storiesWithoutRequirement"), [("Story ID", "id"), ("Title", "title")])),
        _section("Possible overlaps", _table(_list(d, "possibleOverlaps"), [("Stories", "stories"), ("Reason", "reason")])),
        _section("Acceptance criteria without a story", _table(_list(d, "unlinkedAcceptanceCriteriaList"), [("ID", "id"), ("Criterion", "text"), ("Source", "source"), ("Suggested story (similar wording, not confirmed)", "suggestedStory")])),
        _questions(d),
    ]
    return "User Stories", summary, sections, records, {"stories", "summary", "status", "outcome", "unmappedRequirements", "storiesWithoutRequirement", "possibleOverlaps",
                                                         "unlinkedAcceptanceCriteriaList", "unlinkedAcceptanceCriteria", "openQuestions"}


SCENARIO_COLS = [("Scenario ID", "id"), ("Feature ID", "featureId"), ("AC ID", "acId"), ("Requirement IDs", "requirementIds"), ("Story IDs", ("storyIds", "storyId")),
                 ("Title", "title"), ("Type", "type"), ("Priority", "priority"), ("Description", "description"), ("Techniques", "techniques")]
CASE_COLS = [("Test Case ID", "id"), ("Scenario ID", "scenarioId"), ("Feature ID", "featureId"), ("AC ID", "acId"), ("Requirement IDs", "requirementIds"),
             ("Title", "title"), ("Type", ("scenarioType", "type")), ("Technique", "technique"), ("Priority", "priority"), ("Preconditions", "preconditions"),
             ("Test data", "testData"), ("Steps", lambda r: _steps(r.get("steps"))), ("Expected result", "expected"), ("Automation", "automation"), ("Review status", "reviewStatus")]
COVERAGE_COLS = [("AC ID", "acId"), ("Technique", "technique"), ("Status", "status"), ("Scenario IDs", ("scenarioIds", "tcIds")), ("Reason", "reason")]


def scenarios(d):
    sc = _list(d, "scenarios")
    records = {"name": "Test scenarios", "table": _table(sc, SCENARIO_COLS)}
    summary = [["Status", _t(d.get("status"))], ["Mode", _t(d.get("mode"))], ["Scenarios", str(len(sc))], ["Not scenarioed", str(len(_list(d, "notScenarioed")))],
               ["Priority rule", _t(d.get("priorityRule"))], ["Sources", _t(d.get("sources"))]]
    sections = [
        _section("Test scenarios", records["table"], empty="No scenario was designed."),
        _section("Coverage-technique matrix", _table(_list(d, "coverage"), COVERAGE_COLS)),
        _section("Requirements without a scenario", _table(_list(d, "notScenarioed"), [("ID", "id"), ("Reason", "reason")])),
        _section("Test cases in this file", _table(_list(d, "testCases"), CASE_COLS)),          # an older combined file: shown, never invented
        _section("Limitations", paragraphs=[_t(x) for x in d.get("limitations") or []]),
        _questions(d),
    ]
    return "Test Scenarios", summary, sections, records, {"scenarios", "coverage", "notScenarioed", "testCases", "limitations", "openQuestions", "status", "mode",
                                                           "priorityRule", "sources", "skill"}


def testcases(d):
    tc = _list(d, "testCases")
    records = {"name": "Test cases", "table": _table(tc, CASE_COLS)}
    summary = [["Status", _t(d.get("status"))], ["Mode", _t(d.get("mode"))], ["Test cases", str(len(tc))], ["Scenarios", str(len(_list(d, "scenarios")))], ["Sources", _t(d.get("sources"))]]
    sections = [
        _section("Test cases", records["table"], empty="No test case was written."),
        _section("Scenarios", _table(_list(d, "scenarios"), SCENARIO_COLS)),
        _section("Coverage-technique matrix", _table(_list(d, "coverage"), COVERAGE_COLS)),
        _section("Requirements without a test case", _table(_list(d, "notScenarioed") or _list(d, "notCovered"), [("ID", "id"), ("Reason", "reason")])),
        _section("Limitations", paragraphs=[_t(x) for x in d.get("limitations") or []]),
        _questions(d),
    ]
    return "Test Cases", summary, sections, records, {"testCases", "scenarios", "coverage", "notScenarioed", "notCovered", "limitations", "openQuestions", "status", "mode", "sources", "skill"}


def testdata(d):
    ds = _list(d, "datasets")
    records = {"name": "Test data", "table": _table(ds, [("Data ID", "id"), ("Test Case ID", ("testCase", "testCaseId")), ("Requirement IDs", "requirementIds"),
                                                         ("Field", "field"), ("Value", lambda r: "(empty)" if r.get("value") in ("", None) and "value" in r else _t(r.get("value"))),
                                                         ("Category", "category"), ("Constraint", ("constraint", "rule")), ("Note", ("note", "reason")), ("Status", "status")])}
    summary = [["Status", _t(d.get("status"))], ["Datasets", str(len(ds))]] + _scalars(d.get("summary"))
    sections = [
        _section("Test data", records["table"], empty="No dataset was generated."),
        _section("Gaps", _table(_list(d, "gaps") or _list(d, "missing"), [("Item", ("id", "field", "testCase")), ("Gap", ("reason", "detail", "text"))])),
        _section("Limitations", paragraphs=[_t(x) for x in d.get("limitations") or []]),
        _questions(d),
    ]
    return "Test Data", summary, sections, records, {"datasets", "summary", "status", "gaps", "missing", "limitations", "openQuestions"}


def dedup(d):
    f = _list(d, "findings")
    records = {"name": "Findings", "table": _table(f, [("Finding ID", "id"), ("Category", "category"), ("Severity", "severity"),
                                                       ("Similarity", lambda r: f"{round(100 * r['similarity'])}%" if isinstance(r.get("similarity"), (int, float)) else ""),
                                                       ("Item ID", lambda r: _t((r.get("left") or {}).get("id"))), ("Item", lambda r: _t((r.get("left") or {}).get("title") or (r.get("left") or {}).get("text"))),
                                                       ("Compared with ID", lambda r: _t((r.get("right") or {}).get("id"))),
                                                       ("Compared with", lambda r: _t((r.get("right") or {}).get("title") or (r.get("right") or {}).get("text"))),
                                                       ("Recommendation", "recommendation"), ("Rationale", "rationale"), ("Evidence", "evidence")])}
    sm = d.get("summary") if isinstance(d.get("summary"), dict) else {}
    summary = [["Sources", _t(d.get("sources"))], ["Approval required", _t(d.get("approvalRequired"))]] + _scalars(sm) + \
              [[_human(k), _t(v)] for k, v in sm.items() if isinstance(v, dict)]
    sections = [
        _section("Findings", records["table"], empty="No duplicate, overlap or conflict was found."),
        _section("Quality issues", _table(_list(d, "quality"), [("Item", ("id", "item")), ("Issue", ("issue", "detail", "text")), ("Severity", "severity")])),
        _section("Note", paragraphs=[_t(d.get("note"))]),
        _questions(d),
    ]
    return "Deduplication Validation", summary, sections, records, {"findings", "summary", "quality", "note", "sources", "approvalRequired", "openQuestions"}


def _execution_report(d):
    """The ONE Test Failure Analysis output (qa_core.py execution-report): the parsed results with the analyst's final class of each failing or flaky test."""
    t, sm = d["totals"], d.get("summary") if isinstance(d.get("summary"), dict) else {}
    key = lambda x: str(x.get("tcId") or "").strip() or str(x.get("title") or "").strip()     # noqa: E731
    final = {key(c): c for c in _list(d, "classifications") if key(c)}
    per_class = sm.get("countsPerClass") if isinstance(sm.get("countsPerClass"), dict) else {}
    summary = ([["Outcome", _t(d.get("outcome"))], ["Complete", _t(d.get("complete"))]] + _scalars(t)
               + [["Class: " + k, _t(v)] for k, v in per_class.items()] + [["Provisional classes", _t(sm.get("provisional"))], ["Status", _t(d.get("status"))]]
               + [[_human(k), _t(sm[k])] for k in ("runDate", "environment", "browsers", "baseUrl") if k in sm])

    def joined(items):
        out = []
        for x in items:
            c = final.get(key(x)) or {}
            out.append({**x, "class": (c.get("class") or "") + (" (provisional)" if c.get("provisional") else ""), "rootCause": c.get("rootCause"),
                        "analysisEvidence": c.get("evidence"), "action": c.get("action")})
        return out
    cols = [("Test Case ID", "tcId"), ("AC IDs", "acIds"), ("Requirement IDs", "reqIds"), ("Test", "title"), ("Message", "message"), ("Class", "class"),
            ("Root cause", "rootCause"), ("Evidence", "analysisEvidence"), ("Action", "action")]
    records = {"name": "Failures", "table": _table(joined(_list(d, "failures")), cols)}
    impact = d.get("specChangeImpact") if isinstance(d.get("specChangeImpact"), dict) else {}
    sections = [
        _section("Failures", records["table"], empty="No test failed."),
        _section("Flaky tests", _table(joined(_list(d, "flaky")), cols)),
        _section("Skipped or not implemented", _table(_list(d, "skipped"), [("Test Case ID", "tcId"), ("Test", "title"), ("Reason", ("reason", "message"))])),
        _section("Failures without a traced id", paragraphs=[_t(u) for u in d.get("untraced") or []]),
        _section("Application defects (drafts)", _table(_list(d, "applicationDefects"), [("Title", "title"), ("IDs", ("tcIds", "ids", "tcId")), ("Severity", "severity"),
                                                                                        ("Expected", "expected"), ("Actual", "actual"), ("Evidence", "evidence")])),
        _section("Automation fixes", _table(_list(d, "automationFixes"), [("File", "file"), ("Change", "change"), ("Selector re-verified", "selectorReverified"),
                                                                          ("Rerun result", "rerunResult"), ("Status", "status")])),
        _section("Specification change impact", paragraphs=[f"{_human(k)}: {_t(v)}" for k, v in impact.items()]),
        _section("Change log", _table(_list(d, "changeLog"), [("When", ("at", "date")), ("Change", ("change", "text"))])),
        _section("Warnings", paragraphs=[_t(w) for w in d.get("warnings") or []]),
        _section("All test results", _table(_list(d, "testResults"), [("Test Case ID", "tcId"), ("Test", "title"), ("Status", "status"), ("Duration", "duration")])),
        _questions(d),
    ]
    return "Test Failure Analysis", summary, sections, records, {"summary", "status", "outcome", "totals", "complete", "failures", "flaky", "skipped", "untraced", "warnings",
                                                                  "testResults", "classifications", "applicationDefects", "automationFixes", "specChangeImpact",
                                                                  "changeLog", "openQuestions", "derivedFrom", "count", "sources", "unreadable", "duplicatesAcrossFormats"}


def failures(d):
    engine = isinstance(d.get("outcome"), str) and isinstance(d.get("totals"), dict)
    if engine and isinstance(d.get("classifications"), list):            # the ONE execution report (0.12.1 onward)
        return _execution_report(d)
    if engine:                                                           # the parsed execution results of an earlier run (parse_junit.py), read when no execution report exists
        t = d["totals"]
        summary = [["Source", "Parsed execution results (no execution report was written)"], ["Outcome", _t(d.get("outcome"))], ["Complete", _t(d.get("complete"))]] + _scalars(t)
        cols = [("Test Case ID", "tcId"), ("AC IDs", "acIds"), ("Requirement IDs", "reqIds"), ("Test", "title"), ("Message", "message"),
                ("Suggested class", "suggestedClass"), ("Confidence", "confidence"), ("Why", ("suggestedWhy", "rule")), ("Evidence", "evidence")]
        records = {"name": "Failures", "table": _table(_list(d, "failures"), cols)}
        sections = [
            _section("Failures", records["table"], empty="No test failed."),
            _section("Flaky tests", _table(_list(d, "flaky"), cols)),
            _section("Skipped or not implemented", _table(_list(d, "skipped"), [("Test Case ID", "tcId"), ("Test", "title"), ("Reason", ("reason", "message"))])),
            _section("Failures without a traced id", _table(_list(d, "untraced"), [("Test", "title"), ("Message", "message")])),
            _section("Warnings", paragraphs=[_t(w) for w in d.get("warnings") or []]),
        ]
        shown = {"outcome", "totals", "complete", "failures", "flaky", "skipped", "untraced", "warnings"}
        if _list(d, "testResults"):
            sections.append(_section("All test results", _table(_list(d, "testResults"), [("Test Case ID", "tcId"), ("Test", "title"), ("Status", "status"), ("Duration", "duration")])))
            shown.add("testResults")
        return "Test Failure Analysis", summary, sections, records, shown
    sm = d.get("summary") if isinstance(d.get("summary"), dict) else {}
    summary = _scalars(sm) + [[_human(k), _t(v)] for k, v in sm.items() if isinstance(v, (dict, list))] + [["Status", _t(d.get("status"))]]
    cols = [("Test Case ID", ("tcId", "testCaseId", "tc")), ("AC IDs", ("acIds", "acId", "ac")), ("Requirement IDs", ("reqIds", "requirementIds", "requirement")),
            ("Test", ("test", "title")), ("Status", "status"), ("Class", ("class", "classification")), ("Root cause", "rootCause"), ("Evidence", "evidence"),
            ("Action taken", ("actionTaken", "action")), ("Result after action", "resultAfterAction"), ("Owner", "owner")]
    records = {"name": "Failures", "table": _table(_list(d, "failures"), cols)}
    sections = [
        _section("Failures", records["table"], empty="No failure is reported."),
        _section("Flaky tests", _table(_list(d, "flaky"), cols)),
        _section("Failures without a traced id", _table(_list(d, "untraced"), cols)),
        _section("Application defects (drafts)", _table(_list(d, "applicationDefects"), [("Title", "title"), ("IDs", ("tcIds", "ids", "tcId")), ("Severity", "severity"),
                                                                                        ("Expected", "expected"), ("Actual", "actual"), ("Evidence", "evidence")])),
        _section("Automation fixes", _table(_list(d, "automationFixes"), [("File", "file"), ("Change", "change"), ("Selector re-verified", "selectorReverified"),
                                                                          ("Rerun result", "rerunResult"), ("Status", "status")])),
        _section("Specification change impact", _table(_list(d, "specChangeImpact"), [("Item", ("id", "item")), ("Change", ("change", "kind")), ("Affected tests", ("tests", "affected"))])),
        _section("Change log", _table(_list(d, "changeLog"), [("When", ("at", "date")), ("Change", ("change", "text"))])),
        _questions(d),
    ]
    return "Test Failure Analysis", summary, sections, records, {"summary", "status", "failures", "flaky", "untraced", "applicationDefects", "automationFixes",
                                                                  "specChangeImpact", "changeLog", "openQuestions"}


def traceability(d):
    m = _list(d, "matrix")
    cov = d.get("coverage") if isinstance(d.get("coverage"), dict) else {}
    ids = lambda key: lambda r: _t([x.get("id") if isinstance(x, dict) else x for x in r.get(key) or []])     # noqa: E731
    records = {"name": "Traceability matrix", "table": _table(m, [(f"Source ID ({_t(d.get('sourceLabel')) or 'source'})", "source"), ("Source", "title"), ("Status", "status"),
                                                                  (f"Target IDs ({_t(d.get('targetLabel')) or 'target'})", ids("targets")), ("Suggested (not counted)", ids("candidates"))])}
    summary = [["Source", _t(d.get("sourceLabel"))], ["Target", _t(d.get("targetLabel"))], ["Files", _t(d.get("sources"))]] + _scalars(cov)
    pair = [("Source ID", "source"), ("Target ID", "target"), ("Basis", "basis"), ("Strength", "strength")]
    sections = [
        _section("Traceability matrix", records["table"], empty="No source record was found."),
        _section("Validated links", _table(_list(d, "mapped"), pair)),
        _section("Weak links", _table(_list(d, "weak"), pair)),
        _section("Invalid links", _table(_list(d, "invalid"), pair + [("Problem", ("problem", "reason"))])),
        _section("Source records without a link", _table(_list(d, "unmappedSource"), [("ID", "id"), ("Title", "title"), ("Reference", "ref")])),
        _section("Target records without a link", _table(_list(d, "unmappedTarget"), [("ID", "id"), ("Title", "title"), ("Reference", "ref")])),
        _questions(d),
    ]
    return "Requirements Traceability", summary, sections, records, {"matrix", "coverage", "sourceLabel", "targetLabel", "sources", "mapped", "weak", "invalid",
                                                                      "unmappedSource", "unmappedTarget", "openQuestions"}


def review(d):
    """A review-mode output (review_<timestamp>.json, MODES.md): the verdict and every finding."""
    rv = d.get("review") if isinstance(d.get("review"), dict) else {}
    f = _list(rv, "findings")
    cols = []
    for r in f:
        cols += [k for k in r if k not in cols]
    records = {"name": "Review findings", "table": _table(f, [(_human(c), c) for c in cols]) if cols else [["Finding"]]}
    summary = [["Skill", _t(d.get("skill"))], ["Mode", _t(d.get("mode"))], ["Verdict", _t(rv.get("verdict"))], ["Summary", _t(rv.get("summary"))],
               ["Checked against", _t(rv.get("checkedAgainst"))], ["Counts", _t(rv.get("counts"))]]
    sections = [_section("Review findings", records["table"], empty="No finding."), _section("Limitations", paragraphs=[_t(x) for x in rv.get("limitations") or []]), _questions(d)]
    return "Review", summary, sections, records, {"review", "skill", "mode", "openQuestions"}


def generic(d):
    """Any other output: its plain top-level fields and each top-level list of records as a table (labelled as such)."""
    summary = _scalars(d)
    sections, records = [], None
    shown = {k for k, v in d.items() if not isinstance(v, (dict, list))}
    for k, v in d.items():
        recs = [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []
        if recs:
            cols = []
            for r in recs:
                cols += [c for c in r if c not in cols]
            tab = _table(recs, [(_human(c), c) for c in cols])
            sections.append(_section(_human(k), tab))
            shown.add(k)
            if records is None or len(tab) > len(records["table"]):
                records = {"name": _human(k), "table": tab}
        elif isinstance(v, list) and v:
            sections.append(_section(_human(k), paragraphs=[_t(x) for x in v]))
            shown.add(k)
    return "Output", summary, sections, records or {"name": "Fields", "table": [["Field", "Value"]] + summary}, shown


BUILDERS = {"requirements-discovery": discovery, "requirements-analysis": analysis, "user-story-finalization": stories, "test-scenario-design": scenarios,
            "test-case-generation": testcases, "test-data-generation": testdata, "deduplication-validation": dedup, "test-failure-analysis": failures,
            "requirements-traceability": traceability}


def build(skill, data, skill_name=None):
    """The view of one skill's canonical JSON output (see the module docstring)."""
    if not isinstance(data, dict):
        data = {"value": data}
    if isinstance(data.get("review"), dict) and data.get("mode"):
        fn = review
    else:
        fn = BUILDERS.get(skill, generic)
    try:
        title, summary, sections, records, shown = fn(data)
    except (AttributeError, TypeError, KeyError):                     # a shape the builder does not expect: the labelled generic view, never a crash
        title, summary, sections, records, shown = generic(data)
    title = skill_name or title
    sections = [s for s in sections if s]
    omitted = [k for k, v in data.items() if k not in shown and v not in (None, "", [], {})]
    if omitted:
        sections.append({"heading": "Also in the JSON output", "table": None,
                         "paragraphs": ["These fields are not shown in this file and are kept in the JSON output only: " + ", ".join(omitted) + "."]})
    return {"title": title, "summary": [r for r in summary if r[1]], "sections": sections, "records": records, "omitted": omitted}


def meta_line(meta):
    return json.dumps(meta, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
