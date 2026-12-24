"""Reference integrity across the skills of a run.

Every requirement, question, feature and story reference in a skill's output must resolve to a real record. Requirements are resolved against the canonical register of the run's Requirements
Discovery output (`canonical`): an id the register does not know is reported, never guessed at, renumbered or silently dropped. It runs for every skill when it completes (`state.Workflow.complete`),
stores its result with the skill and is review only: a dangling reference is a finding, not a reason to fail the skill.

What is checked, per kind of output:
  discovery   question -> requirements / features / questions; feature -> requirements and questions; requirement -> features; the register's own aliases -> canonical records
  analysis    every specification entry and finding -> a canonical requirement
  stories     every story -> canonical requirements; every question -> its stories, requirements and features; a story's questionIds -> real questions
  others      any field that names requirements (requirementId, forRequirement, requirement, requirements ...) -> a canonical requirement
Result: {skill, file, checked, unresolved[{where, ref}], status}. With no register to check against, only the output's own internal links are checked, and it says so. Never raises."""
import json
import os
import re

_ID = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+(?:\.\d+)?$")
_KEYS = ("requirementId", "requirementIds", "forRequirement", "forRequirements", "requirement", "requirements", "relatedRequirementIds", "reqIds")


def _json(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            d = json.load(h)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _as_list(v):
    return [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, (str, int)) and str(x)]


def _discovery(d):
    bad, n = [], 0
    qs = (d.get("clarification") or {}).get("openQuestions") or []
    qids = {q.get("id") for q in qs if isinstance(q, dict)}
    index = d.get("referenceIndex") or {}
    canon = {c.get("canonicalId") for c in d.get("canonicalRequirements") or [] if isinstance(c, dict)}
    fids = {f.get("id") for f in d.get("features") or [] if isinstance(f, dict)}
    for alias, cid in index.items():
        n += 1
        if cid not in canon:
            bad.append({"where": f"referenceIndex[{alias}]", "ref": cid})
    for q in qs:
        if not isinstance(q, dict):
            continue
        for key, pool in (("relatedRequirementIds", None), ("relatedFeatureIds", fids), ("affectedFeatureIds", fids)):
            for ref in _as_list(q.get(key)):
                n += 1
                if (pool is not None and ref not in pool) or (pool is None and index and str(ref) not in index):
                    bad.append({"where": f'{q.get("id")}.{key}', "ref": ref})
    for f in d.get("features") or []:
        for ref in _as_list(f.get("questionIds")):
            n += 1
            if ref not in qids:
                bad.append({"where": f'{f.get("id")}.questionIds', "ref": ref})
    for r in d.get("requirements") or []:
        for ref in _as_list(r.get("featureIds")):
            n += 1
            if ref not in fids:
                bad.append({"where": f'{r.get("id")}.featureIds', "ref": ref})
    return n, bad


def _analysis(d, index):
    bad, n = [], 0
    spec = ((d.get("specification") or {}).get("requirements")) or []
    uids = {s.get("uid") for s in spec}
    for s in spec:
        if s.get("canonicalId"):
            n += 1
            if index and s["canonicalId"] not in set(index.values()):
                bad.append({"where": f'specification[{s.get("id")}].canonicalId', "ref": s["canonicalId"]})
    for it in ((d.get("analysis") or {}).get("issues")) or []:
        if it.get("requirementId"):
            n += 1
            if index and it["requirementId"] not in set(index.values()):
                bad.append({"where": f'issue[{it.get("id")}].requirementId', "ref": it["requirementId"]})
        if it.get("uid"):
            n += 1
            if it["uid"] not in uids:
                bad.append({"where": f'issue[{it.get("id")}].uid', "ref": it["uid"]})
    return n, bad


def _stories(d, index):
    bad, n = [], 0
    canon = set(index.values()) if index else set()
    sids = {s.get("id") for s in d.get("stories") or [] if isinstance(s, dict)}
    qs = [q for q in d.get("openQuestions") or [] if isinstance(q, dict)]
    qids = {q.get("id") for q in qs}
    for s in d.get("stories") or []:
        if not isinstance(s, dict):
            continue
        for ref in _as_list(s.get("requirementIds")):
            n += 1
            if canon and ref not in canon:
                bad.append({"where": f'{s.get("id")}.requirementIds', "ref": ref})
        for ref in _as_list(s.get("unresolvedRequirementRefs")):
            n += 1
            bad.append({"where": f'{s.get("id")}.forRequirements', "ref": ref})
        for ref in _as_list(s.get("questionIds")):
            n += 1
            if ref not in qids:
                bad.append({"where": f'{s.get("id")}.questionIds', "ref": ref})
    for q in qs:
        for ref in _as_list(q.get("aboutIds")):
            n += 1
            if ref not in sids:
                bad.append({"where": f'{q.get("id")}.aboutIds', "ref": ref})
        for ref in _as_list(q.get("relatedRequirementIds")):
            n += 1
            if canon and ref not in canon:
                bad.append({"where": f'{q.get("id")}.relatedRequirementIds', "ref": ref})
    return n, bad


def _generic(d, index):
    bad, n = [], 0
    if not index:
        return n, bad
    known = set(index) | set(index.values())

    def walk(o, path):
        nonlocal n
        if isinstance(o, dict):
            for k, v in o.items():
                if k in _KEYS:
                    for ref in _as_list(v):
                        if _ID.match(str(ref)):
                            n += 1
                            if str(ref) not in known:
                                bad.append({"where": f"{path}.{k}", "ref": ref})
                else:
                    walk(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o[:500]):
                walk(v, f"{path}[{i}]")
    walk(d, "$")
    return n, bad


def check_file(skill, path, register):
    """The reference check of one output file. `register` is the Discovery output (dict) the run holds, or None."""
    d = _json(path)
    index = (register or {}).get("referenceIndex") or {}
    if skill == "requirements-discovery":
        n, bad = _discovery(d)
        index = d.get("referenceIndex") or index
    elif skill == "requirements-analysis":
        n, bad = _analysis(d, index)
    elif skill == "user-story-finalization":
        n, bad = _stories(d, index)
    else:
        n, bad = _generic(d, index)
    note = "" if (index or skill == "requirements-discovery") else "No Requirements Discovery register in this run: only the output's own links were checked."
    return {"skill": skill, "file": os.path.basename(path), "checked": n, "unresolved": bad[:50], "unresolvedCount": len(bad), "status": "all references resolve" if not bad else f"{len(bad)} reference(s) do not resolve",
            "note": note}


def run(skill, paths, discovery_path=None):
    register = _json(discovery_path) if discovery_path and os.path.isfile(discovery_path) else None
    out = []
    for p in paths:
        if os.path.isfile(p) and p.lower().endswith(".json") and not os.path.basename(p).lower().startswith(("review_",)):
            try:
                out.append(check_file(skill, p, register))
            except Exception as e:                                    # noqa: BLE001
                out.append({"skill": skill, "file": os.path.basename(p), "checked": 0, "unresolved": [], "unresolvedCount": 0, "status": "not checked", "note": f"{type(e).__name__}: {e}"})
    return out


def sentence(results):
    bits = []
    for r in results:
        bits.append(f'{r["file"]}: ' + ("references not checked" if r["status"] == "not checked" else f'{r["checked"]} reference(s) checked, {r["unresolvedCount"]} unresolved'))
    return "reference check: " + "; ".join(bits) if bits else ""
