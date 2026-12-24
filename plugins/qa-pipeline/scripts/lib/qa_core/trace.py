"""Requirements Traceability engine: ANY source artifact -> ANY target artifact.

Mappings come from evidence only, in this order of strength:
  explicit  the target record states the source ID (a cell, a linked-ID field, or an ID inside its text)
  textual   no ID, but strong lexical overlap (needs the minimum overlap and is labelled a "Suggested link")
No relationship is invented. Coverage is computed ONLY from explicit mappings whose IDs exist in both artifacts
(validated). Textual candidates are listed for a human to confirm and are never counted as coverage, and they are
never called "partially covered".
The denominator is the set of LINKABLE source records: unique, non-generated business IDs (metadata and id-less rows
excluded and counted separately). When none is linkable the percentage is None ("not computable"), never 0.0%.
A mention that denies or merely cross-references an ID ("not applicable to FR-05", "see also FR-02") is not a link.
"""
import json
import re

from .model import norm
from .records import REQ_ID, is_generated_id

TEXT_MIN = 0.35
TEXT_MIN_SHARED = 4          # a suggestion also needs this many shared words: a 3-word title contained in a long text is not evidence

# Words just before an id that say it is NOT being covered: a denial or a pointer to another record.
_NOT_A_LINK = re.compile(r"(?:\b(?:not|no|never|without|excluding|except|excludes?|excluded|unrelated|independent|instead|unlike|n/a|na)\b|\bnot applicable\b|\bout of scope\b|\bsee(?: also)?\b|\brefer(?:s|ring)? to\b"
                         r"|\bcompare(?:d)?(?: with| to)?\b|\bsimilar to\b|\bsame as\b|\bdoes not (?:cover|apply|test|affect)\b)[^.;:,\n]{0,40}$", re.I)


# Words just AFTER an id that deny it: "FR-05 is out of scope for this", "FR-05 not covered here". Only a few words may stand between the id and the denial.
_DENIED_AFTER = re.compile(r"^[\s(\[]{0,3}(?:\w+\s+){0,2}?(?:(?:is|are|was|were|remains?|stays?|has been|have been)\s+)?(?:out of scope|not applicable|n/a|not (?:covered|tested|in scope|included|applicable|supported)"
                           r"|excluded|deferred|descoped|does not apply|do not apply|is irrelevant)\b", re.I)


def ids_in(text):
    """The ids a text asserts a link to. An id whose every mention is negated or only a cross-reference ('Not applicable to FR-05', 'see also FR-02', 'FR-05 is out of scope') is not returned."""
    text = text or ""
    out = {}
    for m in REQ_ID.finditer(text):
        i = m.group(0).upper().replace("_", "-").replace(" ", "-")
        negated = bool(_NOT_A_LINK.search(text[max(0, m.start() - 60):m.start()])) or bool(_DENIED_AFTER.match(text[m.end():m.end() + 48]))
        out[i] = out.get(i, False) or not negated
    return {i for i, ok in out.items() if ok}


_ids_in = ids_in


def _canon_id(i):
    """The key an id is matched by: upper case, hyphens, and zero padding removed from its numbers, so TC-1, TC-01 and TC-001 are ONE id (they are written all three ways)."""
    return re.sub(r"(?<=[-.])0+(?=\d)", "", (i or "").upper().replace("_", "-").replace(" ", "-"))


def _show_id(i):
    """An id as it is shown (upper case, hyphens), without the zero-padding normalisation used to match it."""
    return (i or "").upper().replace("_", "-").replace(" ", "-")


def _row_key(r):
    """The key a record is linked and counted by: its canonical business id; a record with no usable id is keyed by where it is (its file and position), never by '' (which would merge every
    id-less record into one)."""
    cid = "" if is_generated_id(r["id"]) else _canon_id(r["id"])
    return cid or "@" + str(r.get("source", "")) + "|" + json.dumps(r.get("ref", ""), sort_keys=True, default=str) + "|" + str(r.get("title", ""))[:40]


def _toks(s):
    return {t for t in norm(s).split() if len(t) > 2}


def trace(source, target, source_label="source", target_label="target"):
    # Only business IDs (FR-01, US-05, TC-003 ...) can link records. A plugin-generated ID (ART-001-xxxx-R2) names one row of one document, so it is never a link key.
    src = {_canon_id(r["id"]): r for r in source if r["id"] and not is_generated_id(r["id"]) and r.get("type") != "metadata"}
    tgt = {_canon_id(r["id"]): r for r in target if r["id"] and not is_generated_id(r["id"]) and r.get("type") != "metadata"}
    source = [r for r in source if r.get("type") != "metadata"]
    target = [r for r in target if r.get("type") != "metadata"]
    no_business_id = sum(1 for r in source + target if is_generated_id(r["id"]) or not r["id"])
    src_no_id = sum(1 for r in source if is_generated_id(r["id"]) or not r["id"])
    # The denominator: unique linkable source records only. A record with no business id cannot be linked by id at all, so counting it would make the percentage meaningless.
    seen_ids, dup_ids, linkable = set(), set(), []
    for r in source:
        if not r["id"] or is_generated_id(r["id"]):
            continue
        cid = _canon_id(r["id"])
        if cid in seen_ids:
            dup_ids.add(_show_id(r["id"]))
            continue
        seen_ids.add(cid)
        linkable.append(r)
    all_source = source
    source = linkable
    explicit, invalid, weak = [], [], []
    mapped_src, mapped_tgt = set(), set()
    pairs = set()

    def link(s, t, basis):
        """One explicit link per (source id, target id): a repeated citation, a duplicated target row or a second route to the same pair never adds a second edge."""
        k = (_row_key(s), _row_key(t))
        if k in pairs:
            return
        pairs.add(k)
        explicit.append({"source": _ref(s), "target": _ref(t), "basis": basis, "strength": "strong"})
        mapped_src.add(k[0])
        mapped_tgt.add(k[1])

    for t in target:
        cites = {_canon_id(x) for x in t["links"]} | {_canon_id(x) for x in _ids_in(" ".join((t["text"], t["title"], t["steps"], t["data"], t["pre"], t["ac"], " ".join(map(str, t["fields"].values())))))}
        own = _canon_id(t["id"])
        cites.discard(own)
        cites = {c for c in cites if not is_generated_id(c)}
        if is_generated_id(own):
            own = ""
        # a target row keyed by the very ID the source uses (e.g. a "TC ID" column in an automation list) names that source record
        if own in src and src[own].get("source") != t.get("source"):
            cites.add(own)
        for c in sorted(cites):
            if c in src:
                link(src[c], t, "explicit-id")
            elif _looks_like_source_id(c, all_source):
                invalid.append({"target": _ref(t), "cited": c, "problem": f"cites {c}, which does not exist in the {source_label} artifact(s)"})
    # reverse direction: the source record names the target (e.g. a requirement lists its test case IDs)
    for s in source:
        if is_generated_id(s["id"]):
            continue
        for c in {_canon_id(x) for x in s["links"]} | {_canon_id(x) for x in ids_in(s["text"] + " " + " ".join(map(str, s["fields"].values())))}:
            if c in tgt and c != _canon_id(s["id"]):
                link(s, tgt[c], "explicit-id (cited by source)")
    # API operations are cited by their exact operation id or by "METHOD /path" (never by loose wording)
    for s in source:
        if s.get("type") != "api-operation":
            continue
        ref = s.get("ref") or {}
        tokens = [f'{ref.get("method", "")} {ref.get("path", "")}'.strip()]
        if len(s["id"]) >= 6 and " " not in s["id"]:
            tokens.append(s["id"])
        for t in target:
            hay = " ".join([t["text"], t["title"], t["steps"], t["data"], t["pre"], t["ac"]] + [str(v) for v in t["fields"].values()])
            if any(tok and re.search(r"(?<![\w/])" + re.escape(tok) + r"(?![\w])", hay, re.I if " " in tok else 0) for tok in tokens):
                link(s, t, "explicit-operation-reference")
    # textual candidates for still-unmapped records (never counted as coverage)
    for s in source:
        sid = _canon_id(s["id"])
        if sid in mapped_src:
            continue
        sts = _toks(s["title"] + " " + s["text"])
        best = None
        for t in target:
            tts = _toks(t["title"] + " " + t["text"] + " " + t["steps"])
            if not sts or not tts:
                continue
            shared = len(sts & tts)
            score = shared / min(len(sts), len(tts))
            if shared >= TEXT_MIN_SHARED and score >= TEXT_MIN and (best is None or score > best[0]):
                best = (score, t)
        if best:
            weak.append({"source": _ref(s), "target": _ref(best[1]), "basis": "textual-overlap", "score": round(best[0], 2),
                         "strength": "weak", "label": "Suggested link", "note": "suggested link only: confirm before it counts as coverage"})
    unmapped_src = [_ref(s) for s in source if _canon_id(s["id"]) not in mapped_src]
    unmapped_tgt = [_ref(t) for t in target if _row_key(t) not in mapped_tgt]
    n_src = len(source)
    cov = {"validatedMappings": len(explicit), "sourceRecords": n_src, "sourceCovered": len(mapped_src),
           "coveragePercent": round(100 * len(mapped_src) / n_src, 1) if n_src else None,
           "coverageStatus": "computed" if n_src else "not computable: no source record has a business ID to link by",
           "targetRecords": len(target), "targetMapped": len(mapped_tgt),
           "targetMappedPercent": round(100 * len(mapped_tgt) / len(target), 1) if target else None,
           "basis": "explicit, validated ID mappings only; suggested (textual) links excluded", "recordsWithoutBusinessId": no_business_id}
    cov["denominator"] = {"counts": "unique source records that carry a business ID (generated ART- ids and metadata rows cannot be linked and are excluded)", "counted": n_src,
                          "excludedWithoutBusinessId": src_no_id, "duplicateSourceIds": sorted(dup_ids), "sourceRowsRead": len(all_source),
                          "text": f"{n_src} linkable source record(s) of {len(all_source)} read; {src_no_id} without a business ID and {len(dup_ids)} duplicate ID(s) excluded"}
    # Per source record: Covered (a validated mapping), Suggested link (only an unconfirmed textual candidate: NOT coverage, never "partially covered"), Not covered.
    weak_src = {_canon_id(w["source"]["id"]) for w in weak} - mapped_src
    cov["covered"] = len(mapped_src)
    cov["partial"] = 0                                         # kept for readers of the old shape: a textual candidate is never partial coverage
    cov["suggested"] = len(weak_src)
    cov["uncovered"] = n_src - len(mapped_src)                 # everything without a validated mapping, suggested or not
    by_priority = {}
    for s in source:
        p = s["priority"] or ""
        if p:
            d = by_priority.setdefault(p, {"total": 0, "covered": 0})
            d["total"] += 1
            d["covered"] += 1 if _canon_id(s["id"]) in mapped_src else 0
    if by_priority:
        cov["byPriority"] = by_priority
    return {"sourceLabel": source_label, "targetLabel": target_label, "mapped": explicit, "weak": weak, "invalid": invalid,
            "unmappedSource": unmapped_src, "unmappedTarget": unmapped_tgt, "coverage": cov,
            "matrix": matrix(source, explicit, weak)}


def _looks_like_source_id(c, source):
    prefixes = {re.match(r"[A-Z]+", _canon_id(r["id"])).group(0) for r in source if r["id"] and re.match(r"[A-Z]+", _canon_id(r["id"]))}
    m = re.match(r"[A-Z]+", c)
    return bool(m and m.group(0) in prefixes)


def _ref(r):
    return {"id": r["id"], "title": r["title"][:100], "source": r["source"], "ref": r["ref"], "type": r["type"]}


def matrix(source, explicit, weak=()):
    rows = []
    for s in source:
        sid = _canon_id(s["id"])
        tg = sorted({e["target"]["id"] for e in explicit if _canon_id(e["source"]["id"]) == sid})
        cand = sorted({w["target"]["id"] for w in weak if _canon_id(w["source"]["id"]) == sid})
        status = "Covered" if tg else "Suggested link" if cand else "Not covered"
        rows.append({"source": s["id"], "title": s["title"][:80], "targets": tg, "candidates": [] if tg else cand, "status": status})
    return rows


def single_artifact(recs):
    """Only one artifact supplied: report what can be analysed and what target is needed. Never guesses a target."""
    cited = {}
    for r in recs:
        for c in r["links"]:
            cited.setdefault(_canon_id(c), []).append(r["id"])
    return {"records": len(recs), "internalLinks": {k: v for k, v in cited.items()},
            "needsTarget": True, "message": "Only one artifact was provided. Internal links are listed; to compute coverage a target artifact is required."}
