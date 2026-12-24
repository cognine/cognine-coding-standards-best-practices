"""Backend helpers for the three requirement skills. Each function is independent: none needs another's output.

  discover()  Requirements Discovery & Clarification   -> normalized inventory + clarification report
  analyze()   Specification Analysis                  -> structured specification + analysis report
  draft_stories()  User Story & AC Finalization        -> DRAFT stories (APPROVED only on an explicit approval)

They work on records (see records.py) from any input; they flag gaps and never invent business content.
"""
import json
import re

from . import archdiag, canonical, classify, features, gapqs, permissions, qpriority, scopeqs, srcdiff, storyctx, storytrace, uigaps
from functools import lru_cache
from .textsim import NEG as _NEG, states_negation as _states_negation, clash_why as _clash_why, concepts as _concepts, numbers as _numbers, unit_clash as _unit_clash, unit_values as _unit_values, record_body as _record_body, strip_comment_head as _strip_comment_head, similarity as _text_similarity, tokens as _tokens
from .records import is_generated_id, states_obligation, describes_behaviour, states_what_happens, REQ_ID, IMPERATIVE
CONTINUATION = storyctx.CONTINUATION
# A heading that only contains other sections ("Functional Requirements", "3. Business Rules"): never an epic, and statements are never grouped by it.
CONTAINER_SECTION = re.compile(r"(?i)^\W*(?:\d+(?:\.\d+)*\.?\s*)?(?:the\s+)?(?:functional|non[- ]?functional|business|system|software|general|other|additional|detailed|core|key)?\s*"
                               r"(?:requirements?|rules?(?:\s+and\s+constraints)?|specifications?|features?|capabilities)(?:\s*\(.*\))?\s*$|^\W*general rules and constraints\b")
MAX_GROUP = 7                                            # statements grouped into one story at most (INVEST: small)
# A section that defines data rather than behaviour (a data model, schema, field list, mapping or glossary): its numbered rows are definitions, never stories by themselves.
_DATA_DEFINITION_SECTION = re.compile(r"(?i)\b(?:data (?:model|dictionary|definitions?|integration|mapping|sources?|structures?)|schemas?|entit(?:y|ies)|fields?|attributes?|tables?|columns?|types? and constants|glossary|definitions?|constants)\b")
# The standard fields of a use-case or requirement template ("Actors: ...", "Preconditions: ..."): part of the numbered item they belong to, never a goal of their own.
_TEMPLATE_FIELD = re.compile(r"(?i)^\s*(?:actors?|roles?|pre-?conditions?|post-?conditions?|triggers?|goal|purpose|notes?|description|summary|priority|status|owner|version)\s*:\s*")


def _numbered_requirement(r, t):
    """True when the document itself numbers a statement as a requirement (FR-12, BR-03, UC-01-04: its own id or its numbered heading's) and it is not a data definition.
    Such a statement states the document's requirement even without a modal verb ("Pagination with page size options: 10, 20, 50", "Search by title or ID"): it is a story candidate.
    Excluded: rows of a data-definition section, and template fields ("Actors: ...") that state no behaviour, which only describe the item they belong to."""
    rid = str(r.get("sourceId") or r.get("id") or "")
    if not rid or is_generated_id(rid) or not REQ_ID.fullmatch(rid.upper()):
        return False
    where = " ".join(str((r.get("ref") or {}).get(k) or "") for k in ("path", "section"))
    if _DATA_DEFINITION_SECTION.search(where):
        return False
    if _TEMPLATE_FIELD.match(t) and not (states_obligation(t) or describes_behaviour(t)):
        return False
    return len(re.findall(r"[A-Za-z]{2,}", t)) >= 3


AC_MATCH = 0.40                                          # a document criterion tied to no requirement is SUGGESTED for the story whose statement it resembles most, at this similarity or above; it is never attached by wording


def _cited_ids(text):
    """Every document id a text cites, upper-case; a shorthand range 'BR-11/12' cites BR-11 and BR-12."""
    t = str(text or "")
    ids = {m.group(0).upper().replace("_", "-").replace(" ", "-") for m in REQ_ID.finditer(t)}
    for m in re.finditer(r"\b([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-)(\d+)((?:/\d+)+)\b", t):
        ids.update(f"{m.group(1)}{n}".upper() for n in m.group(3).strip("/").split("/"))
    return ids


# A labelled line that states the business objective of its section ("Business Objective: Ensure ...", "Goal: ...", "Expected Outcome: ..."): the rank orders the labels by how directly they state value.
_OBJECTIVE_LINE = re.compile(r"(?i)^\W*(?P<label>business objectives?|objectives?|business goals?|goals?|business value|benefits?|expected outcomes?|purpose|business requirements?|business needs?)\s*:\s*(?P<body>\S.{8,})$")
_OBJECTIVE_RANK = (("objective", 0), ("goal", 1), ("value", 2), ("benefit", 2), ("outcome", 3), ("purpose", 4), ("need", 5), ("requirement", 5))   # a stated business need is the weakest


def _section_objectives(inv):
    """{section heading: {id, text, label}}: the objective each section of the document states for itself, in its own words (the most direct label wins, then the first)."""
    out = {}
    for e in inv:
        m = _OBJECTIVE_LINE.match(" ".join(str(e.get("originalText") or "").split()))
        sec = str((e.get("ref") or {}).get("section") or "").strip()
        if not m or not sec:
            continue
        rank = next((n for w, n in _OBJECTIVE_RANK if w in m.group("label").lower()), 9)
        if sec not in out or rank < out[sec]["rank"]:
            out[sec] = {"id": e.get("bizId") or e["id"], "text": m.group("body").strip().rstrip("."), "label": m.group("label").strip(), "rank": rank, "source": e.get("source")}
    return out


def _clause(text):
    t = str(text or "").strip().rstrip(".")
    return t[:1].lower() + t[1:] if t[1:2].islower() else t


def _section_chain(r):
    """The statement's own section, then each heading above it (nearest first)."""
    ref = r.get("ref") or {}
    return [c for c in [str(ref.get("section") or "").strip()] + [x.strip() for x in reversed(str(ref.get("path") or "").split(" > ")[:-1])] if c]


def derive_benefit(r, context, sec_obj, outcomes, common, own_ids=(), stated=""):
    """The business benefit of a story whose source states no "so that", derived (never invented) and always unconfirmed -> {benefit, basis, source, candidates}.
    1. the objective the statement's own section states (else the nearest section above it that states one);
    2. else the ONE business objective the document itself ties to the story: the requirement cites the objective's id, or the objective cites the requirement's (`own_ids`).
    Objectives that only share words with the story (two or more distinguishing ones) are returned as `candidates` for the Product Owner: similar wording never picks one."""
    for sec in _section_chain(r):
        o = sec_obj.get(sec)
        if o and (not o.get("source") or not r.get("source") or o["source"] == r["source"]):      # a heading of the same name in another document states nothing about this one
            return {"benefit": f"it meets the stated {'business need' if o['rank'] >= 5 else 'objective'}: {_clause(o['text'])}", "source": {"id": o["id"], "text": o["text"]},
                    "basis": f"derived: the {o['label'].lower()} stated for '{sec}' ({o['id']})", "candidates": []}
    none = {"benefit": "", "source": None, "basis": "", "candidates": []}
    if not outcomes:
        return none
    cited, mine = _cited_ids(stated), {str(x).upper() for x in own_ids}
    tied = {}
    for o in outcomes:
        oid = str(o.get("id") or "").upper()
        if oid and not is_generated_id(oid) and not o.get("generatedId") and oid in cited:
            tied.setdefault(oid, (o, f"the requirement cites {o['id']}"))
        elif mine & _cited_ids(o.get("text")):
            tied.setdefault(oid or str(o.get("text")), (o, f"the objective cites {', '.join(sorted(mine & _cited_ids(o.get('text'))))}"))
    if len(tied) == 1:
        o, why = next(iter(tied.values()))
        return {"benefit": f"it supports the business objective{' ' + o['id'] if o.get('id') else ''}: {_clause(storyctx.outcome_clause(storyctx.strip_id_lead(str(o.get('text') or ''))))}", "source": {"id": o.get("id"), "text": o.get("text")},
                "basis": f"derived: {why}", "candidates": []}
    if tied:
        return {**none, "candidates": [o for o, _ in tied.values()]}
    if common is None:
        return none
    ctx = storyctx._stems(context) - set(common)
    scored = sorted(((len(ctx & (storyctx._stems(o.get("text")) - set(common))), n, o) for n, o in enumerate(outcomes)), key=lambda x: (-x[0], x[1]))
    if not scored or scored[0][0] < 2:
        return none
    return {**none, "candidates": [o for k, _, o in scored if k == scored[0][0]]}


def _stated_under(e, lead_ids, lead_secs):
    """{story index: why} for a criterion the document places under a requirement: below a heading that carries the requirement's id, or in the very section of exactly one story."""
    for sec in _section_chain(e):
        m = REQ_ID.match(sec)
        if m:
            key = m.group(0).upper().replace("_", "-").replace(" ", "-")
            hit = {i: f"stated under {key}" for i, ids in lead_ids.items() if key in ids}
            if hit:
                return hit
    here = (e["source"], str((e.get("ref") or {}).get("section") or "").strip())
    own = [i for i, secs in lead_secs.items() if here in secs]
    return {own[0]: f"stated in the same section ('{here[1]}')"} if here[1] and len(own) == 1 and not CONTAINER_SECTION.match(here[1]) else {}


def _numbered_heading_key(r):
    """The id of the numbered heading a statement sits under and whose id it extends ('UC-01' for UC-01-04 under 'UC-01: Peer review'), else ''."""
    m = REQ_ID.match(str((r.get("ref") or {}).get("section") or "").strip())
    key = m.group(0).upper() if m else ""
    rid = str(r.get("sourceId") or r.get("id") or "").upper()
    return key if key and (rid == key or rid.startswith(key + "-")) else ""


VAGUE = ["fast", "quick", "quickly", "slow", "user-friendly", "user friendly", "easy", "easily", "simple", "secure", "robust", "scalable", "flexible",
         "appropriate", "adequate", "reasonable", "as needed", "as required", "etc", "and so on", "if possible", "where possible", "efficient", "efficiently",
         "intuitive", "modern", "seamless", "minimal", "optimal", "best", "high performance", "large", "small", "many", "few", "soon", "timely"]
VAGUE_RX = re.compile(r"\b(" + "|".join(re.escape(v) for v in VAGUE) + r")\b", re.I)
TBD_RX = re.compile(r"\b(tbd|tbc|to be (?:decided|determined|confirmed|defined)|\?\?+|n/a yet|placeholder)\b", re.I)
ASSUME_RX = re.compile(r"\b(assum(?:e|es|ed|ing|ption)|presumably|probably|likely|supposedly)\b", re.I)
ABSOLUTE_RX = re.compile(r"\b(always|never|all users|every user|any user|100%|all cases|no exceptions)\b", re.I)
MODAL_RX = re.compile(r"\b(shall|must|should|will|can|may|needs? to|has to)\b", re.I)
NFR_RX = re.compile(r"\b(performance|response time|latency|throughput|within \d+|seconds?|availability|uptime|security|encrypt\w*|authenticat\w*|authoriz\w*|password|audit|log(?:ging)?|accessib\w+|wcag|usability|compatib\w+|browser|scalab\w+|concurrent|backup|recover\w*|compliance|gdpr|hipaa|retention|localization)\b", re.I)
RULE_RX = re.compile(r"\b(between|range|within|if|when|unless|only if|otherwise|calculated|calculate|formula|at least|at most|maximum|minimum|no more than|exceeds?|greater than|less than|must not|cannot)\b", re.I)
# Only explicit dependency language. Sequencing words (before, after, once, following, based on, requires) describe an order or a precondition inside one
# behaviour ("cancel before any reviewer starts"), not a dependency on another item, so they no longer raise a dependency hint.
DEP_RX = re.compile(r"\b(depends? on|dependent on|depend(?:s|ing)? upon|dependenc(?:y|ies)|prerequisites?|relies on|reliant on|blocked by|only after)\b", re.I)
GWT_RX = re.compile(r"\bgiven\b.*\bwhen\b.*\bthen\b", re.I | re.S)
# An acceptance criterion also written "Given ..., then ...", "When ..., then ..." or "If ..., then ..." at the start of the statement.
CRITERION_RX = re.compile(r"^(?:[^|]*\|)*\s*(?:given|when|if)\b.*?\bthen\b", re.I | re.S)   # at the start of the statement or of a "|" field (rows carry "ID | type | text")
# A labelled record row ("Control field: Owner | Record: [..]", "Item: X-1 | Status: Blocked"): two or more "Label: value" fields. It states what it
# is by its shape (no fixed list of labels), so it is not read as a requirement sentence.
# A user story is recognised by its shape ("As a <role>, I want ..."), not by the ID it carries.
STORY_RX = re.compile(r"\bas an? [^.;|]{1,140}?,?\s+i (?:want|need|would like)\b", re.I)
FIELD_RX = re.compile(r"^\s*[A-Za-z][A-Za-z /&-]{1,40}:\s*\S")

# --- Requirements Discovery's own cross-statement comparison ---------------------------------------------------------------------------------------------------------
# Discovery reports potential duplicates and potential conflicts between the statements it extracted. That is Discovery's own check (it must not call another skill's engine),
# built from the neutral text helpers only. Its cut-offs and rules are kept exactly as they were, so its output does not change.
_EXACT, _NEAR, _OVERLAP, _CONFLICT = "exact-duplicate", "near-duplicate", "overlapping-coverage", "conflicting-content"
_NEAR_T, _OVERLAP_T, _CONFLICT_T = 0.88, 0.62, 0.60
_CONFLICT_WHY = "same subject but different or opposite expected outcome: a human must decide which is right"


def _brief(r):
    return {"id": r["id"], "type": r["type"], "title": r["title"][:120], "source": r["source"], "ref": r["ref"]}


# "Stage 1" / "Stage 2", "Step 3" / "Step 4", "Option A" / "Option B": the label that numbers parallel items. Two statements that differ only in that label are siblings (two fields of one data
# model, two steps of one flow), not a contradiction. A different quantity ("within 2 seconds" / "within 5 seconds") is not a label and still counts.
_ORDINAL_LABEL = re.compile(r"\b(stage|step|phase|level|tier|part|section|chapter|page|screen|tab|item|option|row|column|line|group|class|grade|wave|round|flow|type|category|region|zone|slot|lane)\s*(?:#|no\.?)?\s*(\d+|[a-z])\b", re.I)
_BLOB_CHARS = 1000      # a whole pasted document or note held as one statement is never compared word by word with a single requirement


def _label_only_difference(ta, tb):
    """True when the two texts are the same once the number or letter of an ordinal label ("Stage 1" / "Stage 2") is taken out."""
    na, nb = _ORDINAL_LABEL.sub(lambda m: m.group(1).lower() + " #", ta.lower()), _ORDINAL_LABEL.sub(lambda m: m.group(1).lower() + " #", tb.lower())
    return na != ta.lower() and " ".join(na.split()) == " ".join(nb.split())


@lru_cache(maxsize=200000)
def _similarity(a, b):
    """textsim.similarity, remembered per pair of texts: a record whose title is its whole text is compared once, not twice (DS-010). The value is the same."""
    return _text_similarity(a, b)


def _compare_statements(a, b):
    """One pair of statements -> {category, similarity, left, right, evidence.differingValues, rationale} or None."""
    body_a, body_b = _record_body(a), _record_body(b)
    if len(body_a) > _BLOB_CHARS or len(body_b) > _BLOB_CHARS:
        return None
    if _label_only_difference(body_a, body_b):
        return None                                                     # parallel items numbered by a label: siblings, not a conflict or a duplicate
    ta, tb = _tokens(body_a), _tokens(body_b)
    if not ta or not tb or a.get("type") == "metadata" or b.get("type") == "metadata" or not (ta & tb):
        return None
    body_sim, title_sim = _similarity(body_a, body_b), _similarity(_strip_comment_head(a["title"]), _strip_comment_head(b["title"]))
    exp_a, exp_b = a["expected"], b["expected"]
    exp_sim = _similarity(exp_a, exp_b) if exp_a and exp_b else None
    sim = max(body_sim, title_sim * 0.95 if a["type"] != "test-case" else 0)
    from .model import norm
    if norm(body_a) == norm(body_b) and norm(exp_a) == norm(exp_b) and a["type"] == b["type"]:
        cat, sim = _EXACT, 1.0
    elif title_sim >= _CONFLICT_T and exp_sim is not None and exp_sim < 0.4:
        cat, sim = _CONFLICT, max(title_sim, body_sim)
    elif title_sim >= _CONFLICT_T and _states_negation(exp_a or a["text"]) != _states_negation(exp_b or b["text"]) and (exp_a or a["text"]) and (exp_b or b["text"]) and body_sim >= _CONFLICT_T:
        cat, sim = _CONFLICT, body_sim
    elif sim >= _NEAR_T:
        cat = _NEAR
    elif sim >= _OVERLAP_T:
        cat = _OVERLAP
    elif len(_concepts(body_a)) >= 3 and _concepts(body_a) == _concepts(body_b):
        cat = _NEAR                         # the same meaning terms in other words or another order: reported for review (the deduplication engine does the same)
    else:
        return None
    na, nb = _numbers(REQ_ID.sub(" ", body_a + " " + exp_a)), _numbers(REQ_ID.sub(" ", body_b + " " + exp_b))      # DS-008: a record's own id label ("FR-155:") is not a value that differs
    unique_values = sorted(set(na) ^ set(nb))
    if a["type"] != b["type"] and cat in (_EXACT, _NEAR) and not unique_values:
        cat = _OVERLAP                      # a requirement and the story or test that realises it legitimately share wording: a relationship, not a duplicate
    clash = _unit_clash(REQ_ID.sub(" ", body_a + " " + exp_a), REQ_ID.sub(" ", body_b + " " + exp_b)) if cat in (_NEAR, _OVERLAP) and "test-case" not in (a["type"], b["type"]) and "test-scenario" not in (a["type"], b["type"]) else []
    if clash:
        cat = _CONFLICT                     # the same subject with a different number of the same unit (the deduplication engine labels it the same way)
    return {"category": cat, "similarity": sim, "left": _brief(a), "right": _brief(b), "evidence": {"differingValues": unique_values},
            "rationale": _clash_why(clash) if clash else _CONFLICT_WHY if cat == _CONFLICT else ""}


def _same_table_rows(a, b):
    """True for two labelled rows ("Label: value | Label: value") of the same table of the same source: sibling rows, never a duplicate or a contradiction of each other."""
    ra, rb = a.get("ref") or {}, b.get("ref") or {}
    return bool(ra.get("row") and rb.get("row") and a["source"] == b["source"] and ra.get("section") == rb.get("section") and ra.get("path") == rb.get("path")
                and _is_record_row(a["text"] or a["title"]) and _is_record_row(b["text"] or b["title"]))


_LOW_SIM = 0.599        # every category below needs a body or a title similarity of at least 0.6 (rounded to 3 places): nothing under this bound can produce a finding


def _features(r):
    """What the pair filter needs of one statement, computed once: comparable body, word sets and character counts of body and title."""
    from collections import Counter
    from .model import norm
    body = _record_body(r)
    title = _strip_comment_head(r["title"])                       # the same title _compare_statements compares, so the filter stays a proof
    nb, nt = norm(body), norm(title)
    return {"tok": _tokens(body), "ttok": _tokens(title), "nb": nb, "nt": nt, "cb": Counter(nb), "ct": Counter(nt), "pb": _char_masks(nb), "pt": _char_masks(nt), "rb": len(body), "rt": len(title), "meta": r.get("type") == "metadata"}


def _could_be_alike(ta, tb, ca, cb, na, pmb, la, lb, raw_len):
    """False only when the text similarity (textsim.similarity) of two texts is PROVABLY below _LOW_SIM; True when it might reach it. The similarity is max(jaccard, 0.5 * jaccard + 0.5 * seq)
    where seq (difflib's ratio) is at most 2 * (characters the two strings share, counted with multiplicity) / (len a + len b), so a pair is dropped only on a proof, never on a guess:
    the findings are exactly those of the all-pairs comparison."""
    if not ta or not tb:
        return False
    jac = len(ta & tb) / len(ta | tb)
    if jac >= _LOW_SIM:
        return True
    if 0.5 * jac + 0.5 < _LOW_SIM:
        return False                                                       # even a perfect sequence ratio could not lift it
    if raw_len >= 4000:
        return False                                                       # long texts use the word overlap alone
    if not (la + lb):
        return False
    shared = sum((ca & cb).values())
    if 0.5 * jac + 0.5 * (2.0 * shared / (la + lb)) < _LOW_SIM - 1e-9:
        return False
    # difflib's matching blocks are a common subsequence of the two strings, so their total is at most the longest common subsequence (exact, bit-parallel): a tighter proof than the character counts
    return 0.5 * jac + 0.5 * (2.0 * _lcs_len(na, pmb, lb) / (la + lb)) >= _LOW_SIM - 1e-9


def _char_masks(s):
    """char -> bit mask of its positions in s (for _lcs_len)."""
    pm = {}
    for i, ch in enumerate(s):
        pm[ch] = pm.get(ch, 0) | (1 << i)
    return pm


def _lcs_len(a, pm_b, m):
    """Length of the longest common subsequence of a and b (m = len(b), pm_b = _char_masks(b)): the bit-vector algorithm of Hyyro (2004), exact."""
    full = (1 << m) - 1
    v = full
    for ch in a:
        u = v & pm_b.get(ch, 0)
        v = ((v + u) | (v - u)) & full
    return m - bin(v).count("1")


def _comparable_pair(fa, fb):
    """True when _compare_statements(a, b) could return a finding: a cheap necessary condition built from the same inputs, so skipping a pair that fails it cannot change the result."""
    if fa["rb"] > _BLOB_CHARS or fb["rb"] > _BLOB_CHARS or fa["meta"] or fb["meta"] or not fa["tok"] or not fb["tok"] or not (fa["tok"] & fb["tok"]):
        return False
    if _could_be_alike(fa["tok"], fb["tok"], fa["cb"], fb["cb"], fa["nb"], fb["pb"], len(fa["nb"]), len(fb["nb"]), fa["rb"] + fb["rb"]):
        return True
    return _could_be_alike(fa["ttok"], fb["ttok"], fa["ct"], fb["ct"], fa["nt"], fb["pt"], len(fa["nt"]), len(fb["nt"]), fa["rt"] + fb["rt"])


def _statement_findings_allpairs(stmts):
    """Reference implementation: every pair, no filter. Kept to prove the filtered version (below) gives exactly the same findings (see test_ws_a4_discovery_scale)."""
    return _pair_search(stmts, prune=False)


def _statement_findings(stmts):
    return _pair_search(stmts, prune=True)


def _pair_search(stmts, prune):
    """Every comparable pair within the statements, most similar first. Records read from a screen (a control and its label) are never compared with each other: two different controls are not a contradiction.
    A pair whose texts cannot reach any similarity cut-off (a proof on word overlap and difflib's quick ratio, see _could_be_alike) is skipped before the expensive comparison (DS-010)."""
    stmts = [x for x in stmts if not x.get("uiDerived")]
    feats = [_features(x) for x in stmts] if prune else None
    found = []
    for i in range(len(stmts)):
        for j in range(i + 1, len(stmts)):
            a, b = stmts[i], stmts[j]
            if a is b or (a["artifact"] == b["artifact"] and a["id"] == b["id"] and a["ref"] == b["ref"]):
                continue
            if prune and not _comparable_pair(feats[i], feats[j]):
                continue
            if _same_table_rows(a, b):
                continue                                                # two rows of one table are two different items by design (a matrix of actions, a list of statuses)
            f = _compare_statements(a, b)
            if f:
                found.append(f)
    found.sort(key=lambda f: (-f["similarity"], f["left"]["id"]))
    return found


def _is_record_row(t):
    return sum(1 for seg in str(t).split("|") if FIELD_RX.match(seg)) >= 2


def _is_empty_record_row(r):
    """A labelled row that carries NO business content (document control, an empty sign-off line): the only labelled rows that are set aside. A labelled table row that states a
    requirement, a story or a flow (every row of a workbook read as 'Label: value | Label: value') carries content and is processed, using Discovery's own row reading.
    Rows of an actors table and of a state model, and decision and dependency records, are structure or open decisions, not behaviour to build a story for, so they stay set aside as before."""
    if not _is_record_row(r["text"] or r["title"]):
        return False
    row = classify._row_entry(r)
    return row is None or row[2] in (classify.ACTOR_ROW, classify.STATE_ROW, classify.STATUS_ROW) or row[0] in (classify.UD, classify.DEP)


def _status_rule_sentence(r):
    """A status-table row as the rule it states, in the row's own values ("Status: Shipped | Current condition: X" -> "Status is Shipped when Current condition: X."),
    so the rows of one table read as the conditions of one story instead of pipe-joined cells (milestone-run issues 14-16). None when the row is not a status rule."""
    row = classify._row_entry(r)
    if row is None or row[2] != classify.STATUS_ROW:
        return None
    f = classify._fields(r["text"] or r["title"])
    if len(f) < 2:
        return None
    key = next((k for k in f if re.search(r"\b(?:status|state)\b", k)), None)
    if not key or not str(f[key]).strip():
        return None
    rest = "; ".join(f"{k[:1].upper() + k[1:]}: {str(v).strip().rstrip('.')}" for k, v in f.items() if k != key and str(v).strip())
    return f"{key[:1].upper() + key[1:]} is {str(f[key]).strip().rstrip('.')} when {rest}." if rest else None


def _status_table_story(r, first):
    """Title and capability of the story that holds the rows of one status table, from the table's own heading and status column ("3.1 Assembly", "Status")."""
    sec = str((r.get("ref") or {}).get("section") or "").strip()
    subject = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", sec).strip()
    m = re.match(r"^(?P<k>.+?) is .+? when ", first)
    if not subject or not m:
        return None
    key = m.group("k").strip()
    return {"title": f"{subject}: {key.lower()} rules", "capability": f"{key[:1].lower() + key[1:]} of each {subject} follows the conditions listed in section {sec}",
            "basis": f"derived: the status table of section {sec}, one acceptance criterion per row"}


def _k(r):
    """The record's own unique key: the plugin-generated `uid`. Never the document's ID (it can repeat or be missing)."""
    return r.get("uid") or r["id"]


def _parents(stmts):
    """child key -> parent key, from the document's structure: a criterion belongs to the statement before it in the same source, whatever IDs either carries."""
    out, current, source = {}, None, None
    for r in stmts:
        t = r["text"] or r["title"]
        if r["source"] != source:
            current, source = None, r["source"]
        if _is_record_row(t):
            continue
        if r["type"] == "acceptance-criterion" or CRITERION_RX.match(t):
            if current is not None and (r.get("ref") or {}).get("section") == (current.get("ref") or {}).get("section"):
                out[_k(r)] = _k(current)
        else:
            current = r
    return out


def _ref(r):
    return {"id": r["id"], "source": r["source"], "ref": r["ref"]}


def _side(brief, by_key):
    """One side of a duplicate or conflict: id, wording, source and reference, plus the run input it came from when known (so both references stay visible)."""
    rec = by_key.get((brief.get("id"), brief.get("source"), json.dumps(brief.get("ref"), sort_keys=True, default=str)), {})
    out = {k: brief[k] for k in ("id", "source", "ref") if k in brief}
    out["text"] = (rec.get("text") or rec.get("title") or brief.get("title", ""))[:300]
    if rec.get("inputId"):
        out["inputId"] = rec["inputId"]
    return out


def apply_authority(conflicts, authoritative_ids):
    """Record, per potential conflict, which side the USER declared authoritative (an input flagged authoritative in the run). It never picks one itself:
    a conflict stays `unresolved` unless exactly one side comes from an authoritative input."""
    auth = set(authoritative_ids or [])
    for c in conflicts:
        # discovery keeps each side as a record in left/right; analysis keeps the id there and the record in leftSide/rightSide
        pair = [c.get(k + "Side") if isinstance(c.get(k), str) else c.get(k) for k in ("left", "right")]
        sides = [(s or {}).get("inputId") if isinstance(s, dict) else None for s in pair]
        winners = [i for i in sides if i in auth]
        if len(winners) == 1 and sides[0] != sides[1]:
            c["authority"], c["status"] = winners[0], "authority-chosen-by-user"
    return conflicts


DENY_RX = re.compile(r"\b(reject\w*|prevent\w*|den(?:y|ied|ies)|block\w*|cannot|can ?not|must not|not (?:be )?allowed|unauthori[sz]ed|only|required|mandatory|invalid|out of scope|locked)\b", re.I)
OUTCOME_RX = re.compile(r"\b(display|show|return|redirect|save|send|create|update|delete|reject|allow|prevent|calculate|log|notify|open|close|enable|disable|within|contain|match|move|change|become|activate|approve|submit|cancel|assign|mark|record|store|appear|receive|trigger|lock|unlock|deny|denied|blocked|visible|be (?:able|shown|visible|displayed)|not be)\w*", re.I)
STRUCTURED_RX = re.compile(r"^" + REQ_ID.pattern, re.I)      # a record the source labels with an id of its own
STOP = {"the", "a", "an", "and", "or", "of", "to", "is", "be", "for", "in", "on", "by", "with", "that", "this", "are", "can", "must", "only", "user", "users"}


def _structured(r):
    """A record the source itself labels (FR/BR/US/AC id, an acceptance criterion, a Given/When/Then text): it states what it is, so it is not asked 'is this a requirement?'"""
    t = r["text"] or r["title"]
    return r["type"] in ("acceptance-criterion", "user-story") or (r.get("fields") or {}).get("origin") == "ui mockup to be built" or bool(STORY_RX.search(t)) or bool(GWT_RX.search(t)) or bool(CRITERION_RX.match(t)) or bool(r.get("ac")) or "row" in (r.get("ref") or {})   # a table row sits under a labelled section


def _words(r):
    return set(re.findall(r"[a-z]{3,}", (r["text"] or r["title"]).lower())) - STOP


def decision_conflicts(stmts):
    """Open decisions (statements under a heading that says blocked, open or unresolved) that a confirmed rule (a statement under a heading that says confirmed) answers: same subject
    (shared wording), different decision status. Reported as a conflict for a human to resolve, never resolved here."""
    status = lambda r: (r.get("fields") or {}).get("decisionStatus")
    blocked = [r for r in stmts if status(r) == "unresolved"]
    rules = [r for r in stmts if status(r) == "confirmed"]
    out = []
    for d in blocked:
        dt = _words(d)
        for b in rules:
            bt = _words(b)
            shared = dt & bt
            if dt and bt and len(shared) >= 2 and len(shared) / min(len(dt), len(bt)) >= 0.4:
                out.append({"left": d["id"], "right": b["id"], "kind": "decision-status-conflict", "status": "unresolved", "authority": None,
                            "why": f"{d['id']} is a blocked/open backlog decision but {b['id']} states a confirmed rule on the same subject (shared wording: {', '.join(sorted(shared)[:6])}): confirm which is current",
                            "leftSide": {"id": d["id"], "source": d["source"], "ref": d["ref"], "text": (d["text"] or d["title"])[:300]},
                            "rightSide": {"id": b["id"], "source": b["source"], "ref": b["ref"], "text": (b["text"] or b["title"])[:300]}})
    return out


_QUANTITY = re.compile(r"(?<![\w.-])(\d+(?:[.,]\d+)?)\s*(%|[A-Za-z]{2,})")
_FUNCTION = set("the a an and or of to is are was were be been being it its this that these those from into than then when if while whether with by at as for in on can could should would shall will may might must do does did has have had".split())


def _content_order(text):
    """The meaning-bearing words of a statement in reading order, each reduced to a short stem; numbers, their units and function words are left out."""
    t = REQ_ID.sub(" ", str(text or ""))
    t = _QUANTITY.sub(" ", t)
    out = []
    for w in re.findall(r"[a-z]{3,}", t.lower()):
        s = w.rstrip("s")[:6]
        if w not in _FUNCTION and s not in out:
            out.append(s)
    return out


def _quantities(text):
    """textsim.unit_values of a statement, its own id label ("FR-12") left out."""
    return _unit_values(REQ_ID.sub(" ", str(text or "")))


def quantity_conflicts(stmts, reported=()):
    """Two statements about the SAME subject that give a different number of the SAME unit ("... after 30 days" / "... never before 60 days"). The subject is the same when each statement's
    leading content word (its grammatical subject, in reading order) is a word of the other and at least two content words are shared; the unit is whatever word follows the number.
    Which of the two is right, or whether both can hold, is for a person to decide: the pair is only reported, with both statements' wording and references. -> list of conflict dicts.
    `reported` holds (id, id) pairs another check has already reported."""
    cand = []
    for r in stmts:
        t = _strip_comment_head(r["text"] or r["title"] or "")
        if r.get("uiDerived") or len(t) > _BLOB_CHARS or _URL_RX.search(t) or _STAMP_RX.search(t):
            continue
        q, c = _quantities(t), _content_order(t)
        if q and len(c) >= 2:
            cand.append((r, q, c))
    out = []
    for i in range(len(cand)):
        for j in range(i + 1, len(cand)):
            (a, qa, ca), (b, qb, cb) = cand[i], cand[j]
            if (a["id"], b["id"]) in reported or (b["id"], a["id"]) in reported or _same_table_rows(a, b):
                continue
            if ca[0] not in cb or cb[0] not in ca or len(set(ca) & set(cb)) < 2:
                continue
            differ = sorted((qa[u] | qb[u])[n] for u in set(qa) & set(qb) for n in (qa[u].keys() ^ qb[u].keys()))      # numbers of a shared unit that only one side states
            if not differ:
                continue
            out.append({"left": a, "right": b, "differingValues": differ})
    return out


def _statements(recs):
    return [r for r in recs if r["type"] in ("requirement", "statement", "user-story", "specification", "acceptance-criterion", "api-operation") and (r["text"] or r["title"])]


def _excluded(recs):
    """What was NOT counted as a requirement, with the reason (kept so the run report can show it without opening any other file)."""
    items, ui = [], 0
    for r in recs:
        if r["type"] in ("metadata", "unclassified", "diagram"):
            items.append({"id": r["id"], "text": (r["text"] or r["title"])[:300], "type": r["type"], "source": r["source"], "ref": r["ref"],
                          "reason": (r.get("fields") or {}).get("interpretation") or "not a requirement statement"})
        elif r["type"] in ("ui-element", "component", "connection"):
            ui += 1
    return {"items": items, "uiObservations": ui,
            "uiNote": "UI controls observed in the browser are visual evidence, not requirements; they are kept as evidence and never counted as statements" if ui else ""}


def _with_record_rows(excl, rows):
    for r in rows:
        excl["items"].append({"id": r["id"], "text": (r["text"] or r["title"])[:300], "type": "record-row", "source": r["source"], "ref": r["ref"],
                              "reason": "labelled record row (Label: value fields, such as document control or a decision backlog): not a requirement statement"})
    return excl


def _separate_sources(recs):
    """A screen name used by two different UI sources ("Reviews Queue" in a running app and in a mockup) must not become one screen: it is renamed "<name> (<source label>)" in every record of
    that source, and the original name is kept in `baseScreen` so the sources can be compared screen by screen. Names used by one source only are left as they are."""
    ui = [r for r in recs if r["type"] in uigaps.UI_TYPES or r["type"] == "ui-malformed"]
    seen = {}
    for r in ui:
        name = uigaps._screen(r)
        if name:
            seen.setdefault(name, set()).add(r["source"])
    clash = {n for n, srcs in seen.items() if len(srcs) > 1}
    ui_ids = {id(r) for r in ui}
    out = []
    for r in recs:
        f = r.get("fields") or {}
        name = uigaps._screen(r) if id(r) in ui_ids else ""
        if name:
            r = dict(r, fields={**f, "baseScreen": name}, ref=dict(r.get("ref") or {}))
            if name in clash:
                label = str(f.get("sourceLabel") or r["source"]).strip()
                r["ref"]["screen"] = f"{name} ({label})"
        out.append(r)
    return out


_COUNTER_LIST = re.compile(r"^(?:[A-Za-z][A-Za-z /&-]*?\s+\d{1,6})(?:\s*[,;]\s*[A-Za-z][A-Za-z /&-]*?\s+\d{1,6})+\W*$")
_PERSON_NOTE = re.compile(r"\s*,?\s*(?-i:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\s*(?=\))")


def observed_label(label):
    """What a screen shows is a label plus data of the moment. The data is not the requirement: live counters ("Action Required 18, Awaiting Dev 1") keep their names and lose their numbers, and a person's
    name shown in a label ("(read-only, Jane Doe)") is dropped, so a requirement never carries a count or a name that only describes who was logged in and what was on the screen that day."""
    t = " ".join(str(label or "").split())
    head, sep, rest = t.partition(": ")
    if sep and _COUNTER_LIST.match(rest):
        rest = ", ".join(re.sub(r"\s+\d{1,6}$", "", part.strip()) for part in re.split(r"\s*[,;]\s*", rest.rstrip(" .")))
        t = f"{head}: {rest}"
    elif _COUNTER_LIST.match(t):
        t = ", ".join(re.sub(r"\s+\d{1,6}$", "", part.strip()) for part in re.split(r"\s*[,;]\s*", t.rstrip(" .")))
    return _PERSON_NOTE.sub("", t) if "(" in t else t


def _ui_requirements(recs):
    """UI the person said is a mockup TO BE BUILT: every observed control, field and text becomes a requirement statement of the screen it sits on. The wording is built only from what
    was observed (screen, role, label, the documented text); nothing is added, and each keeps its evidence class and screen reference."""
    out = []
    for r in recs:
        if r["type"] not in ("ui-element", "component"):
            continue
        f = r.get("fields") or {}
        screen = str((r.get("ref") or {}).get("screen") or "").strip()
        label = observed_label((r["text"] or r["title"]).strip())
        text = f"{screen + ': ' if screen else ''}{f.get('role') or 'element'} '{label}'" + (f" ({f['documentedText']})" if f.get("documentedText") else "")
        d = dict(r)
        d.update(type="requirement", text=text, title=text[:80], uiDerived=True)
        d["fields"] = {**f, "origin": "ui mockup to be built"}
        out.append(d)
    out += _printed_notes(recs)
    return out


def _printed_notes(recs):
    """A sentence the screen itself prints (a note, a message, an empty-state text) is a statement of that screen, not only page text: "Each request is independent", "Previous findings are always retained".
    Only sentences that state something (a behaviour word, five words or more) are taken, each once, with the screen it was printed on."""
    from .htmlui import BEHAVIOUR
    out, seen = [], set()
    for r in recs:
        if r["type"] != "ui-pagetext":
            continue
        screen = str((r.get("ref") or {}).get("screen") or "").strip()
        for part in re.split(r"(?<=[.!?])\s+|\n+", str(r["text"] or "")):
            t = " ".join(part.split()).strip()
            if len(t.split()) < 5 or not BEHAVIOUR.search(t) or t.lower() in seen:
                continue
            seen.add(t.lower())
            d = dict(r)
            d.update(type="requirement", text=t, title=t[:80], uiDerived=True)
            d["fields"] = {**(r.get("fields") or {}), "origin": "ui mockup to be built", "printedNote": True}
            d["ref"] = {**(r.get("ref") or {}), "screen": screen, "element": "printed text"}
            out.append(d)
    return out


def _unique_ids(recs):
    """A record's `id` is unique within the discovery output: a repeated id (R2 used by two tables, or a document that uses one id twice) keeps its first holder and gives the next ones
    `<id>-D<n>`. The document's own id is never lost: it stays in `sourceId` (so bizId and every citation still show it) and the repeat is raised as a question."""
    seen, out = {}, []
    for r in recs:
        i = r.get("id")
        if i in seen:
            seen[i] += 1
            r = dict(r, id=f"{i}-D{seen[i]}")
            r.setdefault("sourceId", "" if is_generated_id(i) else str(i))
        else:
            seen[i] = 1
            if "sourceId" not in r:
                r = dict(r, sourceId="" if is_generated_id(i) else str(i or ""))
        out.append(r)
    return out


def _source_ids(recs):
    """(reserved, defined): `reserved` = every id token any source uses, anywhere (a generated display id never takes one); `defined` = the ids the sources define, that is a record that
    carries an id of its own (a table row or a paragraph that starts with it). Metadata and unclassified evidence is not a definition."""
    reserved, defined = set(), set()
    for r in recs:
        if r["type"] in uigaps.UI_TYPES or r["type"] == "ui-malformed":
            continue
        txt = f"{r.get('title') or ''} {r.get('text') or ''}"
        reserved.update(m.group(0).upper() for m in REQ_ID.finditer(txt))
        sid = str(r.get("sourceId") or "").strip()
        if sid:
            reserved.add(sid.upper())
            if r["type"] not in ("metadata", "unclassified") and REQ_ID.fullmatch(sid):
                defined.add(sid.upper())
    return reserved, defined


def _is_titleish(text, ref=None, source=""):
    """A short line is an item title only when it reads as one. In a Markdown source (which has real headings) a title is a heading: the line equals its own section name. In other
    sources it has words and no colon, arrow, dash separator or code fence (a lead-in such as "Fill in:", a "Where: ..." line, a drawn status flow and a code fence are not titles)."""
    t = " ".join(str(text).split())
    sec = " ".join(str((ref or {}).get("section") or "").split())
    if sec and t == sec:
        return True
    if str(source).lower().endswith((".md", ".markdown")):
        return False
    return bool(re.search(r"[A-Za-z]{2}", t)) and ":" not in t and not any(a in t for a in "→←↑↓—–") and not t.startswith(("```", "~~~", "---", "***", "-", "*", "|"))


_URL_RX = re.compile(r"https?://|www\.", re.I)
_STAMP_RX = re.compile(r"\b\d{1,2}:\d{2}\s*(?:AM|PM)\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s*\d{4}\b", re.I)


def _row_subject(text):
    """The subject of a labelled row: its first "Label: value" pair ("Status: In Fabrication | ..." -> ("status", "in fabrication")), or None."""
    first = str(text or "").split(" | ", 1)[0]
    m = re.match(r"^\s*([A-Za-z][\w ()/.-]{0,40}?):\s*(.+?)\s*$", first)
    return (m.group(1).strip().lower(), " ".join(m.group(2).lower().split())) if m and " | " in str(text) else None


def _is_proposal(r):
    """A statement the document puts forward rather than states: under a heading that proposes, or labelled as a proposal ("Proposed rule: ...")."""
    path = str((r.get("ref") or {}).get("path") or (r.get("ref") or {}).get("section") or "")
    return bool(classify.PROPOSED_HEADING.search(path) or re.search(r"(?i)(?:^|\|\s)proposed(?: [a-z]+)?\s*:", str(r.get("text") or r.get("title") or "")))


def _proposes_change(a, b):
    """True when exactly one side is a proposal: it differs from the current rule because it proposes to change it (milestone-run issue 1)."""
    return _is_proposal(a) != _is_proposal(b)


def _different_subjects(a, b):
    """True when two labelled rows name different items in the same subject column: they are parallel rows, never a contradiction."""
    x, y = _row_subject(a), _row_subject(b)
    return bool(x and y and x[0] == y[0] and x[1] != y[1])


def _noise_difference(left, right, differing=()):
    """True when two near-identical statements differ only in digits that are not content: part of a link (document ids in a Source line), a date or time stamp (review-comment
    headers) or a drawn status-flow line (two or more arrows). Real numeric differences in a rule or a limit are never noise."""
    for side in (left, right):
        t = side.get("text") or side.get("title") or ""
        if _URL_RX.search(t) or _STAMP_RX.search(t) or t.count("→") >= 2:
            return True
    texts = [(side.get("text") or side.get("title") or "") for side in (left, right)]
    if differing and all(any(re.search(r"(?i)(?:stage|step|phase|level|tier|part|section|page|screen|tab|item|round)\s+" + re.escape(str(v)) + r"\b", t) for t in texts) for v in differing):
        return True                                                        # the number only labels a stage / step / screen ("Stage 1" against "a stage"): not a different rule
    return False


def discover(recs, ui_as_requirements=False):
    """Normalized inventory (original wording + reference preserved) and clarification report. With ui_as_requirements the UI evidence (a mockup the person said is to be built)
    is read as requirements: see _ui_requirements."""
    arch = archdiag.analyse(recs)                       # an architecture diagram read page by page is analysed as a diagram, never as the controls of a screen
    if arch:
        diag = set(arch["sources"])
        recs = [r for r in recs if not archdiag.is_diagram_record(r, diag)]
    recs = _separate_sources(recs)                      # two UI sources that name a screen alike stay two screens, each tagged with its source
    recs = _unique_ids(recs)                            # one stable, unique id per record: the document's own id stays in `sourceId` / bizId
    reserved, defined = _source_ids(recs)               # every id the sources use (never given to a generated item) and the ids they define (reconciled by the quality gate)
    ui_derived = _ui_requirements(recs) if ui_as_requirements else []
    all_stmts = _statements(recs) + ui_derived
    record_rows = [r for r in all_stmts if _is_record_row(r["text"] or r["title"])]   # labelled rows (document control, decision backlog, or an identified table row): classify.enrich decides which carry content
    rr = {id(r) for r in record_rows}
    ui_report = uigaps.analyse(recs)                    # what the observed UI leaves open (works on UI evidence whether or not it is read as requirements)
    cls_inv, row_excl, client_qs, gate = classify.enrich(all_stmts, lambda r: id(r) in rr, ui_gaps=ui_report["gaps"], reserved=reserved, defined_ids=defined)
    _set_aside = {id(r) for r in row_excl}
    stmts = [r for r in all_stmts if id(r) not in _set_aside]       # only the rows that carry no content are left out of the statement checks
    for aq in (arch or {}).get("questions", []):         # what the diagram leaves open or contradicts: same question shape as every other clarification
        page = (aq["pages"] or [""])[0]
        client_qs.append({"id": f"CQ-{len(client_qs) + 1:02d}", "kind": "client-clarification", "questionType": "missing-decision", "question": aq["question"],
                          "source": f"{arch['sources'][0]}, page{'s' if len(aq['pages']) > 1 else ''} " + ", ".join(f'"{p}"' for p in aq["pages"]), "askWho": "Product Owner / business analyst", "status": "open",
                          "about": {"id": (aq["relatedIds"] or ["diagram"])[0], "source": arch["sources"][0], "ref": {"screen": page}}, "decisionId": "", "relatedIds": aq["relatedIds"],
                          "whyNeeded": aq["whyNeeded"], "options": [], "freeText": True, "answer": None, "diagramQuestion": aq["kind"]})
    _TYPE = {classify.FR: "requirement", classify.BR: "requirement", classify.NFR: "requirement", classify.US: "user-story", classify.AC: "acceptance-criterion"}
    inventory = []
    for e in cls_inv:
        e = dict(e)
        e.pop("rec", None)
        e["type"] = _TYPE.get(e["category"], "statement")
        inventory.append(e)
    qs, n = [], 0

    def q(kind, rec, detail, who="Product Owner / business analyst"):
        nonlocal n
        n += 1
        qs.append({"id": f"OQ-{n:02d}", "kind": kind, "detail": detail, "about": _ref(rec), "askWho": who, "status": "open"})
    for r in stmts:
        t = r["text"] or r["title"]
        for m in sorted({m.group(0).lower() for m in VAGUE_RX.finditer(t)}):
            q("ambiguity", r, f"'{m}' has no measurable meaning: what is the target or rule?")
        if TBD_RX.search(t):
            q("missing-information", r, "marked as undecided (TBD/TBC/?): the decision is missing")
        if ASSUME_RX.search(t):
            q("assumption", r, "statement is phrased as an assumption: confirm or remove")
        if ABSOLUTE_RX.search(t):
            q("unsupported-statement", r, "absolute claim (always/never/all): is there a source and are there exceptions?")
        if not states_obligation(t) and r["type"] in ("requirement", "statement") and len(t.split()) > 3 and not _structured(r) and not DENY_RX.search(t) and not CRITERION_RX.match(t) and not r.get("uiDerived"):
            q("unclear-business-rule", r, "no obligation stated (shall/must/should): is this a requirement or background text?")
        if MODAL_RX.search(t) and RULE_RX.search(t) and not re.search(r"\d", t) and re.search(r"\b(limit|maximum|minimum|at least|at most|no more than|exceed|too)\b", t, re.I):
            q("missing-information", r, "a limit is mentioned without a value")
    contradictions, duplicates = [], []
    by_key = {(r["id"], r["source"], json.dumps(r["ref"], sort_keys=True, default=str)): r for r in stmts}
    for f in _statement_findings(stmts):
        if f["category"] in (_EXACT, _NEAR) and f["left"]["source"] != f["right"]["source"]:
            duplicates.append({"kind": "duplicate", "category": f["category"], "similarity": f["similarity"], "left": _side(f["left"], by_key), "right": _side(f["right"], by_key)})
        if f["category"] != _CONFLICT and _noise_difference(_side(f["left"], by_key), _side(f["right"], by_key), f["evidence"]["differingValues"]):      # the whole wording, not the 80-character title
            continue                                                       # the numbers differ only inside a link, a date/time stamp or a drawn flow: not a conflict between statements
        if _proposes_change(f["left"], f["right"]):
            continue                                                       # a proposal differs from the rule it would replace: that is the change put to approval, not a conflict
        if _different_subjects(f["left"].get("text") or f["left"].get("title"), f["right"].get("text") or f["right"].get("title")):
            continue                                                       # two rows about different items (Status: In Fabrication / Status: Released For Fabrication): parallel, never a conflict (issue 1)
        if f["category"] == _CONFLICT or (f["category"] != _EXACT and f["evidence"]["differingValues"] and f["similarity"] >= 0.75):
            contradictions.append({"kind": "potential-conflict", "status": "unresolved", "authority": None, "left": _side(f["left"], by_key), "right": _side(f["right"], by_key),
                                   "similarity": f["similarity"], "differingValues": f["evidence"]["differingValues"]})
            q("contradiction", {"id": f["left"]["id"], "source": f["left"]["source"], "ref": f["left"]["ref"]},
              f"may conflict with {f['right']['id']} ({f['right']['source']}): " + ("values differ: " + ", ".join(f["evidence"]["differingValues"][:5]) if f["evidence"]["differingValues"] else "opposite outcome"))
    _done = {(c["left"]["id"], c["right"]["id"]) for c in contradictions}
    for c in quantity_conflicts(stmts, _done):                            # same subject, same unit, a different number: neither side is chosen here
        if _proposes_change(c["left"], c["right"]):
            continue
        contradictions.append({"kind": "quantity-conflict", "status": "unresolved", "authority": None, "left": _side(_brief(c["left"]), by_key), "right": _side(_brief(c["right"]), by_key),
                               "similarity": None, "differingValues": c["differingValues"]})
        q("contradiction", {"id": c["left"]["id"], "source": c["left"]["source"], "ref": c["left"]["ref"]},
          f"may conflict with {c['right']['id']} ({c['right']['source']}): values differ: " + ", ".join(c["differingValues"][:5]))
    for c in decision_conflicts(stmts):
        contradictions.append({"kind": c["kind"], "status": "unresolved", "authority": None, "left": c["leftSide"], "right": c["rightSide"], "similarity": None, "differingValues": []})
        q("contradiction", {"id": c["left"], "source": c["leftSide"]["source"], "ref": c["leftSide"]["ref"]}, c["why"])
    kinds = {}
    for x in qs:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    assumptions = [x for x in qs if x["kind"] == "assumption"]
    by_cat = {}
    for e in inventory:
        by_cat[e["category"]] = by_cat.get(e["category"], 0) + 1
    for c in gapqs.conflicts(inventory):                 # two sources that pull in opposite directions on one subject: a person decides which applies
        sides = [{"id": x["bizId"] or x["id"], "source": x["source"], "ref": x.get("ref") or {}, "text": x["originalText"][:300]} for x in (c["left"], c["right"])]
        contradictions.append({"kind": "cross-source-conflict", "status": "unresolved", "authority": None, "left": sides[0], "right": sides[1], "similarity": None, "differingValues": [c["subject"]]})
        q("contradiction", {"id": c["left"]["id"], "source": c["left"]["source"], "ref": c["left"].get("ref") or {}}, f"may conflict with {sides[1]['id']} ({sides[1]['source']}) on {c['subject']}")
    asked = {x["about"]["id"] for x in client_qs if isinstance(x.get("about"), dict)}      # records a question is already about
    _qtext = lambda: chr(10).join(" ".join(str(x.get("question") or "").split()) for x in client_qs)       # one question per line
    _add = lambda gq: (client_qs.append({"id": f"CQ-{len(client_qs) + 1:02d}", **gq}), asked.add(gq["about"]["id"]))
    scope_items = scopeqs.out_of_scope(inventory)         # what the documents put out of scope, with their own reason (listed in the report, never asked about)
    ui_recs_ = [r for r in recs if r["type"] in uigaps.UI_TYPES]
    for gq in gapqs.open_point_questions(inventory, asked, _qtext()):   # the document says "to be specified / agreed / pending": that decision is asked, not left in a note
        _add(gq)
    for gq in gapqs.id_questions([r for r in all_stmts if not r.get("uiDerived")], asked):       # a missing number in a document's own id series, or one id used for two items
        _add(gq)
    for it in scopeqs.inconsistent_statements(inventory, ui_recs_):   # one statement removes a value and keeps it
        e0 = it["entries"][0]
        rule = next((x for x in it["entries"][1:] if x.get("category") == classify.BR), None)
        if rule is not None:                                 # a business rule states the value explicitly: the rule settles it, so nothing is asked (the self-contradiction is kept as resolved)
            contradictions.append({"kind": "self-contradiction", "status": "resolved", "authority": rule.get("bizId") or rule["id"], "similarity": None, "differingValues": [it["term"]],
                                   "resolution": f'{rule.get("bizId") or rule["id"]} states it explicitly: "{rule["originalText"][:200]}"',
                                   "left": {"id": e0.get("bizId") or e0["id"], "source": e0["source"], "ref": e0.get("ref") or {}, "text": e0["originalText"][:300]},
                                   "right": {"id": rule.get("bizId") or rule["id"], "source": rule["source"], "ref": rule.get("ref") or {}, "text": rule["originalText"][:300]}})
            continue
        if e0["id"] not in asked:
            _add(scopeqs._q(it["question"], it["why"], it["entries"], kind="self-contradiction"))
            contradictions.append({"kind": "self-contradiction", "status": "unresolved", "authority": None, "similarity": None, "differingValues": [it["term"]],
                                   "left": {"id": e0.get("bizId") or e0["id"], "source": e0["source"], "ref": e0.get("ref") or {}, "text": e0["originalText"][:300]},
                                   "right": {"id": (it["entries"][-1].get("bizId") or it["entries"][-1]["id"]), "source": it["entries"][-1]["source"], "ref": it["entries"][-1].get("ref") or {}, "text": it["entries"][-1]["originalText"][:300]}})
    for gq in scopeqs.scope_questions(inventory, scope_items, ui_recs_, _qtext()):   # a screen or viewpoint the application shows that the documents put out of scope or in a later phase
        _add(gq)
    # What the documents put out of scope is stated scope information (listed in the report), not a question: it is asked about only when a screen of the application contradicts it (above).
    for gq in gapqs.vague_questions(inventory, asked):   # wording that names no concrete outcome: what is wanted? (these were engine notes that no report showed)
        _add(gq)
    scopeqs.narrow_ui_questions(client_qs, inventory)    # a question about a screen element asks only for what the documents do not already say
    _items, _title = set(), {}
    for e_ in inventory:                                 # one requirement ITEM = a titled group of requirement statements (a section of a document, or a short title line of a list)
        sec_ = str((e_.get("ref") or {}).get("section") or "")
        if e_["category"] == classify.DOC and len(e_["originalText"].split()) <= 8 and not e_["originalText"].rstrip().endswith((".", "?", ":")) and _is_titleish(e_["originalText"], e_.get("ref"), e_.get("source")):
            _title[e_["source"]] = e_["id"]
            e_["isTitle"] = True                         # an item heading, not a statement of the document: shown as a title in the report
        elif e_["type"] == "requirement":
            _items.add((e_["source"], sec_ or _title.get(e_["source"]) or e_["id"]))
    qpriority.enrich(client_qs)                         # the register fields travel with each question in the saved output (optional, additive)
    for e_ in inventory:                                 # how well the source supports each item (optional, additive; never overwritten)
        if "evidenceStatus" not in e_:
            e_["evidenceStatus"], e_["evidenceBasis"] = classify.evidence_status(e_)
    _result = {"inventory": inventory, "clarification": {"openQuestions": client_qs, "engineNotes": qs, "assumptions": assumptions, "contradictions": contradictions, "duplicates": duplicates,
                                                        "summary": {"statements": len(inventory), "documentStatements": sum(1 for x in inventory if x.get("origin") != "ui mockup to be built"), "uiStatements": sum(1 for x in inventory if x.get("origin") == "ui mockup to be built"), "requirements": sum(1 for x in inventory if x["type"] == "requirement" and x.get("origin") != "ui mockup to be built"), "uiRequirements": sum(1 for x in inventory if x["type"] == "requirement" and x.get("origin") == "ui mockup to be built"), "requirementItems": len(_items), "acceptanceCriteria": sum(1 for x in inventory if x["type"] == "acceptance-criterion"),
                                                                 "userStories": sum(1 for x in inventory if x["type"] == "user-story"), "backgroundStatements": sum(1 for x in inventory if x["type"] not in ("requirement", "acceptance-criterion", "user-story")),
                                                                 "openQuestions": len(client_qs), "byKind": {"client-clarification": len(client_qs)} if client_qs else {}, "byType": {t: sum(1 for x in client_qs if x.get("questionType") == t) for t in sorted({x.get("questionType") for x in client_qs if x.get("questionType")})},"byCategory": by_cat, "engineNotes": len(qs),
                                                                 "decisions": {"confirmed": sum(1 for x in stmts if (x.get("fields") or {}).get("decisionStatus") == "confirmed"),          # the same numbers byCategory shows (issue 11):
                                                                               "proposed": sum(1 for x in inventory if x["category"] == classify.PD), "unresolved": sum(1 for x in inventory if x["category"] == classify.UD)},
                                                                 "reading": "statements = one per source item = documentStatements + uiStatements = requirements + uiRequirements + acceptanceCriteria + userStories + backgroundStatements. requirements counts the DOCUMENT requirement statements (one per sentence or table row; UI controls read as requirements to build are counted apart in uiRequirements). requirementItems counts the titled groups they belong to (a section, or a titled entry of a list). atomicRequirements counts the independent requirements the statements split into (one statement can hold several). requirementRows is the number of rows of the report's requirements table: the figure to say as 'requirements found'. Open questions are NOT statements: openQuestions counts the client questions; contradictions counts the unresolved conflicts between statements, which the report lists as High open questions too; openItems = openQuestions + contradictions is the total the report shows."}},
            "qualityGate": gate, "excluded": _with_record_rows(_excluded([r for r in recs if not (ui_as_requirements and r["type"] in ("ui-element", "component"))]), row_excl), "uiAsRequirements": bool(ui_as_requirements), "status": "DRAFT / NOT APPROVED", "note": "Nothing was added to the requirements: gaps are questions, not answers."}

    _missing = gapqs.uncaptured_terms(inventory, [r for r in recs if r["type"] in uigaps.UI_TYPES])
    if _missing:
        ui_report["limitations"].append("The requirements name " + ", ".join(f'"{t}"' for t in _missing[:8]) + (" and others" if len(_missing) > 8 else "") + ", but the captured screens do not show "
                                        + ("it" if len(_missing) == 1 else "them") + ": open the screen, dropdown or form that holds " + ("it" if len(_missing) == 1 else "them") + " and capture again, otherwise it stays unconfirmed against the application.")
    _model = features.build(inventory, client_qs, contradictions, ui_report["limitations"], recs, arch)      # the canonical model: what is being built, for whom, from which sources (extra fields only)
    _extra = features.finalize(_model, client_qs, inventory)                                                   # questions the model calls for, complete question records, coverage, traceability
    _result.update(_model)
    _model["_diagrams"] = [{"id": r["id"], "text": r["text"], "ref": r["ref"], "source": r["source"]} for r in recs if r["type"] == "diagram"]       # private: the state model reads the drawn flows
    _result["conflicts"] = list(contradictions)                                                              # both statements of each contradiction, kept side by side
    _result.update(_extra)
    # the screen gaps are recorded before the gates run: the questions cite their ids (UG-nn)
    _result["uiAnalysis"] = {"observations": ui_report["observations"], "limitations": ui_report["limitations"], "evidence": ui_report["evidence"],
                             "gaps": [{"id": g["id"], "category": g["category"], "screens": g["screens"], "labels": g["labels"], "controlIds": g["controlIds"]} for g in ui_report["gaps"]]}
    from . import understanding
    _result.update(understanding.build(_model, inventory, client_qs))                                      # document purpose, feature details and the derived assumptions (never raises)
    understanding.refresh_coverage(_result)
    from . import classification, featuremap, featureoverview, reqrelations, sourcecoverage, discovery_questions, discovery_validation
    for _step in (featuremap.build, canonical.build, classification.build, reqrelations.build, sourcecoverage.build, featureoverview.build, discovery_questions.curate, discovery_validation.run):             # canonical feature links, then the curated register, then the gates (each never raises)
        try:
            _step(_result)
        except Exception as _e:                                                                      # noqa: BLE001
            _result.setdefault("limitations", []).append(f"{_step.__module__.split('.')[-1]} could not run ({type(_e).__name__}).")
    _qg, _val = _result.get("qualityGate"), _result.get("validation")
    if isinstance(_qg, dict) and isinstance(_val, dict):                                             # DS-019: the two gate systems, reconciled in one verdict that names both
        _qg["overall"] = {"passed": bool(_qg.get("passed")) and bool(_val.get("passed")), "qualityGatePassed": bool(_qg.get("passed")), "validationPassed": bool(_val.get("passed")),
                          "validationFailedGates": list(_val.get("failedGates") or [])}
    _result["metadata"] = {"schemaVersion": "3", "mapping": {"questions": "clarification.openQuestions", "conflicts": "clarification.contradictions"},
                           "note": "Every key beside inventory and clarification is additive: an older reader that knows only those two still works."}
    _result["sourceDifferences"] = srcdiff.compare(_model.get("uiScreens") or [], _model.get("uiControls") or [], _model.get("requirements") or [])      # where the supplied UI sources differ or conflict
    _sm = _result["clarification"]["summary"]
    _sm["sourceDifferences"] = srcdiff.summary(_result["sourceDifferences"])
    from . import openq
    _sm["contradictions"] = openq.unresolved_contradictions(_result)
    _sm["openItems"] = len(client_qs) + _sm["contradictions"]
    _sm.update(features=len(_model["features"]), atomicRequirements=len(_model["requirements"]), openQuestions=len(client_qs),
               byType={t: sum(1 for x in client_qs if x.get("questionType") == t) for t in sorted({x.get("questionType") for x in client_qs if x.get("questionType")})})
    from . import discovery_sheet
    _sm["requirementRows"] = discovery_sheet.build(_result)[3]["figures"]["requirements"]                   # the number of rows the report's requirement table has: the one figure everything says
    _result["sections"] = _sections(inventory, client_qs, _result["clarification"]["contradictions"], gate, ui_report, recs)
    if arch:
        _result["architecture"] = arch
        _result["clarification"]["summary"]["architecture"] = arch["summary"]
    return _result


def _sections(inventory, client_qs, contradictions, gate, ui, recs):
    """The separate sections of the discovery output, as views of what was found (nothing is stored twice): a UI observation is never listed with the confirmed requirements."""
    src = {}
    for r in recs:
        isui = r["type"] in uigaps.UI_TYPES or r["type"] == "ui-malformed"
        s = src.setdefault(r["source"], {"source": r["source"], "kind": "ui-evidence" if isui else "document", "records": 0})
        s["records"] += 1
        if isui and (r.get("fields") or {}).get("uiOrigin"):
            s["origin"] = r["fields"]["uiOrigin"]
    explicit = [e for e in inventory if e["category"] in (classify.FR, classify.NFR, classify.US, classify.AC) and e.get("origin") != "ui mockup to be built"]
    uiderived = [e for e in inventory if e.get("origin") == "ui mockup to be built"]
    rules = [e for e in inventory if e["category"] == classify.BR]
    ref = lambda e: {"id": e["id"], "bizId": e["bizId"], "category": e["category"], "source": e["source"], "ref": e["ref"]}
    qref = lambda q: {"id": q["id"], "question": q["question"], "source": q["source"], "origin": "ui-evidence" if q.get("uiGap") else "document", **({"category": q["uiGap"]["category"]} if q.get("uiGap") else {})}
    return {
        "sourceInventory": list(src.values()),
        "requirementsInventory": {"explicitRequirements": [ref(e) for e in explicit], "uiDerivedRequirements": [ref(e) for e in uiderived],
                                  "note": "explicit requirements come from the documents; UI-derived items exist only when the person said the UI is to be built, and stay marked as such"},
        "uiObservationInventory": ui["observations"],
        "businessRulesRegister": [{**ref(e), "decisionStatus": e.get("decisionStatus") or "unmarked", "text": e["originalText"]} for e in rules],
        "missingDecisions": [qref(q) for q in client_qs if q.get("questionType") == "missing-decision"],
        "approvalRequests": [qref(q) for q in client_qs if q.get("questionType") == "approval-request"],
        "partiallyResolved": {"questions": [qref(q) for q in client_qs if q.get("questionType") == "partially-resolved"], "items": gate.get("partiallyResolvedItems", [])},
        "sourceConflicts": contradictions,
        "evidenceAndProvenance": ui["evidence"],
        "inputLimitations": ui["limitations"],
        "classificationKey": {"Explicit Requirement": "requirementsInventory.explicitRequirements", "UI Observation": "uiObservationInventory (classification = UI Observation)",
                              "Inferred Behaviour": "uiObservationInventory (classification = Inferred Behaviour)", "Missing Decision": "missingDecisions", "Confirmed Business Rule": "businessRulesRegister (decisionStatus = confirmed)",
                              "Conflict": "sourceConflicts"}}


def _conflict_why(left, right, rationale):
    """One readable sentence for a conflict: both sides in their own words (shortened) and the reason they were paired. Never a bare fragment."""
    cut = lambda s: " ".join(str(s or "").split())[:140]
    return f'{left.get("id")} states "{cut(left.get("text"))}" but {right.get("id")} states "{cut(right.get("text"))}": {rationale}'


def handoff_from_discovery(discovery):
    """What the Requirements Discovery output hands to analysis: its unresolved conflicts, and every question still open. Nothing is invented and
    nothing is answered: a carried question keeps its id, wording, priority and origin skill. -> (conflicts, carried questions, ids not carried: always empty, kept for the output shape)."""
    c = (discovery or {}).get("clarification") or {}
    conflicts = []
    for x in c.get("contradictions") or []:
        if not isinstance(x, dict) or x.get("status", "unresolved") != "unresolved":
            continue
        left, right = x.get("left") or {}, x.get("right") or {}
        vals = [str(v) for v in (x.get("differingValues") or [])]
        rationale = x.get("rationale") or x.get("why") or (f"same subject but different values ({', '.join(vals)}): a human must decide which is right" if vals else _CONFLICT_WHY)
        conflicts.append({"left": left.get("id"), "right": right.get("id"), "why": _conflict_why(left, right, rationale), "rationale": rationale, "kind": x.get("kind") or "potential-conflict",
                          "status": "unresolved", "authority": None, "leftSide": left, "rightSide": right, "leftRef": {"id": left.get("id"), "source": left.get("source"), "ref": left.get("ref")},
                          "rightRef": {"id": right.get("id"), "source": right.get("source"), "ref": right.get("ref")}, "fromDiscovery": True})
    follow, not_carried = [], []
    for q in c.get("openQuestions") or []:
        if not (isinstance(q, dict) and q.get("status") == "open"):
            continue
        # Every open question is carried (DS-004, TK-010) with its own id, priority and origin skill; priority only orders the display. followUpOf/followUpFrom stay for readers of the earlier shape.
        follow.append({**q, "originSkill": q.get("originSkill") or "requirements-discovery", "followUpOf": q.get("id"), "followUpFrom": "Requirements Discovery"})
    return conflicts, follow, not_carried


# Words that sound precise but name something the statement itself does not define. They are flagged only when no statement of the sources defines them.
_UNDEFINED_TERMS = ["eligible", "relevant", "applicable", "dependent", "contextual", "meaningful", "suitable", "proper", "necessary"]
_LIMIT_RX = re.compile(r"\b(maximum|minimum|limit(?:ed)?|at most|no more than|retention period|time-?out|length|size)\b(?![^.]{0,30}(?:\d|\b(?:one|two|three|four|five|ten)\b))", re.I)
_DECLARATIVE_RX = re.compile(r"^(?:the |an? |all |each |every )?[A-Za-z][\w /-]{1,60}? (?:displays?|shows?|stores?|records?|sends?|clears?|allows?|prevents?|enables?|disables?|updates?|creates?|retains?|requires?|validates?|"
                             r"calculates?|generates?|lists?|filters?|sorts?|opens?|closes?|marks?|moves?|keeps?|logs?|notif(?:y|ies)|sets?|hides?|assigns?|reverts?|resets?|preserves?|blocks?|rejects?|returns?|"
                             r"becomes?|appears?|contains?|includes?|uses?|remains?)\b", re.I)
_INTEGRATION_RX = re.compile(r"\b(?:consum\w+|integrat\w+|retriev\w+|fetch\w*|reads?|pull\w*|import\w*|uses?|obtain\w*)\b[^.]{0,80}\b(?:from|via|through|with)\b[^.]{0,60}\b(?:existing|internal|external|third-party|upstream)\b", re.I)
_RULE_OUTCOME_RX = re.compile(r"\b(preserv\w+|retain\w*|require\w*|keep\w*|prevent\w*|restrict\w*|permit\w*|may|only|invalid|mandatory|must|cannot|not allowed|edit history)\b", re.I)
_PERMISSION_RX = re.compile(r"\b(?:may|only|cannot|must not|not allowed|permitted|authori[sz]ed|preserv\w+|retain\w*)\b", re.I)       # who may do what, and what is kept: a rule, not a quality attribute
_PRECOND_RX = re.compile(r"\b(?:only after|only when|only if|once|after|before|prior to|until|provided that|as long as)\b[^.;]{3,80}", re.I)
# an obligation with an action ("must respond to each finding") or a stated change ("is notified", "is blocked") is itself a checkable outcome: what is missing is only that criteria are written for it
_ACTION_OUTCOME_RX = re.compile(r"\b(?:must|shall|should)\s+(?:not\s+)?(?!be\b)[a-z]{3,}|\b(?:is|are)\s+(?:now\s+)?(?:notified|sent|shown|displayed|blocked|disabled|created|updated|recorded|saved|sealed|closed|assigned|unlocked|cleared)\b", re.I)
_IMPLICIT_ASSUME_RX = re.compile(r"\b(?:existing\s+[a-z]+|already\s+(?:exist\w*|in place|implemented|available|configured|supported)|as today|as-is|unchanged|current(?:ly)?\s+(?:in place|implemented|used|supported|deployed))\b[^.;,]{0,40}", re.I)
_PHASE_RX = re.compile(r"\b(?:(?:phase|release|milestone|sprint|iteration|wave|increment)\s*(?:#\s*)?(?:\d+(?:\.\d+)*|[ivx]+\b|one|two|three|four)|"
                       r"(?:subsequent|later|future|next|follow-?up|second|third|final|initial|first)\s+(?:phase|release|iteration|increment|version)|mvp|roll-?out)\b", re.I)
_RETRY_RX = re.compile(r"\b(?:retry|retries|re-?try|time-?out|back-?off|unavailable|roll-?back|re-?submi\w+|fails?|failed|failure)\b", re.I)


def _defined_terms(texts):
    """Which of the undefined-term candidates some statement of the sources actually defines ('Eligible means ...')."""
    out = set()
    for term in _UNDEFINED_TERMS:
        rx = re.compile(r"\b" + term + r"\b[^.|]{0,60}\b(?:means|is defined|are defined|refers to|are those|is one who)\b|\b(?:defin\w+|meaning of)\b[^.|]{0,30}\b" + term + r"\b", re.I)
        if any(rx.search(x) for x in texts):
            out.add(term)
    return out


def analyze(recs, ui_as_requirements=False, handoff=None):
    """Completeness, consistency, clarity, testability; FR/NFR, business rules, dependencies, ACs; a structured spec (draft).
    With ui_as_requirements the UI evidence (a mockup the person said is to be built) is analysed as requirements, as Requirements Discovery reads it (see _ui_requirements).
    What it adds to discovery, all read from the wording of the sources: the class (functional / non-functional / context) with business rules kept apart from quality attributes,
    testability findings with what is needed to fix each, per-requirement dependencies, preconditions and assumptions, genuine phase wording, and conflicts with a readable rationale."""
    recs = _unique_ids(recs)                            # the same unique ids Discovery gave (a repeated id becomes <id>-D<n>, the document's own id stays in sourceId), so the specification never holds two entries with one id
    stmts = _statements(recs) + (_ui_requirements(recs) if ui_as_requirements else [])
    spec, issues, record_rows = [], [], []
    disc = handoff if (handoff or {}).get("inventory") else discover(recs, ui_as_requirements=ui_as_requirements)       # the Discovery output when it is handed over, else the same reading of the sources
    inv_ = disc.get("inventory") or []
    # A labelled row ("Label: value | Label: value") is set aside only when Discovery found no content in it (document control, an empty decision record). Every other labelled row is a
    # table row that states a requirement or a story, and is analysed. Without Discovery's decision (an older output) every labelled row is set aside, as before.
    _excl_items = (disc.get("excluded") or {}).get("items")
    set_aside_ = {i.get("id") for i in _excl_items if i.get("type") == "record-row"} if isinstance(_excl_items, list) else None
    cat_of = {e["id"]: e["category"] for e in inv_}
    by_biz_ = {e["bizId"]: e for e in inv_ if e.get("bizId")}
    biz_of = {e["id"]: e["bizId"] for e in inv_ if e.get("bizId")}
    feat_ac, feat_id = {}, {}
    for f_ in disc.get("features") or []:
        if f_.get("kind") == "general":
            continue
        for b_ in list(f_.get("requirementIds") or []) + list(f_.get("otherItemIds") or []):
            e_ = by_biz_.get(b_)
            if e_:
                feat_id.setdefault(e_["id"], f_["id"])
                if e_["category"] == classify.AC:
                    feat_ac.setdefault(f_["id"], []).append(e_.get("bizId") or e_["id"])
    atoms_ = {}
    for a_ in disc.get("requirements") or []:
        atoms_.setdefault(a_.get("entryId"), []).append(a_["id"])
    atom_actor = {a_.get("entryId"): a_.get("actor") for a_ in disc.get("requirements") or [] if a_.get("actor")}
    ref_index_ = disc.get("referenceIndex") or {}
    role_names = {n.strip().lower() for a_ in disc.get("actors") or [] if permissions.is_explicit_actor(a_) for n in str(a_.get("name") or "").split(" / ") if n.strip()}
    context_cats = {classify.SCOPE, classify.BG, classify.DOC, classify.META, classify.PD, classify.UD, classify.DEP}
    ids = {r["id"] for r in stmts} | {r.get("sourceId") for r in stmts if r.get("sourceId")} | set(by_biz_)
    parent_of = _parents(stmts)
    id_of_key = {_k(r): r["id"] for r in stmts}
    kids = {}
    for c, par in parent_of.items():
        kids.setdefault(par, []).append(c)
    text_of = {_k(r): (r["text"] or r["title"]) for r in stmts}
    type_of = {_k(r): r["type"] for r in stmts}
    defined = _defined_terms(list(text_of.values()))
    for r in stmts:
        t = r["text"] or r["title"]
        if _is_record_row(t) and (set_aside_ is None or r["id"] in set_aside_ or _is_empty_record_row(r)):
            record_rows.append(r)       # reported under `excluded` with the reason, never silently dropped
            continue
        # A criterion belongs to its parent whatever its wording: one the source labels as acceptance criteria counts even when it is not written Given/When/Then.
        own = [text_of[c] for c in kids.get(_k(r), []) if type_of.get(c) == "acceptance-criterion" or CRITERION_RX.match(text_of[c]) or GWT_RX.search(text_of[c])]
        is_criterion = r["type"] == "acceptance-criterion" or bool(CRITERION_RX.match(t)) or _k(r) in parent_of
        cat = cat_of.get(r["id"])
        # The class follows what the statement IS. Discovery's reading of it (a business rule, a functional requirement, a quality attribute) decides when it is known; the wording heuristic
        # is only the fallback. A rule about who may edit or what is retained is a business rule even when it mentions authorisation or audit.
        cls = "non-functional" if NFR_RX.search(t) and not re.search(r"\b(user|screen|button|field|page)\b", t, re.I) else "functional"
        if NFR_RX.search(t) and re.search(r"\d", t):
            cls = "non-functional"
        if cat == classify.NFR:
            cls = "non-functional"
        elif cat in (classify.FR, classify.BR):
            cls = "functional"
        elif cat in context_cats and r["type"] not in ("acceptance-criterion", "user-story"):
            cls = "context"                                          # scope, background, guidance, proposals and open decisions are read, not tested as requirements
        has_ac = bool(GWT_RX.search(t)) or bool(CRITERION_RX.match(t)) or bool(r["ac"]) or bool(own)
        vague = sorted({m.group(0).lower() for m in VAGUE_RX.finditer(t)})
        integration = bool(_INTEGRATION_RX.search(t))
        is_rule = bool(RULE_RX.search(t)) or bool(_PERMISSION_RX.search(t)) or cat == classify.BR
        # A "then ..." criterion states its outcome by construction, and a story whose own criteria are attached is judged through them. A business rule's obligation, permission or
        # retention IS its checkable outcome; an integration states what is consumed and from where.
        observable = (bool(OUTCOME_RX.search(t)) or bool(DENY_RX.search(t)) or bool(CRITERION_RX.match(t)) or bool(own) or r["type"] == "acceptance-criterion" or bool(_ACTION_OUTCOME_RX.search(t))
                      or integration or (is_rule and bool(_RULE_OUTCOME_RX.search(t))))
        structured = _structured(r)
        if states_obligation(t):
            obligation = "stated (shall / must / should or an instruction)"
        elif _DECLARATIVE_RX.match(t.strip()) or integration:
            obligation = "declarative (present tense, no shall / must): read as a requirement"
        else:
            obligation = "none"
        gaps, needs, findings = [], [], []

        def gap(kind, detail, need):
            gaps.append(detail)
            needs.append(need)
            findings.append({"kind": kind, "detail": detail, "needs": need})
        if cls != "context":
            if vague:
                gap("vague-term", "vague terms: " + ", ".join(vague), "replace each with a measurable value or a defined behaviour")
            if not observable:
                gap("no-observable-outcome", "no observable outcome stated", "state what the user or the system shows, stores or refuses when this applies")
            if obligation == "none" and not structured:
                gap("no-obligation", "no obligation level (shall/must/should)", "state whether it is mandatory (shall / must) or optional (should / may)")
            for term in sorted({m.group(0).lower() for m in re.finditer(r"\b(?:" + "|".join(_UNDEFINED_TERMS) + r")\b", t, re.I)} - defined):
                gap("undefined-term", f"undefined term: '{term}' (no statement of the sources defines it)", f"define '{term}' (who or what qualifies, and how it is decided)")
            if cls == "non-functional" and not re.search(r"\d", t):
                gap("no-measurable-target", "non-functional requirement without a measurable target (no number or unit)", "give the target value and how it is measured")
            lim = _LIMIT_RX.search(t)
            if lim and cls != "non-functional":
                gap("limit-without-value", f"a limit is named without a value ('{lim.group(0)}')", f"give the value of the {lim.group(0).lower()}")
            actor = atom_actor.get(r["id"]) or ""
            if (cls == "functional" and r["type"] == "requirement" and (not actor or str(actor).startswith("Not specified")) and not structured
                    and not any(re.search(r"\b" + re.escape(n) + r"\b", t, re.I) for n in role_names) and not re.search(r"\b(system|application|app|service|platform)\b", t, re.I)):
                gap("no-actor", "no actor stated (who performs or is affected)", "name the role or system this applies to")
        deps = sorted({d for d in re.findall(r"\b[A-Z]{2,5}-\d+\b", t) if d in ids and d != r["id"]})
        if _k(r) in parent_of and id_of_key.get(parent_of[_k(r)]) not in (None, r["id"]):
            deps = sorted(set(deps) | {id_of_key[parent_of[_k(r)]]})        # a criterion depends on the statement it checks
        dep_m = DEP_RX.search(t)
        dep_hint = (t[dep_m.start():dep_m.end() + 60].split(".")[0].strip() if dep_m and not deps else "")
        pre_m = _PRECOND_RX.search(t)
        assume_m = ASSUME_RX.search(t)
        imp_m = _IMPLICIT_ASSUME_RX.search(t)
        assumption_text = ("stated as an assumption: '" + t[max(0, assume_m.start() - 20):assume_m.end() + 40].strip() + "'") if assume_m else (
            f"relies on '{imp_m.group(0).strip()}' being as described; the sources do not verify it" if imp_m and cls != "context" else "")
        phase_m = None
        if cat not in (classify.SCOPE, classify.BG, classify.DOC, classify.META) and not re.match(r"(?i)^\s*(?:[^|]*\|)?\s*(?:in|out of) scope\b", t):
            phase_m = _PHASE_RX.search(t)
        entry = {"id": r["id"], "uid": _k(r), **({"sourceId": r["sourceId"]} if r.get("sourceId") and r.get("sourceId") != r["id"] else {}), **({"bizId": biz_of[r["id"]]} if r["id"] in biz_of else {}),
                 **({"decisionStatus": (r.get("fields") or {}).get("decisionStatus")} if (r.get("fields") or {}).get("decisionStatus") else {}), "text": t, "type": r["type"], "class": cls,
                 "businessRule": is_rule, "dependsOn": deps, "dependencyHint": dep_hint, "acceptanceCriteria": r["ac"] or ("\n".join(own) if own else (t if has_ac else "")),
                 "testable": (not gaps) if cls != "context" else None, "testabilityGaps": gaps, "testabilityNeeds": needs, "testabilityFindings": findings, "obligation": obligation,
                 "assumption": bool(assumption_text), "source": r["source"], "ref": r["ref"]}
        if assumption_text:
            entry["assumptionText"] = assumption_text
        if integration:
            entry["integrationDependency"] = True
        if pre_m:
            entry["precondition"] = pre_m.group(0).strip()
        if phase_m:
            entry["phase"] = phase_m.group(0).strip()
        if cat:
            entry["category"] = cat
        if feat_id.get(r["id"]):
            entry["featureId"] = feat_id[r["id"]]
            if feat_ac.get(feat_id[r["id"]]):
                entry["featureAcceptanceCriteria"] = feat_ac[feat_id[r["id"]]]
        if atoms_.get(r["id"]):
            entry["atomicRequirements"] = atoms_[r["id"]]
        canon_id = next((ref_index_.get(str(x_)) for x_ in (r["id"], _k(r), r.get("sourceId"), biz_of.get(r["id"])) if x_ and ref_index_.get(str(x_))), None)
        if canon_id:
            entry["canonicalId"] = canon_id
        spec.append(entry)
        src = {"uid": _k(r), "source": r["source"], "ref": r["ref"], **({"requirementId": canon_id} if canon_id else {})}       # every issue points back to its exact source location
        for f_ in findings:
            issues.append({"id": r["id"], "kind": "testability-gap", "subKind": f_["kind"], "detail": f_["detail"], "needs": f_["needs"], **src})
        if entry["assumption"]:
            issues.append({"id": r["id"], "kind": "unsupported-assumption", "detail": assumption_text, **src})
        if dep_hint:
            issues.append({"id": r["id"], "kind": "dependency", "detail": f"mentions a dependency without naming it: '{dep_hint}'", **src})
        # A missing acceptance criterion is a genuine gap only for a user story, or for a requirement of a document that has no acceptance criteria of its own
        # anywhere. Requirements of a document whose criteria sit in dedicated sections are not flagged one by one (whatever their ids).
        source_has_criteria = any(x["source"] == r["source"] and (x["type"] == "acceptance-criterion" or CRITERION_RX.match(x["text"] or x["title"] or "")) for x in stmts)
        genuine_gap = r["type"] == "user-story" or (r["type"] == "requirement" and not source_has_criteria)
        if not entry["acceptanceCriteria"] and not is_criterion and genuine_gap and cls != "context":
            issues.append({"id": r["id"], "kind": "missing-acceptance-criteria", "detail": "no acceptance criteria in the source (none were invented)", **src})
    by_key = {(r["id"], r["source"], json.dumps(r["ref"], sort_keys=True, default=str)): r for r in stmts}

    def _found_conflict(f):
        left, right = _side(f["left"], by_key), _side(f["right"], by_key)
        return {"left": f["left"]["id"], "right": f["right"]["id"], "why": _conflict_why(left, right, f["rationale"]), "rationale": f["rationale"], "kind": "potential-conflict",
                "status": "unresolved", "authority": None, "leftSide": left, "rightSide": right,
                "leftRef": {k: left.get(k) for k in ("id", "source", "ref")}, "rightRef": {k: right.get(k) for k in ("id", "source", "ref")}}
    conflicts = [_found_conflict(f) for f in _statement_findings(stmts) if f["category"] == _CONFLICT] + decision_conflicts(stmts)
    for c in conflicts:
        c.setdefault("rationale", c["why"])
        c.setdefault("leftRef", {k: (c.get("leftSide") or {}).get(k) for k in ("id", "source", "ref")})
        c.setdefault("rightRef", {k: (c.get("rightSide") or {}).get(k) for k in ("id", "source", "ref")})
    handed_conflicts, follow_ups, not_carried = handoff_from_discovery(handoff) if handoff else ([], [], [])
    seen_pairs = {(c["left"], c["right"]) for c in conflicts}
    conflicts += [c for c in handed_conflicts if (c["left"], c["right"]) not in seen_pairs]
    for c in conflicts:
        issues.append({"id": c["left"], "kind": "conflict", "detail": f"conflicts with {c['right']}: {c['why']}",
                       "source": c.get("leftSide", {}).get("source"), "ref": c.get("leftSide", {}).get("ref")})
    summary = {"requirements": sum(1 for x in spec if x["type"] == "requirement"), "statementsAnalysed": len(spec),
               "acceptanceCriteria": sum(1 for x in spec if x["type"] == "acceptance-criterion"), "userStories": sum(1 for x in spec if x["type"] == "user-story"),
               "backgroundStatements": sum(1 for x in spec if x["type"] not in ("requirement", "acceptance-criterion", "user-story")),
               "functional": sum(1 for s in spec if s["class"] == "functional"), "contextStatements": sum(1 for s in spec if s["class"] == "context"),
               "nonFunctional": sum(1 for s in spec if s["class"] == "non-functional"), "businessRules": sum(1 for s in spec if s["businessRule"]),
               "withAcceptanceCriteria": sum(1 for s in spec if s["acceptanceCriteria"]), "withFeatureAcceptanceCriteria": sum(1 for s in spec if s.get("featureAcceptanceCriteria") and not s["acceptanceCriteria"]),
               "unlinkedAcceptanceCriteria": sum(1 for e in inv_ if e["category"] == classify.AC and e["id"] not in feat_id),
               "testable": sum(1 for s in spec if s["testable"]), "withDependencies": sum(1 for s in spec if s["dependsOn"] or s["dependencyHint"] or s.get("integrationDependency")),
               "withAssumptions": sum(1 for s in spec if s["assumption"]), "withPhase": sum(1 for s in spec if s.get("phase")),
               "atomicRequirements": len(disc.get("requirements") or []), "issues": len(issues), "conflicts": len(conflicts)}
    summary["reading"] = ("statementsAnalysed = functional + nonFunctional + contextStatements (+ acceptance criteria and stories counted among them); contextStatements are scope, background, guidance, "
                          "proposals and open decisions, read but not tested as requirements; withFeatureAcceptanceCriteria are statements whose own text has none but whose feature carries criteria the document filed under it; "
                          "testable counts statements with no testability finding (each finding names what is needed to fix it)")
    carried = _carried_actor_evidence(disc)
    if handoff:
        summary["fromDiscovery"] = {"conflicts": len(handed_conflicts), "followUpQuestions": len(follow_ups), "lowerPriorityQuestionsNotCarried": len(not_carried), "notCarriedQuestionIds": not_carried,
                                    **{k: n_ for k, v in carried.items() if k != "roleAssumptions" for n_ in [len(v) if isinstance(v, list) else len((v or {}).get("roles") or [])] if n_}}
    return {"specification": {"status": "DRAFT / NOT APPROVED", "requirements": spec}, "analysis": {"summary": summary, "issues": issues, "conflicts": conflicts, "technical": _technical(spec, disc, inv_)},
            "openQuestions": follow_ups, "excluded": _with_record_rows(_excluded(recs), record_rows), **carried,
            "note": "Analysis only. Requirements are not approved and no user story was finalized."}


def _carried_actor_evidence(disc):
    """The actor evidence Requirements Discovery recorded, handed on exactly as recorded: confirmed `actors`, `assumedActors` (unconfirmed doers, with their evidence and any allowed or prohibited
    statement), the `roleMatrix`, and the role-scope assumptions. Ids, canonical names, original wording, classification, confidence, evidence and references are not touched, and nothing
    is classified again here: a later skill reads this, it never re-judges it."""
    import copy
    out = {}
    for key, name in (("actors", "actors"), ("assumedActors", "assumedActors"), ("roleMatrix", "roleMatrix")):
        if disc.get(key):
            out[name] = copy.deepcopy(disc[key])
    scope = [copy.deepcopy(x) for x in disc.get("derivedAssumptions") or [] if x.get("kind") == "role-scope"]
    if scope:
        out["roleAssumptions"] = scope
    return out


def _technical(spec, disc, inv):
    """The technical view this skill owns: what each requirement depends on, what happens on errors and retries, and any phasing the sources give. Everything is read from the sources
    and the Discovery model; what the sources do not say stays empty (nothing is invented). A phase is only genuine phase or release wording inside a requirement or decision, never a scope-table row."""
    deps = [{"id": i.get("id"), "kind": "integration", "name": i.get("name"), "from": i.get("from"), "to": i.get("to"), "requirementIds": i.get("requirementIds"), "sources": i.get("sources")} for i in disc.get("integrations") or []]
    deps += [{"id": e.get("bizId") or e["id"], "kind": "dependency statement", "text": e["originalText"], "source": e["source"], "ref": e.get("ref")} for e in inv if e["category"] == classify.DEP]
    deps += [{"id": s["id"], "kind": "depends on", "dependsOn": s["dependsOn"], "text": s["text"], "source": s["source"], "ref": s["ref"]} for s in spec if s.get("dependsOn")]
    deps += [{"id": s["id"], "kind": "integration stated in the requirement", "text": s["text"], "source": s["source"], "ref": s["ref"]} for s in spec if s.get("integrationDependency")]
    deps += [{"id": s["id"], "kind": "dependency wording", "hint": s["dependencyHint"], "text": s["text"], "source": s["source"], "ref": s["ref"]} for s in spec if s.get("dependencyHint")]
    errs = [{"id": x.get("id"), "requirementId": x.get("requirementId"), "condition": x.get("condition"), "expectedResponse": x.get("expectedResponse"), "recovery": x.get("recovery"), "logging": x.get("logging"), "from": "Requirements Discovery model"}
            for x in disc.get("exceptionHandling") or []]
    seen = {x["requirementId"] for x in errs}
    errs += [{"id": s["id"], "requirementId": s["id"], "condition": s["text"], "from": "wording of the requirement", "source": s["source"], "ref": s["ref"]}
             for s in spec if s["class"] != "context" and _RETRY_RX.search(s["text"]) and s["id"] not in seen]
    phases = [{"id": s["id"], "phase": s["phase"], "text": s["text"], "source": s["source"], "ref": s["ref"]} for s in spec if s.get("phase")]
    by_phase = {}
    for p in phases:
        by_phase.setdefault(p["phase"].lower(), []).append(p["id"])
    return {"dependencies": deps, "errorsAndRetries": errs, "implementationPhases": phases, "byPhase": by_phase,
            "note": "Read from the supplied sources and the Discovery model. An empty list means the sources say nothing, not that there is nothing. Phases come only from phase / release wording in a requirement or decision; scope-table rows are not phases."}


_UI_ITEM_RX = re.compile(r"^(?P<screen>[^:]{1,60}): (?P<role>[A-Za-z]+) '(?P<label>[^']*)'(?: \(.*\))?$")


_UI_GOALS = {"combobox": "narrow what the {screen} screen shows using {labels}", "table": "see {labels} on the {screen} screen", "text": "see the figures {labels} on the {screen} screen",
             "toggle": "switch the viewpoint of the {screen} screen using {labels}"}


def _group_ui(bucket):
    """UI observations -> goals. One group per screen and kind of capability (filters, tables, figures, viewpoint switches, other controls): several observations that belong to one
    workflow become ONE story that keeps a link to every observation it came from. A group of one bare control carries no user goal by itself, so it is returned as an
    observation, not a story. Nothing is invented: the wording only restates what was observed (screen, kind of control, labels)."""
    groups = {}
    for r, m in bucket:
        screen, role, label = m.group("screen").strip(), m.group("role").lower(), m.group("label").strip()
        kind = role if role in _UI_GOALS else "control"
        if uigaps.NOTIFY.search(label):                          # an indicator is not a user goal: what it signals is not established
            kind = "indicator"
        elif kind == "control" and set(re.findall(r"[a-z]+", label.lower())) & uigaps.ROLE_NOUNS:
            kind = "toggle"                                      # a role / viewpoint selector: grouped with the other viewpoint switches of its screen
        groups.setdefault((screen, kind), []).append((r, label))
    for (screen, kind) in [k for k in groups if k[1] == "control"]:                      # a Reset control belongs to the filters of its own screen, not to unrelated controls
        resets = [x for x in groups[(screen, kind)] if x[1].lower() == "reset"]
        if resets and (screen, "combobox") in groups:
            groups[(screen, "combobox")] += resets
            groups[(screen, kind)] = [x for x in groups[(screen, kind)] if x not in resets]
            if not groups[(screen, kind)]:
                del groups[(screen, kind)]
    out = []
    for (screen, kind), items in groups.items():
        labels = list(dict.fromkeys(label for _, label in items))
        ids = [r.get("sourceId") or r["id"] for r, _ in items]
        uids = [_k(r) for r, _ in items]
        refs = [_ref(r) for r, _ in items]
        if kind == "indicator" or (kind == "control" and len(items) == 1):
            out.append({"story": None, "observation": {"screen": screen, "observed": f"control '{labels[0]}'", "sourceIds": ids, "refs": refs,
                                                       "reason": ("an indicator: what it signals is not established, so no user goal can be formed from it" if kind == "indicator" else
                                                                 "a single control: no user goal can be formed from it without business context")}})
            continue
        shown = ", ".join(f"'{x}'" for x in labels)
        if kind == "combobox" and any(x.lower() == "reset" for x in labels):
            shown = ", ".join(f"'{x}'" for x in labels if x.lower() != "reset")
        goal = (_UI_GOALS.get(kind) or "use the controls {labels} on the {screen} screen").format(screen=screen, labels=shown)
        if kind == "combobox" and any(x.lower() == "reset" for x in labels):
            goal += " and reset them"
        out.append({"story": f"As [MISSING: role], I want to {goal}, so that [MISSING: business benefit]", "workflow": f"{screen}: {goal}", "ids": ids, "uids": uids, "refs": refs})
    return out



def _by_feature(stories):
    """Per feature: how many stories and how many are development-ready. A story with no feature is grouped under 'No feature'."""
    rows = {}
    for s_ in stories:
        key = (s_.get("feature") or {}).get("id") or "-"
        row = rows.setdefault(key, {"featureId": key if key != "-" else None, "feature": (s_.get("feature") or {}).get("name") or "No feature", "stories": 0, "developmentReady": 0})
        row["stories"] += 1
        row["developmentReady"] += 1 if s_.get("readiness") == "Development-ready" else 0
    return list(rows.values())


_ONLY_RX = re.compile(r"^only (?:the |an? )?(?P<a>[a-z][a-z -]{1,50}?) (?:can|may|is able to|shall be able to) (?P<v>[^.;]+)", re.I)
_ACTOR_VERB_RX = re.compile(r"^(?:the |an? )?(?P<a>[a-z][a-z -]{1,40}?) (?:shall|must|should|will|can|may) (?:be able to )?(?P<v>[^.;]+)", re.I)
_NOT_ROLES = {"system", "application", "app", "software", "service", "platform", "it", "this", "that", "there"}
# A role is a kind of person, never a pronoun, a quantified thing ("All open findings") or a clause ("developer is notified and"): such a subject is not a role and the story is left without one (and asked about).
_NOT_ROLE_START = re.compile(r"(?i)^(?:if\s+)?(?:you|your|we|they|he|she|all|each|every|any|some|no|both|these|those|one|two|three|four|five)\b")
_NOT_ROLE_CLAUSE = re.compile(r"(?i)\b(?:is|are|was|were|be|been|and|or|if|when|then)\b")



def story_title(r):
    """The story's own heading from the source ('US-01  Browse my reviewable work items' -> 'Browse my reviewable work items'); '' when the source gives none."""
    sec = str((r.get("ref") or {}).get("section") or "").strip()
    t = re.sub(r"^(?:[A-Z]{1,4}-\d+(?:-\d+)?)\s*[-:.]?\s*", "", sec)
    t = re.sub(r"^\d+\.\s*", "", t).strip()
    return t if t and not re.match(r"(?i)^(?:as an?|user story)\b", t) else ""


def _new_title(text):
    """A requirement-derived story has no heading in the source: the title is its first sentence or clause, cut at a word boundary only when very long."""
    first = re.split(r"(?<=[a-z0-9)])[.;](?:\s|$)", text.strip(), maxsplit=1)[0].strip().rstrip(".")
    if len(first) > 90:
        first = first[:90].rsplit(" ", 1)[0] + " ..."
    return first[:1].upper() + first[1:]


def _article(role):
    r = role.strip().lower()
    if re.match(r"(?:uni|use[rd]?\b|usu|uti|eu|one\b)", r):          # "user", "unit": the first sound is "you"/"won", not a vowel
        return "a"
    return "an" if r[:1] in "aeiou" else "a"


def _split_actor(t):
    """(role, capability) when the requirement itself names a user role and an ability ('Only the initiating developer can cancel X' -> role + 'cancel X'); else (None, None).
    The software is never a role, and nothing is guessed from a sentence without an actor."""
    for rx in (_ONLY_RX, _ACTOR_VERB_RX):
        m = rx.match(t.strip())
        if m:
            role = m.group("a").strip()
            if role.lower() in _NOT_ROLES or _NOT_ROLE_START.match(role) or _NOT_ROLE_CLAUSE.search(role) or len(role.split()) > 4 or re.match(r"(?i)^(?:not|be)\b", m.group("v")):
                continue                                                      # "A saved draft must not be treated ..." states a rule about a thing, not an ability of a role
            return role, m.group("v").strip().rstrip(".")
    return _stated_doer(t)


def _actor_subject(t, disc):
    """(wording, verb phrase) when a sentence OPENS with a role Requirements Discovery recorded (confirmed or assumed) in the singular or in its regular plural ("Growers sow seed trays" for the
    actor "Grower"), followed by what it does; else (None, None). Only the exact name or the name plus "s" / "es" matches: no stemming, no shared-word or fuzzy match."""
    t = storyctx.strip_id_lead(" ".join(str(t or "").split()))
    names = {str(a_.get("name") or "").strip() for a_ in ((disc or {}).get("actors") or []) + ((disc or {}).get("assumedActors") or [])} - {""}
    for nm in sorted(names, key=len, reverse=True):
        m = re.match(r"(?i)^(?:the |an? |all |some )?(?P<who>" + re.escape(nm) + r"(?:e?s)?)\s+(?P<v>[^.;]{3,})", t)
        if m and not re.match(r"(?i)(?:is|are|was|were|be|been|not|and|or|if|when|then|who|that|which)\b", m.group("v")):
            return m.group("who"), m.group("v").rstrip(".")
    return None, None


def _stated_doer(t):
    """(role, capability) for a present-tense or passive sentence ("The X approves each change", "A berth is assigned by the Y"): the doer is the noun Requirements Discovery's own doer reading
    finds in the sentence (the same evidence that makes it an assumed actor), never one read from a word list here. The role is still judged by `_vet_role`; the capability is the doer's own verb
    phrase for an active sentence and left open for a passive one (the sentence is then the capability). (None, None) when the sentence names no doer."""
    t = " ".join(str(t or "").split())
    for h in storyctx.doer_candidates([{"originalText": t}]):
        if h["kind"] != "agent" or not h.get("verb") or h["name"].lower() in _NOT_ROLES or _NOT_ROLE_START.match(h["name"]) or _NOT_ROLE_CLAUSE.search(h["name"]) or len(h["name"].split()) > 4:
            continue
        m = re.match(r"(?i)^(?:the |an? )?" + re.escape(h["name"]) + r"\s+(?P<v>[^.;]+)", t)
        if m and re.match(r"(?i)(?:must|shall|should|can|could|may|might|will|would|cannot)\b", m.group("v")):
            continue                                                            # an obligation or ability sentence belongs to the existing path, not to a present-tense statement
        if m and not re.match(r"(?i)(?:is|are|was|were|be|been|not)\b", m.group("v")):
            words = m.group("v").split()
            return h["name"], " ".join([permissions._base_verb(words[0])] + words[1:]).rstrip(".")
        if not m and re.search(r"(?i)\bby\s+(?:the |an? )?" + re.escape(h["name"]) + r"\b", t):
            return h["name"], None                                             # the doer of a passive ("... is assigned by the Y")
    return None, None


def _story_label(st, n=72):
    """What a person calls the story: its title in business words, never its internal id."""
    t = re.sub(r"(?i)^\W*(?:note|important)\s*\W?\s*:\s*\W*", "", " ".join(str(st.get("title") or st.get("sourceStatement") or "").split())).strip(" *")
    return t if len(t) <= n else t[: n - 1].rstrip() + "\u2026"


_ROLE_RANK = {"explicit": 0, "derived": 1, "assumed": 2, "suggested": 3}


def _vet_role(role, basis, disc, first, atom, ability):
    """(role, basis, evidence) once the shared role-evidence classifier (`permissions.classify_role`) has judged each role the story would name. Evidence Requirements Discovery recorded is authoritative:
    a role it did not confirm stays unconfirmed here (an assumption to confirm), and a name that is not a person or role (an interface component, an object, a system) is no role at all."""
    if not role:
        return role, basis, None
    verb = (re.findall(r"[a-z]+", str(ability or "").lower()) or [""])[0]
    evs = [permissions.classify_role(r_, disc, first, atom, verb) for r_ in _roles_of(role)]
    if any(e_["class"] == "rejected" for e_ in evs):
        return "", "", None
    ev = max(evs, key=lambda e_: _ROLE_RANK.get(e_["class"], 9))
    if len(evs) == 1:                                                         # ONE canonical display name per Discovery actor; the wording the requirement used is kept apart
        pool = [a_ for a_ in (disc or {}).get("actors") or [] if ev.get("actorId") and a_.get("id") == ev["actorId"]] + \
               [a_ for a_ in (disc or {}).get("assumedActors") or [] if ev.get("assumedActorId") and a_.get("id") == ev["assumedActorId"]]
        canon = str(pool[0].get("name") or "").strip() if pool else ""
        if canon and canon != role:
            ev = {**ev, "sourceWording": role}
            role = canon
    cls = ev["class"]
    # the basis text always agrees with the class: nothing explicit is described as assumed, and nothing assumed, derived or suggested is described as stated
    if cls == "explicit":
        if str(basis).startswith(("assumed", "derived", "suggested")):
            basis = "the role Requirements Discovery recorded as explicit (" + str(ev.get("rule") or "a role the sources name") + ")"
    elif not str(basis).startswith(("assumed", "derived") if cls == "derived" else cls):      # a role derived from the document is an assumption too: the story keeps the wording that says which
        if cls == "derived":
            basis = "derived: " + str(ev.get("rule") or "the document is written for this role") + " (unconfirmed, see the scope question)"
        elif cls == "suggested":
            basis = "suggested: a role proposed for this feature, not stated in the sources (unconfirmed, see the role-confirmation question)"
        else:
            basis = "assumed: named only as the doer of the action, not stated as a role (unconfirmed, see the role-confirmation question)"
    return role, basis, ev


def _role_evidence_fields(ev):
    """What the story keeps of the role evidence it was given: its class, rule, source and the Discovery ids (question, assumed actor) that trace it back."""
    if not ev:
        return {}
    return {"class": ev["class"], **{k: ev[k] for k in ("rule", "source", "questionId", "assumedActorId", "actorId", "sourceWording") if ev.get(k)}}


def _role_confirmed(role_derivation):
    cls = role_derivation.get("class")
    if cls:
        return cls == "explicit"
    return not str(role_derivation.get("basis") or "").startswith(("assumed", "derived"))


def _question_evidence(stories):
    """The source statements a story question rests on: one per story, in full (never shortened, never capped), each with its source reference. The run report's open-questions
    register shows them as what the source says."""
    return [{"text": " ".join(str(s_.get("sourceStatement") or "").split()), "ref": (s_.get("sourceRefs") or [{}])[0]} for s_ in stories if str(s_.get("sourceStatement") or "").strip()]


def _role_question(members, sub, sources):
    """One non-blocking question for the stories of a subject whose role is named but not confirmed: it keeps the Discovery question ids, the assumed-actor ids and the source references."""
    ev = {}
    for s_ in members:
        d = (s_.get("derivation") or {}).get("role") or {}
        ev.setdefault(str(d.get("value")), d)
    names = sorted(ev)
    titles = [_story_label(s_) for s_ in members]
    canon = list(dict.fromkeys(c for s_ in members for c in (s_.get("requirementIds") or [])))
    every = [(s_.get("derivation") or {}).get("role") or {} for s_ in members]          # the stories of one role may come from several sections: keep every Discovery id they rest on
    cq = sorted({d["questionId"] for d in every if d.get("questionId")})
    aa = sorted({d["assumedActorId"] for d in every if d.get("assumedActorId")})
    who = ", ".join(f'"{n}"' for n in names)
    return {"kind": "client-clarification", "questionType": "missing-decision", "gapKind": "role-confirmation", "status": "open", "askWho": "Product Owner", "originSkill": "user-story-finalization",
            "about": members[0]["id"], "aboutIds": [s_["id"] for s_ in members], "aboutTitles": titles, "subject": sub or "stories without a feature",
            "question": f"Is {who} a role of the product that may perform {'this story' if len(members) == 1 else 'these ' + str(len(members)) + ' stories'}? The sources name it only as the one who does the action, never as a role"
                        + (f' ("{titles[0]}")' if len(members) == 1 else "") + ".",
            "whyNeeded": "The sources only imply this role, so the stories keep it as an assumption until the business confirms it. A role is optional: this never blocks the stories.",
            "decisionNeeded": "Confirm the role (or name the correct one); then say whether other roles may do the same.",
            "whatIsKnown": [f'{n}: {d.get("rule") or "named as the doer of an action"}' for n, d in sorted(ev.items())],
            "relatedRequirementIds": canon, "relatedFeatureIds": sorted({(s_.get("feature") or {}).get("id") for s_ in members if (s_.get("feature") or {}).get("id")}), "relatedQuestionIds": cq,
            "evidence": _question_evidence(members), "source": sources,
            "decisionId": members[0]["id"], "relatedIds": [members[0]["id"]] + canon + aa + cq, "options": [], "freeText": True, "answer": None,
            "priority": "Medium", "priorityBasis": "an unconfirmed role does not stop the story from being built; it is confirmed alongside the other open questions"}


_PLAIN_FIELD = {"business benefit": "a business benefit (\"so that ...\")", "capability": "what the story delivers", "story statement (as a / I want / so that)": "a story statement"}


def _plain_field(f):
    """A missing-list entry in the words the Product Owner uses (L7): every acceptance-criteria variant is 'acceptance criteria (a checkable result)'."""
    return "acceptance criteria (a checkable result)" if str(f).startswith("acceptance criteria") else _PLAIN_FIELD.get(f, f)


def _story_epic(s_):
    return str(s_.get("epic") or (s_.get("feature") or {}).get("name") or "")


_QUALIFIED_THING = re.compile(r"(?i)^\W*(?:to\s+)?(?!(?:is|are|be|have|get|being|it|they|he|she|we|you|i)\b)[a-z][\w/-]*(?:\s+(?!(?:it|they|he|she|we|you|i|that|which|who|when|if)\b)[\w/-]+){0,2}\s+(?:is|are)\s+(?:not\s+)?[a-z]+(?:ed|en)\b")   # "actions (...) are audited": a thing acted upon, nobody acts


def _join_and(items):
    items = [str(x) for x in items if x]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _story_question(members, sub, sources, shared_benefit, benefit_asked_apart=False, per_epic=False):
    """One clarification about stories, written for the person who must answer it: business titles instead of internal ids, why it matters, what is already known, what exactly to decide. Stories
    that lack only the same thing share ONE question (a decision about the business benefit is one decision, not one per story)."""
    sub = re.sub(r"\s*\([^)]{25,}\)\s*$", "", str(sub or ""))     # a heading's long note ("(This is not final and may change ...)") is not part of the subject the question names
    fields = list(dict.fromkeys(f for s_ in members for f in s_["missing"] if not (shared_benefit and str(f).startswith("acceptance criteria"))
                                and not (benefit_asked_apart and f == "business benefit")))      # the shared benefit question is about the benefit only; the others leave the benefit to it
    titles = [_story_label(s_) for s_ in members]
    canon = list(dict.fromkeys(c for s_ in members for c in (s_.get("requirementIds") or [])))
    [x for s_ in members for x in (s_.get("sourceRefs") or []) if isinstance(x, dict)]
    known = []
    for s_ in members:
        d = s_.get("derivation") or {}
        bits = []
        if (d.get("role") or {}).get("value"):
            bits.append(f'role: {d["role"]["value"]} ({d["role"]["basis"].split(":")[0]})')
        if (d.get("capability") or {}).get("value"):
            bits.append("capability: from the requirement")
        if s_.get("acceptanceCriteriaItems"):
            bits.append(f'{len(s_["acceptanceCriteriaItems"])} draft acceptance criteria')
        known.append(f'"{_story_label(s_, 48)}": ' + ", ".join(bits))
    cands_ = next((s_.get("benefitCandidates") for s_ in members if s_.get("benefitCandidates")), None) or []
    epics_ = list(dict.fromkeys(_story_epic(s_) for s_ in members))
    if shared_benefit and len(members) > 6 and len(epics_) > 1:          # many stories over several modules: the person names one objective per module
        titles = [f'{e_ or "other stories"} ({sum(1 for s_ in members if _story_epic(s_) == e_)})' for e_ in epics_]
    if fields == ["business benefit"] and cands_:
        listed = [f'{c_.get("id") or "outcome"}: {storyctx.outcome_clause(c_.get("text"))}' for c_ in cands_]
        q = {"question": f'Which business objective does {"this story" if len(members) == 1 else "each of these " + str(len(members)) + " stories"} serve'
                         + (f' (they span {len(epics_)} modules, listed below)' if len(epics_) > 1 else (f' in "{sub}"' if sub and sub != "all" else "")) + '?',
             "whyNeeded": "A story needs a benefit. The document states business outcomes but does not say which one these stories serve, so the business must say it.",
             "decisionNeeded": "Name the outcome id for each story (one id is enough when it applies to all): " + "; ".join(listed) + ".", "options": listed}
    elif fields == ["business benefit"]:
        q = {"question": f'What business benefit should {"this story" if len(members) == 1 else "these " + str(len(members)) + " stories"} deliver ("so that ...")? The sources do not state one.',
             "whyNeeded": "A story needs a stated benefit to be ready for development. It must come from the business: it cannot be derived from the steps.",
             "decisionNeeded": "State the business outcome the workflow achieves (one sentence that applies to all of them is enough), or a benefit for each story."}
    elif per_epic and fields and all(f == "business benefit" or str(f).startswith("acceptance criteria") for f in fields):
        no_b = [] if benefit_asked_apart else [s_ for s_ in members if "business benefit" in s_["missing"]]
        no_ac = [s_ for s_ in members if any(str(f).startswith("acceptance criteria") for f in s_["missing"])]
        n_ = len(members)
        parts, decide = [], []
        if no_b:
            parts.append(f'which business objective {"does this story" if len(no_b) == 1 else ("do these stories" if len(no_b) == n_ else f"do {len(no_b)} of them")} serve'
                         + ("" if len(no_b) == n_ else " (" + "; ".join(f'"{_story_label(x, 60)}"' for x in no_b[:5]) + (" and others" if len(no_b) > 5 else "") + ")"))
            listed = [f'{c_.get("id") or "objective"}: {storyctx.outcome_clause(c_.get("text"))}' for c_ in (cands_ or [])]
            decide.append("name the objective (one id can cover them all)" + (": " + "; ".join(listed) if listed else ""))
        if no_ac:
            parts.append("what result shows " + ("it" if len(no_ac) == 1 and n_ == 1 else "each of these") + " works: " + "; ".join(f'"{_story_label(x, 60)}"' for x in no_ac[:6]) + (" and others" if len(no_ac) > 6 else ""))
            decide.append("for each, state the observable result (Given ..., When ..., Then ...)")
        ask_ = (f'what result shows that {"it works" if n_ == 1 else "each of its " + str(n_) + " stories works"}' if no_ac else "")
        ask_b = ("which business objective " + ("it serves" if n_ == 1 else "they serve")) if no_b else ""
        q = {"question": f'For "{sub}": ' + " and ".join(x for x in (ask_, ask_b) if x) + "?",           # one short ask; the stories are listed in whatIsKnown
             "whyNeeded": "A story is ready only with a business benefit and a checkable result. The sources state neither for these; a role is optional and not asked.",
             "decisionNeeded": "; ".join(decide)[:1].upper() + "; ".join(decide)[1:] + ".", "options": [f'{c_.get("id") or "objective"}: {storyctx.outcome_clause(c_.get("text"))}' for c_ in (cands_ or [])] if no_b else []}
    elif all(str(f).startswith("acceptance criteria") for f in fields):       # L7: one plain question: what result shows each story works
        q = {"question": f'What result shows that {"this story works" if len(members) == 1 else "each of these " + str(len(members)) + " stories works"}? The sources state no checkable outcome.',
             "whyNeeded": "Without a checkable result the story cannot be tested; the drafted criteria only repeat the requirement.",
             "decisionNeeded": "For each, state the observable result (for example: Given ..., When ..., Then ...)."}
    else:
        plain = list(dict.fromkeys(_plain_field(f) for f in fields))
        q = {"question": f'{"This story still needs" if len(members) == 1 else "These " + str(len(members)) + " stories still need"}: {_join_and(plain)}.',
             "whyNeeded": "A story that lacks any of these cannot be built or tested as intended.",
             "decisionNeeded": "Supply each missing item (one benefit or result may apply to several stories)."}
    if origin_new_ := all(s_.get("origin") != "existing" for s_ in members):
        known = [f'"{t_}"' for t_ in titles]                                  # what the question is about, one story (or module) per line, instead of internal derivation notes
    return {"kind": "client-clarification", "questionType": "missing-decision", "status": "open", "askWho": "Product Owner", "originSkill": "user-story-finalization", "about": members[0]["id"],
            "aboutIds": [s_["id"] for s_ in members], "aboutTitles": titles, "missing": fields, "subject": sub or "stories without a feature", **q, "whatIsKnown": known,
            "relatedRequirementIds": canon, "relatedFeatureIds": sorted({(s_.get("feature") or {}).get("id") for s_ in members if (s_.get("feature") or {}).get("id")}),
            "evidence": _question_evidence(members), "source": sources,
            "decisionId": members[0]["id"], "relatedIds": [members[0]["id"]] + canon, "options": q.get("options", []), "freeText": True, "answer": None}


def _missing_question(sid, missing, source):
    return {"kind": "client-clarification", "questionType": "missing-decision", "status": "open", "askWho": "Product Owner", "about": sid, "missing": list(missing),
            "question": f"Story {sid} is incomplete. Please supply: {', '.join(missing)}.", "source": source}


# --- priority, roles, goals, INVEST and acceptance criteria: all read from the wording of the sources, nothing is invented ---------------------------------------------
_PRIORITY_RX = re.compile(r"\b(?:priority|moscow)\b\s*(?:level)?\s*[:=\-]\s*(critical|blocker|high|medium|low|p[0-4]|must(?: have)?|should(?: have)?|could(?: have)?|won'?t(?: have)?)\b", re.I)
NOT_SPECIFIED = "Not specified"


def _norm_priority(v):
    v = " ".join(str(v).split()).strip(" .")
    m = re.fullmatch(r"(?i)(must|should|could|won'?t)(?: have)?", v)
    if m:
        return m.group(1).capitalize() + " have"
    return v.upper() if re.fullmatch(r"(?i)p[0-4]", v) else v[:1].upper() + v[1:].lower()


def _prio_fields(r):
    return {**(r.get("fields") or {}), **({"priority": r["priority"]} if r.get("priority") else {})}


def source_priority(*texts, fields=None, atom=None):
    """(priority, basis). The priority the SOURCE states: a 'Priority' field of the record, a 'Priority: High' label in its text, or the priority Discovery read from it. When the
    sources state none the answer is 'Not specified': a priority is never guessed from an obligation word (shall / must) or from the wording of the requirement."""
    for k, v in (fields or {}).items():
        if str(k).lower() in ("priority", "moscow") and str(v or "").strip():
            return _norm_priority(v), f"the source's '{k}' field"
    for t in texts:
        m = _PRIORITY_RX.search(str(t or ""))
        if m:
            return _norm_priority(m.group(1)), f"stated in the source: '{m.group(0)}'"
    ap = str((atom or {}).get("priority") or "")
    if ap and not ap.lower().startswith("not specified"):
        return _norm_priority(ap), "the priority Requirements Discovery read from the source"
    return NOT_SPECIFIED, "the sources state no priority"


_SPLIT_ROLES_RX = re.compile(r"\s*(?:,|&|\band\b|\bor\b)\s*", re.I)
_GOAL_VERBS = ("view|see|edit|create|add|delete|remove|cancel|submit|save|display|show|select|search|filter|export|assign|approve|reject|notify|send|update|raise|reopen|close|rename|record|"
               "capture|store|provide|allow|upload|download|reset|sort|configure|manage|track|reassign|escalate|review|comment|attach|import")
_GOAL_SPLIT_RX = re.compile(r";\s*|\s+and then\s+|,?\s+and\s+(?=(?:" + _GOAL_VERBS + r")\b)", re.I)
_TECH_RX = re.compile(r"\b(sql|database|db table|column|endpoint|rest api|json|stored procedure|index|cron|microservice|class|method|schema)\b", re.I)


def _sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-Z0-9\"'(])", " ".join(str(t).split())) if s.strip()]


def _roles_of(role):
    """The distinct roles one role phrase joins ('Editor and Publisher' -> two)."""
    parts = [p.strip() for p in _SPLIT_ROLES_RX.split(str(role or "")) if p.strip()]
    return parts if len(parts) > 1 else ([role] if role else [])


def _goals(cap):
    """The separate goals one capability states: split at ';' and at 'and <verb>'. A long list of items for ONE verb ('display A, B, C, D, E, F') is reported as a list size instead."""
    parts = [p.strip() for p in _GOAL_SPLIT_RX.split(str(cap or "")) if p and p.strip()]
    return parts or ([str(cap)] if cap else [])


def _list_size(cap):
    return len([x for x in re.split(r"\s*,\s*|\s+and\s+", str(cap or "")) if x.strip()])


def _criterion_has_outcome(text):
    """A criterion counts only when it states something checkable: a Given/When/Then with a real 'then' part, or a sentence with an outcome, refusal or obligation."""
    t = " ".join(str(text or "").split())
    m = re.search(r"\bthen\b(.+)$", t, re.I)
    if GWT_RX.search(t) or CRITERION_RX.match(t):
        return bool(m and len(re.findall(r"[A-Za-z]{2,}", m.group(1))) >= 2)
    return len(re.findall(r"[A-Za-z]{2,}", t)) >= 4 and bool(OUTCOME_RX.search(t) or DENY_RX.search(t) or states_obligation(t) or re.search(r"\b(?:is|are|was|were|be|been|remains?|stays?|does|do|has|have)\b", t, re.I))


_AC_RESTATED = "acceptance criteria (none stated by the source; the drafted ones restate the requirement)"       # the missing-list entry for a story whose only criteria restate the requirement


def _counts_as_criterion(i):
    """A criterion counts toward testability and completeness when it states a checkable outcome AND is not a mere restatement of the requirement: a criterion drafted from the requirement's
    own wording counts only when it has a Given/When condition and does not restate the source (DS-005)."""
    if not i.get("testable"):
        return False
    return not i.get("derived") or (not str(i.get("basis") or "").startswith("restated") and bool(re.match(r"(?i)^(?:given|when)\b", str(i.get("text") or ""))))


def _ac_items(sid, entries, default_ref):
    """Structured criteria: [{id, text, source, testable}] from (id, text, source reference) triples; one item per criterion, each keeps its source reference."""
    out = []
    for n, (cid, text, ref) in enumerate(entries, 1):
        text = str(text or "").strip()
        if text:
            out.append({"id": cid or f"{sid}-AC{n}", "text": text, "source": ref or default_ref, "testable": _criterion_has_outcome(text)})
    return out


def _check(result, reason):
    return {"result": result, "reason": reason}


def _invest(p, role, cap, benefit, items, vague, roles, goals):
    """INVEST, per story, from the story's own content: Pass / Fail / Needs input with a reason each, and a splitting suggestion for a story that joins roles or goals."""
    text = " ".join([p.get("source_text") or "", cap or ""])
    dep = DEP_RX.search(text)
    tech = _TECH_RX.search(cap or "")
    split = []
    if len(roles) > 1:
        split.append({"reason": f"joins {len(roles)} roles", "parts": [f"As a {x}, I want {_want(cap)}" for x in roles]})
    if len(goals) > 1:
        split.append({"reason": f"states {len(goals)} separate goals", "parts": [f"As {_article(role) + ' ' + role if role else '[role]'}, I want {_want(g)}" for g in goals]})
    if len(items) > 7:
        split.append({"reason": f"{len(items)} acceptance criteria (more than 7)", "parts": ["group the criteria by goal and give each group its own story"]})
    n_list = _list_size(cap) if len(goals) <= 1 else 0
    inv = {"independent": _check("Needs input", f"the source names a dependency: '{dep.group(0)}'") if dep else _check("Pass", "no dependency wording in the source"),
           "negotiable": _check("Needs input", f"prescribes an implementation detail ('{tech.group(0)}')") if tech else _check("Pass", "states what is needed, not how"),
           "valuable": (_check("Pass", "a business benefit is derived from a stated business objective (unconfirmed)") if p.get("benefit_derived") else _check("Pass", "a business benefit is stated"))
                       if benefit else _check("Needs input", "no business benefit is stated"),
           "estimable": _check("Needs input", "the capability is not stated") if not cap else (_check("Needs input", "vague wording: " + ", ".join(vague)) if vague else _check("Pass", "the capability is stated and not vague")),
           "small": (_check("Fail", "; ".join(s["reason"] for s in split)) if split else
                     (_check("Needs input", f"lists {n_list} items in one story: confirm whether they are one goal or several") if n_list >= 6 else _check("Pass", f"one goal, {len(items)} acceptance criteria"))),
           "testable": (_check("Needs input", "no acceptance criteria") if not items else
                        (_check("Needs input", "the only criteria drafted restate the requirement's own wording: the source states none") if all(i.get("derived") and not _counts_as_criterion(i) for i in items) else
                         (_check("Fail", "no criterion states a checkable outcome") if not any(_counts_as_criterion(i) for i in items) else
                          (_check("Needs input", "vague wording without a measurable target: " + ", ".join(vague)) if vague else _check("Pass", f"{sum(1 for i in items if _counts_as_criterion(i))} criterion(s) state a checkable outcome")))))}
    results = [v["result"] for v in inv.values()]
    inv["overall"] = "Fail" if "Fail" in results else ("Needs input" if "Needs input" in results else "Pass")
    inv["failed"] = [k for k, v in inv.items() if isinstance(v, dict) and v["result"] == "Fail"]
    if split:
        inv["splitSuggestion"] = split
    return inv


def _want(cap):
    cap = str(cap or "").strip()
    return cap if re.match(r"(?i)^(?:to|that)\b", cap) else "to " + cap


def _norm_clar(v):
    """A Product Owner clarification in one shape: {answer, role, capability, benefit, priority, acceptanceCriteria: [text]}. A plain string is only an answer."""
    if v is None or v == "":
        return None
    if not isinstance(v, dict):
        return {"answer": str(v), "role": "", "capability": "", "benefit": "", "priority": "", "acceptanceCriteria": []}
    ac = v.get("acceptanceCriteria", v.get("acceptance_criteria", v.get("ac")))
    ac = [ac] if isinstance(ac, (str, dict)) else list(ac or [])
    ac = [str(x.get("text") if isinstance(x, dict) else x).strip() for x in ac if (x.get("text") if isinstance(x, dict) else x)]
    out = {"answer": str(v.get("answer") or v.get("text") or "").strip(), "role": str(v.get("role") or "").strip(), "capability": str(v.get("capability") or v.get("want") or "").strip(),
           "benefit": str(v.get("benefit") or v.get("soThat") or "").strip(), "priority": str(v.get("priority") or "").strip(), "acceptanceCriteria": ac}
    return out if any(out.values()) else None


def load_clarifications(data):
    """Product Owner clarifications from a JSON document -> {story or requirement id: clarification}. Accepts {id: answer-or-object}, {"clarifications": {...}} or
    [{"id": ..., "answer"/"role"/"benefit"/...}]. Anything else is rejected with a clear message rather than ignored."""
    if data is None:
        return {}
    if isinstance(data, dict) and isinstance(data.get("clarifications"), (dict, list)):
        data = data["clarifications"]
    if isinstance(data, list):
        out = {}
        for x in data:
            if not isinstance(x, dict) or not (x.get("id") or x.get("story") or x.get("about")):
                raise ValueError("each clarification needs an 'id' (the story or requirement it answers)")
            out[str(x.get("id") or x.get("story") or x.get("about"))] = x
        return out
    if isinstance(data, dict):
        return {str(k): v for k, v in data.items()}
    raise ValueError("clarifications must be an object {id: answer} or a list of {id, answer} objects")


def _finish(p, clar, vague):
    """One story from its parts: the clarification applied, the text, the structured criteria, what is missing, INVEST and development readiness are all COMPUTED here from the content,
    so a story's completeness is never a self-declared flag."""
    role, cap, benefit, items = p.get("role") or "", p.get("capability") or "", p.get("benefit") or "", list(p["items"])
    c = _norm_clar(clar)
    applied, conflicts, prio, prio_basis = [], [], p["priority"][0], p["priority"][1]
    if c:
        for fld, cur in (("role", role), ("capability", cap), ("benefit", benefit)):
            v = c.get(fld)
            if not v:
                continue
            if cur and cur.strip().lower() != v.strip().lower():
                conflicts.append(fld)
            elif not cur:
                applied.append(fld)
                role, cap, benefit = (v if fld == "role" else role), (v if fld == "capability" else cap), (v if fld == "benefit" else benefit)
        if c["acceptanceCriteria"]:                                  # the Product Owner's own criteria replace the ones drafted from the wording
            items = [i_ for i_ in items if not i_.get("derived")]
        for k, text in enumerate(c["acceptanceCriteria"], 1):
            items.append({"id": f"{p['id']}-PO{k}", "text": text, "source": {"origin": "Product Owner clarification"}, "testable": _criterion_has_outcome(text)})
        if c["acceptanceCriteria"]:
            applied.append("acceptanceCriteria")
        if c.get("priority"):
            if prio == NOT_SPECIFIED:
                prio, prio_basis = _norm_priority(c["priority"]), "Product Owner clarification"
                applied.append("priority")
            elif prio.lower() != _norm_priority(c["priority"]).lower():
                conflicts.append("priority")
    roles = _roles_of(role)
    goals = _goals(cap) if cap else []
    if len(roles) > 1:
        cap = re.sub(r"\bthey\b", "each of these roles", cap, flags=re.I)
    parsed = bool(role and cap) if p["origin_kind"] == "existing" else True
    if p["origin_kind"] == "existing" and not {"role", "capability", "benefit"} & set(applied) and p.get("text"):
        text = p["text"]
    else:
        so_that = benefit or "[MISSING: business benefit]"
        if role:
            want = _want(cap) if cap else "[MISSING: the capability this requirement gives the role]"
            text = f"As {_article(role)} {role}, I want {want}, so that {so_that}"
        else:                                                        # L4: no role in the source -> a capability story in the source's own words; a role is optional
            what = str(p.get("capability_text") or cap or "").strip().rstrip(".")
            what = (what[:1].upper() + what[1:]) if what else "[MISSING: the capability this requirement gives]"
            text = f"{what}, so that {so_that}"
    missing = []
    if p["origin_kind"] == "existing":
        if not parsed:
            missing.append("story statement (as a / I want / so that)")
        elif not benefit:
            missing.append("business benefit")
    else:                                                            # a role is optional (L4): a story without one is a capability story and is not incomplete
        if not cap:
            missing.append("capability")
        if not benefit:
            missing.append("business benefit")
    ok_items = [i for i in items if _counts_as_criterion(i)]       # DS-005: a criterion that only restates the requirement is a candidate, not a testable criterion
    if not items:
        missing.append("acceptance criteria")
    elif not ok_items:
        missing.append(_AC_RESTATED if all(i.get("derived") and not _counts_as_criterion(i) for i in items) else "acceptance criteria (none states a testable outcome)")
    if p["origin_kind"] == "existing" and vague:
        missing.append("measurable target for: " + ", ".join(vague))
    completeness = {"role": bool(role), "capability": bool(cap), "benefit": bool(benefit), "acceptanceCriteria": bool(ok_items)}
    inv = _invest({**p, "source_text": p.get("source_text") or p.get("text") or ""}, role, cap, benefit, items, vague, roles, goals)
    head = p.get("head") or {}
    req_ref = (head.get("sourceRequirementIds") or [None])[0] if "sourceRequirementIds" in head else (head.get("requirementIds") or [None])[0] or head.get("forRequirement")
    for i in items:                                                  # every criterion says where it comes from, as a short tag the report shows next to it
        i["text"] = storyctx.CHECKBOX.sub("", str(i.get("text") or ""))   # a checklist box of the source ("[ ] AG Grid renders ...") is not part of the criterion
        src = i.get("source") if isinstance(i.get("source"), dict) else {}
        if src.get("origin") == "Product Owner clarification":
            i["tag"] = "PO"
        elif i.get("derived"):
            i["tag"] = f"DERIVED{': ' + str(req_ref) if req_ref else ''}"
        elif str(p.get("origin") or "").startswith("new (grouped from UI"):
            i["tag"] = "UI"
        elif i.get("id") and not str(i["id"]).startswith(str(p["id"]) + "-"):
            i["tag"] = str(i["id"]) + (" (plugin number)" if i.get("idOrigin") == storytrace.GENERATED else "")      # the document's own criterion id (AC-03), or the plugin's number for it
        else:
            i["tag"] = str(req_ref or p["id"])
    ac_text = p["ac_string"]
    extra = [f"{i['id']}: {i['text']}" for i in items if i["id"].startswith(p["id"] + "-PO")]
    if extra:
        ac_text = "\n".join(x for x in [ac_text if ac_text and not ac_text.startswith("[MISSING") else ""] + extra if x)
    story = {"id": p["id"], "origin": p["origin"], **p.get("head", {}), "story": text, "storyForm": "user story" if role or p["origin_kind"] == "existing" else "capability story", "acceptanceCriteria": ac_text or "[MISSING: acceptance criteria]", "acceptanceCriteriaItems": items,
             "acceptanceCriteriaCount": len(items), **p.get("tail", {}), "missing": missing, "completeness": completeness, "priority": prio, "priorityBasis": prio_basis, "invest": inv, "status": "DRAFT"}
    if role:
        story["role"] = role
        story["roleConfirmed"] = _role_confirmed(((p.get("tail") or {}).get("derivation") or {}).get("role") or {})      # DS-006: only an explicit role is confirmed; an assumed, suggested or derived one is not
        if not story["roleConfirmed"]:
            story["completeness"] = {**story["completeness"], "roleConfirmed": False}       # additive: present only when the role is named but unconfirmed
    if len(roles) > 1:
        story["roles"] = roles
    if p.get("candidates"):
        story["candidateCriteria"] = p["candidates"]
    if c:
        applied_note = ("applied to the story: " + ", ".join(applied)) if applied else "recorded; it states no role, capability, benefit, criteria or priority in a form that can be applied, so the story is unchanged"
        story["productOwnerClarification"] = {"answer": c.get("answer") or "", "origin": "Product Owner (user-supplied)", "applied": applied, "note": applied_note,
                                              **({"conflictsWithSource": conflicts} if conflicts else {})}
    else:
        story["productOwnerClarification"] = None
    return story


def _own_id(r):
    """True when a statement carries a document id of its own (FR-12 stated for it), not one it inherits from its section (FR-07, FR-07-02 for the lines under heading FR-07). A requirement the
    document numbers on its own is a separate item: it is never joined or grouped into another statement's story."""
    rid = str(r.get("sourceId") or r.get("id") or "").upper()
    if not REQ_ID.fullmatch(rid) or is_generated_id(rid):
        return False
    sec = REQ_ID.match(str((r.get("ref") or {}).get("section") or "").strip())
    key = sec.group(0).upper() if sec else ""
    return not (key and (rid == key or rid.startswith(key + "-")))


def _epic_title(name):
    return re.sub(r"^\W*(?:[A-Z]{1,6}-\d+(?:\.\d+)*|\d+(?:\.\d+)*\.?)\s*[-–—:]?\s*", "", str(name or "")).strip() or str(name or "").strip()


def _epic_of(feat, r, outcome=None, feat_secs=None, sec_obj=None):
    """The epic a story belongs to and its objective, from the document's own structure: the feature (a specific titled section of requirements), else the statement's own section or the
    nearest specific heading above it. A container heading ("Functional Requirements", "General rules and constraints") is never an epic, nor is a feature that only
    holds many sections of the document (three or more: it is a container too). The objective is the feature's stated purpose,
    else the stated business outcome the story serves; each says what it rests on. {} when no specific heading exists."""
    name = ""
    if feat and feat.get("kind") != "general" and not CONTAINER_SECTION.match(_epic_title(feat.get("name"))) and len((feat_secs or {}).get(feat.get("id"), ())) < 3:
        name = _epic_title(feat["name"])
    if not name:
        ref = r.get("ref") or {}
        for h in [ref.get("section")] + list(reversed(str(ref.get("path") or "").split(" > "))):
            h = _epic_title(h)
            if h and not CONTAINER_SECTION.match(h):
                name = h
                break
    if not name:
        return {}
    out = {"epic": name}
    chain = _section_chain(r)
    own = next(((c, (sec_obj or {})[c]) for c in chain if c in (sec_obj or {})), None)
    purpose = (feat or {}).get("purpose")
    p_where = str(((purpose or {}).get("ref") or {}).get("where") or "") if isinstance(purpose, dict) else ""
    p_text = purpose.get("text") if isinstance(purpose, dict) else purpose
    if own:                                                          # L8: the objective the story's own section (or the nearest one above it) states
        out["epicObjective"] = {"text": own[1]["text"], "basis": f"the {own[1]['label'].lower()} stated for '{own[0]}' ({own[1]['id']})"}
    elif p_text and not str(p_text).startswith("Not specified") and (not p_where or any(p_where.strip() == c or c in p_where for c in chain)):
        out["epicObjective"] = {"text": str(p_text), "basis": "the feature's stated purpose"}     # only a purpose stated in the story's own sections: never another module's objective
    elif outcome:
        out["epicObjective"] = {"text": f"Support the stated business objective: {_clause(storyctx.strip_id_lead(str(outcome.get('text') or '')))}.", "basis": f"derived: {outcome.get('id') or 'stated objective'} (confirm)"}
    return out


def _new_story_id(r, taken):
    """The id of a story drafted for a requirement, keyed on the requirement's own stable id (NEW-FR-007), so adding or removing another requirement never renumbers it (DS-023).
    A requirement the document gives no id of its own (a plugin-generated one counts by position, so it is not stable) is keyed on a short hash of its wording instead."""
    import hashlib
    key = str(r.get("id") or "")
    if not key or is_generated_id(key):
        key = "T" + hashlib.sha1(" ".join(str(r.get("text") or r.get("title") or "").lower().split()).encode("utf-8")).hexdigest()[:6].upper()
    sid, n = "NEW-" + key.upper().replace(" ", "-"), 1
    while sid in taken:                                  # two records of one wording: a numeric suffix in draft order
        n += 1
        sid = f"NEW-{key.upper().replace(' ', '-')}-{n}"
    taken.add(sid)
    return sid


def _is_dup_heading(a, b):
    """True when statement a is only the heading of statement b (all its words occur in b) or the two are near-identical wording."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    return (len(ta) >= 3 and ta <= tb) or _similarity(a, b) >= 0.8


_TRACE_MATRIX = re.compile(r"(?i)\btraceability\s+matri(?:x|ces)\b|\bRTM\b")
_FILE_ROW = re.compile(r"(?i)^\s*(?:file|path|source file)\s*:\s*\S+\.(?:tsx?|jsx?|py|cs|java|kt|go|rb|php|sql|vue|html?|css|scss)\b")


def spec_index(spec):
    """The Specification Analysis output as a lookup: every name of a requirement (inventory id, uid, the document's own id) -> its analysed record, plus the
    unresolved conflicts by name. None when no usable specification is given."""
    reqs_ = ((spec or {}).get("specification") or {}).get("requirements")
    if not isinstance(reqs_, list):
        return None
    by_name, conflicts = {}, {}
    for r in reqs_:
        if isinstance(r, dict):
            for n in (r.get("id"), r.get("uid"), r.get("bizId")):
                if n:
                    by_name.setdefault(str(n).upper(), r)
    for c in ((spec.get("analysis") or {}).get("conflicts") or []):
        if not isinstance(c, dict) or str(c.get("status") or "unresolved") != "unresolved":
            continue
        for side, other in ((c.get("left"), c.get("right")), (c.get("right"), c.get("left"))):
            r = by_name.get(str(side or "").upper())
            o = by_name.get(str(other or "").upper())
            if r is not None:
                conflicts.setdefault(str(r.get("id")).upper(), []).append({"with": (o or {}).get("bizId") or other, "why": c.get("rationale") or c.get("why") or ""})
    return {"byName": by_name, "conflicts": conflicts}


def _apply_spec(out, idx, cites_of):
    """What Specification Analysis found about the requirements each story covers: the stories it depends on (from the requirements' `dependsOn`), the
    testability findings and the unresolved conflicts. Nothing is invented: each item names the requirement it comes from."""
    covers = {}                                            # requirement name -> stories that cover it
    for sid, cs in cites_of.items():
        for c in cs:
            covers.setdefault(str(c).upper(), set()).add(sid)
    for s_ in out:
        sid = str(s_["id"])
        names = {str(c).upper() for c in cites_of.get(sid, set())} | {str(c).upper() for c in s_.get("forRequirements") or []}
        recs_ = list({id(r): r for r in (idx["byName"].get(n) for n in names) if r is not None}.values())
        if not recs_:
            continue
        deps, dep_reqs, finds, confl = set(), set(), {}, []
        for r in recs_:
            for d in r.get("dependsOn") or []:
                dep_reqs.add(str(d))
                deps |= covers.get(str(d).upper(), set()) - {sid}
            for f in r.get("testabilityFindings") or []:
                if isinstance(f, dict) and f.get("kind") != "no-actor":          # a role is optional for a story: a missing actor is not a story finding
                    finds.setdefault((f.get("kind"), f.get("needs")), []).append(r.get("bizId") or r.get("id"))
            confl += idx["conflicts"].get(str(r.get("id")).upper(), [])
        if dep_reqs:
            s_["dependsOn"] = sorted(deps)
            s_["dependsOnRequirements"] = sorted(dep_reqs - names)
        if finds:
            s_["specificationFindings"] = [{"kind": k, "needs": n, "requirements": sorted(set(map(str, ids)))} for (k, n), ids in finds.items()]
        if confl:
            s_["conflictsWith"] = confl


def draft_stories(recs, approval=None, clarifications=None, ui_as_requirements=False, handoff=None, spec=None):
    """DRAFT stories. Existing stories (US-01 ...) are PRESERVED with their original ID, wording and acceptance criteria; gaps are flagged only where they really exist.
    A new story is drafted only for a requirement that no existing story cites. Metadata and background text never become stories.
    clarifications: {id: answer or {role, capability, benefit, acceptanceCriteria, priority}} from the Product Owner; a structured one is APPLIED (and recorded with its origin), a plain answer
    is recorded only. A story is never approved here: approval is the Approve step of the workflow, bound to the file it approves (`approval` is accepted and refused).
    spec: the Specification Analysis output of the run (optional): a statement it classes as context or non-functional is not a story, and each story carries the
    dependencies, testability findings and unresolved conflicts it found for the requirements the story covers."""
    clarifications = {str(k).upper(): v for k, v in (clarifications or {}).items()}
    sidx = spec_index(spec)
    recs = _unique_ids(recs)                            # the same unique ids Discovery and Analysis use (a repeated id becomes <id>-D<n>; the document's own id stays in sourceId)
    out, covered = [], set()
    cites_of = {}                                        # story id -> every requirement name it covers (for the requirement-to-story coverage)
    # An existing story is a user story as written. Labelled record rows (document control, dependency and decision records) and metadata are never stories,
    # even when the whole document is typed "user-stories".
    stories = [r for r in recs if r["type"] == "user-story" and (r["text"] or r["title"]) and not _is_empty_record_row(r)]
    all_ac = [r for r in recs if r["type"] == "acceptance-criterion"]
    # What each statement IS (requirement, rule, guidance, dependency, background ...): only genuine business requirements and rules can need a new story.
    disc = handoff if (handoff or {}).get("inventory") and (handoff or {}).get("requirements") else discover(recs, ui_as_requirements=ui_as_requirements)       # the Discovery output of the run when handed over
    inv = disc["inventory"]
    ref_index = disc.get("referenceIndex") or {}
    req_by_id = {a_["id"]: a_ for a_ in disc.get("requirements") or []}
    vocab = storyctx.actor_vocabulary(disc)
    by_biz = {e["bizId"]: e for e in inv if e.get("bizId")}
    feat_of, feat_acs, feat_secs = {}, {}, {}            # the feature each statement belongs to, the acceptance criteria the document's own structure gives that feature, and the sections it spans
    for f_ in disc.get("features") or []:
        if f_.get("kind") == "general":
            continue
        for b_ in list(f_.get("requirementIds") or []) + list(f_.get("otherItemIds") or []):
            e_ = by_biz.get(b_) or by_biz.get(re.sub(r"\.\d+$", "", str(b_)))      # an atom id (BR-23.1) belongs to its statement (BR-23)
            if e_:
                feat_of.setdefault(e_["id"], f_)
                feat_secs.setdefault(f_["id"], set()).add(str((e_.get("ref") or {}).get("section") or ""))
                if e_["category"] == classify.AC:
                    feat_acs.setdefault(f_["id"], []).append(e_)
    atoms_of = {}
    for a_ in disc.get("requirements") or []:
        atoms_of.setdefault(a_.get("entryId"), []).append(a_)
    rowkind_of = {e["id"]: e.get("rowKind") for e in inv}
    role_list = [n.strip() for a_ in disc.get("actors") or [] if permissions.is_explicit_actor(a_) for n in str(a_.get("name") or "").split(" / ") if n.strip()]
    role_names = [n.lower() for n in role_list]
    outcomes = [{"id": o.get("id") or (o.get("ref") or {}).get("id"), "text": o.get("text") or o.get("statement")} if isinstance(o, dict) else {"id": None, "text": str(o)}
                for o in ((disc.get("businessContext") or {}).get("outcomes") or [])]          # every outcome the sources state, each with the id the document gives it
    kind_of = {(e["id"], e["source"], json.dumps(e["ref"], sort_keys=True, default=str)): e["category"] for e in inv}
    kind_by_id = {}
    for e in inv:                                          # statements merged into one record (the lines of one proposed item) share that record's kind
        for m_ in [e["id"]] + list(e.get("members") or []):
            kind_by_id[(m_, e["source"])] = e["category"]
    not_stories, reason_of = {}, {}
    sec_obj = _section_objectives(inv)                     # L5: the objective each section states for itself
    outcome_list = storyctx.outcome_items(disc)            # the document's own business objectives, one item each
    made_up = {str(e.get("bizId")) for e in inv if e.get("idOrigin") == storytrace.GENERATED}
    for o_ in outcome_list:
        if str(o_.get("id")) in made_up:
            o_["generatedId"] = True                        # a number the plugin gave the objective: no citation can mean it
    common = storyctx.common_stems([e.get("originalText") for e in inv])      # the everyday vocabulary of the document (None for a very short one: then no objective is matched by words)

    def clar_for(sid, names):
        for k in [str(sid)] + list(names):
            if str(k).upper() in clarifications:
                return clarifications[str(k).upper()]
        return None

    def skip(r, cat, reason, requirement=True):
        not_stories[reason] = not_stories.get(reason, 0) + 1
        if requirement:
            for n in (r.get("id"), r.get("sourceId"), _k(r)):
                if n:
                    reason_of[str(n).upper()] = reason

    for r in stories:
        t = (r["text"] or r["title"]).strip()
        sid = str(r["id"])
        own_ac = [a for a in all_ac if str(a["id"]).upper().startswith(sid.upper() + "-") or sid.upper() in [str(x).upper() for x in a.get("links", [])]]
        ac = "\n".join(a["text"] for a in own_ac) or r.get("ac", "") or (t if (GWT_RX.search(t) or CRITERION_RX.match(t)) else "")
        m = re.match(r"(?i)^(?:user story\s+)?as an? (.+?),? i (?:want|need|can) (.+)$", t)
        role, cap, benefit = "", "", ""
        if m:
            role = m.group(1).strip()
            sm = re.split(r",?\s+so that\s+", m.group(2).strip(), maxsplit=1, flags=re.I)
            cap = sm[0].strip().rstrip(",")
            benefit = sm[1].strip().rstrip(".") if len(sm) > 1 and sm[1].strip() else ""
        vague = sorted({v.group(0).lower() for v in VAGUE_RX.finditer(t)})
        for ref_id in {c.upper() for c in re.findall(REQ_ID, t)} | {str(x).upper() for x in r.get("links", [])}:
            covered.add(ref_id)
        covered.add(sid.upper())
        covered.update(m_.group(0).upper().replace("_", "-").replace(" ", "-") for m_ in REQ_ID.finditer(" ".join([t] + [a["text"] for a in own_ac])))   # every ID the story or its criteria cite, whatever the scheme
        cites = sorted({m_.group(0).upper().replace("_", "-").replace(" ", "-") for m_ in REQ_ID.finditer(" ".join([t] + [a["text"] for a in own_ac]))}
                       | {str(x).upper() for x in r.get("links", [])})
        cites = [c for c in cites if c != sid.upper() and not c.startswith(sid.upper() + "-")]     # the requirement ids this story states, never its own id or its own criteria
        if own_ac:
            entries = [(a["id"], a["text"], _ref(a)) for a in own_ac]
        elif r.get("ac"):
            entries = [(None, x, _ref(r)) for x in str(r["ac"]).splitlines() if x.strip()]
        else:
            entries = [(None, ac, _ref(r))] if ac else []
        pr = source_priority(t, *[a["text"] for a in own_ac], fields=_prio_fields(r))
        p = {"id": sid, "origin": "existing", "origin_kind": "existing", "role": role, "capability": cap, "benefit": benefit, "items": _ac_items(sid, entries, _ref(r)), "ac_string": ac, "text": t,
             "priority": pr, "head": {"title": story_title(r), "forRequirements": cites}, "tail": {"sourceRefs": [_ref(r)]}}
        s_ = _finish(p, clar_for(sid, cites), vague)
        cites_of[sid] = set(cites) | {sid.upper()}
        out.append(s_)
    n_new = 0
    cands = []                                           # new-story candidates, checked against each other before they are numbered
    joined = {}                                          # candidate index -> continuation records joined to it ("Until then ...", "Otherwise ...")
    ui_bucket = []                                       # UI observations are grouped into goals after the loop (one story per coherent group, not per control)
    status_rule_idx = set()                              # candidates that are rows of a status table (read by _status_rule_sentence)
    for r in _statements(recs) + (_ui_requirements(recs) if ui_as_requirements else []):
        if r["type"] not in ("requirement", "statement", "specification"):
            continue
        # A requirement is covered when an existing story cites it by ANY of its names (its own ID, the ID the document gave it, or the plugin's own key). Whether it
        # carries an ID of its own, or what that ID looks like, no longer decides whether it gets a story.
        names = {str(r.get("id") or "").upper(), str(r.get("sourceId") or "").upper(), str(_k(r)).upper()} - {""}
        rule_row = _status_rule_sentence(r) if rowkind_of.get(r["id"]) == "state-definition" or (rowkind_of.get(r["id"]) is None and _is_record_row(r["text"] or r["title"])) else None
        if rule_row and (kind_of.get((r["id"], r["source"], json.dumps(r["ref"], sort_keys=True, default=str))) or kind_by_id.get((r["id"], r["source"]))) == classify.BR and not (names & covered):
            status_rule_idx.add(len(cands))
            cands.append((r, rule_row, classify.BR))                         # one row of a status table: the rule that gives a status, read in the row's own values; the rows of one table form one story
            continue
        if _is_empty_record_row(r):
            skip(r, None, "labelled record row (document control, dependency or decision record)", requirement=False)
            continue
        t = (r["text"] or r["title"]).strip()
        ui = _UI_ITEM_RX.match(t)
        cat = kind_of.get((r["id"], r["source"], json.dumps(r["ref"], sort_keys=True, default=str))) or kind_by_id.get((r["id"], r["source"])) or "Not a requirement statement"
        s_cls = str((sidx["byName"].get(str(r.get("id") or "").upper()) or {}).get("class") or "") if sidx else ""
        if not ui and cat in (classify.FR, classify.BR) and s_cls in ("context", "non-functional"):   # Specification Analysis read it as context or a constraint: not a story
            skip(r, cat, f"Specification Analysis classed it as {s_cls}", requirement=True)
            continue
        if not ui and cat not in (classify.FR, classify.BR):                # guidance, metadata, background, scope, dependencies, proposals and open decisions never become stories
            skip(r, cat, cat if cat != classify.NFR else cat, requirement=(cat == classify.NFR))
            if cat == classify.NFR:
                reason_of[str(r["id"]).upper()] = "non-functional requirement: not a user story; it constrains the stories it applies to"
                for n in (r.get("sourceId"), _k(r)):
                    if n:
                        reason_of[str(n).upper()] = reason_of[str(r["id"]).upper()]
            continue
        if not ui and classify.BACKGROUND_SECTION.search(str((r.get("ref") or {}).get("section") or "")):
            skip(r, cat, "Statement under a background heading (summary, purpose): covered by the detailed requirements")
            continue
        sec_ = str((r.get("ref") or {}).get("section") or "")
        ctx_ = classify.context_heading(sec_) if not ui else None
        if ctx_:                                                          # challenges, risks, assumptions, future work: context, even when a handed-over Discovery output called it a requirement
            skip(r, cat, f"Statement under a context heading: {ctx_[1]}")
            continue
        if not ui and _TRACE_MATRIX.search(sec_):
            skip(r, cat, "Row of a traceability matrix: it cross-references requirements stated elsewhere")
            continue
        if not ui and _FILE_ROW.search(t):
            skip(r, cat, "File listing (technical evidence): names a source file, states no behaviour")
            continue
        if not ui and CONTINUATION.match(t) and not (names & covered) and rowkind_of.get(r["id"]) not in ("actor", "state-transition"):
            # a sentence that opens with a pronoun or a discourse connector continues the statement before it ("Until then, the order stays Pending"), with or without a modal verb.
            # It is joined to that statement when both sit in one section; a sentence the document numbers on its own is never joined, and like any orphan continuation it is not a story.
            prev = cands[-1] if cands else None
            if not _own_id(r) and prev and prev[0]["source"] == r["source"] and (prev[0].get("ref") or {}).get("section") == (r.get("ref") or {}).get("section"):
                cands[-1] = (prev[0], f"{prev[1].rstrip()} {t}", prev[2])        # joined to it: one statement, one story, its criteria read the whole thought
                joined.setdefault(len(cands) - 1, []).append(r)
                not_stories["Continuation joined to the statement before it"] = not_stories.get("Continuation joined to the statement before it", 0) + 1
            else:
                skip(r, cat, "Continuation of the statement before it (covered by that statement)")
            continue
        if not ui and not states_obligation(t) and not ((describes_behaviour(t) or states_what_happens(t)) and _stated_doer(t)[0] or _actor_subject(t, disc)[0]) and not _numbered_requirement(r, t) \
                and not (_numbered_heading_key(r) and _TEMPLATE_FIELD.match(t)):      # a numbered requirement needs no modal verb; a template field joins its numbered item's story      # a story needs a behaviour: a modal verb, an instruction, or what an actor or the system does in the present tense or the passive ("The X approves ...", "A Y is assigned by ..."); a data definition or a label states none, and a sentence that names no doer stays unmapped
            skip(r, cat, "Definition without an obligation or ability")
            continue
        if names & covered:
            continue
        if ui:
            ui_bucket.append((r, ui))
            continue
        if rowkind_of.get(r["id"]) in ("actor", "state-transition"):         # a row of an actors or state-model table describes who or which transition: it is context for the stories that use it
            skip(r, cat, "Row of an actors or state-model table (context for the stories that use it)", requirement=False)
            continue
        cands.append((r, t, cat))
    # Within-run duplicate guard: a heading and its body, or the same item stated twice in one source, are ONE story; looser overlaps are only reported.
    merged_into, overlaps = {}, []
    first_of_id = {}
    for i, (ri, ti, _) in enumerate(cands):                                 # the same document id stated again (a traceability matrix, a summary table) is one requirement: its later rows join the first
        did = str(ri.get("sourceId") or "").upper()
        if did and not is_generated_id(did) and REQ_ID.fullmatch(did) and str(ri.get("id") or "").upper() != did:
            if did in first_of_id:
                merged_into[i] = first_of_id[did]
                not_stories["Later citation of a requirement id (traceability or summary table): covered by the story for that id"] = not_stories.get("Later citation of a requirement id (traceability or summary table): covered by the story for that id", 0) + 1
                continue
        if did:
            first_of_id.setdefault(did, i)
    for i, (ri, ti, _) in enumerate(cands):
        for j in range(i):
            rj, tj, _ = cands[j]
            if j in merged_into or i in merged_into:
                continue
            oi, oj = storytrace.source_id(ri).upper(), storytrace.source_id(rj).upper()
            if oi and oj and oi != oj:                                         # the document numbers them apart: two requirements, however alike the wording
                if _similarity(ti, tj) >= 0.5:
                    overlaps.append((i, j))
                continue
            if ri["source"] == rj["source"] and _is_dup_heading(ti, tj) or _is_dup_heading(tj, ti) and ri["source"] == rj["source"]:
                keep, drop = (j, i) if len(tj) >= len(ti) else (i, j)
                merged_into[drop] = keep
            elif _similarity(ti, tj) >= 0.5:
                overlaps.append((i, j))
    for drop, keep in merged_into.items():
        not_stories["Heading and body (or repeat) of the same item: merged into one story"] = not_stories.get("Heading and body (or repeat) of the same item: merged into one story", 0) + 1
    merged_ids = {}
    for drop, keep in merged_into.items():
        merged_ids.setdefault(keep, []).append(drop)
    # One story per user goal, not per sentence: the statements of ONE specific section (never a container heading such as "Functional Requirements") that name the same doer, or none,
    # become one story whose criteria cover each statement. At most MAX_GROUP statements per story (a larger section stays split, so a story stays small).
    group_text = {}
    by_sec = {}
    for i, (ri, ti, _) in enumerate(cands):
        if i in merged_into:
            continue
        sec_ = str((ri.get("ref") or {}).get("section") or "").strip()
        if not sec_ or CONTAINER_SECTION.match(sec_) or GWT_RX.search(ti) or CRITERION_RX.match(ti):
            continue
        doer = (_split_actor((_sentences(ti) or [ti])[0])[0] or "").lower()
        key = (ri["source"], sec_)
        grp = by_sec.setdefault(key, [])
        item = _numbered_heading_key(ri)                                    # a numbered item (UC-01 and its steps): one story, as the document defines it; a large one is offered a split, never split silently
        if grp and item and grp[-1].get("item") == item:
            grp[-1]["members"].append(i)
            continue
        if item:
            grp.append({"members": [i], "doer": doer, "item": item})
            continue
        if grp and not _own_id(ri) and not grp[-1].get("item") and len(grp[-1]["members"]) < MAX_GROUP and (not doer or not grp[-1]["doer"] or doer == grp[-1]["doer"]):
            grp[-1]["members"].append(i)
            grp[-1]["doer"] = grp[-1]["doer"] or doer
        else:
            grp.append({"members": [i], "doer": doer})
    for grps in by_sec.values():
        for g_ in grps:
            g_["members"].sort(key=lambda k: bool(_TEMPLATE_FIELD.match(cands[k][1])))      # the item's behaviour leads; its template fields (actors, preconditions) follow
            keep, rest = g_["members"][0], g_["members"][1:]
            for d_ in rest:
                merged_into[d_] = keep
            if rest:
                group_text[keep] = " ".join(cands[k][1].rstrip(" .") + "." for k in g_["members"])
                not_stories["Statement of the same section and doer: grouped into one story"] = not_stories.get("Statement of the same section and doer: grouped into one story", 0) + len(rest)
    for d_ in list(merged_into):                                             # a statement merged into one that was itself grouped belongs to the final story
        k_ = merged_into[d_]
        while k_ in merged_into:
            k_ = merged_into[k_]
        merged_into[d_] = k_
    merged_ids = {}
    for drop, keep in merged_into.items():
        merged_ids.setdefault(keep, []).append(drop)
    # The document's own acceptance criteria (L2): a criterion belongs to every story whose requirement it cites ("BR-05: Stage 2 ..."), else to the story of the requirement whose
    # section it is written in, else to the one the Product Owner named for it. Similar wording is only ever a suggestion (>= AC_MATCH): the criterion is then reported
    # (`unlinkedAcceptanceCriteriaList`) and asked about, never attached.
    used_by_existing = {str(it.get("id") or "").upper() for s_ in out for it in s_.get("acceptanceCriteriaItems") or []}
    lead_ids, lead_texts, lead_secs = {}, {}, {}
    for i, (r_, t_, _) in enumerate(cands):
        if i not in merged_into:
            grp_ = [i] + merged_ids.get(i, [])
            lead_ids[i] = {str(n_).upper() for k in grp_ for n_ in (cands[k][0].get("id"), cands[k][0].get("sourceId"), storytrace.source_id(cands[k][0])) if n_}
            lead_secs[i] = {(cands[k][0]["source"], str((cands[k][0].get("ref") or {}).get("section") or "").strip()) for k in grp_}
            lead_texts[i] = [cands[k][1] for k in grp_]
    ac_for, ac_basis, ac_unattached = {}, {}, []
    ac_origin = {str(e_.get("bizId") or e_["id"]).upper(): e_.get("idOrigin") for e_ in inv if e_["category"] == classify.AC}

    def unlinked_reason(e_):
        c_ = sorted(_cited_ids(e_["originalText"]) - {str(e_.get("bizId") or e_["id"]).upper()})
        return (f"cites {', '.join(c_)}, which no drafted story covers" if c_ else "the document ties it to no requirement") + ": the Product Owner decides which story it belongs to"
    for e_ in inv:
        aid = str(e_.get("bizId") or e_["id"]).upper()
        if e_["category"] != classify.AC or aid in used_by_existing:
            continue                                                         # a criterion of an existing story stays with that story
        cited = _cited_ids(e_["originalText"]) - {aid}
        hits = {i: "cites " + ", ".join(sorted(cited & ids_)) for i, ids_ in lead_ids.items() if cited & ids_}
        best = max(((max(_similarity(e_["originalText"], x) for x in lead_texts[i]), i) for i in lead_ids), default=(0.0, None))
        if not hits and not cited:
            hits = _stated_under(e_, lead_ids, lead_secs)
        said = clarifications.get(aid)
        said = str((said.get("answer") if isinstance(said, dict) else said) or "").strip().upper()
        if not hits and said and re.fullmatch(r"(?:NEW-)?[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?:\s*(?:,|;|&|AND)\s*(?:NEW-)?[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)*", said):      # the answer to the question below: ids only
            named = {re.sub(r"^NEW-", "", x) for x in re.findall(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+", said)}
            hits = {i: "confirmed by the Product Owner for " + ", ".join(sorted(named & ids_)) for i, ids_ in lead_ids.items() if named & ids_}
        for i, why in hits.items():
            ac_for.setdefault(i, []).append(e_)
            ac_basis[(i, aid)] = why
        if not hits:
            ac_unattached.append((e_, best))
    new_id_of, taken_ids = {}, set()
    for i, (r, t, cat) in enumerate(cands):
        if i in merged_into:
            continue
        n_new += 1
        t = group_text.get(i, t)                                            # a grouped story reads every statement it covers
        group = [i] + merged_ids.get(i, [])
        item_key = _numbered_heading_key(r) if len(group) > 1 else ""
        sid = _new_story_id({"id": item_key} if item_key else r, taken_ids)       # a numbered item's story is keyed on the item's own id (NEW-UC-01)
        new_id_of[i] = sid
        rs = [cands[k][0] for k in group] + [x for k in group for x in joined.get(k, [])]
        feat = feat_of.get(r["id"])
        atom = (atoms_of.get(r["id"]) or [None])[0]
        sents = _sentences(t)
        first = sents[0] if sents else t
        role_ev = None
        first_r = storyctx.strip_id_lead(first)                               # the sentence without its identifier or number: role evidence is read from the sentence itself
        role, ability = _split_actor(first_r)
        if role and not features.plausible_actor(role, first_r):        # "Reviews shall show ..." or "Each order must ..." names a screen or a thing, not a role
            role = None
        role_basis = "stated in the requirement" if role else ""
        role, role_basis, role_ev = _vet_role(role, role_basis, disc, first, atom, ability)
        if not role:                                                          # a role of the document's actors table named at the start of the sentence is the actor ("Editor and Publisher may edit ...")
            named = []
            for nm in sorted(set(role_list), key=len, reverse=True):
                mm = re.search(r"\b" + re.escape(nm) + r"\b", first, re.I)
                if mm and len(re.findall(r"\S+", first[:mm.start()])) <= 4 and not any(nm.lower() in x[1].lower() and nm.lower() != x[1].lower() for x in named):
                    named.append((mm.start(), nm))
            named = sorted({x[1]: x for x in named}.values())
            if named:
                role = " and ".join(x[1] for x in named)
                role_basis = "the role of the actors table named in the requirement"
                tail = first[max(mm_.end() for mm_ in (re.search(r"\b" + re.escape(x[1]) + r"\b", first, re.I) for x in named)):]
                vm = re.match(r"\s*(?:shall|must|should|will|can|may)\s+(?:be able to\s+)?(?P<v>(?!not\b|be\b)[^.;]+)", tail, re.I)
                ability = vm.group("v").strip() if vm else ability
                role, role_basis, role_ev = _vet_role(role, role_basis, disc, first, atom, ability)
        if not role:                                                          # "Growers sow ...": the regular plural of a role Discovery recorded is that role, with the sentence's own wording kept
            who_, verb_ = _actor_subject(first_r, disc)
            if who_:
                ability = ability or verb_
                role, role_basis, role_ev = _vet_role(who_, "stated in the requirement", disc, first, atom, ability)
        if not ability and IMPERATIVE.match(first):                           # an instruction sentence is itself the capability, in the source's own words
            ability = first.rstrip(".")
        if not role and atom and atom.get("actor") and not str(atom["actor"]).startswith("Not specified") and str(atom["actor"]).lower() not in _NOT_ROLES:
            role, role_basis = atom["actor"], "the actor the requirement names"
            ability = ability or atom.get("expectedBehaviour")
            role, role_basis, role_ev = _vet_role(role, role_basis, disc, first, atom, ability)
        if not role:                                                          # "The system shall allow a shopper to ...": the shopper is the actor named in the sentence (DS-006)
            al_role, al_cap = storyctx.allowed_actor(first_r)
            if al_role and features.plausible_actor(al_role, first):
                role, role_basis, ability = al_role, "stated in the requirement (the person the system lets act)", ability or al_cap
                role, role_basis, role_ev = _vet_role(role, role_basis, disc, first, atom, ability)
        if not role:                                                          # the doer named in the sentence, else the role the document is written for (marked as an assumption)
            role, role_basis = storyctx.derive_role(first_r, atom, vocab)
            role, role_basis, role_ev = _vet_role(role, role_basis, disc, first, atom, ability)
        # No role is named: the story is a capability story in the source's own words (L4: a role is optional and never blocks). No role is invented: storyctx.assume_role is not called.
        if role and ability and _QUALIFIED_THING.match(re.sub(r"\([^)]*\)", "", str(ability))):
            role, role_basis, role_ev = None, "", None                       # "Reviewer actions (...) are audited": the role word only qualifies a thing that is acted on; nobody acts, so no role (L7)
        role_hint = feat["actors"][0] if (not role and feat and len(feat.get("actors") or []) == 1) else ""      # only a hint for the Product Owner
        cap = (ability[:1].lower() + ability[1:]) if ability else ""
        cap, cap_basis = storyctx.derive_capability(first, cap, atom, role)
        rule_table = _status_table_story(r, first) if all(k in status_rule_idx for k in group) else None
        if rule_table:                                                        # the rows of one status table: ONE story named after its table, one criterion per row
            cap, cap_basis = rule_table["capability"], rule_table["basis"]
        so = re.search(r"(?i),?\s+so that\s+(?P<b>\S[^.;]*)", t)                 # the benefit the source itself gives
        if so:
            cap = re.sub(r"(?i),?\s+so that\s+\S.*$", "", cap).strip()
        benefit = so.group("b").strip() if so else ""
        benefit_basis, benefit_outcome = ("stated in the source", None) if benefit else ("", None)
        derived_b = None if benefit else derive_benefit(r, " ".join([t, story_title(r)]), sec_obj, outcome_list, common,
                                                              [storytrace.source_id(x) for x in rs if storytrace.source_id(x)], " ".join(str(x.get("text") or "") for x in rs))      # L5: no "so that" -> the section's objective, else the one the document ties to it
        if derived_b and derived_b["benefit"]:
            benefit, benefit_basis, benefit_outcome = derived_b["benefit"], derived_b["basis"], derived_b["source"]
        tied = derived_b["candidates"] if derived_b else []
        ac = r["ac"] or (t if (GWT_RX.search(t) or CRITERION_RX.match(t)) else "")
        ac_from, entries = [], []
        if ac:
            entries = [(None, ac, _ref(r))]
        elif ac_for.get(i):                                                    # the document's own criteria that cite this requirement or match its wording (see above), in their own wording
            ac_from = [e_.get("bizId") or e_["id"] for e_ in ac_for[i]]
            entries = [(e_.get("bizId") or e_["id"], e_["originalText"], {"id": e_["id"], "source": e_["source"], "ref": e_.get("ref")}) for e_ in ac_for[i]]
            ac = "\n".join(f"{e_.get('bizId') or e_['id']}: {e_['originalText']}" for e_ in ac_for[i])
        derived_ac = []
        if not entries:                                                        # nothing the source calls an acceptance criterion: draft them from the explicit behaviour, each marked as derived
            derived_ac = storyctx.derive_criteria(t, atom, role, disc.get("requirementRelations"), req_by_id, screen=storyctx.screen_of((r.get("ref") or {}).get("section")))
            entries = [(None, c_["text"], _ref(r)) for c_ in derived_ac]
            ac = "\n".join(f"{n_}. {c_['text']}" for n_, c_ in enumerate(derived_ac, 1))
        cand_c = [{"id": f"{sid}-C{n}", "text": x, "basis": f"sentence {n + 1} of the requirement", "status": "candidate: not an acceptance criterion until the Product Owner confirms it"}
                  for n, x in enumerate(sents[1:], 1) if OUTCOME_RX.search(x) or DENY_RX.search(x) or states_obligation(x)]
        pr = source_priority(t, fields=_prio_fields(r), atom=atom)
        ids = list(dict.fromkeys(x.get("sourceId") or x["id"] for x in rs))       # a requirement cited twice (its row and a traceability-table row) is listed once
        uids = list(dict.fromkeys(_k(x) for x in rs))
        canon_of = lambda x_: next((ref_index[str(i_)] for i_ in (x_["id"], x_.get("sourceId"), _k(x_)) if i_ and ref_index.get(str(i_))), None)
        canon = list(dict.fromkeys(c_ for c_ in (canon_of(x_) for x_ in rs) if c_))
        head = {"forRequirement": ids[0], "forRequirementUid": uids[0], "forRequirements": ids, "forRequirementUids": uids, "title": (rule_table or {}).get("title") or (story_title(r) if item_key else "") or _new_title(first),
                "requirementIds": canon, **storytrace.fields(rs, canon_of, canon), **({"unresolvedRequirementRefs": [str(i_) for i_ in ids if str(i_) not in ref_index]} if ref_index and not canon else {})}
        tail = {"sourceStatement": t, **({"roleBasis": role_basis} if role_basis else {}), **({"roleHint": role_hint} if role_hint else {}),
                **({"feature": {"id": feat["id"], "name": feat["name"]}} if feat else {}), **_epic_of(feat, r, benefit_outcome, feat_secs, sec_obj), **({"acceptanceCriteriaFrom": ac_from} if ac_from else {}),
                "sourceRefs": [_ref(x) for x in rs], **({"mergedFrom": [{"forRequirement": cands[k][0].get("sourceId") or cands[k][0]["id"], "statement": cands[k][1]} for k in group[1:]]} if len(group) > 1 else {}),
                **({"benefitCandidates": [{**o_, **({"similarWording": True} if any(c_.get("id") == o_.get("id") and c_.get("text") == o_.get("text") for c_ in tied) else {})} for o_ in outcomes]} if outcomes and not benefit else {}),
                **({"benefitBasis": benefit_basis, "benefitConfirmed": False} if benefit and benefit_basis != "stated in the source" else {}),
                **({"benefitSource": {"id": benefit_outcome.get("id"), "text": benefit_outcome.get("text")}} if benefit_outcome else {}),
                "derivation": {"role": {"value": role or None, "basis": role_basis or "unresolved", **_role_evidence_fields(role_ev)}, "capability": {"value": cap or None, "basis": cap_basis or "unresolved"},
                               "acceptanceCriteria": [{"text": c_["text"], "basis": c_["basis"]} for c_ in derived_ac] or ([{"basis": "stated in the source"}] if entries else []),
                               "benefit": {"value": benefit or None, "basis": benefit_basis or ("unresolved: the sources do not say which business objective this serves; objectives with similar wording are listed as suggestions only" if tied else "unresolved: the sources state no benefit and tie no business objective to this requirement"),
                                           **({"class": "derived", "status": "unconfirmed"} if benefit and benefit_basis != "stated in the source" else {})}}}
        items_ = _ac_items(sid, entries, _ref(r))
        for it_ in items_:
            why_ = ac_basis.get((i, str(it_.get("id") or "").upper()))
            if why_:
                it_["attachedBecause"] = why_                                  # why a document criterion is on this story: the id it cites, the section it is in, or who confirmed it
                if ac_origin.get(str(it_.get("id") or "").upper()) == storytrace.GENERATED:
                    it_["idOrigin"] = storytrace.GENERATED                     # the document does not number this criterion: its AC number is the plugin's
        if derived_ac:
            for it_, c_ in zip(items_, derived_ac):
                it_["derived"], it_["basis"] = True, c_["basis"]                  # drafted from the explicit behaviour: a draft, never a criterion the source states
        p = {"id": sid, "origin": "new (requirement without a story)", "origin_kind": "new", "role": role or "", "capability": cap, "benefit": benefit, "items": items_,
             "capability_text": (rule_table or {}).get("capability") or (story_title(r) if item_key else "") or storyctx.strip_id_lead(first).strip().rstrip("."),
             "ac_string": ac, "source_text": t, "priority": pr, "head": head, "tail": tail, "candidates": cand_c}
        p["benefit_derived"] = bool(benefit and benefit_basis != "stated in the source")
        s_ = _finish(p, clar_for(sid, ids + uids), [])
        cites_of[sid] = {str(x).upper() for x in ids + uids}
        out.append(s_)
    overlap_pairs = [{"stories": [new_id_of[i], new_id_of[j]], "reason": "similar wording: check with Deduplication Validation before development"} for i, j in overlaps if i in new_id_of and j in new_id_of]
    observations = []
    questions = []
    for g in _group_ui(ui_bucket):
        if g["story"] is None:                                              # not enough context to form a user goal: reported, never turned into a story
            observations.append(g["observation"])
            continue
        n_new += 1
        sid = _new_story_id({"id": g["ids"][0], "text": g["workflow"]}, taken_ids)
        goal = g["workflow"].split(": ", 1)[1] if ": " in g["workflow"] else g["workflow"]
        p = {"id": sid, "origin": "new (grouped from UI observations)", "origin_kind": "new", "role": "", "capability": goal, "benefit": "", "items": [], "ac_string": "", "source_text": g["workflow"],
             "priority": (NOT_SPECIFIED, "the sources state no priority"),
             "head": {"workflow": g["workflow"], "forRequirement": g["ids"][0], "forRequirementUid": g["uids"][0], "forRequirements": g["ids"], "forRequirementUids": g["uids"]},
             "tail": {"sourceRefs": g["refs"], "groupedFrom": len(g["ids"])}}
        s_ = _finish(p, clar_for(sid, g["ids"] + g["uids"]), [])
        cites_of[sid] = {str(x).upper() for x in g["ids"] + g["uids"]}
        out.append(s_)
        if s_["missing"]:
            questions.append({"id": f"SQ-{len(questions) + 1:02d}", "kind": "client-clarification", "questionType": "missing-decision", "status": "open", "askWho": "Product Owner",
                              "question": f"For the goal '{g['workflow']}': which user role performs it, what business benefit does it give, and what acceptance criteria apply?",
                              "missing": list(s_["missing"]), "source": "; ".join(sorted({str((r_.get('ref') or {}).get('screen') or r_.get('source') or '') for r_ in g["refs"]})), "about": sid})
    asked = {q["about"] for q in questions}
    pending = [s_ for s_ in out if s_["missing"] and s_["id"] not in asked]
    groups = {}

    def subject_of(s_):
        refs_ = [x for x in (s_.get("sourceRefs") or [{}]) if isinstance(x, dict)]
        return _story_epic(s_) or (s_.get("feature") or {}).get("name") or str(((refs_[0] if refs_ else {}).get("ref") or {}).get("section") or (refs_[0] if refs_ else {}).get("source") or "")
    benefit_wide = len({subject_of(s_) for s_ in pending if s_["origin"] != "existing" and "business benefit" in s_["missing"]}) > 1      # several subjects lack a benefit: ONE question for the document; one subject: asked with its other gaps
    for s_ in pending:                                                       # one question per subject (feature, else source section): existing stories are asked one by one, they carry their own text
        if benefit_wide and s_["origin"] != "existing" and "business benefit" in s_["missing"]:
            groups.setdefault(("benefit", "all"), []).append(s_)             # which objective each module serves is ONE decision for the whole document (listed per module)
            if not [x for x in s_["missing"] if x != "business benefit"]:
                continue
        if s_["origin"] != "existing" and _story_epic(s_):
            groups.setdefault(("epic", _story_epic(s_)), []).append(s_)       # L7: ONE question per epic for the results that show its stories work
            continue
        refs_ = [x for x in (s_.get("sourceRefs") or [{}]) if isinstance(x, dict)]
        sub = (s_.get("feature") or {}).get("name") or str(((refs_[0] if refs_ else {}).get("ref") or {}).get("section") or (refs_[0] if refs_ else {}).get("source") or "")
        groups.setdefault(("existing", s_["id"]) if s_["origin"] == "existing" else ("new", sub), []).append(s_)
    for (kind, sub), members in groups.items():
        sources = "; ".join(sorted({str(x.get("source") or "") for s_ in members for x in (s_.get("sourceRefs") or []) if isinstance(x, dict)} - {""}))
        if True:
            q_ = _story_question(members, sub, sources, kind == "benefit", benefit_asked_apart=(benefit_wide and kind in ("epic", "new")), per_epic=(kind == "epic"))
        elif len(members) == 1:
            q_ = _missing_question(members[0]["id"], members[0]["missing"], sources)
        else:
            fields = list(dict.fromkeys(f for s_ in members for f in s_["missing"]))
            lines = "; ".join(f"{f}: " + ", ".join(s_["id"] for s_ in members if f in s_["missing"]) for f in fields)
            q_ = {"kind": "client-clarification", "questionType": "missing-decision", "status": "open", "askWho": "Product Owner", "about": members[0]["id"], "aboutIds": [s_["id"] for s_ in members],
                  "missing": fields, "subject": sub or "stories without a feature",
                  "question": f"{len(members)} stories ({sub or 'no feature'}) are incomplete. Missing, by story: {lines}. Please supply each, or name the one role or benefit that applies to all of them.",
                  "source": sources}
        q_["id"] = f"SQ-{len(questions) + 1:02d}"
        if all(s_.get("productOwnerClarification") for s_ in members):
            q_["status"] = "answered (recorded, not yet applied to the story)"
        questions.append(q_)
    role_groups = {}
    for s_ in out:                                        # a role that is named but not confirmed (assumed doer, suggestion) is asked once per subject; a role derived from the document's title is asked by Discovery's scope question
        d_ = (s_.get("derivation") or {}).get("role") or {}
        if s_.get("role") and s_.get("roleConfirmed") is False and d_.get("class") in ("assumed", "suggested"):
            role_groups.setdefault(str(s_["role"]).strip().lower(), []).append(s_)      # one decision per role (L7): "is X a role?" is asked once, whatever sections use it
    for sub_, members in role_groups.items():
        sources_ = "; ".join(sorted({str(x.get("source") or "") for s_ in members for x in (s_.get("sourceRefs") or []) if isinstance(x, dict)} - {""}))
        q_ = _role_question(members, ", ".join(sorted({_story_epic(m_) for m_ in members} - {""})) or sub_, sources_)
        q_["id"] = f"SQ-{len(questions) + 1:02d}"
        questions.append(q_)
    if ac_unattached:                                     # ONE question for every criterion the document does not tie to a requirement; its answer ({criterion id: requirement id}) links it
        hints = [(f'{e.get("bizId") or e["id"]} "{" ".join(str(e["originalText"]).split())[:90]}"' + (f" (similar wording: {new_id_of[b[1]]})" if b[1] in new_id_of and b[0] >= AC_MATCH else "")) for e, b in ac_unattached]
        n_ = len(ac_unattached)
        questions.append({"id": f"SQ-{len(questions) + 1:02d}", "kind": "client-clarification", "questionType": "missing-decision", "gapKind": "criterion-link", "status": "open", "askWho": "Product Owner",
                          "about": str(ac_unattached[0][0].get("bizId") or ac_unattached[0][0]["id"]), "subject": "acceptance criteria without a story",
                          "question": f'Which requirement does {"this acceptance criterion" if n_ == 1 else f"each of these {n_} acceptance criteria"} belong to? The document does not say.',
                          "whyNeeded": "A criterion is linked only where the document ties it to a requirement. Similar wording is not proof, so it is offered as a suggestion.",
                          "whatIsKnown": "; ".join(hints), "decisionNeeded": "Name the requirement ID for each criterion, or say that it applies to none.",
                          "evidence": [{"text": " ".join(str(e["originalText"]).split()), "ref": {"id": e.get("bizId") or e["id"], "source": e.get("source"), "ref": e.get("ref")}} for e, _ in ac_unattached],
                          "source": "; ".join(sorted({str(e["source"]) for e, _ in ac_unattached}))})
    qpriority.enrich(questions, out)
    if sidx:
        _apply_spec(out, sidx, cites_of)
    blocking, qids = {}, {}
    for q_ in questions:                                  # an open Critical or High question about a story blocks development; a grouped question covers every story it names
        for about in (q_.get("aboutIds") or [q_.get("about")]):
            sid = str(about.get("id") if isinstance(about, dict) else about)
            qids.setdefault(sid, []).append(q_.get("id"))
            if str(q_.get("status", "")).startswith("open") and q_.get("priority") in ("Critical", "High"):
                blocking.setdefault(sid, []).append(q_.get("id"))
    for s_ in out:                                        # readiness: missing information or an open critical decision means the story is not ready to be built
        sid = str(s_.get("id"))
        why = ([f"missing: {', '.join(map(str, s_['missing']))}"] if s_["missing"] else []) \
            + ([f"open critical question(s): {', '.join(map(str, blocking[sid]))}"] if blocking.get(sid) else []) \
            + (["its requirement conflicts with " + ", ".join(sorted({str(c['with']) for c in s_['conflictsWith']})) + " (unresolved in the Specification Analysis)"] if s_.get("conflictsWith") else [])
        s_["readiness"] = "Not development-ready" if why else "Development-ready"
        s_["developmentReady"] = not why
        s_["readinessReason"] = "; ".join(why)
        if qids.get(sid):
            s_["questionIds"] = qids[sid]
    # requirement-to-story coverage: every requirement or rule of the sources is mapped to the stories that cite it, or listed as unmapped with the reason
    story_cites = {sid: {c.upper() for c in cs} for sid, cs in cites_of.items()}
    coverage, unmapped = [], []
    for e in inv:
        if e["category"] not in (classify.FR, classify.BR, classify.NFR) or e.get("origin") == "ui mockup to be built":
            continue
        names = {str(x).upper() for x in (e["id"], e.get("bizId"), e.get("uid")) if x}
        mapped = [sid for sid, cs in story_cites.items() if cs & names]
        reason = "" if mapped else next((reason_of[n] for n in names if n in reason_of), "no story cites it")
        row = {"id": e.get("bizId") or e["id"], "uid": e.get("uid"), "category": e["category"], "text": " ".join(str(e["originalText"]).split())[:200], "source": e["source"], "ref": e.get("ref"),
               "stories": mapped, "status": "mapped" if mapped else "unmapped", **({"reason": reason} if reason else {})}
        coverage.append(row)
        if not mapped:
            unmapped.append(row)
    no_req = [s_["id"] for s_ in out if not s_.get("forRequirements")]
    return {"stories": out, "status": "DRAFT / NOT APPROVED", **({"approvalRefused": "Stories are never approved when they are drafted. Approve them with the Approve step of the workflow: it binds the approval to the exact file shown."} if approval else {}),
            "byFeature": _by_feature(out), "unlinkedAcceptanceCriteria": len(ac_unattached),
            "unlinkedAcceptanceCriteriaList": [{"id": e.get("bizId") or e["id"], "text": " ".join(str(e["originalText"]).split())[:200], "source": e["source"], "ref": e.get("ref"),
                                                "idOrigin": e.get("idOrigin"), "reason": unlinked_reason(e),
                                                **({"suggestedStory": new_id_of[b[1]], "suggestionBasis": f"similar wording ({b[0]:.2f}): a suggestion, not a link"} if b[1] in new_id_of and b[0] >= AC_MATCH else {})} for e, b in ac_unattached],
            "summary": {"stories": len(out), "existingPreserved": sum(1 for x in out if x["origin"] == "existing"), "newDrafted": n_new,
                        "withMissing": sum(1 for x in out if x["missing"]), "incompleteStories": sum(1 for x in out if x["missing"]),
                        "missingFields": sum(len(x["missing"]) for x in out), "awaitingClarification": sum(1 for x in out if x["missing"] and not x.get("productOwnerClarification")),
                        "draft": sum(1 for x in out if x["status"] == "DRAFT"), "unresolvedQuestions": sum(1 for q in questions if str(q.get("status", "")).startswith("open")),
                        "approved": 0, "developmentReady": sum(1 for x in out if x["readiness"] == "Development-ready"), "notDevelopmentReady": sum(1 for x in out if x["readiness"] != "Development-ready"),
                        "investPass": sum(1 for x in out if x["invest"]["overall"] == "Pass"), "investFail": sum(1 for x in out if x["invest"]["overall"] == "Fail"),
                        "investNeedsInput": sum(1 for x in out if x["invest"]["overall"] == "Needs input"), "splitSuggested": sum(1 for x in out if x["invest"].get("splitSuggestion")),
                        "withStatedPriority": sum(1 for x in out if x["priority"] != NOT_SPECIFIED), "clarificationsApplied": sum(1 for x in out if (x.get("productOwnerClarification") or {}).get("applied")),
                        "requirementsInScope": len(coverage), "requirementsMapped": len(coverage) - len(unmapped), "requirementsUnmapped": len(unmapped), "storiesWithoutRequirement": len(no_req)},
            "unmappedRequirements": unmapped, "requirementCoverage": coverage, "storiesWithoutRequirement": no_req, "possibleOverlaps": overlap_pairs,
            "observations": observations, "openQuestions": questions,
            "notStories": {"reason": "statements that are not business requirements or rules (guidance, metadata, background, scope, dependencies, proposals, open decisions) never become stories", "byKind": not_stories},
            "note": "Every story is a DRAFT. Generation never approves: approval is the Approve step of the workflow, bound to the file shown. A story is development-ready only when its capability, business benefit and a testable acceptance criterion are present (computed from its content; a role is optional) and no Critical or High question about it is open."}
