"""Test Case Generation, step 3 of 3: normalise the drafted cases into the canonical ISTQB-style test case file and validate them against the plan.

The draft (written by the model from the plan, SKILL.md) is a JSON object:
  {"testCases": [{"conditionIds": ["REQ-09"], "title": "Verify ...", "preconditions": "...", "testData": "...", "priority": "...", "technique": "Negative",
                  "scenarioId": "...", "automationCandidate": "Yes|No|Partial", "steps": [{"step": "...", "expected": "..."}, ...]}],
   "notApplicable": [{"conditionId": "REQ-01", "technique": "*" | "Boundary", "reason": "..."}],
   "openQuestions": [...]}

What the build does (all deterministic, all tested):
  * ids: <MODULE>-TC-001 ... per module, in the draft's order (the module prefix comes from the module name);
  * source references: copied from the PLAN for every condition the case cites (the document's own ids in `requirementIds`, generated ids apart in
    `generatedRequirementIds`, the section and row in `sourceRef`), never taken from the draft's wording;
  * steps: one object per step {step, expected, data}; a step's expected result stays with its step (ISTQB layout); the case's `expected` is the last stated result.
What makes the file FAIL (nothing is written; every failure is listed):
  * a case citing no condition, or a condition the plan does not hold; a case with no step, a step with no action, no expected result at all;
  * a precondition that only says the build / environment / application is available (that is a given when a build is handed over for testing);
  * placeholder wording a tester cannot execute ("as described in the scenario", "relevant page", "TBD", "[OPEN", a list literal "['...']");
  * test data that is only a description ("valid data") with no value or dataset id;
  * a condition with neither a case nor a not-applicable reason, or a technique the condition's wording calls for with neither a case nor a reason;
  * two cases with the same steps and expected results;
  * quoted text no input states (the shared input-fidelity rule).
Warnings (written into the file, shown in the report): a title not phrased as "Verify ...", a step without its own expected result, a proposed behaviour under test."""
import datetime
import json
import re

from . import casesteps

ENV_ONLY = re.compile(r"^\s*(?:the\s+)?(?:application|app|system|build|environment|test environment|pipeline|service|server|backend|frontend|ui|database|tool)s?\b[^.]*"
                      r"\b(?:is|are|can be)\s+(?:available|running|deployed|accessible|up|reachable|installed|configured|run)\b[^.]*\.?\s*$", re.I)
PLACEHOLDER = re.compile(r"described in the scenario|as specified by (?:the )?scenario|relevant (?:page|screen|api|module)|\bTBD\b|\bTODO\b|\[OPEN|\[\s*'|lorem ipsum|<placeholder>", re.I)
DESCRIBED_DATA = re.compile(r"^\s*(?:valid|invalid|some|any|appropriate|suitable|relevant|required|test|sample|dummy)\s+(?:data|values?|input|details|record|user|account)s?\.?\s*$", re.I)
DATASET_ID = re.compile(r"\b[A-Z]{1,6}-\d{2,}\b")
TECH_KEYS = {"positive": "Positive", "negative": "Negative", "boundary": "Boundary", "equivalence": "Equivalence", "stateworkflow": "StateWorkflow",
             "rolespermissions": "RolesPermissions", "fieldvalidation": "FieldValidation", "errorhandling": "ErrorHandling", "datacombinations": "DataCombinations",
             "uiaccessibility": "UiAccessibility", "security": "Security", "nonfunctional": "NonFunctional", "edgecase": "EdgeCase"}


def _tech(t):
    return TECH_KEYS.get(re.sub(r"[^a-z]", "", str(t or "").lower()), str(t or "").strip())


def _prefix(module):
    words = re.findall(r"[A-Za-z]+", str(module or ""))
    return (words[0] if words else "TC").upper()[:10]


def _text(v):
    return casesteps._text(v)


def build(plan, draft, sources=None):
    """-> (result dict, failures list). result is the canonical file content (with `validation`); write it only when failures is empty."""
    conds = {c["conditionId"]: c for c in plan.get("conditions") or []}
    failures, warnings = [], []
    raw = [c for c in (draft.get("testCases") or []) if isinstance(c, dict)]
    if not raw:
        failures.append("the draft holds no test case")
    out, counters, prefixes = [], {}, {}
    for n, c in enumerate(raw, 1):
        label = f"draft case {n} ('{_text(c.get('title'))[:60]}')"
        cids = [str(x) for x in (c.get("conditionIds") or ([c["conditionId"]] if c.get("conditionId") else []))]
        unknown = [x for x in cids if x not in conds]
        if not cids:
            failures.append(f"{label} cites no condition of the plan")
        if unknown:
            failures.append(f"{label} cites {', '.join(unknown)}, which the plan does not hold")
        known = [conds[x] for x in cids if x in conds]
        module = re.sub(r"^\s*(?:step\s+)?\d+(?:\.\d+)*[.:)]?\s+", "", _text(c.get("module")) or (known[0]["module"] if known else ""), flags=re.I).strip() or "General"
        pre = _text(c.get("preconditions") or c.get("prerequisite"))
        if pre and ENV_ONLY.match(pre):
            failures.append(f"{label}: the precondition only says the environment is available ('{pre[:80]}'); state the data or state this test needs, or leave it empty")
        steps = casesteps.step_rows(c)
        if not steps:
            failures.append(f"{label} has no step")
        if any(not s["action"] for s in steps):
            failures.append(f"{label} has a step with no action")
        if steps and not any(s["expected"] for s in steps):
            failures.append(f"{label} has no expected result")
        elif any(not s["expected"] for s in steps):
            warnings.append(f"{label}: {sum(1 for s in steps if not s['expected'])} step(s) have no expected result of their own")
        data = _text(c.get("testData"))
        if data and DESCRIBED_DATA.match(data) and not DATASET_ID.search(data):
            failures.append(f"{label}: test data '{data}' is a description; give the values or a dataset id")
        texts = [_text(c.get("title")), pre, data] + [s["action"] for s in steps] + [s["expected"] for s in steps]
        bad = [t for t in texts if t and PLACEHOLDER.search(t)]
        if bad:
            failures.append(f"{label} has wording a tester cannot execute: '{bad[0][:90]}'")
        title = _text(c.get("title"))
        if not title:
            failures.append(f"{label} has no title")
        elif not re.match(r"^verify\b", title, re.I):
            warnings.append(f"{label}: the title is not phrased as 'Verify ...'")
        if any(k["proposed"] for k in known):
            warnings.append(f"{label} tests behaviour the source marks as proposed ({', '.join(k['conditionId'] for k in known if k['proposed'])})")
        pfx = prefixes.setdefault(module, _prefix(module))
        counters[pfx] = counters.get(pfx, 0) + 1
        req_ids = list(dict.fromkeys(x for k in known for x in (k.get("requirementIds") or [])))
        gen_ids = list(dict.fromkeys(k["sourceId"] for k in known if k["idOrigin"] == "generated" and k["sourceId"]))
        refs = list(dict.fromkeys(" ".join(x for x in (k["file"] + ",", str(k["ref"].get("section") or ""), f"row {k['ref']['row']}" if k["ref"].get("row") else "") if x).rstrip(",")
                                  for k in known))
        case = {"id": f"{pfx}-TC-{counters[pfx]:03d}", "module": module, "title": title, "conditionIds": cids,
                "requirementIds": req_ids, "generatedRequirementIds": gen_ids, "sourceRef": "; ".join(refs),
                "technique": _tech(c.get("technique")) or "Positive", "priority": _text(c.get("priority")) or "Not specified",
                "preconditions": pre, "testData": data, "steps": [{"step": s["action"], "expected": s["expected"], **({"data": s["data"]} if s["data"] else {})} for s in steps],
                "expected": next((s["expected"] for s in reversed(steps) if s["expected"]), ""), "automationCandidate": _text(c.get("automationCandidate")) or "Not assessed"}
        for k in ("scenarioId", "storyId", "acId"):
            v = c.get(k) or next((x.get(k) for x in known if x.get(k)), None)
            if v:
                case[k] = v
        case["scenarioType"] = {"Negative": "negative", "FieldValidation": "negative", "ErrorHandling": "negative", "Security": "negative",
                                "Boundary": "boundary", "EdgeCase": "edge"}.get(case["technique"], "functional")     # the guardrail's scenario types
        out.append(case)
    sig = {}
    for case in out:
        key = (json.dumps(case["steps"], sort_keys=True).lower(), case["testData"].lower())
        if key in sig:
            failures.append(f"{case['id']} repeats {sig[key]} (same steps, data and expected results)")
        sig.setdefault(key, case["id"])
    na = [x for x in (draft.get("notApplicable") or []) if isinstance(x, dict)]
    for x in na:
        if len(str(x.get("reason") or "").split()) < 4:
            failures.append(f"not-applicable entry for {x.get('conditionId')} / {x.get('technique') or '*'} needs a specific reason")
        if str(x.get("conditionId")) not in conds:
            failures.append(f"not-applicable entry names {x.get('conditionId')}, which the plan does not hold")
    whole_na = {str(x.get("conditionId")) for x in na if str(x.get("technique") or "*") in ("*", "")}
    tech_na = {(str(x.get("conditionId")), _tech(x.get("technique"))) for x in na if str(x.get("technique") or "*") not in ("*", "")}
    covered = {}
    for case in out:
        for cid in case["conditionIds"]:
            covered.setdefault(cid, set()).add(case["technique"])
    matrix = []
    for cid, k in conds.items():
        if cid in whole_na:
            for t in k["techniques"]:
                matrix.append({"acId": cid, "technique": t, "status": "na", "reason": next(str(x.get("reason")) for x in na if str(x.get("conditionId")) == cid)})
            continue
        if cid not in covered:
            failures.append(f"condition {cid} ({k['text'][:70]}) has no test case and no not-applicable reason")
            continue
        for t in k["techniques"]:
            if t in covered[cid]:
                matrix.append({"acId": cid, "technique": t, "status": "covered", "tcIds": [c["id"] for c in out if cid in c["conditionIds"] and c["technique"] == t]})
            elif (cid, t) in tech_na:
                matrix.append({"acId": cid, "technique": t, "status": "na",
                               "reason": next(str(x.get("reason")) for x in na if str(x.get("conditionId")) == cid and _tech(x.get("technique")) == t)})
            else:
                failures.append(f"condition {cid}: its wording calls for a {t} case; write one or give a not-applicable reason")
    if sources:
        from . import fidelity
        fid = fidelity.check_doc({"testCases": out}, sources)
        for d in fid["deviations"]:
            (failures if d["blocking"] else warnings).append(f"{d['where']}: {d['kind']} '{d['value'][:80]}' is not stated in the inputs")
    validation = {"passed": not failures, "failures": failures, "warnings": warnings, "checkedOn": datetime.datetime.now().isoformat(timespec="seconds"),
                  "coverage": {"numerator": sum(1 for cid in conds if cid in covered), "explained": len(whole_na & set(conds)), "denominator": len(conds),
                               "rule": "conditions of the plan with at least one test case, over all conditions of the plan; conditions set aside with a reason are counted apart"}}
    result = {"status": "DRAFT / NOT APPROVED", "skill": "test-case-generation", "generatedOn": datetime.datetime.now().isoformat(timespec="seconds"),
              "format": "istqb-steps", "planInputs": plan.get("inputs") or [], "testCases": out, "coverage": matrix,      # acId = the plan's condition id (the guardrail's matrix shape)
              "openQuestions": list(plan.get("openQuestions") or []) + [q for q in (draft.get("openQuestions") or []) if isinstance(q, dict)],
              "validation": validation, "summary": {"testCases": len(out), "modules": len(prefixes), "conditions": len(conds), "covered": validation["coverage"]["numerator"],
                                                     "explained": validation["coverage"]["explained"]}}
    return result, failures
