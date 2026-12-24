"""Deduplication Validation engine. Works on ANY records (requirements, stories, ACs, specs,
scenarios, test cases, test data, Playwright tests, UI elements, components), from any supplied files.

Review only: analyze() returns evidence-backed findings and a recommendation (Retain | Merge | Edit | Investigate).
Nothing is removed or changed. apply_approved() refuses (see its docstring); merge_map() lists which ids an approved Merge would retire.
"""
import functools
import hashlib
import json
import re

from .model import norm
from . import textsim as _ts
from .textsim import (NEG, states_negation, record_body as _body, similarity as _sim)   # neutral helpers; the classification below is this skill's own

EXACT, NEAR, OVERLAP, CONFLICT = "exact-duplicate", "near-duplicate", "overlapping-coverage", "conflicting-content"
NEAR_T, OVERLAP_T, CONFLICT_T = 0.88, 0.62, 0.60
SEVERITY = {CONFLICT: "High", EXACT: "Medium", NEAR: "Medium", OVERLAP: "Low"}
TEST_LEVEL = ("test-scenario", "test-case")
_OUTCOME_TERMS = {"succeed", "reject", "cannot", "unauthorized", "disabled", "display", "error", "fail", "invalid", "not", "never", "accept", "allow", "authorized", "valid"}
_LEADING_STEP = re.compile(r"(?<![\w.])\d{1,3}[.)]\s+(?=[A-Za-z])")                 # "1. Open ..." step numbering is not a value
_ID_TOKEN = re.compile(r"\b[A-Za-z]{1,8}[-_]\d+(?:[-_.]\d+)*\b")                       # AC-01, TC-12, REQ-3.1 are identifiers, not values


# The text-level helpers are pure functions of a string, and every record is compared with every other: a record's text is analysed once, not once per pair (the pairwise
# cost was dominated by re-deriving the same concept sets). Same results as textsim; sets are returned frozen so that a cached value cannot be changed by a caller.
@functools.lru_cache(maxsize=65536)
def _concepts(s):
    return frozenset(_ts.concepts(s))


@functools.lru_cache(maxsize=65536)
def _tokens(s):
    return frozenset(_ts.tokens(s))


@functools.lru_cache(maxsize=65536)
def _is_negative(s):
    return _ts.is_negative(s)


@functools.lru_cache(maxsize=65536)
def _numbers_t(s):
    return tuple(_ts.numbers(s))


def _numbers(s):
    return list(_numbers_t(s))


def _semsim(a, b):
    """textsim.semantic_similarity on cached concept sets (same formula)."""
    ca, cb = _concepts(a), _concepts(b)
    if not ca or not cb:
        return 0.0
    inter = len(ca & cb)
    dice = 2 * inter / (len(ca) + len(cb))
    if min(len(ca), len(cb)) >= 3:
        dice = max(dice, 0.5 * (dice + inter / min(len(ca), len(cb))))
    return round(dice, 3)


def pair_key(a, b):
    """A finding's stable identity: derived from the two records only (source, type, id, position), so it does not change when other records are added or removed."""
    side = sorted(json.dumps([r.get("source"), r.get("type"), r.get("id"), r.get("ref")], sort_keys=True, default=str) for r in (a, b))
    return "DK-" + hashlib.sha1("\n".join(side).encode("utf-8")).hexdigest()[:10]


def r_meta(r):
    return r.get("type") == "metadata"


def _empty(r):
    return not _tokens(_body(r))


@functools.lru_cache(maxsize=65536)
def _clean_values(text):
    return _ID_TOKEN.sub(" ", _LEADING_STEP.sub(" ", text))


def _value_text(r, exp):
    """The text numbers are read from: step numbers and identifiers are removed first (they are not business values)."""
    return _clean_values(_body(r) + " " + exp)


def _linked(a, b):
    """True when one record is a scenario and the other a test case derived from it (the case cites the scenario's id): a parent and its own child are never duplicates."""
    for sc, tc in ((a, b), (b, a)):
        if sc.get("type") == "test-scenario" and tc.get("type") == "test-case" and sc.get("id"):
            if str(sc["id"]).strip().upper() in {str(x).strip().upper() for x in (tc.get("links") or [])}:
                return True
    return False


def _cross_level_same_file(a, b):
    """A scenario against a test case of the same file that is not its child: the same relation seen twice, a traceability matter, not a duplicate."""
    return {a.get("type"), b.get("type")} == set(TEST_LEVEL) and a.get("artifact") == b.get("artifact")


def _condition(r):
    """The input condition a test is run under (title, preconditions, data), with outcome and polarity words removed."""
    return _concepts(" ".join(x for x in (r["title"], r["pre"], r["data"]) if x)) - _OUTCOME_TERMS


def _jac(x, y):
    return len(x & y) / len(x | y) if x and y else 1.0


def compare(a, b):
    """One pair -> finding dict or None. Empty records are invalid input, never duplicates; nothing without shared content is a duplicate."""
    if _empty(a) or _empty(b) or r_meta(a) or r_meta(b):
        return None
    if not (_tokens(_body(a)) & _tokens(_body(b))):
        return None
    test_level = a["type"] in TEST_LEVEL and b["type"] in TEST_LEVEL
    if test_level and (_linked(a, b) or _cross_level_same_file(a, b)):
        return None
    sim_f = _semsim if test_level else _sim                    # test artifacts: meaning-level comparison (paraphrases, template words ignored); other records: unchanged
    data_pair = a["type"] == "test-data" and b["type"] == "test-data"
    body_sim = 0.0 if data_pair else sim_f(_body(a), _body(b))     # two datasets are alike only when the value is the same (the EXACT test below): text similarity of values means nothing (8 vs 9 "a" characters)
    title_sim = sim_f(a["title"], b["title"])
    exp_a, exp_b = a["expected"], b["expected"]
    exp_sim = sim_f(exp_a, exp_b) if exp_a and exp_b else None
    if data_pair:
        title_sim_eff = 0.0                                    # a dataset's title is only "field category": every dataset of one field and kind shares it, so it says nothing about the values
    else:
        title_sim_eff = title_sim
    sim = max(body_sim, title_sim_eff * 0.95 if a["type"] != "test-case" else 0)
    distinct, reworded = None, False
    if norm(_body(a)) == norm(_body(b)) and norm(exp_a) == norm(exp_b) and a["type"] == b["type"]:
        cat = EXACT
        sim = 1.0
    elif test_level:
        cond_a, cond_b = _condition(a), _condition(b)
        same_condition = _jac(cond_a, cond_b) >= 0.8 and _jac(_concepts(a["title"]) - _OUTCOME_TERMS, _concepts(b["title"]) - _OUTCOME_TERMS) >= 0.8     # in the title too: shared preconditions must not hide a different input
        pol_a, pol_b = _is_negative(exp_a or a["title"]), _is_negative(exp_b or b["title"])
        if pol_a != pol_b:
            # a valid/invalid pair of one rule is correct coverage; only the same condition with opposite outcomes is a conflict
            if same_condition and title_sim >= CONFLICT_T:
                cat, sim = CONFLICT, max(title_sim, body_sim)
            else:
                return None
        elif same_condition and title_sim >= CONFLICT_T and exp_sim is not None and exp_sim < 0.4:
            cat, sim = CONFLICT, max(title_sim, body_sim)
        elif sim >= NEAR_T:
            cat = NEAR
        elif sim >= OVERLAP_T:
            cat = OVERLAP
        else:
            return None
        if cat in (NEAR, OVERLAP):
            ta_, tb_ = _concepts(a["title"]) - _OUTCOME_TERMS, _concepts(b["title"]) - _OUTCOME_TERMS
            da, db = ta_ - tb_, tb_ - ta_
            if da and db and max(len(da), len(db)) <= 2:     # the same test shape on a different field, role or state: a distinct test
                if cat == OVERLAP:
                    return None
                distinct = (sorted(da), sorted(db))
    elif title_sim_eff >= CONFLICT_T and exp_sim is not None and exp_sim < 0.4:
        cat, sim = CONFLICT, max(title_sim, body_sim)
    elif title_sim_eff >= CONFLICT_T and states_negation(exp_a or a["text"]) != states_negation(exp_b or b["text"]) and (exp_a or a["text"]) and (exp_b or b["text"]) and body_sim >= CONFLICT_T:
        cat, sim = CONFLICT, body_sim
    elif sim >= NEAR_T:
        cat = NEAR
    elif sim >= OVERLAP_T:
        cat = OVERLAP
    elif not data_pair and len(_concepts(_body(a))) >= 3 and _concepts(_body(a)) == _concepts(_body(b)):
        cat, reworded = NEAR, True                             # the same meaning terms in other words or another order ("X can do Y before Z" / "Before Z, X is able to do Y"): reported for review, never merged here
    else:
        return None
    na, nb = _numbers(_value_text(a, exp_a)), _numbers(_value_text(b, exp_b))
    ta, tb = _tokens(_body(a)), _tokens(_body(b))
    differing = sorted((ta ^ tb))[:12]
    unique_rules = sorted(set(na) ^ set(nb))
    rec, why = _recommend(cat, unique_rules, a, b)
    if distinct and not unique_rules:
        rec, why = "Retain", f"the same test on a different condition ({', '.join(distinct[0])} vs {', '.join(distinct[1])}): distinct tests, keep both"
    clash = [] if (test_level or data_pair or cat not in (NEAR, OVERLAP)) else _ts.unit_clash(_value_text(a, exp_a), _value_text(b, exp_b))
    if clash:
        cat, rec, why = CONFLICT, "Investigate", _ts.clash_why(clash)
    elif reworded and rec == "Merge":
        rec, why = "Investigate", "the same meaning in different wording: confirm whether it is a duplicate before anything is merged"
    if a["type"] != b["type"] and rec == "Merge":
        # a requirement and the story or test that realises it legitimately share wording: that is a relationship (traceability), not a duplicate
        cat, rec, why = OVERLAP, "Retain", f"different artifact types ({a['type']} vs {b['type']}): a cross-document relationship, not a duplicate; do not merge"
    return {"category": cat, "similarity": sim, "pairKey": pair_key(a, b), "severity": SEVERITY[cat], "left": _brief(a), "right": _brief(b),
            "evidence": {"titleSimilarity": title_sim, "bodySimilarity": body_sim, "expectedSimilarity": exp_sim,
                         "sharedTokens": len(ta & tb), "differingTokens": differing, "differingValues": unique_rules},
            "recommendation": rec, "rationale": why}


def _recommend(cat, unique_values, a, b):
    if cat == CONFLICT:
        return "Investigate", "same subject but different or opposite expected outcome: a human must decide which is right"
    if unique_values:
        return ("Edit" if cat in (NEAR, EXACT) else "Retain"), \
            f"differing values ({', '.join(unique_values[:6])}) may be distinct business rules or boundaries; keep both unless confirmed equivalent"
    if cat == EXACT:
        return "Merge", "identical content; keep one and record the other's reference"
    if cat == NEAR:
        return "Merge", "near-identical wording and outcome; differences are cosmetic"
    return "Investigate", "overlapping coverage: confirm whether the scenarios add distinct value"


def _brief(r):
    return {"id": r["id"], "type": r["type"], "title": r["title"][:120], "source": r["source"], "ref": r["ref"]}


def analyze(source, target=None, as_cross=False):
    """source/target: lists of records. With target: every source record is compared to every target record
    (coverage/duplication ACROSS artifacts, e.g. requirements vs stories). Without: within the source."""
    findings = []
    if target is None:
        pairs = ((source[i], source[j]) for i in range(len(source)) for j in range(i + 1, len(source)))
    else:
        pairs = ((a, b) for a in source for b in target)
    for a, b in pairs:
        if a is b or (a["artifact"] == b["artifact"] and a["id"] == b["id"] and a["ref"] == b["ref"]):
            continue
        f = compare(a, b)
        if f:
            findings.append(f)
    findings.sort(key=lambda f: (-f["similarity"], f["left"]["id"]))      # unchanged order: Requirements Discovery's statement comparison mirrors it (test_independence)
    for n, f in enumerate(findings, start=1):
        f["id"] = f"DF-{n:03d}"
    quality = quality_checks(source + (target or []))
    counts = {}
    for f in findings:
        counts[f["category"]] = counts.get(f["category"], 0) + 1
    by_sev = {}
    for f in findings:
        by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
    return {"summary": {"sourceRecords": len(source), "targetRecords": len(target) if target is not None else None,
                        "findings": len(findings), "byCategory": counts, "bySeverity": by_sev, "qualityIssues": len(quality)},
            "findings": findings, "quality": quality, "approvalRequired": True,
            "note": "Review only. Nothing was removed or modified. Apply requires an explicit approval."}


def quality_checks(recs):
    """Quality validation independent of duplicates: empty / incomplete records."""
    out = []
    for r in recs:
        if r["type"] == "test-case":
            if not r["steps"]:
                out.append({"id": r["id"], "issue": "test case has no steps", "ref": r["ref"], "source": r["source"]})
            if not r["expected"]:
                out.append({"id": r["id"], "issue": "test case has no expected result", "ref": r["ref"], "source": r["source"]})
        if r["type"] in ("requirement", "user-story", "specification") and len(r["text"].split()) < 3:
            out.append({"id": r["id"], "issue": "text too short to be a testable statement", "ref": r["ref"], "source": r["source"]})
        if _empty(r) and r.get("type") != "metadata":
            out.append({"id": r["id"], "issue": "record is empty: invalid input, excluded from duplicate detection", "ref": r["ref"], "source": r["source"]})
    ids = {}
    for r in recs:
        if r["id"] and not r["id"].startswith("ART-"):
            ids.setdefault((r["type"], r["id"]), []).append(r)
    for (t, i), group in ids.items():
        if len(group) > 1 and len({g["artifact"] for g in group}) == 1:
            out.append({"id": i, "issue": f"duplicate ID used {len(group)} times", "ref": group[0]["ref"], "source": group[0]["source"]})
    return out


def merge_map(report, approved_ids):
    """{retired id: surviving id} for the approved Merge findings. Pure: nothing is written or removed. A finding whose records have no id, or whose id is used by another
    record of the report, is refused (listed under `refused`) because an id alone would not identify what to retire."""
    ok = set(approved_ids or [])
    all_ids = {}
    for f in report.get("findings", []):
        for side in ("left", "right"):
            i = f[side]["id"]
            all_ids.setdefault(i, set()).add((f[side]["source"], str(f[side]["ref"])))
    mapping, refused = {}, []
    for f in report.get("findings", []):
        if f["id"] not in ok:
            continue
        if f["recommendation"] != "Merge":
            refused.append({"finding": f["id"], "reason": f"recommendation is {f['recommendation']}, only Merge findings retire a record"})
            continue
        l, r = f["left"]["id"], f["right"]["id"]
        if not l or not r or len(all_ids.get(r, ())) > 1 or len(all_ids.get(l, ())) > 1:
            refused.append({"finding": f["id"], "reason": "a record has no id or its id is shared with another record: it cannot be identified safely"})
            continue
        mapping[r] = l
    return {"idMap": mapping, "refused": refused}


def apply_approved(report, approval, source_records, out_path):
    """Intentionally NOT implemented. A normalised record is a lossy copy of the source row (acceptance-criterion links, feature ids, preconditions and data are not
    carried), so writing a 'kept' list from records would silently drop data, and removing by id alone can remove the wrong record. Deduplication Validation is
    review only: after the Approve button, the retained/merged records are applied to a NEW copy of the source artifact, keeping every field and writing the retired ->
    surviving id map from merge_map(). Nothing here writes a file."""
    raise NotImplementedError("apply is not available: this skill reviews only. Apply the approved findings to a new copy of the source artifact (all fields kept) and record merge_map() as the id map.")
