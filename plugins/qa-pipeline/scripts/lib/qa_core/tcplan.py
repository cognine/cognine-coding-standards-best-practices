"""Test Case Generation, step 1 of 3: the test-condition plan (deterministic, no model).

ONE condition per testable behaviour of the supplied sources, taken from the most specific source given:
  scenarios (Test Scenario Design)  ->  acceptance criteria of stories (User Story Generation)  ->  requirements of a Discovery or Specification Analysis output
  ->  a raw document or file, read by the shared Discovery engine (so a document with no requirement ids still yields conditions, each with its section and row).

Each condition keeps: the source's own id when the source has one (`sourceId`), otherwise the stable id the Discovery engine gives the statement, marked
`idOrigin: generated` (never presented as an id of the document); the source reference (file, section, row); the module it belongs to; the original wording;
whether the wording states an observable outcome; whether the source marks it as proposed rather than current; and the test techniques its wording calls for
(positive always; negative, boundary, equivalence, state/workflow and roles only when the wording supports them). Nothing is invented: a condition with no
stated outcome gets an open question instead of an expected result.

Step 2 is the model writing the cases for the plan (SKILL.md). Step 3 is `tcbuild`: normalise, validate against this plan, write the file only when it passes."""
import datetime
import json
import os
import re

TESTABLE_CATEGORIES = {"Functional Requirement", "Business Rule", "Non-Functional Requirement", "Acceptance Criterion", "Proposed Decision", "User Story"}
TECH_RULES = [
    ("Negative", re.compile(r"\b(only|cannot|can ?not|must not|never|not allowed|reject|rejected|invalid|unless|required|mandatory|without|blocked|denied|prevent|excluded?)\b", re.I)),
    ("Boundary", re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|characters?|digits?|attempts?|seconds?|minutes?|hours?|days?|kb|mb|gb|items?|rows?)\b|[<>]=?\s*\d|\b(?:at least|at most|maximum|minimum|max|min|up to|no more than|exceed\w*|limit\w*|or earlier|or later|before|after)\b", re.I)),
    ("Equivalence", re.compile(r"\b(?:one of|any of|either|e\.g\.|such as|types?|categories|statuses|values?)\b|(?:\w+,\s*){2,}\w+\s*(?:,\s*)?(?:or|and)\s+\w+", re.I)),
    ("StateWorkflow", re.compile(r"\b(status|state|moves? to|changes? (?:to|from)|transition\w*|becomes?|stage|workflow|->|→|then)\b", re.I)),
    ("RolesPermissions", re.compile(r"\b(role|permission|authori[sz]\w*|access|admin\w*|only the \w+|as an? \w+)\b", re.I)),
]
OUTCOME = re.compile(r"\b(is|are|becomes?|shows?|displays?|returns?|sets?|moves?|changes?|counts?|gives?|marks?|applies|remain\w*|stays?|appears?|opens?|sends?|"
                     r"saves?|creates?|rejects?|blocks?|disables?|enables?|ignores?|excluded?|included?|required|must|shall|will|should|cannot|can)\b", re.I)
PROPOSED = re.compile(r"\b(proposed|proposal|to be confirmed|tbc|pending approval)\b", re.I)


def _load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            d = json.load(h)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def techniques(text):
    out = ["Positive"]
    for name, rx in TECH_RULES:
        if rx.search(str(text or "")):
            out.append(name)
    return out


def _cond(source_id, id_origin, text, ref, module, kind, file_, extra=None):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    c = {"sourceId": str(source_id or ""), "idOrigin": id_origin, "text": t, "ref": ref or {}, "module": module or "", "kind": kind, "file": os.path.basename(file_),
         "outcomeStated": bool(OUTCOME.search(t)), "proposed": bool(PROPOSED.search(t) or kind == "Proposed Decision"), "techniques": techniques(t)}
    if extra:
        c.update(extra)
    return c


def _from_scenarios(d, path):
    out = []
    for s in d.get("scenarios") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        text = " ".join(str(s.get(k) or "") for k in ("title", "description", "expected") if s.get(k))
        out.append(_cond(s["id"], "source", text, {"featureId": s.get("featureId"), "acId": s.get("acId")}, s.get("module") or s.get("featureId") or "", "Scenario", path,
                         {"scenarioId": s["id"], "requirementIds": [x for x in [s.get("acId"), s.get("storyId"), *(s.get("requirementIds") or [])] if x]}))
    return out


def _from_stories(d, path):
    out = []
    for s in d.get("stories") or []:
        if not isinstance(s, dict):
            continue
        items = s.get("acceptanceCriteriaItems") or []
        for i in items:
            if isinstance(i, dict) and str(i.get("text") or "").strip() and "[MISSING" not in str(i.get("text")):
                out.append(_cond(i.get("id") or s.get("id"), "source" if i.get("id") else "generated", i["text"], {"story": s.get("id"), "section": (s.get("requirementTrace") or [{}])[0].get("section") if s.get("requirementTrace") else ""},
                                 s.get("epic") or "", "Acceptance Criterion", path, {"storyId": s.get("id"), "requirementIds": list(s.get("sourceRequirementIds") or s.get("requirementIds") or [])}))
    return out


def _from_discovery(d, path):
    feats = {f.get("id"): f.get("name") for f in d.get("features") or [] if isinstance(f, dict)}
    canon = {}
    for c in d.get("canonicalRequirements") or []:
        if isinstance(c, dict) and c.get("statementId"):
            canon[c["statementId"]] = c
    out = []
    for e in d.get("inventory") or []:
        if not isinstance(e, dict) or e.get("category") not in TESTABLE_CATEGORIES:
            continue
        c = canon.get(e.get("id")) or {}
        sid = e.get("bizId") or c.get("canonicalId") or e.get("id")
        origin = "source" if (c.get("idOrigin") == "source" or (e.get("idOrigin") == "source")) else "generated"
        ref = e.get("ref") if isinstance(e.get("ref"), dict) else {}
        module = next((feats.get(f) for f in (c.get("featureIds") or []) if feats.get(f) and f != "F-GEN"), "") or ref.get("section") or ""   # the catch-all feature is no module
        out.append(_cond(sid, origin, e.get("originalText") or e.get("rawText"), {k: ref.get(k) for k in ("section", "row", "page", "sheet") if ref.get(k) not in (None, "")},
                         module, e.get("category"), path, {"requirementIds": [sid] if origin == "source" else []}))
    return out


def _from_spec(d, path):
    out = []
    for e in (d.get("specification") or {}).get("requirements") or []:
        if isinstance(e, dict) and e.get("testable") is not False and str(e.get("text") or "").strip():
            sid = e.get("bizId") or e.get("canonicalId") or e.get("id")
            out.append(_cond(sid, "source" if e.get("bizId") else "generated", e["text"], {"section": e.get("section") or ""}, e.get("featureName") or e.get("featureId") or "",
                             e.get("type") or "Requirement", path, {"requirementIds": [sid] if e.get("bizId") else []}))
    return out


def _from_raw(path):
    from . import records, reqs, resolver
    recs = records.records(resolver.resolve_file(path))
    d = reqs.discover(recs)
    return _from_discovery(d, path)


def plan(paths):
    """-> the plan dict. Raises ValueError when no input yields a testable condition (the caller reports it; nothing is written)."""
    by_level = {"scenario": [], "story": [], "requirement": []}
    used, unreadable = [], []
    for p in paths:
        if not os.path.isfile(p):
            unreadable.append({"file": os.path.basename(p), "reason": "not found"})
            continue
        d = _load_json(p) if p.lower().endswith(".json") else None
        if d is not None and d.get("scenarios"):
            by_level["scenario"] += _from_scenarios(d, p)
        elif d is not None and d.get("stories"):
            by_level["story"] += _from_stories(d, p)
        elif d is not None and d.get("inventory"):
            by_level["requirement"] += _from_discovery(d, p)
        elif d is not None and isinstance(d.get("specification"), dict):
            by_level["requirement"] += _from_spec(d, p)
        else:
            try:
                by_level["requirement"] += _from_raw(p)
            except Exception as e:                                       # noqa: BLE001 - said, never a silent drop
                unreadable.append({"file": os.path.basename(p), "reason": f"{type(e).__name__}: {e}"})
                continue
        used.append(os.path.basename(p))
    level = next((k for k in ("scenario", "story", "requirement") if by_level[k]), None)
    if not level:
        raise ValueError("no testable condition was found in the supplied inputs" + (f" (unreadable: {', '.join(u['file'] for u in unreadable)})" if unreadable else ""))
    conds, seen = [], set()
    for c in by_level[level]:
        key = (c["sourceId"], c["text"].lower())
        if key in seen:                                                     # the same statement given twice (two copies of one file) is one condition
            continue
        seen.add(key)
        conds.append(c)
    ids = {}
    for i, c in enumerate(conds, 1):                                        # the plan's own key: the source id, made unique when two statements share one
        base = c["sourceId"] or f"COND-{i:03d}"
        n = ids.get(base, 0) + 1
        ids[base] = n
        c["conditionId"] = base if n == 1 else f"{base}#{n}"
    questions = [{"id": f"TQ-{i:02d}", "conditionId": c["conditionId"], "question": f"What observable result should a tester check for: \"{c['text'][:300]}\"?",
                  "kind": "client-clarification", "askWho": "Product Owner", "status": "OPEN", "priority": "Medium",
                  "source": f"{c['file']}, {c['ref'].get('section') or c['ref'].get('story') or c['sourceId']}"}
                 for i, c in enumerate([c for c in conds if not c["outcomeStated"]], 1)]
    return {"kind": "test-condition-plan", "generatedOn": datetime.datetime.now().isoformat(timespec="seconds"), "level": level, "inputs": used, "inputPaths": [os.path.abspath(p) for p in paths if os.path.isfile(p)], "unreadable": unreadable,
            "conditions": conds, "openQuestions": questions,
            "summary": {"conditions": len(conds), "withoutStatedOutcome": len(questions), "proposed": sum(1 for c in conds if c["proposed"]),
                        "generatedIds": sum(1 for c in conds if c["idOrigin"] == "generated")},
            "note": "Write one or more test cases per condition (one per behaviour and technique it calls for), or record a not-applicable reason per condition and technique. "
                    "Conditions marked proposed describe behaviour the source puts forward for approval: test them only as the person decides."}
