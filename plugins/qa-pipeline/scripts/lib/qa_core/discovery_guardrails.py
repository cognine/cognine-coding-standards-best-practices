"""Requirements Discovery: the guardrail for the written explanation (`understanding`) and the command that merges it into a new output.

The engine gathers the evidence; the skill (the model) writes a short explanation of what is being built, feature by feature. This module makes sure that explanation cannot invent:

  every item has text, a basis (explicit | derived | assumption) and at least one source reference that resolves to something in the output;
  an `explicit` item is supported by the cited text (most of its content words occur in what it cites);
  a `derived` item names the rule it was derived by; an `assumption` points at an open question that will confirm it;
  a permission claim ("the Peer Reviewer can approve ...") agrees with the role matrix: it is never made for a cell that is Unknown and never contradicts a cell that is Allowed or Prohibited;
  every feature id exists.

  check(data, narrative=None) -> {passed, failures[], warnings[], checked}
  references in `refs` may be plain ids ("FR-10") or objects ({"id": ...} / {"source": ...}); merge() stores them as objects
  merge(data, narrative)      -> a copy of `data` with `understanding` added and metadata.schemaVersion "3" (only the caller decides whether to write it)

Nothing here reads a network or a file other than the ones the caller passes.
"""
import re

BASIS = ("explicit", "derived", "assumption")
MAX_TEXT = 1500
SUPPORT_EXPLICIT = 0.5
SUPPORT_DERIVED = 0.3
_STOP = set("the a an and or of to is are was were be been for in on by with that this it its as at from into not no can may must shall should will would also each every any all new their there which who what how per via than then when".split())
_MODAL_ALLOW = re.compile(r"(?i)(?:^|[^a-z])(?:can|may|is allowed to|are allowed to|is able to|are able to|must|should)(?:[^a-z]|$)")
_MODAL_DENY = re.compile(r"(?i)(?:^|[^a-z])(?:cannot|can not|may not|must not|is not allowed to|are not allowed to|not allowed|only the)(?:[^a-z]|$)")


def ref_key(ref):
    """The output id a narrative reference names, or None when it names nothing. A reference is either a plain id ("FR-10") or an object
    ({"id": ...} or {"source": ...}); both forms are accepted everywhere a narrative is read."""
    if isinstance(ref, str):
        return ref.strip() or None
    if isinstance(ref, dict):
        key = ref.get("id") or ref.get("source")
        return str(key).strip() or None if key is not None else None
    return None


def normalize(narrative):
    """A copy of the narrative with every `refs` entry in the one stored form, {"id": ...}; an object is kept as given. Entries that name nothing
    are kept unchanged so that check() reports them."""
    if not isinstance(narrative, dict):
        return narrative

    def fix(it):
        if isinstance(it, dict) and isinstance(it.get("refs"), list):
            it = dict(it, refs=[{"id": r.strip()} if isinstance(r, str) and r.strip() else r for r in it["refs"]])
        return it
    out = dict(narrative)
    if "projectOverview" in out:
        out["projectOverview"] = fix(out["projectOverview"])
    if isinstance(out.get("featureExplanations"), list):
        out["featureExplanations"] = [fix(fe) for fe in out["featureExplanations"]]
    return out


def _words(text):
    return {w[:6] for w in re.findall(r"[a-z]{3,}", str(text).lower()) if w not in _STOP}


def _index(data):
    """{id: text} of everything a reference may point at."""
    idx = {}
    for e in data.get("inventory") or []:
        for k in (e.get("id"), e.get("bizId")):
            if k:
                idx.setdefault(str(k), "")
                idx[str(k)] += " " + str(e.get("originalText") or "")
    for f in data.get("features") or []:
        txt = " ".join([str(f.get("name") or ""), str((f.get("purpose") or {}).get("text") if isinstance(f.get("purpose"), dict) else ""), str(f.get("location") or "")]
                       + [s.get("text", "") for s in f.get("steps") or []] + [i.get("description", "") + " " + i.get("label", "") for i in f.get("inputs") or []]
                       + [o.get("text", "") for o in (f.get("expectedOutcome") if isinstance(f.get("expectedOutcome"), list) else [])])
        idx[str(f["id"])] = txt
    for r in data.get("requirements") or []:
        idx[str(r["id"])] = str(r.get("statement") or "") + " " + str(r.get("originalText") or "")
    for q in (data.get("clarification") or {}).get("openQuestions") or []:
        idx[str(q["id"])] = str(q.get("question") or "")
    for a in data.get("derivedAssumptions") or []:
        idx[str(a["id"])] = str(a.get("statement") or "")
    for s in data.get("sources") or []:
        idx.setdefault(str(s.get("name")), "")
    m = data.get("roleMatrix") or {}
    for c in m.get("cells") or []:
        for e in c.get("evidence") or []:
            ref = e.get("ref") or {}
            if ref.get("id"):
                idx.setdefault(str(ref["id"]), "")
                idx[str(ref["id"])] += " " + str(e.get("text") or "")
    for r in m.get("roles") or []:
        idx[str(r["id"])] = r["name"] + " " + " ".join(r.get("aliases") or [])
    for a in m.get("actions") or []:
        idx[str(a["id"])] = a["name"]
    return idx


def _items(narr):
    out = []
    po = narr.get("projectOverview")
    if isinstance(po, dict):
        out.append(("projectOverview", po))
    for i, fe in enumerate(narr.get("featureExplanations") or []):
        out.append((f"featureExplanations[{i}]", fe))
    for i, rs in enumerate(narr.get("roleSummary") or []):
        out.append((f"roleSummary[{i}]", rs))
    return out


def _permission_claims(text, data):
    """[(role, action, 'allow'|'deny')] the sentence states, matched against the role matrix names and aliases."""
    m = data.get("roleMatrix") or {}
    roles = [(r, [r["name"]] + list(r.get("aliases") or [])) for r in m.get("roles") or []]
    actions = [(a, [a["name"]] + list(a.get("labels") or [])) for a in m.get("actions") or []]
    claims = []
    for sent in re.split(r"(?<=[.;!?])\s+", str(text)):
        low = sent.lower()
        deny = bool(_MODAL_DENY.search(sent))
        allow = bool(_MODAL_ALLOW.search(sent)) and not deny
        if not (deny or allow):
            continue
        rs = [r for r, names in roles if any(re.search(r"(?<![a-z])" + re.escape(n.lower()) + r"(?![a-z])", low) for n in names if len(n) >= 3)]
        acts = [a for a, names in actions if any(n.lower() in low for n in names if len(n) >= 4)]
        for r in rs:
            for a in acts:
                claims.append((r, a, "deny" if deny else "allow"))
    return claims


def check(data, narrative=None):
    narr = narrative if narrative is not None else data.get("understanding")
    failures, warnings = [], []
    if not isinstance(narr, dict):
        return {"passed": False, "failures": ["there is no `understanding` object to check"], "warnings": [], "checked": 0}
    idx = _index(data)
    feature_ids = {f["id"] for f in data.get("features") or []}
    open_q = {q["id"] for q in (data.get("clarification") or {}).get("openQuestions") or []}
    cell = {(c["role"], c["action"]): c for c in (data.get("roleMatrix") or {}).get("cells") or []}
    items = _items(narr)
    for where, it in items:
        if not isinstance(it, dict):
            failures.append(f"{where}: is not an object")
            continue
        text = str(it.get("text") or "").strip()
        basis = it.get("basis")
        refs = it.get("refs")
        if where == "projectOverview":                       # what the application is for is never a role's description
            from . import understanding
            first = [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
            if first and all(understanding.is_role_description(s) for s in first):
                failures.append(f"{where}: describes what a role does, not what the application is for; say that the application purpose is not specified, or quote a sentence that states it")
            ap = (data.get("featureOverview") or {}).get("applicationPurpose") or {}
            if ap.get("basis") == "unknown" and basis in ("explicit", "derived") and not re.search(r"(?i)not specified|not stated|do(?:es)? not (?:state|say)", text):
                warnings.append(f"{where}: the sources state no application purpose, but this overview presents one as {basis}")
        if not text:
            failures.append(f"{where}: has no text")
            continue
        if len(text) > MAX_TEXT:
            failures.append(f"{where}: is longer than {MAX_TEXT} characters; split it")
        if basis not in BASIS:
            failures.append(f"{where}: basis must be one of {', '.join(BASIS)}")
            continue
        if not isinstance(refs, list) or not refs:
            failures.append(f"{where}: has no source reference")
            continue
        cited = ""
        for n, r in enumerate(refs, 1):
            key = ref_key(r)
            if key is None:
                failures.append(f"{where}: reference {n} names nothing; give an id (\"FR-10\") or an object with an `id`")
            elif key not in idx:
                failures.append(f"{where}: the reference '{key}' does not exist in the output")
            else:
                cited += " " + idx[key]
        if it.get("featureId") is not None and it["featureId"] not in feature_ids:
            failures.append(f"{where}: the feature '{it['featureId']}' does not exist")
        w = _words(text)
        if basis == "explicit" and w:
            ratio = len(w & _words(cited)) / len(w)
            if ratio < SUPPORT_EXPLICIT:
                failures.append(f"{where}: an explicit claim is not supported by the text it cites ({len(w & _words(cited))} of {len(w)} content words found)")
        elif basis == "derived":
            if not str(it.get("rule") or "").strip():
                failures.append(f"{where}: a derived claim must name the rule it was derived by (`rule`)")
            elif w and len(w & _words(cited)) / len(w) < SUPPORT_DERIVED:
                warnings.append(f"{where}: a derived claim shares few words with what it cites")
        elif basis == "assumption":
            if it.get("questionId") not in open_q:
                failures.append(f"{where}: an assumption must point at an open question (`questionId`) that will confirm it")
        for r, a, kind in _permission_claims(text, data):
            c = cell.get((r["id"], a["id"]))
            state = c["state"] if c else "Unknown"
            if state == "Unknown":
                failures.append(f"{where}: states what the {r['name']} may do about '{a['name']}', but the role matrix has no evidence for it (Unknown)")
            elif kind == "allow" and state == "Prohibited":
                failures.append(f"{where}: says the {r['name']} can '{a['name']}', but the sources prohibit it")
            elif kind == "deny" and state in ("Allowed",):
                failures.append(f"{where}: says the {r['name']} cannot '{a['name']}', but the sources allow it")
    explained = {fe.get("featureId") for _, fe in items if isinstance(fe, dict) and fe.get("featureId")}
    missing = sorted(f for f in feature_ids if f not in explained and f != "F-GEN")
    if missing and narr.get("featureExplanations") is not None:
        warnings.append(f"no explanation was written for feature(s): {', '.join(missing[:12])}" + (" ..." if len(missing) > 12 else ""))
    return {"passed": not failures, "failures": failures, "warnings": warnings, "checked": len(items)}


def merge(data, narrative):
    out = dict(data)
    out["understanding"] = {**normalize(narrative), "generatedBy": "skill", "checkedBy": "qa_core.py discovery-guardrails"}
    meta = dict(out.get("metadata") or {})
    meta["schemaVersion"] = "3"
    out["metadata"] = meta
    return out
