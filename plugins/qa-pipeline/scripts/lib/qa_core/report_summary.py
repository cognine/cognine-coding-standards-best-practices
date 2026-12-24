"""The run report's Summary sheet: Purpose, then Feature-wise Details (the traceability charts follow them; audit.py places them).

Shared by every skill and both execution modes; nothing here knows a skill by name:
  * the PURPOSE is written from the recorded run: the mode, the inputs, the outputs each skill declares in the skill contract (`outputs`), which skills
    really produced a VALIDATED output that still exists, which did not finish, the features the outputs cover, and the overall result. At most
    PURPOSE_SENTENCES sentences and PURPOSE_WORDS words. A skill is never said to have produced something unless its output file exists and passed its check.
  * FEATURE-WISE DETAILS group each skill's primary records (the records table its readable view already defines, skill_views.py) by feature. A record's
    feature is found from evidence only, in this order: a feature id the record states that the run's feature catalogue knows; the features of the IDs it
    references (requirements -> Requirements Discovery's feature links; test cases, scenarios, stories -> the features already found for them); the feature
    label the record states itself. A record none of these place is grouped under UNPLACED: no feature is ever guessed from wording.
Text is made readable without changing its meaning (readable()): whitespace, "a | b" field lists, capitals and the closing full stop. Nothing is cut short.
"""
import re

from . import contract, skill_views

PURPOSE_SENTENCES = 5
PURPOSE_WORDS = 500
UNPLACED = "Feature not identified"
EXAMPLES = 3                                   # records quoted per feature and skill; every record stays on the skill's own sheet
CANDIDATES = 12                                # examples collected per group, so one already quoted for the feature by an earlier skill is not repeated
_ID_SPLIT = re.compile(r"\s*[;,]\s*")
_STATUS_HEADS = ("status", "category")        # a records column with this name is counted per value (Covered / Not covered, near-duplicate / conflict ...)
_ID_HEAD = re.compile(r"\bids?\b", re.I)       # 'Requirement IDs', 'Target IDs (test-cases)', 'Test Case ID'
_PROVENANCE = ("source", "reference", "evidence", "path", "rationale")       # columns that say where a record comes from, never what it is
_SHORTENED = re.compile(r"(\.\.\.|\u2026)\s*$")


def readable(text):
    """One readable sentence from a record's text, meaning unchanged and never shortened: whitespace collapsed, a 'Field: value | Field: value' list written
    as '...; ...', a leading bullet removed, the first letter capitalised and a closing full stop added when the text has no end punctuation."""
    t = " ".join(str(text or "").split())
    t = re.sub(r"^[\-•*–]+\s*", "", t)
    t = re.sub(r"\s*\|\s*", "; ", t)
    if not t:
        return ""
    t = t[0].upper() + t[1:]
    return t if t[-1] in ".!?" or t[-2:] in ('."', ".'", '.)') else t + "."


def _words(s):
    return len(str(s).split())


def _join(names):
    names = [n for n in names if n]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def _ids(v):
    return [x for x in _ID_SPLIT.split(str(v or "")) if x]


# ---------------------------------------------------------------------------------------------------------------- features
def catalogue(discovery):
    """({feature id: name}, {requirement id or alias: [feature ids]}) from a Requirements Discovery output; empty when the run has none."""
    names, of_req = {}, {}
    d = discovery if isinstance(discovery, dict) else {}
    for f in d.get("features") or []:
        if isinstance(f, dict) and f.get("id"):
            names[str(f["id"])] = " ".join(str(f.get("name") or f["id"]).split())
            for r in f.get("requirementIds") or []:
                of_req.setdefault(str(r), []).append(str(f["id"]))
    for link in d.get("featureRequirementLinks") or []:
        if isinstance(link, dict) and link.get("requirementId") and link.get("featureId"):
            of_req.setdefault(str(link["requirementId"]), []).append(str(link["featureId"]))
    for r in d.get("requirements") or []:
        if isinstance(r, dict) and r.get("id") and r.get("featureId"):
            of_req.setdefault(str(r["id"]), []).append(str(r["featureId"]))
    index = d.get("referenceIndex") if isinstance(d.get("referenceIndex"), dict) else {}
    for alias, canon in index.items():                                # an alias (source id, statement id) belongs to its canonical requirement's features
        if str(canon) in of_req and str(alias) not in of_req:
            of_req[str(alias)] = of_req[str(canon)]
    return names, {k: list(dict.fromkeys(v)) for k, v in of_req.items()}


def _table_records(skill, data):
    """(records name, header, rows) of the skill's primary records, from its readable view; (None, [], []) when the output has none."""
    view = skill_views.build(skill, data, contract.NAMES.get(skill))
    rec = view.get("records") or {}
    table = rec.get("table") or []
    if len(table) < 2:
        return None, [], []
    return rec.get("name") or "records", [str(h) for h in table[0]], [list(r) for r in table[1:]]


def _stem(name):
    """'User stories' -> 'story', 'Test cases' -> 'case', 'Requirements' -> 'requirement': the record type a records table is named after."""
    w = str(name or "").lower().split()[-1:] or [""]
    w = w[0]
    return w[:-3] + "y" if w.endswith("ies") else w[:-1] if w.endswith("s") else w


def _text_column(header, rows, rec_name=None):
    """The column that says what a record is, in full: 'Title' when the table has one whose values are not shortened, else the column with the most distinct,
    longest text. Never an ID column, a provenance column (source, reference, evidence ...) or a column whose values were already shortened ('...')."""
    lower = [h.lower() for h in header]

    def values(i):
        return [str(r[i]) for r in rows if i < len(r) and str(r[i]).strip()]

    def shortened(i):
        v = values(i)
        return bool(v) and sum(1 for x in v if _SHORTENED.search(x)) * 5 > len(v)          # more than one value in five ends in '...'
    stem = _stem(rec_name)
    named = [i for i, h in enumerate(lower) if i > 0 and stem and h == stem and not shortened(i)]      # the column named after the record type ("Story" in "User stories")
    if named:
        return named[0]
    if "title" in lower and not shortened(lower.index("title")):
        return lower.index("title")
    best, score = None, -1
    for i, h in enumerate(lower):
        if i == 0 or _ID_HEAD.search(h) or h in _STATUS_HEADS or any(w in h for w in _PROVENANCE) or shortened(i):
            continue
        v = values(i)
        s = len(set(v)) * (sum(len(x) for x in v) / len(v) if v else 0)
        if s > score:
            best, score = i, s
    return best


def group(skill, data, names, of_req, of_item):
    """{feature name: {"records": n, "examples": [...], "status": {value: n}}} for one skill output, and the records' features added to `of_item`
    (record id -> feature ids) so a later skill's records that reference them are placed too."""
    rec_name, header, rows = _table_records(skill, data)
    if not header:
        return None, {}
    lower = [h.lower() for h in header]
    fcols = [i for i, h in enumerate(lower) if h.startswith("feature")]
    refcols = [i for i, h in enumerate(lower) if i > 0 and _ID_HEAD.search(h) and i not in fcols]
    scols = [i for i, h in enumerate(lower) if h in _STATUS_HEADS]
    tcol = _text_column(header, rows, rec_name)
    out = {}
    for r in rows:
        cell = lambda i: str(r[i]) if i is not None and i < len(r) and r[i] is not None else ""
        feats = []
        for i in fcols:                                                     # 1. a feature id the catalogue knows
            feats += [names[x] for x in _ids(cell(i)) if x in names]
        if not feats:                                                       # 2. the features of what the record references
            for i in [0] + refcols:
                for x in _ids(cell(i)):
                    feats += [names.get(f, f) for f in of_req.get(x, []) + of_item.get(x, [])]
        if not feats:                                                       # 3. the feature label the record states itself
            feats = [readable(cell(i)).rstrip(".") for i in fcols if cell(i).strip() and not cell(i).strip().lower().startswith("not specified")]
        feats = list(dict.fromkeys(feats)) or [UNPLACED]
        if cell(0):
            ids = [k for k, v in names.items() if v in feats]
            of_item[cell(0)] = list(dict.fromkeys(of_item.get(cell(0), []) + (ids or feats)))
        for f in feats:
            g = out.setdefault(f, {"records": 0, "examples": [], "status": {}})
            g["records"] += 1
            text = readable(cell(tcol)) if tcol is not None else ""
            if text and len(g["examples"]) < CANDIDATES and text not in g["examples"]:
                g["examples"].append(text)
            for i in scols:
                if cell(i).strip():
                    g["status"][cell(i).strip()] = g["status"].get(cell(i).strip(), 0) + 1
    return rec_name, out


def record_count(skill, data):
    """How many primary records a skill output holds (its records table), None when it has no records table."""
    _, header, rows = _table_records(skill, data)
    return len(rows) if header else None


def feature_rows(outputs, discovery):
    """Rows [Feature, Area / Type, Details] for the Summary, grouped by feature (catalogue order, then other labels, the unplaced last).
    outputs: [(skill id, loaded JSON)] in the run's skill order."""
    names, of_req = catalogue(discovery)
    of_item, per = {}, []
    for skill, data in outputs:
        if not isinstance(data, dict):
            continue
        rec_name, groups = group(skill, data, names, of_req, of_item)
        if groups:
            per.append((skill, rec_name, groups))
    order = list(names.values())
    seen = order + sorted({f for _, _, g in per for f in g if f not in order and f != UNPLACED}) + [UNPLACED]
    rows = []
    for feat in seen:
        quoted = set()                                                      # an example already quoted for this feature is never repeated by a later skill
        for skill, rec_name, groups in per:
            g = groups.get(feat)
            if not g:
                continue
            g = dict(g, examples=[e for e in g["examples"] if e not in quoted][:EXAMPLES])
            quoted.update(g["examples"])
            noun = str(rec_name).lower()
            noun = noun if noun.endswith("s") else f"{noun} records"
            text = f"{g['records']} {noun}"
            if g["status"]:
                text += " (" + ", ".join(f"{v} {k.lower()}" for k, v in sorted(g["status"].items(), key=lambda kv: -kv[1])) + ")"
            if g["examples"]:
                text += (", including: " if g["records"] > len(g["examples"]) else ": ") + " ".join(g["examples"])
            text += f" All are listed on the {contract.NAMES.get(skill, skill)} sheet." if g["records"] > len(g["examples"]) else ""
            rows.append([feat, contract.NAMES.get(skill, skill), text])
    return rows


# ---------------------------------------------------------------------------------------------------------------- status (individual run)
PAUSE_EVENTS = ("run_paused",)
PAUSE_ANSWERS = ("pause the flow",)
RESUME_EVENTS = ("resume", "prompt_resumed", "begin", "complete", "approval_confirmed", "fail", "block", "skip", "cancel", "finish")


def _paused(st):
    """True when the person's last word on the run was to pause it (an unanswered question that timed out, or the answer 'Pause the flow') and nothing resumed it since."""
    last_pause = last_resume = -1
    for i, h in enumerate(st.get("history") or []):
        if not isinstance(h, dict):
            continue
        if h.get("event") in PAUSE_EVENTS or str(h.get("answer") or "").strip().lower() in PAUSE_ANSWERS:
            last_pause = i
        elif h.get("event") in RESUME_EVENTS:
            last_resume = i
    return last_pause > last_resume


def status_line(st, skill, approved, has_output):
    """The Status of an individual run in one plain sentence, from the recorded run and skill states only: completed (approved or a draft), paused, cancelled, failed, blocked,
    skipped, in progress or not started. `has_output`: the skill's output file exists (it is then named as kept, never otherwise)."""
    name = contract.NAMES.get(skill, skill)
    run = str(st.get("status") or "")
    rec = (st.get("skills") or {}).get(skill) or {}
    state = str(rec.get("state") or "")
    kept = " Its output is kept as a draft, not approved." if has_output else ""
    if state in ("COMPLETED", "PARTIALLY_COMPLETED"):
        return f"{name} completed. " + ("Its output is approved." if approved else "Its output is a draft, not approved.")
    if run == "CANCELLED" or state == "CANCELLED":
        return f"Run cancelled before {name} completed." + kept
    if state in ("FAILED", "BLOCKED", "STOPPED"):
        why = str(rec.get("error") or rec.get("reason") or "").strip().rstrip(".")
        return f"{name} {state.lower()}" + (f": {why}." if why else ".")
    if state == "SKIPPED":
        return f"{name} skipped."
    if _paused(st):
        return f"Run paused before {name} completed; say continue to resume it." + kept
    if state == "WAITING_FOR_USER":
        return f"{name} is waiting for your answer."
    if state == "IN_PROGRESS":
        return f"{name} is in progress."
    return f"{name} has not started."


# ---------------------------------------------------------------------------------------------------------------- purpose
def purpose(st, order, produced, features, overall):
    """The Purpose paragraph (at most PURPOSE_SENTENCES sentences, PURPOSE_WORDS words), from recorded facts only.
    produced: {skill id: number of records or None} for the skills whose output exists and passed its check; features: the feature names the outputs cover."""
    skills = st.get("skills") or {}
    inputs = [str((i or {}).get("name") or "") for i in st.get("inputs") or [] if isinstance(i, dict) and i.get("name")]
    src = _join(inputs) if inputs else "the supplied inputs"
    wanted = [o for n in order for o in (contract.BY_ID.get(n, {}).get("outputs") or [])]
    if st.get("mode") == "individual" and order:
        s1 = f"This run used {contract.NAMES.get(order[0], order[0])} on {src}" + (f" to produce its {_join(wanted)}." if wanted else ".")
    else:
        s1 = f"This end-to-end run took {src} through {len(order)} QA skills" + (f", which produce: {'; '.join(wanted)}." if wanted else ".")
    done = [f"{contract.NAMES.get(n, n)} ({produced[n]} records)" if produced.get(n) else contract.NAMES.get(n, n) for n in order if n in produced]
    s2 = (f"Completed with a checked output: {_join(done)}." if done else "No skill has produced a checked output yet.")
    gaps = [f"{contract.NAMES.get(n, n)} ({str(skills[n].get('state') or '').replace('_', ' ').lower()})" for n in order if n not in produced and n in skills]
    s3 = f"Not completed: {_join(gaps)}." if gaps else ""
    named = [f for f in features if f != UNPLACED]
    s4 = f"The outputs cover {len(named)} feature{'s' if len(named) != 1 else ''}: {_join(named)}." if named else ""
    state = str(st.get("status") or "").replace("_", " ").lower()
    finished = sum(1 for n in order if (skills.get(n) or {}).get("state") in ("COMPLETED", "PARTIALLY_COMPLETED"))
    # an individual run states its status in its own Status section (status_line), so the Purpose does not repeat it
    s5 = f"Run status: {state}; {finished} of {len(order)} skill{'s' if len(order) != 1 else ''} completed." if state and st.get("mode") != "individual" else ""
    if st.get("mode") == "individual":                                    # what the run is for; how it went is the Status section's one sentence (status_line), never repeated here
        s2 = s3 = s4 = ""
    sentences = [s for s in (s1, s2, s3, s4, s5) if s][:PURPOSE_SENTENCES]
    while sum(_words(s) for s in sentences) > PURPOSE_WORDS and s4 and named:      # a long feature list is shortened first, never cut mid-sentence
        named = named[:-1]
        s4_new = f"The outputs cover {len(features) - (UNPLACED in features)} features, among them {_join(named + [f'{len(features) - len(named) - (UNPLACED in features)} more'])}."
        sentences = [s4_new if s == s4 else s for s in sentences]
        s4 = s4_new
    return sentences
