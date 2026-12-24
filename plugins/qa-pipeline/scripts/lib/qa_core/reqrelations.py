"""Relationships between requirements of one source: what overlaps, what depends on what, what is only related. Nothing is merged, deleted or hidden; a relationship is an additional record that says
which two requirements are involved, what kind of relationship it is, why, and whether a person should review it.

Types:
  exact-duplicate      the same wording (after case and punctuation)
  repeated-evidence    the same underlying requirement stated twice in nearly the same words
  parent-child         one is the broader behaviour and the other adds a condition, outcome or constraint within it (also: atoms split from one statement)
  semantic-overlap     substantially overlapping behaviour in different words; may be the same rule seen from two sides, a supporting condition, or two things to build: a person decides
  dependency           one requirement's condition ("once", "after", "if") is the outcome of another
  related-independent  connected by shared subject matter, independently testable
  sequence             consecutive requirements of one section, in the source's own order (adds no judgement: the order is what the source states)

Only requirements of the same source are compared (across documents the duplicate analysis already exists). Never raises."""
import re
from functools import lru_cache

_STOP = {"the", "a", "an", "of", "to", "for", "and", "or", "in", "on", "by", "with", "your", "you", "is", "are", "be", "as", "at", "from", "it", "its", "that", "this", "if", "when", "then",
         "all", "any", "each", "every", "can", "may", "must", "shall", "should", "will", "not", "no", "only", "also", "into", "their", "they", "them", "has", "have", "had", "was", "were", "been"}
_COND = re.compile(r"(?i)\b(?:once|after|before|when|whenever|if|unless|until|while)\b\s+(?P<c>[^,;.]{4,120})")
MAX_PER_REQUIREMENT = 5
_STEP = re.compile(r"^\W*(?:click|tap|press|select|choose|enter|type|open|check|read|set|save|submit|repeat)\b", re.I)


def _stem(w):
    for suf in ("ations", "ation", "ings", "ing", "ions", "ion", "ments", "ment", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def _tokens(text):
    return {_stem(w) for w in re.findall(r"[a-z]{3,}", str(text).lower()) if w not in _STOP}


@lru_cache(maxsize=65536)
def _tokens_of(text):
    """_tokens of a text, computed once per distinct text (a requirement is compared with every other one: DS-010). The set is shared, so callers must not change it."""
    return frozenset(_tokens(text))


@lru_cache(maxsize=65536)
def _norm_of(text):
    return _norm(text)


def _same(x, y):
    """Two word stems are the same word when they share a long enough start ("approved" and "approval" both start "approv")."""
    if x == y:
        return True
    n = 0
    for p, q in zip(x, y):
        if p != q:
            break
        n += 1
    return n >= 5 and n >= 0.8 * min(len(x), len(y))


def _shared_reference(ta, tb):
    """The definition of `_shared`, kept as the reference the indexed version is tested against (tests/test_reqrelations_scale.py)."""
    return {x for x in ta if x in tb or any(_same(x, y) for y in tb)}


@lru_cache(maxsize=65536)
def _prefix_index(tokens):
    """First five letters -> the stems of `tokens` that start with them. `_same` needs a common start of at least five letters, so a stem can only match a stem of its own bucket
    (a stem shorter than five letters matches only an identical one): the same answer as comparing it with every stem, from a handful of comparisons instead of all of them."""
    idx = {}
    for y in tokens:
        if len(y) >= 5:
            idx.setdefault(y[:5], []).append(y)
    return idx


def _shared(ta, tb):
    """The words two token sets have in common, counting related word forms."""
    if not isinstance(tb, frozenset):                                          # only the cached token sets are indexed; anything else takes the plain definition
        return _shared_reference(ta, tb)
    idx = _prefix_index(tb)
    return {x for x in ta if x in tb or (len(x) >= 5 and any(_same(x, y) for y in idx.get(x[:5], ())))}   # an identical stem is always "the same": no need to look further


def _norm(text):
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", str(text).lower()).split())


@lru_cache(maxsize=65536)
def _condition_of(statement):
    """(word set, short text) of the condition a statement states ("once ...", "after ...", "if ..."), or None: found once per distinct statement, not once per pair."""
    m = _COND.search(statement)
    return (_tokens_of(m.group("c")), " ".join(m.group("c").split())[:80]) if m else None


@lru_cache(maxsize=65536)
def _step_lead(statement):
    """The first word of a statement that is a user step ("click ...", "select ..."), else None."""
    if not _STEP.match(statement):
        return None
    return re.sub(r"^\W+", "", str(statement)).split(" ")[0].lower()


def _source(r):
    return next((s.get("source") for s in r.get("sources") or [] if isinstance(s, dict)), None)


def _rule_like(r):
    """A rule, validation or permission: the kind of requirement where saying the same thing twice matters. Steps and screen text that merely share topic words are related, not overlapping."""
    c = r.get("classification") or {}
    return c.get("nature") == "business-rule" or bool(set(c.get("behaviours") or []) & {"validation", "authorization"})


def _classify(a, b):
    """(type, rationale, confidence, needs review) for an ordered pair a, b of one source, or None when they are unrelated."""
    ta, tb = _tokens_of(a["statement"]), _tokens_of(b["statement"])
    if not ta or not tb:
        return None
    shared = _shared(ta, tb)
    union_n = len(ta) + len(tb) - len(shared)
    jac = len(shared) / union_n if union_n else 0.0
    if a.get("parentId") and a.get("parentId") == b.get("parentId"):
        return "parent-child", f'both were split from the same source statement ({a["parentId"]}); the statement is the parent of each part', "high", False
    if _norm_of(a["statement"]) == _norm_of(b["statement"]):
        return "exact-duplicate", "the two requirements have the same wording", "high", False
    if jac >= 0.8:
        return "repeated-evidence", "the same requirement is stated in nearly the same words in two places; both source references are kept", "medium", True
    small, big, sname, bname = (a, b, "first", "second") if len(ta) <= len(tb) else (b, a, "second", "first")
    ts, tg = _tokens_of(small["statement"]), _tokens_of(big["statement"])
    if len(ts) >= 3 and len(tg) - len(ts) >= 2 and len(_shared(ts, tg)) == len(ts):          # the cheap size tests first: the same answer, without the word comparison for most pairs
        return "parent-child", f'the {sname} states the broad behaviour and the {bname} adds a condition or constraint to it', "medium", True
    for x, y, xn in ((a, b, "first"), (b, a, "second")):                      # x's own condition is what y produces
        found_cond = _condition_of(x["statement"])
        if found_cond:
            cond, cond_text = found_cond
            hit = _shared(cond, _tokens_of(y["statement"]))
            if cond and len(hit) >= 2 and len(hit) / len(cond) >= 0.75 and not _COND.match(y["statement"]):
                return "dependency", f'the {xn} applies once "{cond_text}", which the other requirement produces or states', "medium", True
    lead_a = _step_lead(a["statement"])
    if lead_a is not None and lead_a == _step_lead(b["statement"]):
        return "related-independent", "two separate user steps that begin the same way; each is built and tested alone", "low", False
    contain = len(shared) / min(len(ta), len(tb))
    if (jac >= 0.4 or (len(shared) >= 3 and contain >= 0.4) or (len(shared) >= 2 and contain >= 0.6)) and _rule_like(a) and _rule_like(b):
        return "semantic-overlap", f'the two describe overlapping behaviour ({", ".join(sorted(shared)[:5])}); they may be one rule seen from two sides, a supporting condition, or two things to build', "medium", True
    if len(shared) >= 2 and jac >= 0.2:
        return "related-independent", f'they share subject matter ({", ".join(sorted(shared)[:4])}) but each can be built and tested alone', "low", False
    return None


def build(result):
    reqs = [r for r in result.get("requirements") or [] if isinstance(r, dict) and r.get("statement")]
    by_source = {}
    for r in reqs:
        by_source.setdefault(_source(r), []).append(r)
    rels, per = [], {}
    order = {"exact-duplicate": 0, "repeated-evidence": 1, "parent-child": 2, "semantic-overlap": 3, "dependency": 4, "related-independent": 5}
    for src, rs in by_source.items():
        found = []
        for i, a in enumerate(rs):
            for b in rs[i + 1:]:
                hit = _classify(a, b)
                if hit:
                    found.append((order[hit[0]], a, b, hit))
        found.sort(key=lambda x: (x[0], x[1]["id"], x[2]["id"]))
        for _, a, b, (typ, why, conf, review) in found:
            if per.get(a["id"], 0) >= MAX_PER_REQUIREMENT or per.get(b["id"], 0) >= MAX_PER_REQUIREMENT:
                continue
            per[a["id"]] = per.get(a["id"], 0) + 1
            per[b["id"]] = per.get(b["id"], 0) + 1
            rels.append({"id": f"RR-{len(rels) + 1:03d}", "type": typ, "requirementIds": [a["id"], b["id"]], "rationale": why, "confidence": conf,
                         "reviewStatus": "needs review" if review else "no review needed", "source": src,
                         "evidence": [{"requirementId": x["id"], "text": " ".join(str(x["originalText"]).split())[:160], "ref": (x.get("sources") or [{}])[0]} for x in (a, b)]})
    for a, b in zip(reqs, reqs[1:]):                                   # the source's own order: consecutive requirements of one section follow each other
        wa = next((x.get("where") for x in a.get("sources") or [] if isinstance(x, dict)), None)
        wb = next((x.get("where") for x in b.get("sources") or [] if isinstance(x, dict)), None)
        if _source(a) == _source(b) and wa and wa == wb and not (a.get("parentId") and a.get("parentId") == b.get("parentId")):
            rels.append({"id": f"RR-{len(rels) + 1:03d}", "type": "sequence", "requirementIds": [a["id"], b["id"]], "rationale": f"{b['id']} follows {a['id']} in the same section of the source; the order is the source order",
                         "confidence": "high", "reviewStatus": "no review needed", "source": _source(a),
                         "evidence": [{"requirementId": x["id"], "text": " ".join(str(x["originalText"]).split())[:160], "ref": (x.get("sources") or [{}])[0]} for x in (a, b)]})
    rel_of = {}
    for rr in rels:
        x, y = rr["requirementIds"]
        rel_of.setdefault(x, []).append(y)
        rel_of.setdefault(y, []).append(x)
    for r in reqs:
        r["relatedRequirementIds"] = sorted(set(rel_of.get(r["id"], [])))
    result["requirementRelations"] = rels
    by_type = {}
    for rr in rels:
        by_type[rr["type"]] = by_type.get(rr["type"], 0) + 1
    result.setdefault("clarification", {}).setdefault("summary", {})["requirementRelations"] = {
        "total": len(rels), "byType": by_type, "needingReview": sum(1 for rr in rels if rr["reviewStatus"] == "needs review"),
        "reading": "Relationships within one source. No requirement is merged or removed; overlapping ones are flagged for a person to decide whether they are duplicates, supporting conditions or separate things to build."}


def check(result):
    """Failures: a relationship that points at a requirement that does not exist, or at itself."""
    ids = {r.get("id") for r in result.get("requirements") or []}
    bad = []
    for rr in result.get("requirementRelations") or []:
        a, b = rr["requirementIds"]
        if a not in ids or b not in ids or a == b:
            bad.append(f'{rr.get("id")} relates {a} and {b}, which are not two existing requirements')
    return bad
