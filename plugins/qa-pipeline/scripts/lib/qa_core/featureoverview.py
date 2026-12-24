"""The feature overview: what the sources say about the application, kept in separate parts so one is never filled from another.
  applicationPurpose   what the application is for (never taken from a role's description)
  businessObjectives   the problem and the outcomes the business expects
  scope                what is in and out of scope
  actorsAndRoles      the roles the sources name (with how each was found)
  roleResponsibilities what each role does, in the sources' own words
  featuresAndSubfeatures  each feature with the sub-sections its steps and requirements come from
A part the sources do not state is `Not specified` (basis `unknown`), never inferred. Never raises."""
import re

NOT_SPECIFIED = "Not specified in the supplied sources."
_AS_A = re.compile(r"(?i)^as an?\s+(?P<role>[A-Za-z][A-Za-z /&+-]{1,40}?)\s*[,:]")
_META = re.compile(r"(?i)(?:comment|business rules|glossary|summary|overview|legend|revision|appendix|status flow)")
_STEP = re.compile(r"(?i)^\s*(?:step|stage|phase|section|part)\s*\d+\s*[—–:.\-]*\s*")


def _part(items):
    items = [i for i in items if isinstance(i, dict) and i.get("text")]
    if not items:
        return {"basis": "unknown", "text": NOT_SPECIFIED, "evidence": []}
    return {"basis": "explicit", "text": " ".join(str(i["text"]).strip() for i in items[:3]), "evidence": [{"text": i["text"], "ref": i.get("ref")} for i in items[:6]]}


def _norm(t):
    return " ".join(_STEP.sub("", str(t or "")).lower().split())


_COMMENT = re.compile(r"^\s*\[(?:document\s+)?comment\s+by\s+(?P<who>[^,\]]+?),\s*(?P<when>[^\]]*?)(?:,\s*on\s+\"(?P<anchor>[^\"]*)\")?\]\s*(?P<text>.*)$", re.I | re.S)


def review_comments(result):
    """Comments reviewers left on the source documents (who, when, the text they are anchored to, what they say). They are kept as evidence and are never counted as requirements; a comment that
    asks for a change is flagged `asksForChange` so a person decides what to do with it."""
    from .records import states_obligation
    out = []
    cov = {}
    for u in (result.get("sourceCoverage") or {}).get("units") or []:                # the coverage disposition of the comment's sentences
        cov.setdefault(u.get("entryId"), []).append(u)
    for e in result.get("inventory") or []:
        t = " ".join(str(e.get("originalText") or "").split())
        m = _COMMENT.match(t)
        if m:
            body = m.group("text").strip()
            units = [u for u in cov.get(e.get("id"), []) if u.get("disposition")]
            out.append({"id": e.get("id"), "author": m.group("who").strip(), "when": m.group("when").strip(), "anchor": (m.group("anchor") or "").strip() or None, "text": body,
                        "asksForChange": bool(states_obligation(body)), "source": e.get("source"), "ref": e.get("ref"),
                        **({"coverage": {"disposition": units[0]["disposition"] if len({u["disposition"] for u in units}) == 1 else "mixed",
                                         "reason": next((u["reason"] for u in units if u.get("reason")), "")}} if units else {})})
    result["reviewComments"] = out


def build(result):
    review_comments(result)
    dp = result.get("documentPurpose") or {}
    feats = [f for f in result.get("features") or [] if isinstance(f, dict)]
    roles = []
    for a in result.get("actors") or []:
        if isinstance(a, dict) and a.get("name"):
            roles.append({"name": a["name"], "basis": a.get("basis") or "explicit", "sources": a.get("sources") or []})
    for u in dp.get("intendedUsers") or []:
        if u.get("role") and not any(_norm(u["role"]) == _norm(r["name"]) for r in roles):
            roles.append({"name": u["role"], "basis": u.get("basis", "explicit"), "sources": [(u.get("ref") or {}).get("source")] if u.get("ref") else []})
    resp = []
    for x in dp.get("roleDescriptions") or []:
        m = _AS_A.match(str(x.get("text") or "").strip())
        resp.append({"role": " ".join(m.group("role").split()) if m else None, "text": x.get("text"), "ref": x.get("ref"), "basis": "explicit"})
    objectives = (dp.get("problem") or []) + (dp.get("expectedOutcome") or []) + (dp.get("whyBuilt") or [])
    subs = []
    for f in feats:
        wheres, seen = [], {_norm(f.get("name"))}
        for st in f.get("steps") or []:
            w = (st.get("ref") or {}).get("where") if isinstance(st, dict) else None
            if w and _norm(w) not in seen and not _META.search(w):
                seen.add(_norm(w))
                wheres.append(w)
        subs.append({"featureId": f["id"], "name": f.get("name"), "subfeatures": wheres, "requirementCount": f.get("requirementCount"), "actors": f.get("actors") or []})
    result["featureOverview"] = {
        "applicationPurpose": _part(dp.get("whatIsBuilt") or []),
        "businessObjectives": _part(objectives),
        "scope": {"inScope": dp.get("inScope") or [], "outOfScope": dp.get("outOfScope") or [], "basis": "explicit" if (dp.get("inScope") or dp.get("outOfScope")) else "unknown",
                  "text": "" if (dp.get("inScope") or dp.get("outOfScope")) else NOT_SPECIFIED},
        "actorsAndRoles": roles,
        "roleResponsibilities": resp,
        "featuresAndSubfeatures": subs,
        "note": "Each part is quoted from the sources. Role descriptions are role responsibilities and never the application purpose; a part the sources do not state is Not specified."}
