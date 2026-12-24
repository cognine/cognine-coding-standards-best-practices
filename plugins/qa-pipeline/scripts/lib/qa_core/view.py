"""Outline, Slice and View: bounded, section-based retrieval over a normalized artifact.

These three operations run in Python over the artifact every skill and E2E already use (the cache holds it, so no source is re-read), and print
only what is asked for. Nothing here sends anything to a model; it decides what should be sent.

  outline   what sections exist (page, sheet, slide, frame, issue, work item, endpoint ...), with unit counts and approximate size
  slice     chosen sections or ranges, bounded, with their original source references and a `next` marker when it stopped
  view      what one skill needs, within a character budget: every CRITICAL unit, then preferred kinds, then the rest in document order

Rules that matter
  * The budget is in CHARACTERS because that is the only thing this code can enforce exactly. Tokens are only an ESTIMATE (characters / 4) and are
    always labelled so; `tokenCount` stays null because the plugin cannot see the model's own count.
  * Critical content is never dropped. If the critical units alone do not fit the budget the answer is BUDGET_INSUFFICIENT: no content, the size
    that would be needed, and an index of where the critical units are. Nothing is silently truncated, and every response lists what it left out
    (`omitted`) with the command that fetches it.
  * What is critical is decided mainly from STRUCTURE, not keywords: units an adapter typed as acceptance criteria/dependencies/API operations,
    rows of structured tables, records the project's own classifier (records.py) types as requirements, platform fields that carry the story
    itself, and text under a requirements-like heading. Keyword patterns only ADD recall. If nothing in an input can be classified the response
    says so (`unclassified`) instead of pretending.
"""
import json
import math
import re

from . import contract, model, records as _records

BASIS = "approx-chars/4"
DEFAULT_SLICE_CHARS = 12000
CRITICAL_KINDS = {"acceptance-criterion", "requirement", "dependency", "constraint", "api-operation"}
CORE_FIELDS = {"summary", "description", "acceptanceCriteria", "reproSteps"}          # Jira / Azure DevOps fields that ARE the story
ROW_NOT_CRITICAL = {"ui-design", "architecture"}
REQ_RECORD_TYPES = {"requirement", "user-story", "acceptance-criterion", "specification", "api-operation"}
SECTION_RX = re.compile(r"requirement|acceptance|criteria|constraint|depend|business rule|assumption|non[- ]functional|validation|error|limit", re.I)
STRICT_RX = re.compile(r"\b(shall|must|must not|shall not|required|mandatory|cannot|not allowed|at least|at most|no more than|maximum|minimum)\b", re.I)
ID_RX = re.compile(r"\b(?:REQ|FR|NFR|BR|US|AC|UC|SR)[-_ ]?\d+\b")
DATA_KINDS = {"api-operation", "element", "connection", "component", "screen", "navigation", "attachment", "file"}
LIST_MARK = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")


def estimate(chars):
    return {"chars": chars, "approxTokens": math.ceil(chars / 4), "basis": BASIS}


# ------------------------------------------------------------------------------------------------------------ units
def unit_view(u, index, label=None):
    """The compact form returned to the caller. Rows return their header->value mapping (it is the same content as the joined text plus the column
    names); other kinds return their text, plus `data` for kinds whose content lives there."""
    out = {"u": index, "ref": u.get("ref", {}), "kind": u["kind"]}
    data = u.get("data") or {}
    if u["kind"] == "row" and data:
        out["data"] = {k: v for k, v in data.items() if str(v).strip()}
    else:
        out["text"] = u["text"]
        if data and u["kind"] in DATA_KINDS:
            out["data"] = data
    if label:
        out["input"] = label
    return out


def size_of(uv):
    return len(json.dumps(uv, ensure_ascii=False, separators=(",", ":")))


def section_key(ref):
    """Which section a unit belongs to, from its source reference (the same references the adapters and platforms already record)."""
    ref = ref or {}
    parts = []
    if "driveItem" in ref:
        parts.append(f"file {ref['driveItem']}")
    for k, label in (("issue", "issue"), ("workItem", "work item")):
        if k in ref:
            parts.append(f"{label} {ref[k]}")
            if "attachment" in ref:
                parts.append(f"attachment {ref['attachment']}")
            return " / ".join(parts)
    if "frame" in ref or "screen" in ref:
        if ref.get("page"):
            parts.append(f"page {ref['page']}")
        parts.append(f"frame {ref.get('frame') or ref.get('screen')}")
    elif "pageId" in ref:
        parts.append(f"page {ref['page']}")
        if ref.get("section"):
            parts.append(f"section {ref['section']}")
    elif "sheet" in ref:
        parts.append(f"sheet {ref['sheet']}")
    elif "slide" in ref:
        parts.append(f"slide {ref['slide']}")
    elif "page" in ref:
        parts.append(f"page {ref['page']}")
    elif "method" in ref and "path" in ref:
        parts.append(f"{ref['method']} {ref['path']}")
    elif "section" in ref:
        parts.append(f"section {ref['section']}")
    elif "jsonPath" in ref:
        parts.append("json " + ".".join(str(ref["jsonPath"]).split(".")[:3]))
    elif "xmlPath" in ref:
        parts.append("xml " + "/".join(str(ref["xmlPath"]).split("/")[:4]))
    elif "line" in ref:
        start = ((int(ref["line"]) - 1) // 50) * 50 + 1
        parts.append(f"lines {start}-{start + 49}")
    elif "element" in ref:
        parts.append("page elements")
    elif "image" in ref:
        parts.append(f"image {ref['image']}")
    if not parts:
        parts.append("(no reference)")
    return " / ".join(parts)


def sections(art):
    """Ordered {key: {idx, chars, kinds, title}} for the artifact's units."""
    out = {}
    for i, u in enumerate(art["units"]):
        key = section_key(u.get("ref"))
        s = out.setdefault(key, {"idx": [], "chars": 0, "kinds": {}, "title": ""})
        s["idx"].append(i)
        s["chars"] += size_of(unit_view(u, i))
        s["kinds"][u["kind"]] = s["kinds"].get(u["kind"], 0) + 1
        if not s["title"] and u["text"]:
            s["title"] = u["text"][:60]
    return out


# --------------------------------------------------------------------------------------------------------- criticality
def critical_indices(art):
    """Indices of the units that must never be dropped (see the module notes: structure first, keyword patterns only add)."""
    units = art["units"]
    crit = set()
    typed = set()
    try:
        for r in _records.records(art):
            if r["type"] in REQ_RECORD_TYPES and r.get("text"):
                typed.add((json.dumps(r["ref"], sort_keys=True, default=str), LIST_MARK.sub("", r["text"]).strip()[:80]))
    except Exception:  # noqa: BLE001 - classification is best effort; the structural rules below still apply
        pass
    for i, u in enumerate(units):
        ref, kind, text = u.get("ref") or {}, u["kind"], u["text"] or ""
        if kind in CRITICAL_KINDS:
            crit.add(i)
        elif kind == "row" and art.get("artifactType") not in ROW_NOT_CRITICAL:
            crit.add(i)
        elif ref.get("field") in CORE_FIELDS and kind in ("text", "heading"):
            crit.add(i)
        elif (json.dumps(ref, sort_keys=True, default=str), LIST_MARK.sub("", text).strip()[:80]) in typed:
            crit.add(i)
        elif kind in ("text", "heading", "value") and (SECTION_RX.search(str(ref.get("section", ""))) or STRICT_RX.search(text) or ID_RX.search(text)):
            crit.add(i)
    return crit


# --------------------------------------------------------------------------------------------------------------- outline
def outline(art, label=None):
    secs = sections(art)
    total = sum(s["chars"] for s in secs.values())
    return {"input": label or art["name"], "name": art["name"], "artifactType": art.get("artifactType"), "units": len(art["units"]), "estimate": estimate(total), "tokenCount": None,
            "retrieval": model.retrieval_of(art), "cache": art["meta"].get("cache"), "limitations": art["status"]["limitations"],
            "sections": [{"key": k, "units": len(s["idx"]), "chars": s["chars"], "title": s["title"][:40]} for k, s in secs.items()]}


# ---------------------------------------------------------------------------------------------------------------- slice
def slice_units(art, label=None, section=None, start=0, end=None, max_chars=DEFAULT_SLICE_CHARS, critical_only=False):
    """critical_only keeps just the critical units of the selection (offsets then count within that filtered selection): the efficient way to read all
    requirements of a large input page by page when `view` says BUDGET_INSUFFICIENT."""
    secs = sections(art)
    if section:
        want = section.strip().lower()
        keys = [k for k in secs if k.lower() == want or k.lower().startswith(want + " / ")]
        if not keys:
            return {"status": "NOT_FOUND", "input": label or art["name"], "section": section, "available": list(secs)[:30], "units": [], "truncated": False, "next": None}
        idx = [i for k in keys for i in secs[k]["idx"]]
    else:
        keys, idx = list(secs), list(range(len(art["units"])))
    if critical_only:
        crit = critical_indices(art)
        idx = [i for i in idx if i in crit]
    idx = sorted(idx)[start:end]
    out, used = [], 0
    for pos, i in enumerate(idx):
        uv = unit_view(art["units"][i], i)
        n = size_of(uv)
        if used + n > max_chars:
            if not out:                              # one unit alone is larger than the whole budget
                return {"status": "BUDGET_INSUFFICIENT", "input": label or art["name"], "section": section, "budget": max_chars, "requiredChars": n,
                        "units": [], "truncated": True, "next": {"section": section, "from": start + pos}, "estimate": estimate(0), "tokenCount": None}
            return {"status": "OK", "input": label or art["name"], "section": section, "units": out, "truncated": True, "next": {"section": section, "from": start + pos},
                    "total": len(idx) + start, "estimate": estimate(used), "tokenCount": None}
        out.append(uv)
        used += n
    return {"status": "OK", "input": label or art["name"], "section": section, "units": out, "truncated": False, "next": None, "total": len(idx) + start,
            "estimate": estimate(used), "tokenCount": None}


# ----------------------------------------------------------------------------------------------------------------- view
def view(items, skill, budget=None, specs=None):
    """items: [(label, artifact)]. specs is accepted for compatibility and no longer used (the slice command is one template, `sliceCommand`)."""
    prof = contract.view_profile(skill)
    budget = int(budget or prof["budgetChars"])
    prefer = prof.get("prefer", [])
    pool = []                                     # (order, label, art, index, uv, size, critical)
    classified = False
    for n, (label, art) in enumerate(items):
        crit = critical_indices(art)
        classified = classified or bool(crit)
        for i, u in enumerate(art["units"]):
            uv = unit_view(u, i, label)
            pool.append({"o": (n, i), "label": label, "art": art, "i": i, "uv": uv, "size": size_of(uv), "crit": i in crit, "kind": u["kind"], "key": section_key(u.get("ref")), "n": n})
    crit_units = [p for p in pool if p["crit"]]
    crit_chars = sum(p["size"] for p in crit_units)
    base = {"skill": contract.canonical(skill), "budget": budget, "budgetUnit": "characters", "tokenCount": None, "inputs": [lb for lb, _ in items],
                        "omittedFields": {"s": "section", "n": "units", "c": "characters", "i": "input (only when several inputs)"},
            "sliceCommand": "qa_core.py slice <input> --section \"<s>\"   (fetches one omitted or critical section, bounded)"}

    many = len(items) > 1

    def grouped(units):
        g = {}
        for p in units:
            e = g.setdefault((p["label"], p["key"]), {"s": p["key"], "n": 0, "c": 0, **({"i": p["label"]} if many else {})})
            e["n"] += 1
            e["c"] += p["size"]
        return list(g.values())             # short entries only (see `omittedFields`): a long list must cost far less than the content it stands for
    if crit_chars > budget:
        return {**base, "status": "BUDGET_INSUFFICIENT", "complete": False, "requiredChars": crit_chars, "estimate": estimate(0),
                "critical": {"count": len(crit_units), "chars": crit_chars, "approxTokens": math.ceil(crit_chars / 4)}, "criticalIndex": grouped(crit_units),
                "included": [], "omittedAll": True,
                "note": f"the critical content alone needs {crit_chars} characters; raise --budget to at least that, or read the critical units page by page with `qa_core.py slice <input> --critical --max N` (add --section to narrow it). Nothing was truncated."}
    chosen = {id(p) for p in crit_units}
    used = crit_chars

    def tier(p):
        if p["kind"] in prefer:
            return prefer.index(p["kind"])
        return len(prefer) + (0 if p["kind"] == "heading" else 1)
    for p in sorted((p for p in pool if not p["crit"]), key=lambda p: (tier(p), p["o"])):
        if used + p["size"] <= budget:
            chosen.add(id(p))
            used += p["size"]
    included = [p for p in pool if id(p) in chosen]
    omitted = [p for p in pool if id(p) not in chosen]
    inc = []
    for p in included:
        uv = dict(p["uv"])
        if p["crit"]:
            uv["critical"] = True
        inc.append(uv)
    res = {**base, "status": "OK", "complete": not omitted, "criticalIncluded": len(crit_units), "criticalTotal": len(crit_units), "usedChars": used,
           "estimate": estimate(used), "included": inc, "omitted": grouped(omitted)}
    if not classified and pool:
        res["unclassified"] = True
        res["note"] = "no unit in these inputs could be identified as a requirement, criterion or dependency, so nothing is claimed to be critical: the content below was chosen by kind and order only. Use the outline and slice to read what matters."
    return res
