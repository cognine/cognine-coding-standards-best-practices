"""Structural check of the known QA JSON artifacts, shared by the PostToolUse hook and the CLI (scripts/validate_artifact.py) and by the backend
(state.Workflow.complete), so there is ONE implementation. It checks that the file exists, is not empty, parses as JSON, has the top-level keys its skill
defines (and that those keys have content, except where an empty result is legitimate), and, with a phase, that the file was produced for that phase.
The Playwright suite (a zip) is checked by `suite_problems`. A pass is NOT approval and says nothing about content quality."""
import json
import os
import re

from . import contract

STAMP = r"(_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(_\d{2})?)?"
KEYS = {
    "stories": ["stories"],
    "user-stories": ["stories"],
    "spec": ["requirements", "features"],
    "testscenarios": ["scenarios"],
    "testcases": ["testCases"],
    "testdata": ["datasets"],
    "testdata-draft": ["datasets"],
    "requirements-discovery": ["inventory", "clarification"],
    "requirements-analysis": ["specification", "analysis"],
    "dedup-validation": ["findings", "summary"],
    "traceability": ["mapped", "coverage"],
    "coverage-summary": ["acs", "testCases", "passed"],
    "review": ["review"],          # the output of any skill run in review mode (see scripts/MODES.md)
    "failures": ["outcome", "totals", "failures"],   # the parsed execution results of scripts/parse_junit.py (the one canonical schema); an intermediate since 0.12.1, still checked when an earlier run's file is read
    "execution-report": ["summary", "outcome", "totals", "failures", "classifications"],   # test-failure-analysis: its ONE final JSON (qa_core.py execution-report): the parsed results + the classification of every failure
    "proposals": ["proposals"],              # test-failure-analysis: proposed fixes / test updates (never applied without approval), approved one proposal at a time
    "impact": [],                            # spec impact of an earlier run (since 0.12.1 embedded in the execution report as `specChangeImpact`)
}
PHASE_STEM = {"user-story-finalization": "user-stories",
              "requirements-discovery": "requirements-discovery", "requirements-analysis": "requirements-analysis",
              "test-scenario-design": "testscenarios", "test-case-generation": "testcases", "test-data-generation": "testdata-draft",
              "deduplication-validation": "dedup-validation", "requirements-traceability": "traceability", "test-failure-analysis": "execution-report"}
# companion files a phase may also produce (the guardrail report of test-scenario-design); Test Failure Analysis: only its separately approved proposals
PHASE_EXTRA = {"test-scenario-design": ("coverage-summary", "review"), "requirements-analysis": ("review",), "user-story-finalization": ("review",),
               "test-data-generation": ("review",), "test-failure-analysis": ("proposals", "review")}
STRICT_NAMES = {"test-failure-analysis"}        # phases whose JSON must carry a recognised artifact name (no earlier name convention to stay compatible with)
SUITE_PHASE = "playwright-generation"          # its deliverable is a zip, checked by `suite_problems`
# Companion files never need an approval of their own (the guide puts the primary file to the person).
COMPANION = {"coverage-summary", "impact"}
PATTERN = re.compile(r"^(review|coverage-summary|user-stories|stories|spec|testscenarios|testcases|testdata-draft|testdata|requirements-discovery|requirements-analysis|dedup-validation|traceability|failures|execution-report|proposals|impact)(\.approved)?" + STAMP + r"(_v\d+)?\.json$", re.I)


# A legitimate result can be empty: no duplicates found, no datasets needed, nothing mapped. These keys must exist but may be empty; every other key must have content.
# Test Scenario Design (testscenarios_*.json) requires scenarios only; detailed test cases belong to Test Case Generation (testcases_*.json).
ALLOW_EMPTY_FOR_PHASE = set()
ALLOW_EMPTY = {"findings", "datasets", "mapped", "passed", "review", "results", "proposals", "failures", "classifications"}   # "passed" is a boolean: false is a legitimate guardrail result; a run with no failures has an empty `failures` (and `classifications`) list

# failures_*.json (parse_junit.py): the vocabulary and the outcomes of the one canonical schema
FAILURE_CLASSES = ("application-defect-or-spec-mismatch", "automation-defect", "environment-issue", "test-data-problem", "unclassified")     # the same list as parse_junit.py's docstring
FAILURE_OUTCOMES = ("failures", "flaky", "all-passed", "nothing-ran")             # a file with one of these holds an analysis
NO_ANALYSIS_OUTCOMES = {"no-results": "no result file was found", "unreadable": "every result file was unreadable", "no-tests": "the result files held no test"}   # parse_junit.py still writes these, but there is nothing to analyse
TOTAL_INTS = ("tests", "passed", "failed", "errors", "flaky", "skipped", "executed")


def _is_count(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def failures_problems(name, data):
    """Structural and consistency check of failures_*.json, the output of parse_junit.py (the one canonical schema): outcome, totals, the failures with their classification. Returns the problems."""
    out = []
    outcome = data.get("outcome")
    if outcome in NO_ANALYSIS_OUTCOMES:
        return [f"{name} has outcome '{outcome}' ({NO_ANALYSIS_OUTCOMES[outcome]}): there are no execution results to analyse, so this is not a failure-analysis artifact"]
    if outcome not in FAILURE_OUTCOMES:
        out.append(f"{name} has outcome '{outcome}', expected one of {', '.join(FAILURE_OUTCOMES)}")
    tot = data.get("totals")
    if not isinstance(tot, dict):
        return out + [f"{name}: 'totals' must be an object"]
    bad = [k for k in TOTAL_INTS if not _is_count(tot.get(k))]
    if bad:
        out.append(f"{name}: totals.{', totals.'.join(bad)} must be a whole number of 0 or more")
    fl = data.get("failures")
    if not isinstance(fl, list):
        return out + [f"{name}: 'failures' must be a list"]
    if not bad and tot["executed"] != tot["tests"] - tot["skipped"]:
        out.append(f"{name}: totals.executed ({tot['executed']}) is not totals.tests ({tot['tests']}) minus totals.skipped ({tot['skipped']})")
    if not bad and tot["failed"] + tot["errors"] != len(fl):
        out.append(f"{name}: totals say {tot['failed']} failed and {tot['errors']} errors but the file lists {len(fl)} failure(s)")
    if "count" in data and data["count"] != len(fl):
        out.append(f"{name}: count is {data['count']} but the file lists {len(fl)} failure(s)")
    if outcome == "failures" and not fl:
        out.append(f"{name} has outcome 'failures' but lists no failure")
    if fl and outcome in ("flaky", "all-passed", "nothing-ran"):
        out.append(f"{name} lists {len(fl)} failure(s) but has outcome '{outcome}'")
    if "testResults" in data:                                    # every test of the run, passed ones included (what makes execution coverage measurable)
        tr = data["testResults"]
        if not isinstance(tr, list):
            out.append(f"{name}: 'testResults' must be a list")
        elif not bad and len(tr) != tot["tests"]:
            out.append(f"{name}: testResults lists {len(tr)} test(s) but totals.tests is {tot['tests']}")
    if "complete" in data and not isinstance(data["complete"], bool):
        out.append(f"{name}: 'complete' must be true or false")
    for n, f in enumerate(fl, 1):
        if not isinstance(f, dict):
            out.append(f"{name}: failure {n} is not an object")
            continue
        label = f.get("tcId") or f.get("title") or f"#{n}"
        gaps = [k for k in ("title", "status", "suggestedClass") if not str(f.get(k) or "").strip()]
        if gaps:
            out.append(f"{name}: failure {label} has no {', '.join(gaps)}")
        if f.get("status") and f["status"] not in ("failed", "broken"):
            out.append(f"{name}: failure {label} has status '{f['status']}', expected failed or broken")
        if f.get("suggestedClass") and f["suggestedClass"] not in FAILURE_CLASSES:
            out.append(f"{name}: failure {label} has class '{f['suggestedClass']}', expected one of {', '.join(FAILURE_CLASSES)}")
        if len(out) >= 8:
            out.append(f"{name}: more problems not shown")
            break
    return out


def problems(path, phase=None):
    """Return a list of problems with the artifact at path (empty list = structurally valid)."""
    phase = contract.canonical(phase) if phase else phase   # a legacy skill ID is accepted
    name = os.path.basename(path)
    if not os.path.isfile(path):
        return [f"{name} does not exist"]
    if os.path.getsize(path) == 0:
        return [f"{name} is empty"]
    if not name.lower().endswith(".json"):
        if phase == SUITE_PHASE and name.lower().endswith(".zip"):
            return suite_problems(path)
        return []
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as err:
        return [f"{name} is not valid JSON ({err})"]
    match = PATTERN.match(name)
    allowed = (PHASE_STEM.get(phase), "review") + PHASE_EXTRA.get(phase, ())      # `review` is what any skill writes in review mode (MODES.md)
    if phase and PHASE_STEM.get(phase) and ((match and match.group(1).lower() not in allowed) or (not match and phase in STRICT_NAMES)):
        return [f"{name} is not a {PHASE_STEM[phase]} artifact, so it cannot be the output of {phase}"]
    if not match:
        return []
    if match.group(1).lower() == "review" and isinstance(data, dict) and isinstance(data.get("review"), dict):
        missing = [k for k in ("verdict", "findings") if k not in data["review"]]
        if missing:
            return [f"{name} is missing {', '.join(repr(k) for k in missing)} inside 'review'"]
        rv = data["review"]
        found = rv.get("findings") if isinstance(rv.get("findings"), list) else []
        bad = []
        for f in found:                                           # MODES.md: every finding names the supplied item and an evidence source, and says what to change
            if not isinstance(f, dict):
                bad.append("a finding is not an object")
                continue
            gaps = [k for k in ("severity", "item", "issue", "source", "recommendation") if not str(f.get(k) or "").strip()]
            if gaps:
                bad.append(f"finding {f.get('id') or '?'} has no " + ", ".join(gaps))
        if bad:
            return [f"{name}: " + "; ".join(bad[:4]) + " (a finding with no evidence is an open question, not a finding)"]
        verdict = str(rv.get("verdict") or "").upper()
        high = any(str(f.get("severity")).lower() == "high" for f in found if isinstance(f, dict))
        if verdict == "PASS" and found:
            return [f"{name}: the verdict is PASS but {len(found)} finding(s) are listed (PASS means none)"]
        if high and verdict != "FAIL":
            return [f"{name}: a high-severity finding is listed, so the verdict must be FAIL"]
        if verdict not in ("PASS", "PASS WITH FINDINGS", "FAIL"):
            return [f"{name}: the verdict must be PASS, PASS WITH FINDINGS or FAIL"]
    out = []
    for key in KEYS[match.group(1).lower()]:
        if not isinstance(data, dict) or key not in data:
            out.append(f"{name} is missing required top-level key '{key}'")
        elif key == "inventory" and not data[key] and isinstance(data.get("architecture"), dict) and any(data["architecture"].get(k) for k in ("components", "dataFlows", "steps")):
            continue                                       # a diagram-only discovery has no document statements: its content is the architecture section
        elif data[key] is None or (not data[key] and key not in ALLOW_EMPTY and (key, phase) not in ALLOW_EMPTY_FOR_PHASE):
            out.append(f"{name} has an empty '{key}'")
    if not out and match.group(1).lower() in ("failures", "execution-report") and isinstance(data, dict):     # the execution report carries the parsed results unchanged
        out += failures_problems(name, data)
    return out


def suite_problems(path):
    """Structural check of a generated Playwright suite zip: a readable archive that holds a package.json, a Playwright config and at least one spec file, with no secrets file (.env) or
    installed packages in it. It says nothing about whether the tests pass or the selectors are right (that needs a run)."""
    import zipfile
    name = os.path.basename(path)
    try:
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:
                return [f"{name} is a damaged zip"]
            names = [n.replace("\\", "/") for n in z.namelist()]
    except (zipfile.BadZipFile, OSError) as err:
        return [f"{name} is not a readable zip ({err})"]
    base = [n.rsplit("/", 1)[-1].lower() for n in names if not n.endswith("/")]
    out = []
    if "package.json" not in base:
        out.append(f"{name} has no package.json, so it is not a Playwright suite")
    if not any(b.startswith("playwright.config.") for b in base):
        out.append(f"{name} has no playwright.config file")
    if not any(b.endswith((".spec.ts", ".spec.js", ".test.ts", ".test.js")) for b in base):
        out.append(f"{name} contains no spec file (no test was generated)")
    if any(b == ".env" for b in base) or any("/node_modules/" in "/" + n for n in names) or any(n.startswith("auth/") or "/auth/" in n for n in names):
        out.append(f"{name} contains a .env file, an auth/ folder (saved sessions) or node_modules, which must never be shipped")
    check = next((n for n in names if n.endswith("traceability/compile-check.json")), None)
    if check:
        try:
            with zipfile.ZipFile(path) as z:
                status = json.loads(z.read(check).decode("utf-8")).get("status")
        except (ValueError, KeyError, OSError, zipfile.BadZipFile):
            status = "UNREADABLE"
        if status not in ("PASSED", "NOT_CHECKED"):
            out.append(f"{name} records that the suite did not compile when it was packaged ({status}): fix it and package it again")
    return out


def stem_of(path):
    """The artifact stem of a QA JSON file name (testcases, coverage-summary, ...), or None."""
    m = PATTERN.match(os.path.basename(str(path)))
    return m.group(1).lower() if m else None


def output_problems(paths, phase):
    """Checks on the SET of files a phase registers: each must pass `problems`, and the phase's own primary deliverable must be among them (a companion alone, or an unrelated
    file, cannot complete it)."""
    phase = contract.canonical(phase) if phase else phase
    out = []
    for p in paths:
        out += problems(p, phase)
    if out or not paths:
        return out
    if phase == SUITE_PHASE:
        if not any(str(p).lower().endswith(".zip") for p in paths):
            out.append("a Playwright suite zip is the deliverable of playwright-generation and none was registered")
    elif PHASE_STEM.get(phase) and any(str(p).lower().endswith(".json") for p in paths) and (phase in STRICT_NAMES or any(stem_of(p) for p in paths)):
        primary = {PHASE_STEM[phase], "review"} | ({"execution-report"} if phase in STRICT_NAMES else set())
        if not any(stem_of(p) in primary for p in paths):
            out.append(f"none of the registered files is a {PHASE_STEM[phase]} artifact, so {phase} has no deliverable")
    return out


def needs_decision(paths):
    """The registered files that must each carry an approval or draft decision: all of them except companions (coverage summary, impact), unless nothing else is left."""
    paths = list(paths)
    return [p for p in paths if stem_of(p) not in COMPANION] or paths


def _json(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            d = json.load(h)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def counts(path):
    """The figures a skill may state about its own output, counted from the file itself. `complete --facts` is checked against these, so a hand-typed number can never disagree with the file."""
    d = _json(path)
    if d is None:
        return {}
    out = {}
    if isinstance(d.get("inventory"), list):
        out["statements"] = len(d["inventory"])
        rows = ((d.get("clarification") or {}).get("summary") or {}).get("requirementRows") if isinstance(d.get("clarification"), dict) else None
        if isinstance(rows, int):
            out["requirements"] = rows              # the figure the run report shows; a hand-typed `requirements=` fact must equal it
    cl = d.get("clarification") if isinstance(d.get("clarification"), dict) else None
    q = d.get("openQuestions") if isinstance(d.get("openQuestions"), list) else (cl or {}).get("openQuestions")
    if isinstance(q, list):
        out["openQuestions"] = len(q)
    sm_c = (cl or {}).get("summary") if isinstance((cl or {}).get("summary"), dict) else {}
    for k in ("contradictions", "openItems"):                  # Discovery's two other open figures, so a stated one is checked too (issue 12)
        if isinstance(sm_c.get(k), int):
            out[k] = sm_c[k]
    for key, name in (("scenarios", "scenarios"), ("testCases", "testCases"), ("stories", "stories"), ("datasets", "datasets"), ("findings", "findings"), ("mapped", "mappings")):
        if isinstance(d.get(key), list):
            out[name] = len(d[key])
    if isinstance(d.get("review"), dict) and isinstance(d["review"].get("findings"), list):
        out["reviewFindings"] = len(d["review"]["findings"])
    spec = d.get("specification")
    if isinstance(spec, dict) and isinstance(spec.get("requirements"), list):
        # One name, one meaning: `requirements` is the figure the analysis summary itself prints (requirements proper); `statementsAnalysed` is every analysed statement
        # (requirements + acceptance criteria + stories + background), which is the length of the specification list. A hand-typed `requirements=` is checked against the summary.
        out["statementsAnalysed"] = len(spec["requirements"])
        sm = (d.get("analysis") or {}).get("summary") or {}
        out["requirements"] = sm["requirements"] if isinstance(sm.get("requirements"), int) else len(spec["requirements"])
        for k in ("testable", "issues", "conflicts", "functional", "nonFunctional", "businessRules", "acceptanceCriteria", "userStories", "backgroundStatements", "withAcceptanceCriteria"):
            if k in sm:
                out[k] = sm[k]
        from . import report_sheets
        out["findings"] = len(report_sheets.analysis_findings(d))        # exactly the rows of the Specification Analysis sheet
    return out


def _ac_state(ac):
    """'ok' (structured criteria {id,text,source}), 'legacy' (a free string, or strings, with real text: accepted with a warning) or 'missing'. Any non-empty text is NOT a criterion:
    a [MISSING] marker, a blank or a one/two-word string is missing."""
    if isinstance(ac, list):
        objs = [x for x in ac if isinstance(x, dict)]
        if objs and len(objs) == len(ac) and all(str(x.get("text") or "").strip() and "[MISSING" not in str(x.get("text")) and x.get("id") for x in objs):
            return "ok"
        ac = "\n".join(str(x.get("text") if isinstance(x, dict) else x or "") for x in ac)
    text = str(ac or "").strip()
    if not text or "[MISSING" in text or len(re.findall(r"\w+", text)) < 3:
        return "missing"
    return "legacy"


def _kept_open(q):
    return bool(q.get("keptOpen")) or "kept open" in str(q.get("status", "")).lower()


def _story_blockers(d):
    """(stories incomplete by their own content, ids of stories with an open Critical/High question about them). Computed from the data: the self-declared `missing` list is only ONE input."""
    stories = [x for x in d["stories"] if isinstance(x, dict)]
    incomplete = [x for x in stories if x.get("missing") or "[MISSING" in str(x.get("story", "")) or _ac_state(x.get("acceptanceCriteria")) == "missing"]
    ids = {str(x.get("id")) for x in stories}
    blocked = set()
    for q in d.get("openQuestions") or []:
        if not isinstance(q, dict) or not str(q.get("status", "")).lower().startswith("open") or _kept_open(q) or q.get("priority") not in ("Critical", "High"):
            continue
        about = q.get("about")
        about = str(about.get("id") if isinstance(about, dict) else about)
        if about in ids:
            blocked.add(about)
    return incomplete, blocked


def story_statuses(path, resolved):
    """{story id: "Skipped" | "On hold"} for the stories of this file that the person skipped or held (and that would otherwise block the approval or are named in the file)."""
    d = _json(path)
    if not resolved or not isinstance(d, dict) or not isinstance(d.get("stories"), list):
        return {}
    ids = {str(x.get("id")) for x in d["stories"] if isinstance(x, dict)}
    return {k: v for k, v in resolved.items() if k in ids}


def approval_blockers(path, resolved=None):
    """Reasons a file cannot be APPROVED as it stands (it can still be kept as a draft or sent back with changes requested). An approval must never contradict the file's own status.
    Readiness is computed from the data (the stories' text and criteria, the test cases' fields, the dataset lists), never from a flag the file declares about itself.
    resolved: {story id: status} the person set aside in the run (Skip / Hold answers to the story questions): those stories no longer block the approval."""
    d = _json(path)
    if d is None:
        return []
    out = []
    if isinstance(d.get("stories"), list):
        incomplete, blocked = _story_blockers(d)
        aside = set(resolved or {})
        incomplete = [x for x in incomplete if str(x.get("id")) not in aside]
        blocked = blocked - aside
        if incomplete:
            out.append(f"{len(incomplete)} of {len(d['stories'])} stories still have [MISSING] items (capability, business benefit or acceptance criteria; a role is optional)")
        extra = blocked - {str(x.get("id")) for x in incomplete}
        if extra:
            out.append(f"{len(extra)} stor{'y has' if len(extra) == 1 else 'ies have'} an open Critical or High question that must be answered or kept open first")
    if isinstance(d.get("stories"), list):
        from . import storytrace
        wrong = storytrace.file_failures(d)
        if wrong:
            out.append(f"{len(wrong)} requirement ID(s) do not belong to the story that shows them ({'; '.join(wrong[:3])}{'; ...' if len(wrong) > 3 else ''})")
    if isinstance(d.get("testCases"), list):
        from . import casesteps
        n = sum(1 for x in d["testCases"] if isinstance(x, dict) and not (casesteps.expected_text(x) or str(x.get("expectedResults") or "")).strip())   # a per-step expected result counts
        if n:
            out.append(f"{n} test case(s) have no expected result")
    if stem_of(path) == "testcases" and isinstance(d.get("testCases"), list) and d["testCases"]:
        from . import guardrails                                         # the same file rules the guardrail gate applies: a file it fails cannot be approved (16 Dec 2026)
        broken = [x for x in guardrails.file_failures(d) if "no expected" not in x]
        if broken:
            out.append(f"{len(broken)} test case rule(s) are broken ({'; '.join(broken[:3])}{'; ...' if len(broken) > 3 else ''})")
    if stem_of(path) == "testscenarios" and isinstance(d.get("scenarios"), list):
        from . import guardrails
        broken = guardrails.file_failures(d)
        if broken:
            out.append(f"{len(broken)} scenario rule(s) are broken ({'; '.join(broken[:3])}{'; ...' if len(broken) > 3 else ''})")
    if isinstance(d.get("datasets"), list):
        v = d.get("validation")
        if not isinstance(v, dict):
            out.append("the dataset file has no validation section, so its completeness cannot be confirmed")
        else:
            labels = (("casesWithoutData", "case(s) without data"), ("unexplainedGaps", "unexplained gap(s)"), ("limited", "case(s) with only positive data"), ("orphanDatasets", "orphan dataset(s)"))
            bad = [f"{len(v[k])} {label}" for k, label in labels if isinstance(v.get(k), list) and v[k]]
            if bad or v.get("complete") is False:
                out.append("the dataset validation is not complete" + (f" ({', '.join(bad)})" if bad else "") + ": a case has only positive data or no data")
    return out


def unconfirmed_roles(path):
    """[{story, role, class, source, questionIds}] for the stories of this file whose role is present but NOT confirmed (assumed, suggested or derived). Read from the file as it stands: approving
    such a story accepts the role as an assumption, it never confirms it (the file is not changed by an approval)."""
    d = _json(path)
    if not isinstance(d, dict) or not isinstance(d.get("stories"), list):
        return []
    out = []
    for x in d["stories"]:
        if isinstance(x, dict) and x.get("role") and x.get("roleConfirmed") is False:
            ev = ((x.get("derivation") or {}).get("role")) or {}
            out.append({"story": x.get("id"), "role": x.get("role"), "class": ev.get("class") or "assumed", "source": ev.get("source"),
                        "questionIds": [q for q in (ev.get("questionId"),) if q] + [q for q in (x.get("questionIds") or []) if q not in (ev.get("questionId"),)]})
    return out


def unconfirmed_benefits(path):
    """[{story, benefit, basis, source}] for the stories of this file whose business benefit was DERIVED from a stated business objective and is not confirmed. Approving such a story
    accepts the benefit as an assumption; it never confirms it (the file is not changed by an approval)."""
    d = _json(path)
    if not isinstance(d, dict) or not isinstance(d.get("stories"), list):
        return []
    return [{"story": x.get("id"), "benefit": ((x.get("derivation") or {}).get("benefit") or {}).get("value"), "basis": x.get("benefitBasis"), "source": x.get("benefitSource")}
            for x in d["stories"] if isinstance(x, dict) and x.get("benefitConfirmed") is False]


def approval_warnings(path):
    """What the person should know when approving or keeping a file as a draft, that does NOT block approval: open questions the guide says never block, and acceptance criteria in the old free-text form."""
    d = _json(path)
    if d is None:
        return []
    out = []
    if isinstance(d.get("stories"), list):
        legacy = sum(1 for x in d["stories"] if isinstance(x, dict) and _ac_state(x.get("acceptanceCriteria")) == "legacy")
        if legacy:
            out.append(f"{legacy} stor{'y has' if legacy == 1 else 'ies have'} acceptance criteria as free text (no id and source per criterion)")
        unc = unconfirmed_roles(path)
        if unc:
            out.append(f"{len(unc)} stor{'y carries' if len(unc) == 1 else 'ies carry'} a role that is NOT confirmed ({', '.join(sorted({str(u['role']) for u in unc})[:5])}): approving accepts it as an assumption and does not confirm it")
        ub = unconfirmed_benefits(path)
        if ub:
            out.append(f"{len(ub)} stor{'y has' if len(ub) == 1 else 'ies have'} a business benefit DERIVED from a stated business objective, not confirmed by the business: approving accepts it as an assumption and does not confirm it")
    cl = d.get("clarification") if isinstance(d.get("clarification"), dict) else {}
    qs = d.get("openQuestions") if isinstance(d.get("openQuestions"), list) else cl.get("openQuestions")
    if isinstance(qs, list):
        n = sum(1 for q in qs if isinstance(q, dict) and str(q.get("status", "")).lower().startswith("open") and q.get("priority") in ("Critical", "High"))
        if n:
            out.append(f"{n} open Critical/High question(s) remain open (open questions never block the flow)")
    return out
