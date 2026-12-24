"""Canonical feature-to-requirement relationships.

One list, `featureRequirementLinks`, is the single source of truth for which requirement belongs to which feature. Every count (a feature's `requirementCount`, a requirement's `featureIds`, the
summary) is derived from it, so they cannot disagree. A link is made only from evidence in the sources, and its `basis` says which:
  requirement grouping   the requirement was grouped under the feature when the model was built
  section ownership      the requirement sits in the section (heading) that the feature's own steps come from
  cited identifier       the requirement carries an identifier (e.g. BR-17) that the feature's name carries
  named in statement     the requirement's wording contains the feature's name (every distinctive word of a name of two or more words)
A requirement may belong to several features (a cross-feature rule); one that no evidence ties to a feature is left unassigned with the reason written down, never forced. Nothing here reads a
particular document's vocabulary: only headings, identifiers and the feature names the sources themselves gave. Never raises."""
import re

_STOP = {"the", "a", "an", "of", "to", "for", "and", "or", "in", "on", "by", "with", "your", "you", "is", "are", "be", "as", "at", "from", "optional", "step", "all", "any", "new"}
_ID = re.compile(r"\b[A-Z]{2,}-\d+\b")
_STEP_PREFIX = re.compile(r"(?i)^\s*(?:step|stage|phase|section|part)\s*\d+\s*[—–:.\-]*\s*")
_GENERAL = "general"


def _norm(text):
    t = _STEP_PREFIX.sub("", str(text or ""))
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", t.lower()).split())


def _stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _tokens(text):
    return [_stem(w) for w in _norm(text).split() if w not in _STOP and len(w) > 2]


def _req_wheres(r):
    return {_norm(s.get("where")) for s in (r.get("sources") or []) if isinstance(s, dict) and s.get("where")}


def _feature_wheres(f):
    out = {_norm(f.get("name"))}
    for s in f.get("steps") or []:
        ref = s.get("ref") if isinstance(s, dict) else None
        if isinstance(ref, dict) and ref.get("where"):
            out.add(_norm(ref["where"]))
    return {w for w in out if w}


def _is_general(f):
    return f.get("id") == "F-GEN" or _norm(f.get("name")).startswith(_GENERAL)


def build(result):
    feats = [f for f in result.get("features") or [] if isinstance(f, dict)]
    reqs = [r for r in result.get("requirements") or [] if isinstance(r, dict)]
    if not feats or not reqs:
        return
    links, seen = [], set()

    feat_basis = {str(e.get("id")): e.get("featureBasis") for e in result.get("inventory") or []}

    def link(r, f, basis, primary):
        key = (r["id"], f["id"])
        if key in seen:
            return
        seen.add(key)
        weak = basis == "requirement grouping" and feat_basis.get(str(r.get("entryId"))) in ("wording", "none", None) and r.get("entryId") is not None
        links.append({"requirementId": r["id"], "featureId": f["id"], "basis": basis, "primary": primary, "strength": "weak" if weak else ("medium" if basis == "named in statement" else "strong")})

    by_id = {f["id"]: f for f in feats}
    specific = [f for f in feats if not _is_general(f)]
    wheres = {f["id"]: _feature_wheres(f) for f in specific}
    owners_of = {}
    for fid_, ws in wheres.items():
        for w in ws:
            owners_of[w] = owners_of.get(w, 0) + 1
    wheres = {fid_: {w for w in ws if owners_of[w] == 1} for fid_, ws in wheres.items()}       # a heading shared by several features (a document title) owns nothing
    f_ids = {f["id"]: set(_ID.findall(str(f.get("name") or "").upper())) for f in specific}
    f_tok = {f["id"]: set(_tokens(f.get("name"))) for f in specific}
    for r in reqs:
        fid = r.get("featureId")
        if fid in by_id:
            link(r, by_id[fid], "requirement grouping", True)
        rw = _req_wheres(r)
        text = " ".join([str(r.get("statement") or ""), str(r.get("originalText") or ""), str(r.get("id") or "")])
        words = set(_tokens(text))
        cited = set(_ID.findall(text.upper()))
        for f in specific:
            if r.get("featureId") == f["id"]:
                continue
            if rw & wheres[f["id"]]:
                link(r, f, "section ownership", fid not in by_id)
            elif f_ids[f["id"]] & cited:
                link(r, f, "cited identifier", False)
            elif len(f_tok[f["id"]]) >= 2 and len(f_tok[f["id"]] & words) >= len(f_tok[f["id"]]):
                link(r, f, "named in statement", False)
    {l["requirementId"] for l in links}
    for r in reqs:
        ids = sorted({l["featureId"] for l in links if l["requirementId"] == r["id"]}, key=lambda x: [f["id"] for f in feats].index(x))
        primary = next((l["featureId"] for l in links if l["requirementId"] == r["id"] and l["primary"]), ids[0] if ids else None)
        r["featureIds"] = ids
        r["strongFeatureIds"] = [i for i in ids if any(l["requirementId"] == r["id"] and l["featureId"] == i and l["strength"] == "strong" for l in links)]
        r["featureId"] = primary
        if ids:
            r["featureAssignment"] = {"state": "assigned", "bases": sorted({l["basis"] for l in links if l["requirementId"] == r["id"]}),
                                      "reason": "Linked by source evidence (" + ", ".join(sorted({l["basis"] for l in links if l["requirementId"] == r["id"]})) + ")."}
        else:
            where = next(iter(sorted(_req_wheres(r))), "")
            r["featureAssignment"] = {"state": "unassigned", "bases": [], "reason": "No feature's section, identifier or name ties to this requirement" + (f" (it sits under \"{where}\")" if where else "")
                                      + "; it is not forced into a feature."}
    counts = {}
    for l in links:
        counts.setdefault(l["featureId"], []).append(l["requirementId"])
    for f in feats:
        ids = counts.get(f["id"], [])
        f["requirementIds"] = list(dict.fromkeys(ids))
        f["requirementCount"] = len(f["requirementIds"])
        if f["requirementCount"] == 0:
            n = len(f.get("steps") or [])
            f["zeroRequirementReason"] = (f"The sources describe this feature in {n} step(s) but no requirement statement was extracted from them or tied to it." if n
                                          else "No requirement statement was extracted from the sources for this feature.")
        else:
            f.pop("zeroRequirementReason", None)
    result["featureRequirementLinks"] = links
    unassigned = [r["id"] for r in reqs if not r.get("featureIds")]
    result.setdefault("clarification", {}).setdefault("summary", {})["featureMapping"] = {
        "features": len(feats), "requirements": len(reqs), "links": len(links), "requirementsAssigned": len(reqs) - len(unassigned), "requirementsUnassigned": len(unassigned),
        "unassignedRequirementIds": unassigned, "featuresWithoutRequirements": [f["id"] for f in feats if not f["requirementCount"]],
        "reading": "Counts come from featureRequirementLinks, the one list of requirement-feature relationships; a requirement can belong to more than one feature."}


def check(result):
    """Failures of the mapping contract: counts that do not follow from the links. [] when consistent."""
    bad = []
    links = result.get("featureRequirementLinks")
    if links is None:
        return bad
    rids = {r.get("id") for r in result.get("requirements") or []}
    fids = {f.get("id") for f in result.get("features") or []}
    per = {}
    for l in links:
        if l["requirementId"] not in rids or l["featureId"] not in fids:
            bad.append(f"link {l['requirementId']} -> {l['featureId']} points at something that does not exist")
        per.setdefault(l["featureId"], set()).add(l["requirementId"])
    for f in result.get("features") or []:
        if f.get("requirementCount") != len(per.get(f.get("id"), ())):
            bad.append(f"{f.get('id')} counts {f.get('requirementCount')} requirement(s) but the links hold {len(per.get(f.get('id'), ()))}")
    for r in result.get("requirements") or []:
        if not r.get("featureIds") and not (r.get("featureAssignment") or {}).get("reason"):
            bad.append(f"{r.get('id')} has no feature and no reason")
    return bad
