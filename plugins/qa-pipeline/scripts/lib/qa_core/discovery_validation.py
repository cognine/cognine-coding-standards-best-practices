"""Validation gates for the Requirements Discovery output. They run after every layer, are stored as `validation` and never stop the output: a failed gate is reported, with what failed, so a
reader knows what not to trust. A gate checks structure and evidence, never a particular document's content. Never raises."""
import re

from . import discovery_questions as dq
from . import featuremap, refcheck, reqrelations, sourcecoverage

_CQ = re.compile(r"CQ-\d+")
_HISTORICAL = re.compile(r"(?i)(?:previous|earlier|prior|old|historical|last run)")


def _gate(gates, name, failures, note=""):
    gates.append({"gate": name, "status": "Passed" if not failures else "Failed", "failures": failures[:25], "failureCount": len(failures), "note": note})


def _canonical_problems(result):
    canon = [c for c in result.get("canonicalRequirements") or [] if isinstance(c, dict)]
    ids = [c.get("canonicalId") for c in canon]
    out = [f"{i} is the canonical id of more than one requirement" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for r in result.get("requirements") or []:
        if isinstance(r, dict) and r.get("id") and str(r["id"]) not in (result.get("referenceIndex") or {}):
            out.append(f'requirement {r["id"]} is not in the canonical register')
    n, bad = refcheck._discovery(result)
    return out + [f'{b["where"]} -> {b["ref"]} does not resolve' for b in bad]


def run(result):
    gates = []
    try:
        reqs = [r for r in result.get("requirements") or [] if isinstance(r, dict)]
        qs = (result.get("clarification") or {}).get("openQuestions") or []
        ids = [r.get("id") for r in reqs]
        _gate(gates, "Requirement ids are unique", [f"{i} appears {ids.count(i)} times" for i in sorted({i for i in ids if ids.count(i) > 1})])
        _gate(gates, "Every requirement has source evidence", [f"{r.get('id')} has no source reference" for r in reqs if not r.get("sources")])
        funct = [r for r in reqs if r.get("primaryClass") not in ("Non-Functional", "Infrastructure and Deployment", "Dependency / Constraint")]
        _gate(gates, "Every functional requirement has a feature or an explicit unassigned reason",
              [f"{r.get('id')} has neither a feature nor a reason" for r in funct if not (r.get("featureIds") or r.get("featureId")) and not (r.get("featureAssignment") or {}).get("reason")])
        _gate(gates, "Feature counts match the canonical requirement-feature relationships", featuremap.check(result))
        _gate(gates, "Requirement relationships point at existing requirements", reqrelations.check(result))
        _gate(gates, "Every meaningful source behaviour is represented, related or explained (source-to-output coverage)", sourcecoverage.check(result),
              "; ".join(f"{k}: {v}" for k, v in ((result.get("sourceCoverage") or {}).get("summary") or {}).items()))
        _gate(gates, "The canonical requirement register is consistent and every reference of the output resolves", _canonical_problems(result))
        known = dq.known_ids(result)
        bad_q = []
        for q in qs:
            q["validation"] = {"ok": True, "problems": []}
            problems = dq.check_question(q, known)
            if problems:
                q["validation"] = {"ok": False, "problems": problems}
                bad_q.append(f"{q.get('id')}: " + "; ".join(problems))
        _gate(gates, "Every open question has source context, evidence, a feature association, related ids that resolve and a decision to make", bad_q)
        current = {q.get("id") for q in qs}
        stale = []
        for q in qs:
            for m in _CQ.findall(" ".join(str(q.get(k) or "") for k in ("question", "whyNeeded", "decisionNeeded"))):
                if m not in current and not _HISTORICAL.search(str(q.get("question") or "")):
                    stale.append(f"{q.get('id')} refers to {m}, which is not in this run's register")
        for f in result.get("features") or []:
            stale += [f"{f.get('id')} lists {i}, which is not in this run's register" for i in f.get("questionIds") or [] if i not in current]
        for r in reqs:
            stale += [f"{r.get('id')} lists {i}, which is not in this run's register" for i in r.get("relatedQuestionIds") or [] if i not in current]
        _gate(gates, "No stale question ids", stale)
        gaps = [q for q in qs if q.get("gapKind") == "id-gap"]
        cited = [f"{q.get('id')} asks about a missing id that no statement cites" for q in gaps if not dq._cited(result, q.get("missingIds") or dq._missing_ids(q))]
        _gate(gates, "A missing source id is not read as a missing requirement unless a statement cites it", cited,
              f"{len((result.get('sourceAnomalies') or []))} id gap(s) recorded as source anomalies")
        cells = (result.get("roleMatrix") or {}).get("cells") or []
        # A Prohibited cell needs evidence that denies: a sentence ("cannot", "only X may", "never") or a role-by-action table whose cell for the role says No / Not allowed.
        # (17 Dec 2026: the evidence reader writes polarity "Prohibited"; the gate compared it with lower-case words only and failed every access-matrix "No".)
        _deny_text = re.compile(r"(?i)\b(?:cannot|can ?not|can't|must not|may not|shall not|never|only|not allowed|not permitted|prohibited|denied|no)\b")
        bad_cell = [f"{c.get('role')}/{c.get('action')} is Prohibited without a sentence that says so" for c in cells
                    if c.get("state") == "Prohibited" and not any(str(e.get("polarity") or "").lower() in ("deny", "prohibit", "prohibited", "negative", "only") and _deny_text.search(str(e.get("text") or ""))
                                                                    or _deny_text.search(str(e.get("text") or "")) and re.search(r"(?i)\b(?:cannot|only|never|must not|may not|shall not)\b", str(e.get("text") or ""))
                                                                    for e in c.get("evidence") or [])]
        bad_cell += [f"{c.get('role')}/{c.get('action')} is {c.get('state')} but cites no evidence" for c in cells if c.get("state") in ("Allowed", "Conditional", "Prohibited") and not c.get("evidence")]
        _gate(gates, "No permission is inferred without evidence (absence is Not specified, never Prohibited)", bad_cell)
        overview = result.get("featureOverview") or {}
        bad_ov = []
        purpose = overview.get("applicationPurpose") or {}
        if purpose.get("basis") in ("explicit", "derived") and not purpose.get("evidence"):
            bad_ov.append("Application purpose is stated without source evidence")
        _gate(gates, "Application purpose is evidenced or marked Not specified", bad_ov)
    except Exception as e:                                    # noqa: BLE001
        gates.append({"gate": "Validation ran", "status": "Failed", "failures": [f"{type(e).__name__}: {e}"], "failureCount": 1, "note": ""})
    failed = [g for g in gates if g["status"] == "Failed"]
    result["validation"] = {"passed": not failed, "gates": gates, "failedGates": [g["gate"] for g in failed],
                            "reading": "A failed gate does not stop the output; it lists what a reader should not rely on until it is fixed."}
    return result["validation"]
