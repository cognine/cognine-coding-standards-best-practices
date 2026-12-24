"""Test Failure Analysis: the proposals file (`proposals_<time>.json`).

Claude drafts the proposals (fixes for automation defects, updates and retirements of tests after a specification change); this module checks them and
`qa_core.py proposals` writes them as ONE new timestamped file. Nothing here applies a proposal: every proposal is written DRAFT / NOT APPROVED, and one that claims
to be approved already is refused, because approval is the person's decision on the exact proposal (test-failure-analysis SKILL.md, sections 3 and 4).
"""

KINDS = {
    "automation-fix": "a change to the automation (page object, component, fixture, data or wait) for an automation defect",
    "test-update": "an update of a test case or automated test after a changed acceptance criterion",
    "test-retirement": "the retirement of a test case or automated test after a removed acceptance criterion (the id is kept, never reused)",
}
DRAFT = "DRAFT / NOT APPROVED"
_TEXT = ("id", "kind", "sourceArtifact", "issue", "change")


def _text(v):
    return v.strip() if isinstance(v, str) else ""


def _items(v):
    return [x for x in v if (isinstance(x, str) and x.strip()) or isinstance(x, dict)] if isinstance(v, list) else []


def build(data, sources=None):
    """-> (document, problems). `data`: {"proposals": [...], "openQuestions": [...] (optional)}. A document is returned only when there is no problem."""
    problems = []
    if not isinstance(data, dict) or not isinstance(data.get("proposals"), list) or not data["proposals"]:
        return None, ["the input holds no `proposals` list (write at least one proposal, or write no proposals file)"]
    seen, out = set(), []
    for n, p in enumerate(data["proposals"], 1):
        if not isinstance(p, dict):
            problems.append(f"proposal {n} is not an object")
            continue
        pid = _text(p.get("id")) or f"#{n}"
        missing = [k for k in _TEXT if not _text(p.get(k))]
        if missing:
            problems.append(f"proposal {pid} has no {', '.join(missing)}")
        if _text(p.get("id")):
            if pid in seen:
                problems.append(f"proposal id {pid} is used twice")
            seen.add(pid)
        kind = _text(p.get("kind"))
        if kind and kind not in KINDS:
            problems.append(f"proposal {pid} has kind '{kind}'; expected one of {sorted(KINDS)}")
        if not _items(p.get("evidence")):
            problems.append(f"proposal {pid} has no evidence (a non-empty list: result, trace, screenshot or the changed criterion)")
        if kind == "test-retirement" and not _items(p.get("tcIds")):
            problems.append(f"proposal {pid} retires a test but names no test case id (tcIds)")
        if p.get("approved") is True or "APPROVED" == _text(p.get("status")).upper() or p.get("approvedBy") or p.get("approvedOn"):
            problems.append(f"proposal {pid} claims an approval: a proposal is written as a draft, and only the person's Approve decision on that exact proposal approves it")
        out.append({**p, "status": DRAFT, "approved": False})
    if problems:
        return None, problems
    counts = {k: sum(1 for p in out if p["kind"] == k) for k in KINDS}
    doc = {"artifact": "proposals", "status": DRAFT, "applied": False, "proposals": out, "counts": {**counts, "total": len(out)},
           "derivedFrom": sources or {}, "openQuestions": data.get("openQuestions") if isinstance(data.get("openQuestions"), list) else []}
    return doc, []
