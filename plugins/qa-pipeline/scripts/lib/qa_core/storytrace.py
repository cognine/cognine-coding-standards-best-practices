"""Where every requirement id of a story comes from: the source document, or the plugin.

A story keeps `requirementIds` (the canonical ids the skills link by). Those may be numbers the plugin gave a statement that has no id of its own ("BR-01"), which look exactly like ids of the
document. So each story also says, separately:

  sourceRequirementIds     the ids the document itself gives the statements the story was written from (a line under the heading "UC-01: ..." belongs to UC-01)
  generatedRequirementIds  the plugin's own reference numbers among `requirementIds`: never presented as ids of the document
  requirementTrace         one entry per statement: {id, idOrigin, canonicalId, source, section, statement}

Nothing here compares wording: an id is the statement's own, its heading's, or none. Stdlib only."""
import json
import re

from .records import REQ_ID, is_generated_id

SOURCE, GENERATED = "source", "generated"
NOT_IN_SOURCE = "plugin reference, not an ID of the source"


def _norm(i):
    return re.sub(r"[_\s]+", "-", str(i or "").strip()).upper()


def heading_id(r):
    m = REQ_ID.match(str((r.get("ref") or {}).get("section") or "").strip())
    return _norm(m.group(0)) if m else ""


def source_id(r):
    """The id the document gives this statement ('' when it gives none). A line numbered by the plugin under an id-carrying heading (UC-01-02) has the heading's id."""
    i = str(r["sourceId"] if "sourceId" in r else (r.get("id") or "")).strip()
    if not i or is_generated_id(i):
        return ""
    return heading_id(r) if r.get("idFrom") == "section" else i


def id_origin(shown, r):
    """Whether the id an inventory entry is shown with is written in the document or was given by the plugin."""
    own = source_id(r)
    if own and _norm(own) == _norm(shown):
        return SOURCE
    where = " ".join([str(r.get("text") or ""), str(r.get("title") or ""), str((r.get("ref") or {}).get("section") or ""), json.dumps(r.get("fields") or {}, ensure_ascii=False, default=str)])
    return SOURCE if r.get("idFrom") != "section" and in_text(shown, where) else GENERATED


def in_text(i, text):
    """True when the id stands in the text as a whole id (BR-1 is not found in BR-12, nor in XBR-1), whatever separator the document uses."""
    rx = r"[-_\s]*".join(re.escape(p) for p in re.split(r"[-_\s]+", str(i or "").strip()) if p)
    return bool(rx) and bool(re.search(r"(?<![A-Za-z0-9])" + rx + r"(?![A-Za-z0-9])", str(text or ""), re.I))


def fields(recs, canon_of, canon):
    """{sourceRequirementIds, generatedRequirementIds, requirementTrace} of the story written from `recs`. canon_of(record) -> its canonical id or None."""
    trace = []
    for r in recs:
        own = source_id(r)
        t = {"id": own or None, "idOrigin": SOURCE if own else GENERATED, "canonicalId": canon_of(r), "statementId": r.get("id"), "source": r.get("source"),
             "section": str((r.get("ref") or {}).get("section") or ""), "statement": " ".join(str(r.get("text") or r.get("title") or "").split())}
        if t not in trace:
            trace.append(t)
    src = list(dict.fromkeys(t["id"] for t in trace if t["id"]))
    return {"sourceRequirementIds": src, "generatedRequirementIds": [c for c in canon if _norm(c) not in {_norm(x) for x in src}], "requirementTrace": trace}


def shown_ids(s):
    """The requirement ids of a story as a person should read them: the document's own first; only a story with none shows the plugin's number, labelled. None for a story without this trace."""
    if not isinstance(s, dict) or "sourceRequirementIds" not in s:
        return None
    if s["sourceRequirementIds"]:
        return [str(x) for x in s["sourceRequirementIds"]]
    secs = list(dict.fromkeys(str(t.get("section") or "") for t in s.get("requirementTrace") or [] if isinstance(t, dict) and t.get("section")))
    where = f"; section \"{secs[0]}\"" if secs else ""
    return [f"{g} ({NOT_IN_SOURCE}{where})" for g in s.get("generatedRequirementIds") or []] or [f"No ID in the source{where}"]


def _texts(art):
    for u in art.get("units") or []:
        if isinstance(u, dict):
            ref = u.get("ref") or {}
            yield " ".join([str(u.get("text") or ""), str(ref.get("section") or ""), str(ref.get("path") or ""), json.dumps(u.get("data") or {}, ensure_ascii=False, default=str)])


def verify(result, arts):
    """Checks every source id of every story against the text of the inputs themselves (not against what was derived from them) and records the outcome as `requirementIdCheck`."""
    from .reqs import _cited_ids                           # a shorthand range "BR-11/12" states BR-12
    texts = [t for a in arts for t in _texts(a)]
    cited = {i for t in texts for i in _cited_ids(t)}
    n, bad, seen = 0, [], {}
    for s in result.get("stories") or []:
        for i in s.get("sourceRequirementIds") or []:
            n += 1
            if i not in seen:
                seen[i] = _norm(i) in cited or any(in_text(i, t) for t in texts)
            if not seen[i]:
                bad.append({"story": s.get("id"), "id": i, "problem": "not found in the source document"})
    bad += problems(result)
    gen = sum(1 for s in result.get("stories") or [] if "sourceRequirementIds" in s and not s["sourceRequirementIds"])
    result["requirementIdCheck"] = {"checked": n, "problems": bad, "storiesWithoutSourceId": gen,
                                    "status": ("every requirement ID shown as a source ID is in the source and belongs to the statement of its story" if not bad else f"{len(bad)} requirement ID problem(s)")}
    return result["requirementIdCheck"]


def problems(d):
    """[{story, id, problem}] of a stories file as it stands now: an id that is not the id of any statement the story was written from (added or changed after the draft). Stories without a
    trace (older files) are not judged."""
    out = []
    for s in d.get("stories") or []:
        if not isinstance(s, dict) or not isinstance(s.get("requirementTrace"), list):
            continue
        tr = [t for t in s["requirementTrace"] if isinstance(t, dict)]
        own = {_norm(t.get("id")) for t in tr if t.get("id") and t.get("idOrigin") == SOURCE}
        known = own | {_norm(t.get("canonicalId")) for t in tr if t.get("canonicalId")}
        for i in s.get("sourceRequirementIds") or []:
            if _norm(i) not in own:
                out.append({"story": s.get("id"), "id": i, "problem": "is not the ID of a statement this story was written from"})
        for i in s.get("requirementIds") or []:
            if _norm(i) not in known:
                out.append({"story": s.get("id"), "id": i, "problem": "belongs to no statement this story was written from"})
    return out


def file_failures(d):
    """Reasons a stories file cannot be approved because of its requirement ids."""
    chk = d.get("requirementIdCheck") if isinstance(d.get("requirementIdCheck"), dict) else {}
    now = problems(d)
    still = {(str(s.get("id")), str(i)) for s in d.get("stories") or [] if isinstance(s, dict) for i in s.get("sourceRequirementIds") or []}
    old = [b for b in chk.get("problems") or [] if isinstance(b, dict) and "not found" in str(b.get("problem")) and (str(b.get("story")), str(b.get("id"))) in still]
    return [f"{b['story']}: {b['id']} {b['problem']}" for b in old + now]
