"""Guardrails for Test Scenario Design and Test Case Generation (replaces the PowerShell script that could not read the plugin's own artifacts).

Input: the scenarios/test-cases JSON (`scenarios`, `testCases`, optional `coverage`) and, optionally, the requirements side: ANY plugin artifact the records layer understands
(Specification Analysis, User Story Generation, Requirements Discovery output, or a requirements file). It checks what can be checked deterministically and reports what only a person
can judge; it never rewrites anything and never says a set of cases is *good*, only whether it breaks a rule.

  failures  - a rule is broken (a case without steps or expected result, a link to a scenario or requirement that does not exist, a technique that is not recognised)
  warnings  - suspicious but possible (a requirement with only positive cases, near-duplicate cases, a vague expected result, missing test data, a requirement with no scenario)
  coverage  - requirement coverage with numerator and denominator (testable requirements and acceptance criteria with at least one scenario / all of them), never a percentage without them

What it checks (all deterministic): ids and links, required case fields, technique names, references against the supplied requirements side (Specification Analysis, Requirements Discovery,
stories or a requirements file), coverage of the testable requirement set (background statements, scope, guidance and UI-element rows are not counted), the coverage matrix (`coverage`:
no blank cell, covered cells list real cases of that AC and technique, NA needs a specific reason and may not contradict an existing case), same-AC agreement between a case and its scenario,
[ASSUMPTION] marking, duplicate cases (same AC, data and expected result), concrete test data, reachable preconditions, priority spread, and open questions the sources already answer."""
import re

from .textsim import concepts as _concepts
from .safe import find_secrets

TECHNIQUES = {"positive", "negative", "boundary", "equivalence", "equivalence partitioning", "fieldvalidation", "field validation", "errorhandling", "error handling", "stateworkflow",
              "state workflow", "state transition", "rolespermissions", "roles permissions", "role-based", "datacombinations", "data combinations", "decision table", "uiaccessibility",
              "ui accessibility", "accessibility", "integration", "api", "security", "performance", "observed behaviour", "observed behavior", "error guessing", "exploratory",
              "boundary value", "equivalence class", "equivalence class partitioning", "decision table", "state transition", "use case", "pairwise", "regression", "smoke", "usability", "positive",
              "negative", "error handling", "field validation", "role based", "roles and permissions", "data combination", "edgecase", "edge case", "nonfunctional", "non functional"}
_NOISE = (" testing", " analysis", " technique", " test")


def _technique_key(t):
    """'Boundary Value Analysis', 'boundary-value' and 'Boundary_Value_Testing' are the same technique: case, separators and a trailing 'testing/analysis/technique' do not matter."""
    k = re.sub(r"[\s_\-]+", " ", str(t).lower()).strip()
    for n in _NOISE:
        if k.endswith(n):
            k = k[: -len(n)].strip()
    return k


_TECH_KEYS = {_technique_key(t) for t in TECHNIQUES} | {_technique_key(t).replace(" ", "") for t in TECHNIQUES}
TYPES = {"functional", "negative", "boundary", "edge"}
NEGATIVE_WORDS = re.compile(r"\b(invalid|reject\w*|refus\w*|denied|not allowed|cannot|must not|fails?|error|unauthori[sz]ed|forbidden|missing|empty|exceed\w*)\b", re.I)
VAGUE_EXPECTED = re.compile(r"^(works?|success(ful)?|ok|as expected|correct(ly)?|passes?|it works|no errors?)\.?$", re.I)
# A clause of an expected result that names no observable outcome ("the page works correctly", "it is successful as expected"). Only the words that make the clause a wrapper around the vague
# phrase are set aside (the subject and the auxiliary verb); what is left must BE one of the vague phrases. Nothing is judged by topic, so a clause that names anything specific is never flagged.
_VAGUE_WRAP = set("the a an it its this that these those is are was were will would should shall must can may be been being then also all everything and system application app page screen operation process action feature function result results".split())
_VAGUE_RUN = re.compile(r"^(?:(?:works?|success(?:ful(?:ly)?)?|ok|as expected|correct(?:ly)?|passes?|no errors?|it works)\s*)+$", re.I)      # the vague phrases of VAGUE_EXPECTED, alone or in a run
_CLAUSE_SPLIT = re.compile(r"[;,.]|\b(?:and|but|then)\b", re.I)


def vague_clauses(exp):
    """The clauses of an expected result that say nothing observable. A result that is vague as a whole is one clause; an otherwise concrete result can still hold one."""
    out = []
    for part in _CLAUSE_SPLIT.split(str(exp or "")):
        core = " ".join(w for w in re.findall(r"[A-Za-z']+", part.lower()) if w not in _VAGUE_WRAP)
        if core and _VAGUE_RUN.match(core):
            out.append(part.strip())
    return out


REQ_TYPES = ("requirement", "user-story", "specification", "acceptance-criterion")
TECHNIQUE_KEYS = ("Positive", "Negative", "Boundary", "Equivalence", "FieldValidation", "ErrorHandling", "StateWorkflow", "RolesPermissions", "DataCombinations", "UiAccessibility",
                  "Security", "NonFunctional", "EdgeCase")
_GENERATED = re.compile(r"^ART-\d+", re.I)                      # an id the plugin generated for a row with no business id: nobody can cite it
_NOT_COUNTED_PREFIX = re.compile(r"^(ACT|ART)-", re.I)            # actor-table rows and generated ids are not requirements to be scenarioed
_DESCRIBED_DATA = re.compile(r"^\s*(?:one|two|three|four|five|six|a|an|the|some|another|several|each|all|any)\b[^:=\d\"'<{}]*$", re.I)
_DATASET_ID = re.compile(r"\b(?:D|TD|DS|DATA)[-_ ]?\d+\b", re.I)
_ASSUMPTION_MARK = re.compile(r"\[ASSUMPTION\]", re.I)
_OPEN_Q = re.compile(r"\b(?:SCQ|CQ|OQ|AQ|TCQ|TDQ)-\d+\b")
_RESTRICTION = re.compile(r"\b(cannot|can not|must not|only|denied|reject\w*|refus\w*|not allowed|invalid|required|mandatory|blank|empty|unauthori[sz]ed|forbidden|prevent\w*|blocked?|at most|at least|maximum|minimum)\b", re.I)
_BOILER_REASON = re.compile(r"^(n/?a|not applicable|none|not relevant|no|nothing|not needed|not required|not testable)\W*$", re.I)
_PRE_BOILER = {"signed", "logged", "authenticated", "logged-in", "login", "available", "exists", "exist", "present", "valid", "access", "accessible", "session", "active"}



def _tok(s):
    return {w for w in re.findall(r"[a-z0-9]+", str(s).lower()) if len(w) > 2}


def _jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


REF_KEYS = ("acId", "storyId", "requirementId", "forRequirement", "links", "sourceReqs", "forRequirements", "requirementIds", "acIds",
            "generatedRequirementIds")      # the plugin's own stable ids (Discovery's REQ-nn) for a document without ids: kept apart, never shown as the document's


def _refs(x, with_feature=True):
    out = []
    for k in (("featureId",) if with_feature else ()) + REF_KEYS:
        v = x.get(k)
        for i in (v if isinstance(v, list) else [v]):
            if i and str(i) not in out:
                out.append(str(i))
    return out


def _is_generated(i):
    return bool(_GENERATED.match(str(i or "").strip()))


def _story_criteria(raw):
    """[(story id, [(criterion id, text)], [requirement ids])] of a User Story Generation output, ids upper-cased. The criteria are in `acceptanceCriteriaItems` (or, in older files, a list in `acceptanceCriteria`)."""
    out = []
    for s in (raw.get("stories") if isinstance(raw, dict) else None) or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        items = next((v for v in (s.get("acceptanceCriteriaItems"), s.get("acceptanceCriteria")) if isinstance(v, list) and v), [])
        acs = [(str(a["id"]).strip().upper(), str(a.get("text") or " ".join(f"{k.capitalize()} {a[k]}" for k in ("given", "when", "then") if a.get(k)))) for a in items if isinstance(a, dict) and a.get("id")]
        reqs = [str(r).strip().upper() for k in ("requirementIds", "forRequirements", "forRequirement", "sourceReqs") for r in (s.get(k) if isinstance(s.get(k), list) else [s.get(k)]) if r]
        out.append((str(s["id"]).strip().upper(), acs, list(dict.fromkeys(reqs))))
    return out


def _implied(stories, req_ids, cited, settled):
    """Stories and requirements covered through their acceptance criteria. A story counts when EVERY one of its criteria is settled (has a scenario, or a specific reason why not) and at least one has
    a scenario; a requirement counts when every story written for it does. So a criterion nobody tests still leaves its story and requirement uncovered."""
    done = {sid for sid, acs, _r in stories if acs and all(a in settled for a, _t in acs) and any(a in cited for a, _t in acs)} | {sid for sid, _a, _r in stories if sid in cited}
    by_req = {}
    for sid, _acs, reqs in stories:
        for r in reqs:
            by_req.setdefault(r, []).append(sid)
    return (done | {r for r, sids in by_req.items() if all(s in done for s in sids)}) & set(req_ids)


def requirement_set(recs, raw=None):
    """The requirements side as {counted, known, texts}.
    counted: the ids coverage is measured against = explicit requirements, business rules, non-functional requirements, stories and acceptance criteria. Background / context
    statements, scope and guidance, proposals, UI-element rows (evidence class Visual), actor-table rows and generated row ids are NOT counted.
    known: every id a scenario or case may cite without being wrong: counted ids, the other business ids of the source, feature ids and the AC ids a feature lists.
    texts: id -> statement text (used to check open questions against what the sources already state).
    `raw` is the parsed JSON of a Requirements Discovery or Specification Analysis artifact when the source is one (its business ids are not all carried by the normalised records)."""
    counted, known, texts, ac_set = set(), set(), {}, set()             # ac_set: the counted ids that are acceptance criteria (the coverage matrix needs a row for each)
    unlinked = 0

    def add(target, i):
        if i and not _is_generated(i):
            target.add(str(i).upper())

    for r in recs or []:
        t = (r.get("text") or r.get("title") or "")
        for i in [r.get("id"), r.get("sourceId")] + list(r.get("links") or []):
            add(known, i)
        for i in [r.get("id"), r.get("sourceId")]:
            if i and not _is_generated(i):
                texts.setdefault(str(i).upper(), t)
        if r.get("type") in REQ_TYPES and (r.get("fields") or {}).get("evidenceClass") != "Visual":
            ids = [r.get("id"), r.get("sourceId")] + (list(r.get("links") or []) if r.get("type") != "acceptance-criterion" else [])
            for i in ids:
                if i and not _NOT_COUNTED_PREFIX.match(str(i)):
                    add(counted, i)
                    if r.get("type") == "acceptance-criterion":
                        add(ac_set, i)
    if isinstance(raw, dict) and (raw.get("inventory") or isinstance(raw.get("specification"), dict)):
        counted, ac_set = set(), set()                    # the artifact's own evidence classes decide what counts; the normalised records do not carry them for every list
    if isinstance(raw, dict):
        for e in raw.get("inventory") or []:                                   # Requirements Discovery
            if not isinstance(e, dict) or not e.get("bizId"):
                continue
            bid = str(e["bizId"]).upper()
            known.add(bid)
            texts.setdefault(bid, str(e.get("originalText") or ""))
            if e.get("type") in ("requirement", "acceptance-criterion", "user-story") and e.get("evidenceClass") != "Visual" and not _NOT_COUNTED_PREFIX.match(bid):
                counted.add(bid)
                if e.get("type") == "acceptance-criterion":
                    ac_set.add(bid)
        spec = raw.get("specification")
        for e in (spec.get("requirements") if isinstance(spec, dict) else None) or []:      # Specification Analysis
            if not isinstance(e, dict):
                continue
            atoms = [str(a) for a in (e.get("atomicRequirements") or []) if a and not _is_generated(a)]
            acs = [str(a) for a in (e.get("featureAcceptanceCriteria") or []) if a]
            for i in atoms + acs + ([e["featureId"]] if e.get("featureId") else []):
                known.add(str(i).upper())
            for i in atoms:
                texts.setdefault(i.upper(), str(e.get("text") or ""))
            own = str(e.get("bizId") or e.get("canonicalId") or "")
            own = own if own and not _is_generated(own) else ""
            if own:
                known.add(own.upper())
            ac_ids = ([own] if own else acs) if e.get("type") == "acceptance-criterion" else []      # a criterion's id is its OWN (AC-04); its feature's list names its siblings, never itself
            if e.get("type") == "acceptance-criterion" and not ac_ids:
                unlinked += 1                                                   # an acceptance criterion the artifact carries without its business id (AC-nn)
            if e.get("testable") and e.get("type") != "statement":
                for i in (ac_ids if e.get("type") == "acceptance-criterion" else atoms):
                    if not _NOT_COUNTED_PREFIX.match(i):
                        counted.add(i.upper())
                        if e.get("type") == "acceptance-criterion":
                            ac_set.add(i.upper())
                        texts.setdefault(i.upper(), str(e.get("text") or ""))
        for f in raw.get("features") or []:                                    # feature ids are resolvable references, never requirements to cover
            if isinstance(f, dict) and f.get("id"):
                known.add(str(f["id"]).upper())
    stories = _story_criteria(raw)
    for sid, acs, reqs in stories:                                             # User Story Generation
        known.update([sid, *reqs])
        for i, t in acs:
            counted.add(i)
            ac_set.add(i)
            if t.strip():
                texts[i] = t
    generated = False
    if not counted and (recs or (isinstance(raw, dict) and raw.get("inventory"))):
        # A source that defines no requirement id (a design note, a plain document): coverage is measured on the stable ids the Discovery engine gives its
        # testable statements (REQ-nn, the same ids the Discovery output and the test-condition plan carry), flagged as generated. Nothing is invented: no id
        # is shown as the document's own, and a source with ids keeps them (16 Dec 2026, issue 24).
        from . import tcplan
        try:
            if isinstance(raw, dict) and raw.get("inventory"):
                conds = tcplan._from_discovery(raw, "")
            else:
                from . import reqs as _reqs
                conds = tcplan._from_discovery(_reqs.discover(recs), "")
        except Exception:                                                       # noqa: BLE001 - the denominator stays 0 and the gate says coverage cannot be measured
            conds = []
        for c in conds:
            i = str(c["sourceId"]).upper()
            if i:
                counted.add(i)
                texts.setdefault(i, c["text"])
        generated = bool(conds)
    return {"counted": counted, "known": known | counted, "texts": texts, "acWithoutId": unlinked, "acs": ac_set & counted, "stories": stories, "generatedIds": generated}


def requirement_ids(recs, raw=None):
    """Ids of the requirements side that coverage is measured against (see requirement_set)."""
    return requirement_set(recs, raw)["counted"]


def _norm_text(v):
    return re.sub(r"\s+", " ", ("\n".join(str(x) for x in v) if isinstance(v, (list, tuple)) else str(v or ""))).strip().lower()


def _specific_reason(reason):
    r = str(reason or "").strip()
    return len(r) >= 15 and not _BOILER_REASON.match(r)


_CASE_FIELDS = ("steps", "testData", "data", "expected", "expectedResult", "expectedResults")      # these belong to a test case, never to a scenario
_PRIORITIES = re.compile(r"^(?:P[0-4]|[1-5]|critical|high|medium|low|must(?: have)?|should(?: have)?|could(?: have)?|won'?t(?: have)?)$", re.I)      # P1-P3, or a priority scale a source uses
_NUM = r"\d[\d,.]*"
_LIMIT = re.compile(rf"\bbetween\s+\S?{_NUM}\s*\S*\s+and\s+\S?{_NUM}|\b(?:at least|at most|minimum|maximum|min|max|no (?:more|less|fewer) than|up to|(?:not|never) exceed|exceeds?|(?:more|less|fewer|greater|longer|shorter) than)"
                    rf"(?:\s+(?:of|is|length|value|the|a))*\s+\S?{_NUM}|\bwithin\s+{_NUM}\s+(?:calendar |business |working )?(?:days?|weeks?|months?|years?|hours?)\b|{_NUM}\s*(?:-|\u2013|to)\s*{_NUM}\s+(?:characters|digits|days|items|files)\b", re.I)
_TYPE_OF = {"positive": "functional", "negative": "negative", "boundary": "boundary", "edgecase": "edge"}                       # the technique whose cell a scenario of this type always fills


def _scenario_rules(data, scenarios, failures, warnings, strict):
    """Rules of a file that holds scenarios and no test cases (Test Scenario Design): a scenario is an intent, described once, with no content of a test case."""
    bad = failures if strict else warnings
    if isinstance(data.get("testCases"), list):
        warnings.append("the file has an empty `testCases` array: a scenarios file holds scenarios only, leave the key out")
    seen, toks = {}, []
    for s in scenarios:
        sid, title, desc = s.get("id"), _norm_text(s.get("title")), _norm_text(s.get("description"))
        held = [k for k in _CASE_FIELDS if s.get(k) not in (None, "", [], {})]
        if held:
            bad.append(f"scenario {sid} holds {', '.join(held)}: steps, data and expected results belong to a test case (test-case-generation), never to a scenario")
        if not desc:
            bad.append(f"scenario {sid} has no description")
        pr = str(s.get("priority") or "").strip()
        if pr and not _PRIORITIES.match(pr):
            warnings.append(f"scenario {sid} has priority '{pr}', which is not P1, P2 or P3: use it only when the source ranks its items that way")
        about = str(s.get("acId") or "").strip().upper() or tuple(sorted(r.upper() for r in _refs(s)))
        key = (about, title)
        if title and key in seen:
            bad.append(f"scenarios {seen[key]} and {sid} repeat each other: the same title for the same acceptance criterion or requirement")
        elif title:
            seen[key] = sid
            words = set(re.findall(r"[a-z0-9]+", f"{title} {desc}"))                  # short words and numbers count: 'length 4' and 'length 5' are two scenarios
            near = next((i for a, i, w in toks if a == about and _jaccard(w, words) >= 0.9), None)
            if near:
                warnings.append(f"scenarios {near} and {sid} are near-duplicates")
            toks.append((about, sid, words))


def file_failures(data):
    """The rules a scenarios file breaks on its own, without the source it was written from (ids, types, content, duplicates, the coverage matrix). Used by the approval step, so a broken file is
    never approved even when nobody ran the `guardrails` command. Coverage of the source needs the source: only the command measures it."""
    out = check(data, strict=True, source_required=False)["failures"]
    if not any(isinstance(s, dict) and s.get("acId") for s in data.get("scenarios") or []):           # a source with no acceptance criteria has no criterion x technique matrix
        out = [f for f in out if "coverage matrix (`coverage`)" not in f]
    return out


def source_failures(data, source_path):
    """What the file breaks only when compared with `source_path` (an earlier output of the run): uncovered or unknown ids, a missing matrix row, a limit the matrix calls NA."""
    import json
    from . import records, resolver
    with open(source_path, encoding="utf-8-sig") as h:
        raw = json.load(h)
    rs = requirement_set(records.records(resolver.resolve_file(source_path)), raw if isinstance(raw, dict) else None)
    if not rs["counted"]:
        return []
    own = set(file_failures(data))
    res = check(data, rs["counted"], rs["known"], rs["texts"], rs["acWithoutId"], strict=True, ac_ids=rs["acs"], stories=rs["stories"])
    return [f for f in res["failures"] if f not in own]


def _matrix(data, cases, scenarios, req_texts, failures, warnings, strict=False):
    """The coverage matrix: one cell per AC x technique with status covered (real cases of that AC and technique) or NA (a specific reason that no existing case contradicts)."""
    cov = data.get("coverage")
    if cov is None:
        (failures if strict else warnings).append("no coverage matrix (`coverage`) was supplied: a list of {acId, technique, status, tcIds, reason}, one cell per acceptance criterion and technique, is required"
                                                  if strict else "no coverage matrix (`coverage`) was supplied: techniques per acceptance criterion were not checked")
        return
    if not isinstance(cov, list):
        (failures if strict else warnings).append("`coverage` must be a list of {acId, technique, status, tcIds, reason}" + ("; it is not, so coverage cannot be verified" if strict else "; it was not checked"))
        return
    if strict and not cov:
        failures.append("the coverage matrix (`coverage`) is empty: it needs one cell per acceptance criterion and technique")
        return
    by_id = {str(c.get("id")): c for c in cases}
    by_sc = {str(s.get("id")): s for s in scenarios}
    cells, seen = [], {}
    for n, cell in enumerate(cov, 1):
        if not isinstance(cell, dict):
            failures.append(f"coverage row {n} is not an object")
            continue
        ac, tech, status = str(cell.get("acId") or "").strip(), str(cell.get("technique") or "").strip(), str(cell.get("status") or "").strip().lower()
        if not ac or not tech or not status:
            failures.append(f"coverage row {n} has a blank cell (acId '{ac}', technique '{tech}', status '{status}')")
            continue
        key = (ac.upper(), _technique_key(tech).replace(" ", ""))
        if key in seen:
            failures.append(f"coverage has two cells for {ac} / {tech}")
        seen[key] = cell
        cells.append((ac, tech, status, cell))
    reasons = {}
    for ac, tech, status, cell in cells:
        tcs = [str(t) for t in (cell.get("tcIds") or [])]
        scs = [str(t) for t in (cell.get("scenarioIds") or [])]      # a scenarios-only file (no test cases) points its cells at scenarios
        if status == "covered":
            if not tcs and not scs:
                failures.append(f"coverage {ac} / {tech} is covered but lists no test case" + (" or scenario" if scenarios else ""))
            for s_id in scs:
                sc = by_sc.get(s_id)
                if sc is None:
                    failures.append(f"coverage {ac} / {tech} lists {s_id}, which is not a scenario of the file")
                elif sc.get("acId") and str(sc["acId"]).strip().upper() != ac.upper():
                    failures.append(f"coverage {ac} / {tech} lists {s_id}, but {s_id} belongs to {sc['acId']}")
            kinds = {str((by_sc.get(i) or {}).get("type") or "").lower() for i in scs if i in by_sc}
            tk = _technique_key(tech).replace(" ", "")
            if not cases and ((tk == "negative" and kinds == {"functional"}) or (tk == "positive" and kinds == {"negative"})):
                failures.append(f"coverage {ac} / {tech} is covered only by {', '.join(scs[:4])}, of type {next(iter(kinds))}: that does not test it")
            elif not cases and tk in ("boundary", "edgecase") and kinds == {"functional"}:
                warnings.append(f"coverage {ac} / {tech} is covered only by {', '.join(scs[:4])}, of type functional: check that it really tests a limit or an unusual case")
            for t in tcs:
                c = by_id.get(t)
                if c is None:
                    failures.append(f"coverage {ac} / {tech} lists {t}, which is not a test case of the file")
                    continue
                if c.get("acId") and str(c["acId"]).strip().upper() != ac.upper():
                    failures.append(f"coverage {ac} / {tech} lists {t}, but {t} belongs to {c['acId']}")
                if c.get("technique") and _technique_key(c["technique"]).replace(" ", "") != _technique_key(tech).replace(" ", ""):
                    failures.append(f"coverage {ac} / {tech} lists {t}, whose technique is {c['technique']}")
        elif status in ("na", "n/a", "not applicable"):
            reason = cell.get("reason")
            if not str(reason or "").strip():
                failures.append(f"coverage {ac} / {tech} is NA without a reason")
            elif not _specific_reason(reason):
                failures.append(f"coverage {ac} / {tech} is NA with a reason that says nothing specific: '{str(reason).strip()[:60]}'")
            reasons.setdefault((_technique_key(tech), _norm_text(reason)), set()).add(ac.upper())
            tk = _technique_key(tech).replace(" ", "")
            clash = [str(c.get("id")) for c in (cases if cases else []) if str(c.get("acId") or "").strip().upper() == ac.upper()
                     and (_technique_key(c.get("technique") or "").replace(" ", "") == tk or (tk == "negative" and str(c.get("scenarioType") or "").lower() == "negative"))]
            if not cases:                                                  # a scenarios-only file: its scenarios contradict the cell
                clash = [str(s.get("id")) for s in scenarios if str(s.get("acId") or "").strip().upper() == ac.upper() and str(s.get("type") or "").lower() == _TYPE_OF.get(tk)]
            limit = _LIMIT.search(req_texts.get(ac.upper(), "")) if tk == "boundary" else None
            if clash:
                failures.append(f"coverage {ac} / {tech} is NA but the file has {', '.join(clash[:4])} for it: the matrix contradicts the {'cases' if cases else 'scenarios'}")
            elif limit:
                (failures if strict else warnings).append(f"coverage {ac} / {tech} is NA, but the criterion states a limit ('{limit.group(0)}'): it needs a boundary scenario")
            elif tk == "negative" and _RESTRICTION.search(req_texts.get(ac.upper(), "")):
                warnings.append(f"coverage {ac} / Negative is NA, but the criterion states a restriction ('{_RESTRICTION.search(req_texts[ac.upper()]).group(0)}'): check that no negative case is needed")
        else:
            failures.append(f"coverage {ac} / {tech} has status '{status}', expected covered or NA")
    for (tech, reason), acs in reasons.items():
        if len(acs) >= 4 and reason:
            warnings.append(f"the NA reason '{reason[:60]}' is used for {len(acs)} acceptance criteria under {tech}: a reason must quote what was checked in that criterion")
    ac_ids = {str(x.get("acId")).strip() for x in cases + scenarios if x.get("acId")}
    have = {}
    for ac, tech, _s, _c in cells:
        have.setdefault(ac.upper(), set()).add(_technique_key(tech).replace(" ", ""))
    for ac in sorted(ac_ids):
        missing = [t for t in TECHNIQUE_KEYS if _technique_key(t).replace(" ", "") not in have.get(ac.upper(), set())]
        if missing and cells:
            failures.append(f"coverage matrix has no cell for {ac} / {', '.join(missing)}")


def _skew(items, label, warnings):
    pr = [str(x.get("priority") or "").strip().upper() for x in items]
    pr = [p for p in pr if p]
    if len(pr) >= 5:
        top = max(set(pr), key=pr.count)
        if pr.count(top) / len(pr) > 0.8:
            warnings.append(f"{pr.count(top)} of {len(pr)} {label} have priority {top}: a priority shared by almost everything ranks nothing (state the rule that sets it)")


def _questions(data, texts, warnings):
    """An open question whose answer a statement of the sources already gives is not asked (warning): a question names a subject and a statement with a permission/obligation
    verb covers the same subject terms."""
    qs = data.get("openQuestions") or []
    if not isinstance(qs, list) or not texts:
        return
    stmt = [(i, _concepts(t)) for i, t in texts.items() if re.search(r"\b(may|can|must|shall|only|cannot|should|is required|are required)\b", t, re.I)]
    for q in qs:
        if not isinstance(q, dict):
            continue
        qt = str(q.get("question") or "")
        if not re.match(r"\W*(who|which|what|how|when|where|is|are|can|may|does)\b", qt, re.I):
            continue
        cq = _concepts(re.sub(r"\b(who|which|what|how|when|where|counts?|count|as|authori[sz]ed|internal|allowed|permitted)\b", " ", qt, flags=re.I)) - {"role", "roles", "rule", "rules"}
        cq = {w for w in cq if not re.fullmatch(r"[a-z]+-\d+|ac\d+|\d+", w)}
        best = None
        for i, cs in stmt:
            shared = cq & cs
            if len(shared) >= 2 and len(shared) / max(len(cq), 1) >= 0.4 and (best is None or len(shared) > best[1]):
                best = (i, len(shared))
        if best:
            warnings.append(f"open question {q.get('id', '?')} may already be answered by {best[0]} in the supplied sources: check before asking")


NO_PRE = re.compile(r"^\W*(none|n/?a|nil|not applicable|no preconditions?)\b", re.I)


_QUOTED = re.compile(r"\"([^\"\n]{3,200})\"|\u201c([^\u201d\n]{3,200})\u201d|(?<![A-Za-z0-9])'([^'\n]{3,200})'(?![A-Za-z0-9])")


def _quoted_messages(cases, req_texts, failures, warnings, strict):
    """An expected result that quotes a message ("Invalid amount") must take it from the supplied sources: a quoted message no source states is invented. Needs the source
    texts; compared ignoring case, spacing and punctuation. A one-word quote (a button or field label) is not checked."""
    if not req_texts:
        return
    norm = lambda s: " ".join(re.findall(r"[a-z0-9]+", str(s).lower()))
    corpus = " " + " ".join(norm(v) for v in req_texts.values()) + " "
    for c in cases:
        exp = c.get("expected")
        text = "\n".join(str(x) for x in exp) if isinstance(exp, (list, tuple)) else str(exp or "")
        for m in _QUOTED.finditer(text):
            q = norm(next(g for g in m.groups() if g))
            if len(q.split()) >= 2 and f" {q} " not in corpus:
                (failures if strict else warnings).append(f"test case {c.get('id')} expects the message '{q[:80]}', which no supplied source states: an expected message must come from the sources (otherwise raise an open question)")


def json_text(v):
    import json
    try:
        return json.dumps(v, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(v)


def _assumption(x, xid, label, extra, failures, warnings):
    """[ASSUMPTION] marking: an item that says it rests on an assumption must carry the marker in its title; one that rests on an open question should."""
    title = str(x.get("title") or "")
    marked = bool(_ASSUMPTION_MARK.search(title))
    text = " ".join(str(x.get(k) or "") for k in extra)
    if not marked and (x.get("assumption") is True or re.search(r"\bassum(?:ption|ed|es|ing)\b", text, re.I)):
        failures.append(f"{label} {xid} rests on an assumption but its title has no [ASSUMPTION] marker")
    elif not marked and _OPEN_Q.search(text):
        warnings.append(f"{label} {xid} refers to an open question ({_OPEN_Q.search(text).group(0)}) but its title has no [ASSUMPTION] marker")


def check(data, req_ids=None, known_ids=None, req_texts=None, ac_without_id=0, strict=True, min_coverage=100.0, ac_ids=None, stories=None, source_required=True, other_scenarios=None):
    """-> {passed, failures, warnings, coverage, byTechnique, byType, counts}. `req_ids`: the testable requirement set coverage is measured against (None = no requirements side given: reference and coverage checks are skipped and said so).
    `known_ids`: every id a case may cite (defaults to `req_ids`); `req_texts`: id -> statement text; `ac_without_id`: how many acceptance criteria the source carries without their
    business id (a cited AC-nn that cannot be found is then unverifiable, a warning, not a failure).
    strict (the default, and the only mode the CLI uses): the gate FAILS when the coverage matrix is missing, empty or malformed, when no requirements side was supplied (coverage cannot be measured), or when
    coverage = (requirements with a scenario or case + requirements explained by a specific reason) / testable requirements is below `min_coverage` percent (default 100); every uncovered id is listed with its reason.
    Strict also fails a scenario or case that cites no source id, a source acceptance criterion (`ac_ids`) with no row in the coverage matrix and no specific reason in
    `notScenarioed`, and an expected result that quotes a message no supplied source states (`req_texts`): a quoted message is never invented.
    `stories`: the stories of the source with their criteria and requirements (`requirement_set`): covering every criterion of a story covers the story and its requirement.
    `other_scenarios`: scenarios held in another file (the Test Scenario Design output of the run). A case may name one of them. They are only looked up: the file's own rules and coverage do
    not count them. A case without a scenario is allowed (scenarios are optional) as long as it cites a source id.
    strict=False keeps the older advisory behaviour (those conditions are warnings) and exists so unit tests can exercise one rule at a time; it is not reachable from the command line."""
    failures, warnings = [], []
    if not (0 < float(min_coverage) <= 100):
        raise ValueError("min_coverage must be a percentage above 0 and at most 100")
    scenarios = [s for s in (data.get("scenarios") or []) if isinstance(s, dict)]
    cases = [c for c in (data.get("testCases") or []) if isinstance(c, dict)]
    if not scenarios and not cases:
        return {"passed": False, "failures": ["no scenarios and no test cases in the file"], "warnings": [], "coverage": None, "byTechnique": {}, "byType": {}, "counts": {"scenarios": 0, "testCases": 0}}
    _sid = lambda v: "" if v is None else str(v).strip()                                  # an id may be a number: 1 and "1" are the same id
    sc_ids = [_sid(s.get("id")) for s in scenarios]
    tc_ids = [_sid(c.get("id")) for c in cases]
    for label, ids in (("scenario", sc_ids), ("test case", tc_ids)):
        dup = {i for i in ids if i and ids.count(i) > 1}
        if dup:
            failures.append(f"duplicate {label} ids: {sorted(dup)}")
        if any(not i for i in ids):
            failures.append(f"a {label} has no id")
    for s in scenarios:
        sid = s.get("id")
        if not s.get("title"):
            failures.append(f"scenario {sid} has no title")
        if str(s.get("type", "")).lower() not in TYPES:
            failures.append(f"scenario {sid} has type '{s.get('type')}', expected one of {sorted(TYPES)}")
        if not s.get("priority"):
            warnings.append(f"scenario {sid} has no priority")
        _assumption(s, sid, "scenario", ("description", "notes"), failures, warnings)
        if not _refs(s):
            (failures if strict else warnings).append(f"scenario {sid} carries no source id (requirement, acceptance criterion or story): traceability cannot link it")
        if sid and cases and not any(_sid(c.get("scenarioId")) == _sid(sid) for c in cases):      # a scenarios-only file has no cases by design
            warnings.append(f"scenario {sid} has no test case")
    by_tech, by_type = {}, {}
    sc_by_id = {_sid(x.get("id")): x for x in list(other_scenarios or []) + scenarios if isinstance(x, dict) and _sid(x.get("id"))}      # the file's own scenario wins over another file's
    known_early = {str(k).upper() for k in (known_ids if known_ids is not None else (req_ids or ()))} | {str(k).upper() for k in (req_ids or ())}      # a scenario id of the supplied source side
    unlinked = [_sid(c.get("id")) for c in cases if not _sid(c.get("scenarioId"))]
    if not scenarios and sc_by_id and unlinked:                                # scenarios only in the separate scenarios file: one summary line (cases in a file WITH scenarios are named one by one below)
        warnings.append(f"{len(unlinked)} of {len(cases)} test case(s) name no scenario although scenarios exist ({', '.join(unlinked[:6])}{', ...' if len(unlinked) > 6 else ''}): add the scenario id where one applies")
    for c in cases:
        cid = c.get("id")
        for k in ("title", "steps", "expected"):
            v = c.get(k)
            if not (("\n".join(str(x) for x in v) if isinstance(v, (list, tuple)) else str(v or "")).strip()):
                failures.append(f"test case {cid} has no {k}")
        if not str(c.get("preconditions") or "").strip():
            warnings.append(f"test case {cid} has no preconditions")
        if not str(c.get("testData") or "").strip():
            warnings.append(f"test case {cid} has no test data statement")
        sref = _sid(c.get("scenarioId"))
        if sref:                                                                  # a cited scenario must exist: in this file, in the scenarios file, or among the ids of the supplied source side
            if sref not in sc_by_id and sref.upper() not in known_early:
                failures.append(f"test case {cid} points at scenario '{c.get('scenarioId')}' which does not exist in "
                                + ("this file or the scenarios file" if other_scenarios is not None else "this file (no separate scenarios file was given)")
                                + ("" if sc_by_id else " (no scenarios were supplied: cite only a supplied scenario, or leave scenarioId empty and cite the requirement or acceptance criterion)"))
        elif scenarios:                                                           # scenarios are optional (test-case-generation SKILL.md); the case's own source id links it
            warnings.append(f"test case {cid} is linked to no scenario")
        tech = str(c.get("technique") or "").strip()
        by_tech[tech or "(none)"] = by_tech.get(tech or "(none)", 0) + 1
        if not tech:
            warnings.append(f"test case {cid} names no technique")
        elif _technique_key(tech) not in _TECH_KEYS and _technique_key(tech).replace(" ", "") not in _TECH_KEYS:
            failures.append(f"test case {cid} uses technique '{tech}', which is not recognised")
        t = str(c.get("scenarioType") or "").lower()
        by_type[t or "(none)"] = by_type.get(t or "(none)", 0) + 1
        exp = str(c.get("expected") or "").strip()
        if exp and (VAGUE_EXPECTED.match(exp) or len(exp) < 8):
            warnings.append(f"test case {cid} has a vague expected result: '{exp}'")
        elif exp and vague_clauses(exp):
            warnings.append(f"test case {cid} has an expected result with a clause that names no observable outcome: '{vague_clauses(exp)[0][:80]}'")
        steps_raw = c.get("steps")
        steps_txt = "\n".join(str(x) for x in steps_raw) if isinstance(steps_raw, (list, tuple)) else str(steps_raw or "")
        if steps_txt.strip() and not isinstance(steps_raw, (list, tuple)) and not re.search(r"(^|\n)\s*\d+[.)]", steps_txt):          # a list of steps is ordered by position
            warnings.append(f"test case {cid} steps are not numbered")
        td = c.get("testData")
        td_txt = _norm_text(td) if not isinstance(td, (dict, list)) else "structured"
        if td_txt and td_txt != "structured" and _DESCRIBED_DATA.match(td_txt) and not _DATASET_ID.search(td_txt) and len(td_txt.split()) <= 12:
            failures.append(f"test case {cid} test data is a description ('{str(td).strip()[:50]}'), not concrete values or a dataset id (name the values the source states, or a dataset id from test data)")
        _assumption(c, cid, "test case", ("expected", "preconditions"), failures, warnings)
        if not _refs(c):
            (failures if strict else warnings).append(f"test case {cid} carries no source id (requirement, acceptance criterion or story): traceability cannot link it")
        pre_terms = _concepts(c.get("preconditions") or "") - _PRE_BOILER
        if pre_terms and not NO_PRE.match(str(c.get("preconditions") or "")):
            reach = _concepts(steps_txt + " " + (td_txt if td_txt != "structured" else json_text(td)))
            if not (pre_terms & reach):
                warnings.append(f"test case {cid} precondition '{str(c.get('preconditions')).strip()[:60]}' is set up by neither its steps nor its test data: it may not be reachable")
        sc = sc_by_id.get(_sid(c.get("scenarioId")))
        if sc is not None and sc.get("acId") and c.get("acId") and str(sc["acId"]).strip().upper() != str(c["acId"]).strip().upper():
            failures.append(f"test case {cid} is for {c['acId']} but its scenario {sc.get('id')} is for {sc['acId']}: a case and its scenario must be for the same acceptance criterion")
    # near-duplicate cases
    toks = [(c.get("id"), _tok(f"{c.get('title', '')} {c.get('steps', '')} {c.get('expected', '')}")) for c in cases]
    for i in range(len(toks)):
        for j in range(i + 1, len(toks)):
            if _jaccard(toks[i][1], toks[j][1]) >= 0.9:
                warnings.append(f"test cases {toks[i][0]} and {toks[j][0]} are near-duplicates")
    groups = {}
    for c in cases:
        k = (str(c.get("acId") or "").strip().upper(), _norm_text(c.get("testData")), _norm_text(c.get("expected")))
        if k[0] and k[2]:
            groups.setdefault(k, []).append(str(c.get("id")))
    for (ac, _d, _e), ids in groups.items():
        if len(ids) > 1:
            warnings.append(f"test cases {', '.join(ids[:4])} have the same acceptance criterion {ac}, the same data and the same expected result: duplicates")
    if scenarios and not cases:
        _scenario_rules(data, scenarios, failures, warnings, strict)
    _skew(scenarios, "scenarios", warnings)
    _skew(cases, "test cases", warnings)
    if len(scenarios) >= 5 and cases:
        ct = {_norm_text(c.get("title")) for c in cases}
        same = sum(1 for x in scenarios if _norm_text(x.get("title")) in ct)
        if same / len(scenarios) > 0.9:
            warnings.append(f"{same} of {len(scenarios)} scenario titles equal a test case title: the two levels add nothing (a scenario is the intent; its cases vary data, role or state)")
    for x in scenarios + cases:                                                     # a literal secret in a case is copied into every report and suite: it must be an environment reference
        for fld in ("title", "preconditions", "steps", "testData", "data", "expected"):
            v = x.get(fld)
            keys = find_secrets(v if isinstance(v, str) else json_text(v)) if v else []
            if keys:
                failures.append(f"{x.get('id')} holds a literal secret in {fld} ({', '.join(sorted(set(k.lower() for k in keys)))}): use an environment reference such as <env:PASSWORD>, never the value")
    _matrix(data, cases, scenarios, req_texts or {}, failures, warnings, strict)
    _quoted_messages(cases, req_texts or {}, failures, warnings, strict)
    _questions(data, req_texts or {}, warnings)
    known = {str(k).upper() for k in (known_ids if known_ids is not None else (req_ids or ()))} | {str(k).upper() for k in (req_ids or ())}
    coverage = None
    if req_ids is not None:
        cited, per_req, unknown_features, unverifiable = set(), {}, set(), set()
        for x in scenarios + cases:
            for r in _refs(x, with_feature=False):
                r_up = r.upper()
                parent = re.sub(r"[-_.]?AC[-_.]?\d+$", "", r_up)              # an acceptance-criterion id ("US-01-AC2") is a child of its story: it cites the story
                if r_up not in known and parent != r_up and parent in known:
                    r_up = parent
                if r_up in req_ids:
                    cited.add(r_up)
                    per_req.setdefault(r_up, []).append(x)
                elif r_up not in known and ac_without_id and re.fullmatch(r"AC[-_ ]?\d+", r_up):
                    unverifiable.add(r_up)
                elif r_up not in known:
                    failures.append(f"{x.get('id')} cites '{r}', which is not a requirement, criterion or story of the supplied source")
            fid = str(x.get("featureId") or "").strip().upper()
            if fid and fid in req_ids:                                          # legacy files cite the requirement in featureId
                cited.add(fid)
                per_req.setdefault(fid, []).append(x)
            elif fid and fid not in known and fid not in unknown_features and not re.match(r"^(?:F|FEAT|FEATURE)[-_]?[A-Z0-9]*$", fid):
                unknown_features.add(fid)
                failures.append(f"{x.get('id')} cites '{x.get('featureId')}', which is not a requirement, criterion or story of the supplied source")
            elif fid and fid not in known and fid not in unknown_features:
                unknown_features.add(fid)
                warnings.append(f"{x.get('id')} has featureId '{x.get('featureId')}', which is not a feature or requirement id of the supplied source (a feature id must come from the source, never a made-up bucket)")
        by_scenario = {}
        for c in cases:
            if _sid(c.get("scenarioId")):
                by_scenario.setdefault(_sid(c.get("scenarioId")), []).append(c)
        for r, xs in list(per_req.items()):
            for x in list(xs):
                if any(x is sc for sc in scenarios):                              # the cases of a scenario that cites the requirement count for the requirement
                    xs.extend(c for c in by_scenario.get(_sid(x.get("id")), []) if not any(c is y for y in xs))
        for r, xs in per_req.items():
            kinds = {str(x.get("type") or x.get("scenarioType") or "").lower() for x in xs}
            has_neg = bool(kinds & {"negative", "boundary", "edge"}) or any(NEGATIVE_WORDS.search(str(x.get("title", "")) + " " + str(x.get("expected", ""))) for x in xs)
            if not has_neg:
                warnings.append(f"{r} has only positive scenarios and cases: no negative or boundary condition")
        if unverifiable:
            warnings.append(f"{', '.join(sorted(unverifiable)[:12])} could not be verified: the source carries {ac_without_id} acceptance criteria without their business id (AC-nn)")
        explained = {}
        for e in (data.get("notScenarioed") or []):                              # a requirement that gets no scenario must say why, specifically
            i, why = (str(e.get("id") or ""), e.get("reason")) if isinstance(e, dict) else (str(e).split(":", 1)[0], str(e).split(":", 1)[1] if ":" in str(e) else "")
            if i.strip():
                explained[i.strip().upper()] = why
        for i, why in explained.items():
            if i in req_ids and not _specific_reason(why):
                warnings.append(f"{i} is listed as not scenarioed with a reason that says nothing specific: '{str(why or '').strip()[:60]}'")
        settled = cited | {i for i, why in explained.items() if _specific_reason(why)}
        implied = _implied(stories or [], req_ids, cited, settled) - cited
        cited |= implied
        ok_expl = {r for r in (req_ids - cited) if r in explained and _specific_reason(explained[r])}
        uncovered = sorted(req_ids - cited - ok_expl)
        numerator = len(cited) + len(ok_expl)
        percent = round(100.0 * numerator / len(req_ids), 1) if req_ids else None
        coverage = {"requirementsWithScenario": len(cited), "requirements": len(req_ids), "coveredThroughCriteria": len(implied), "explainedNotScenarioed": len(ok_expl), "uncovered": uncovered,
                    "uncoveredDetail": [{"id": u, "reason": "no scenario or test case cites it and no specific reason was given in notScenarioed"
                                                              + (f" (the reason given, '{str(explained[u] or '').strip()[:60]}', says nothing specific)" if u in explained else "")} for u in uncovered],
                    "numerator": numerator, "denominator": len(req_ids), "percent": percent, "threshold": float(min_coverage),
                    "note": "traceability of a scenario to a requirement, not a test result; denominator = testable requirements and acceptance criteria (background, scope, guidance and UI-element rows are not counted)"}
        if strict and not req_ids:
            failures.append("coverage cannot be measured: the requirements source holds no testable requirement or acceptance criterion (denominator 0)")
        elif strict and percent < float(min_coverage):
            failures.append(f"coverage {numerator}/{len(req_ids)} = {percent}% is below the required {float(min_coverage):g}%: no scenario or test case (and no specific reason) for "
                            + ", ".join(f"{d['id']}" for d in coverage["uncoveredDetail"]))
        elif uncovered:
            warnings.append(f"{len(uncovered)} of {len(req_ids)} requirement(s) have no scenario or test case and no stated reason ({', '.join(uncovered)}); coverage {percent}% meets the required {float(min_coverage):g}%")
        if strict and ac_ids and isinstance(data.get("coverage"), list) and data["coverage"]:      # every acceptance criterion of the source has its row, not only the ones cases cite
            rows = {str(c.get("acId") or "").strip().upper() for c in data["coverage"] if isinstance(c, dict)}
            no_row = sorted(x for x in {str(a).upper() for a in ac_ids} if x not in rows and x not in ok_expl)
            if no_row:
                failures.append(f"coverage matrix has no row for {', '.join(no_row[:12])}{' ...' if len(no_row) > 12 else ''}: every acceptance criterion of the supplied source needs its cells (or a specific reason in notScenarioed)")
        if strict and isinstance(data.get("coverage"), list):                      # a matrix cell must be about something the source holds
            for ac in sorted({str(c.get("acId") or "").strip() for c in data["coverage"] if isinstance(c, dict)} - {""}):
                up = ac.upper()
                if up not in known and re.sub(r"[-_.]?AC[-_.]?\d+$", "", up) not in known:
                    failures.append(f"coverage matrix row {ac} is not a requirement, criterion or story of the supplied source")
    elif strict and not source_required:
        pass
    elif strict:
        failures.append("coverage cannot be verified: no requirements source was supplied (pass --spec with the Discovery, Specification Analysis or User Story output), so the denominator is unknown")
    else:
        warnings.append("no requirements source was supplied: references and coverage were not checked")
    return {"passed": not failures, "strict": bool(strict), "failures": failures, "warnings": warnings, "coverage": coverage, "byTechnique": by_tech, "byType": by_type,
            "counts": {"scenarios": len(scenarios), "testCases": len(cases)}}
