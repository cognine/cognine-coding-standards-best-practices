"""The "Consolidated Open Questions" worksheet: one actionable clarification register for the whole run.

Collected from the `openQuestions` of every skill output that contributes to the report (plus unresolved contradictions a discovery output records); nothing is added to or changed in
a skill's own output. Questions that say the same thing are consolidated into one row that keeps EVERY source skill, question id, requirement id and evidence reference; a question
is never dropped. Every row is written for a reader who has not seen the extraction output: a complete question, why it is being asked and what it affects.

Priority is assigned by a stated rule from the kind of question and the evidence it carries (never arbitrarily, never from position) and the basis is written into the Context.
Status starts as Open; it becomes Clarified only when an answer was really recorded for it, and Closed only when the source marks it closed: nothing is resolved automatically.
`validate()` checks the register before the workbook is written and returns its problems instead of reporting success silently."""
import os
import re
import sys

from . import qpriority, qtext

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import build_run_report as brr  # noqa: E402

PRIORITIES = ("Critical", "High", "Medium", "Low")
STATUSES = ("Open", "Clarified", "Closed")
# Priority, ID and ONE plain question first; then Details: what the source says about it, as one plain paragraph (decided 16 Dec 2026). The Details column is left out when no
# question has a source statement. An individual-skill run has one skill and is about that skill's own requirements, so it has no Related Requirement IDs and no Raised by column.
HEADERS = ["Priority", "ID", "Question", "Details", "Related Requirement IDs", "Raised by"]          # the full set (end-to-end run with details)
WIDTHS = [10, 7, 70, 90, 24, 26, 30, 30, 30]
COL = {"priority": 0, "id": 1, "question": 2, "details": 3, "reqs": 4, "skills": 5}
_WIDTH_OF = dict(zip(HEADERS, WIDTHS))


def columns(individual=False, details=True):
    """The register's headers for a run: Details only when some question has a source statement; Related Requirement IDs and Raised by only in an end-to-end run."""
    return [h for h in HEADERS if (h != "Details" or details) and not (individual and h in ("Related Requirement IDs", "Raised by"))]
DOWNSTREAM_ID = re.compile(r"^(?:US|STORY|PBI|SC|TS|TC|TD|PW|NEW)[-_ ]?\d", re.I)       # a story, scenario, test case, test data or script id; anything else is a requirement id
TYPE_LABEL = {"approval-request": "Needs approval", "missing-decision": "Needs a decision", "partially-resolved": "Partly answered", "scope-confirmation": "Scope check", "conflict": "Sources contradict"}
PRI_COL = "A"
TITLE = "Consolidated Open Questions"
SECURITY_RX = re.compile(r"\b(secur\w*|authenticat\w*|authori[sz]\w*|permission\w*|access control|encrypt\w*|credential\w*|privacy|personal data)\b", re.I)
INTERNAL_ID_RX = re.compile(r"^(?:ART-\d+-[0-9a-f]{3,}-|UG-\d+$)", re.I)          # the plugin's own record keys are not requirement ids a reader knows
CONTROL_ANSWERS = ("keep", "continue", "skip", "go ahead")
WHY = {"approval-request": "The document proposes this for sign-off; only the business can approve it, and nothing is treated as approved until then.",
       "missing-decision": "The supplied sources do not state this decision, so it cannot be treated as a requirement.",
       "partially-resolved": "A related rule exists but does not cover this part, so the remainder is still undecided."}


def unresolved_contradictions(data):
    """How many unresolved contradictions with both statements' wording a discovery output holds (the rule `collect` applies: each one is an Open Questions row)."""
    clar = data.get("clarification") if isinstance(data.get("clarification"), dict) else {}
    n = 0
    for c in _as_list(clar.get("contradictions")):
        if isinstance(c, dict) and str(c.get("status", "unresolved")) == "unresolved":
            l, r = (c.get("left") if isinstance(c.get("left"), dict) else {}), (c.get("right") if isinstance(c.get("right"), dict) else {})
            n += 1 if (l.get("text") and r.get("text")) else 0
    return n


def question_groups(data):
    """What to say and what to ask after a skill that raises questions, taken only from its own output: the one-sentence count and the open questions grouped the way the orchestration
    guide asks them (the `combined` prompt once; the per-type `groups` only when the person chooses to answer now). Nothing is invented: every number is counted from the file."""
    qs = [q for q in ((data.get("clarification") or {}).get("openQuestions") or data.get("openQuestions") or []) if isinstance(q, dict)]
    sm = (data.get("clarification") or {}).get("summary") or (data.get("analysis") or {}).get("summary") or {}
    # An unresolved contradiction is an open question in the report (a High one: both statements cannot be built), so it is counted here too: the sentence said to the person, the report's
    # Open Questions rows and the JSON summary's `openItems` all give one number. `openQuestions` alone counts the client questions the skill wrote.
    conflicts = unresolved_contradictions(data)
    by_pri = {p: sum(1 for q in qs if q.get("priority") == p) for p in ("Critical", "High", "Medium", "Low")}
    by_pri["High"] += conflicts
    parts = [f"{n} {p}" for p, n in by_pri.items() if n]
    found = sm.get("requirementRows", sm.get("requirements"))
    scope = sum(1 for q in qs if q.get("questionType") == "scope-confirmation")
    total = len(qs) + conflicts
    sentence = ((f"{found} requirements found, " if found is not None else "") + f"{total} open question{'' if total == 1 else 's'}" + (f" ({', '.join(parts)})" if parts else "")
                + (f", {conflicts} of them contradictions between statements" if conflicts else "")
                + (f", {scope} of them scope confirmations" if scope else "") + ".")
    sd = [r for r in (data.get("sourceDifferences") or []) if isinstance(r, dict)]
    blocking = [r.get("id") for r in sd if r.get("blocking")]
    if sd:
        sentence += f" {len(sd)} difference(s) between the supplied sources, {len(blocking)} of them conflict(s)."
    groups = []
    for kind in ("approval-request", "missing-decision", "partially-resolved", "scope-confirmation"):
        ids = [q.get("id") for q in qs if q.get("questionType") == kind]
        if ids:
            groups.append({"questionType": kind, "count": len(ids), "ids": ids})
    if conflicts:
        groups.append({"questionType": "conflict", "count": conflicts, "ids": [f"CF-{i:02d}" for i in range(1, conflicts + 1)]})
    other = [q.get("id") for q in qs if q.get("questionType") not in ("approval-request", "missing-decision", "partially-resolved", "scope-confirmation")]
    if other:
        groups.append({"questionType": "other", "count": len(other), "ids": other})
    if sd:
        groups.append({"questionType": "source-difference", "count": len(sd), "ids": [r.get("id") for r in sd]})
    pause = {"needed": bool(blocking), "conflicts": len(blocking), "ids": blocking,
             "question": (f"{len(blocking)} conflict(s) between the supplied sources affect the requirements, so they cannot be settled yet. Pause the flow until they are answered, or go ahead with them kept open?" if blocking else ""),
             "options": ["Pause the flow", "Go ahead with them kept open"] if blocking else []}
    ids = [i for g in groups for i in g["ids"]]
    combined = {"text": f"{sentence} Keep all of them open, or answer them now?", "options": ["Keep all open", "Answer now"], "ids": ids,
                "counts": {g["questionType"]: g["count"] for g in groups}}              # ONE prompt for all of them; `groups` are asked one by one only when the person answers "Answer now"
    return {"sentence": sentence, "combined": combined, "groups": groups, "pause": pause, "note": "Ask the combined prompt once; only on \"Answer now\" ask one prompt per group (missing-decision and partially-resolved may share one prompt only when about one subject); an answer to an approval-request is never an approval."}


def _tokens(s):
    return {w for w in re.findall(r"[a-z0-9]+", str(s).lower()) if len(w) > 2 or any(ch.isdigit() for ch in w)}      # a number or short id ("12", "5b") can be the only difference between two questions


def _norm(s):
    return " ".join(sorted(_tokens(s)))


def _clean(s):
    return re.sub(r"\s+", " ", str(s or "").replace("—", "-")).strip()


def _full_section(text, about):
    """A quoted topic that is the tail of the section the question records ("1 Assembly" of "3.1 Assembly", from an older Discovery output that cut the number)
    is shown as the whole section name, taken from the question's own recorded location (issue 3). Nothing else is changed."""
    sec = str(((about or {}).get("ref") or {}).get("section") or "").strip() if isinstance((about or {}).get("ref"), dict) else ""
    if not sec:
        return text

    def fix(m):
        t = m.group(1)
        cut = sec[: -len(t)] if t != sec and sec.endswith(t) else ""
        return f'"{sec}"' if re.fullmatch(r"\d+(?:\.\d+)*\.", cut) else m.group(0)
    return re.sub(r'"([^"]{1,120})"', fix, text, count=1)


def _readable_side(x, data):
    """One side of a contradiction as a person reads it: the canonical id the output's referenceIndex gives an internal statement id (REQ-09), else the section and
    row it sits in ("3.1 Assembly, row 4"). `_canon` keeps the id only when it is a real one (it is listed as a related requirement)."""
    raw = str(x.get("id") or "").strip()
    canon = raw if raw and not INTERNAL_ID_RX.match(raw) else ""
    idx = data.get("referenceIndex") if isinstance(data, dict) and isinstance(data.get("referenceIndex"), dict) else {}
    if not canon and raw and idx.get(raw) and not INTERNAL_ID_RX.match(str(idx[raw])):
        canon = str(idx[raw])
    ref = x.get("ref") if isinstance(x.get("ref"), dict) else {}
    where = ", ".join(v for v in (str(ref.get("section") or "").strip(), f"row {ref['row']}" if ref.get("row") not in (None, "") else "") if v)
    return {**x, "id": canon or where, "_canon": canon}


def _first_sentence_block(text, n=240):
    t = _clean(text)
    return t if len(t) <= n else t[: n - 3].rstrip() + "..."


def _req_ids(q, about_biz, story):
    ids = []
    canon = [str(x) for x in (q.get("relatedRequirementIds") or []) if x]            # the canonical requirement ids the question is about (all of them), when the skill gives them
    for x in canon + ([] if canon else [q.get("decisionId")] + list(q.get("relatedIds") or []) + [r.get("id") for r in (q.get("relatedRules") or []) if isinstance(r, dict)] + [about_biz]):
        if x and not INTERNAL_ID_RX.match(str(x)) and str(x) not in ids and str(x) != "role-scope":          # "role-scope" names a decision, not a requirement
            ids.append(str(x))
    if story and not canon:
        for x in list(story.get("requirementIds") or []) or list(story.get("forRequirements") or []):
            if x and not INTERNAL_ID_RX.match(str(x)) and str(x) not in ids:
                ids.append(str(x))
    # A repeated citation of one id gets a "-D<n>" key inside the plugin (FR-Q-07-D2); the reader sees the document's own id once.
    shown = []
    for x in ids:
        base = re.sub(r"-D\d+$", "", x)
        if base not in shown:
            shown.append(base)
    return shown


def _sentence(t):
    t = _clean(t)
    return t if not t or t[-1] in ".!?" else t + "."


def _context_parts(q, story, qtype):
    """(known, why): what the sources already say about the point, and why an answer matters. Both are lists of sentences; nothing is invented."""
    known, why_parts = [], []
    why = _clean(q.get("whyNeeded") or "")
    ui = q.get("uiGap") or {}
    if why and not ui:
        why_parts.append(why)
    if ui:
        if ui.get("known"):
            known.append(_clean(ui["known"]))
        if ui.get("unknown"):
            known.append(("Still not stated beyond that rule: " if q.get("narrowed") else "Not stated in the sources: ") + _clean(ui["unknown"]))
        if ui.get("whyClarificationNeeded") and _clean(ui["whyClarificationNeeded"]) not in why_parts:
            why_parts.append(_clean(ui["whyClarificationNeeded"]))
        if ui.get("impact"):
            why_parts.append("Impact: " + _clean(ui["impact"]))
    for r in (q.get("relatedRules") or [])[:2]:
        if isinstance(r, dict) and r.get("id"):
            piece = f'{r.get("id")} says: "{_first_sentence_block(r.get("text", ""), 220)}"'
            if r.get("pending"):
                piece += " (itself still pending sign-off)"
            if r.get("uncovered"):
                piece += " It does not cover: " + ", ".join(map(str, r["uncovered"])) + "."
            known.append(piece)
    for k in (q.get("whatIsKnown") or [])[:8]:                          # what the sources and the upstream outputs already establish
        if k and _clean(k) not in known:
            known.append(_clean(k))
    if q.get("whatIsUnknown"):
        known.append("Not stated in the sources: " + "; ".join(_clean(x) for x in q["whatIsUnknown"][:5]))
    if story is not None and q.get("missing") and not q.get("aboutTitles"):
        why_parts.append(f'"{_first_sentence_block(story.get("title") or story.get("story", ""), 120)}" cannot be reviewed or approved until the missing information is supplied.')
    if why and ui:
        why_parts.append(why)                                          # the specific facts come first, the general reason last
    if not known and not why_parts and qtype in WHY:
        why_parts.append(WHY[qtype])
    return known, why_parts


def _unquote(t):
    t = _clean(t)
    return t[1:-1].strip() if len(t) > 1 and t[0] == t[-1] and t[0] in "\"'" else t


def _said(q, inv_text=None):
    """What the source itself says about the point, in its own full wording: the statements the question cites (`evidence[].text`, with the document's id), the rules it quotes, the
    screen fact it rests on, and the items a scope or approval question lists. Missing information ("not stated") is never part of it, and nothing is shortened. When a skill gives
    no full statement, its own `whatIsKnown` quotes are used as they are."""
    out = []

    def add(text, rid=None):
        text = re.sub(r"^\[[ xX]?\]\s*", "", _clean(text))                  # a checklist box ("[ ]") is layout, not what the source says
        if text:
            out.append(f"{_sentence(text).rstrip('.')} ({rid})." if rid else _sentence(text))
    for e in _as_list(q.get("evidence")):
        if isinstance(e, dict) and _clean(e.get("text")):
            ref = e.get("ref") if isinstance(e.get("ref"), dict) else {}
            rid = ref.get("id") or e.get("id")
            add(e["text"], str(rid) if isinstance(rid, (str, int)) and not INTERNAL_ID_RX.match(str(rid)) else None)
    for r in _as_list(q.get("relatedRules")):
        if isinstance(r, dict) and _clean(r.get("text")):
            add(r["text"], str(r["id"]) if r.get("id") else None)
    ui = q.get("uiGap") if isinstance(q.get("uiGap"), dict) else {}
    if ui.get("known"):
        add(ui["known"])
    for t in (inv_text or []):
        add(t)
    if not out:
        for k in _as_list(q.get("whatIsKnown")):
            add(_unquote(k))
    return list(dict.fromkeys(out))


def source_summary(c):
    """The Details cell: what the source says, as one plain paragraph (no bullets, no labels, no missing information). '' when the source says nothing about the point."""
    return " ".join(dict.fromkeys(x for x in (c.get("said") or []) if x))


def _context(q, story, qtype):
    known, why_parts = _context_parts(q, story, qtype)
    return " ".join(_sentence(x) for x in known + why_parts)


def _priority(q, text, ctx, qtype, story):
    """(level, basis): the question's own saved priority when it has one, otherwise the shared rule (qpriority.priority) that Discovery and Story Generation save with the question."""
    own = str(q.get("priority") or "").strip().capitalize()
    if own in PRIORITIES:                                                   # the priority the question itself states is kept, never re-rated (16 Dec 2026)
        return own, q.get("priorityBasis") or "the priority the question states"
    return qpriority.priority(q, text, qtype, story)


NON_ANSWERS = {"tbd", "tbc", "tba", "n/a", "na", "none", "unknown", "unsure", "not sure", "later", "todo", "to do", "pending", "open", "?", "??", "-", "--", ".", "..."}


def _real_answer(a):
    """True only for text that actually answers: not empty, not a placeholder ("TBD", "n/a", "?") and not a control word (Keep it open, Continue, Skip, Go ahead)."""
    t = re.sub(r"\s+", " ", str(a if a is not None else "")).strip()
    low = t.lower().strip(" .!")
    if not low or low in NON_ANSWERS or t.lower().startswith(CONTROL_ANSWERS) or not re.search(r"[^\W_]", t):
        return False
    return True


def _as_list(v):
    """A list from a list, a single string or nothing: a string must never be iterated character by character."""
    if isinstance(v, (list, tuple, set)):
        return list(v)
    return [v] if v not in (None, "") else []


def _status(q, answer):
    st = str(q.get("status") or "").lower()
    if st.startswith(("closed", "resolved")):
        return "Closed"
    if st.startswith(("answered", "clarified")) and (q.get("answer") is None or _real_answer(q.get("answer"))):       # marked answered by the source, unless the recorded answer is a placeholder
        return "Clarified"
    if _real_answer(q.get("answer")) or _real_answer(answer):
        return "Clarified"
    return "Open"


def collect(order, arts, names, load, answer_for, history_for=None):
    """-> (items, considered, unreadable). One item per source question, unmerged. `answer_for(skill, qid)` returns the answer text recorded for it, or ''."""
    items, considered, unreadable = [], [], []
    for n in order:
        latest = [a for a in arts if a.get("skill") == n and os.path.exists(a.get("path", ""))]
        if not latest:
            continue
        data = load(latest[-1]["path"])
        if not isinstance(data, dict):
            unreadable.append(n)
            continue
        considered.append(n)
        invl = [e for e in _as_list(data.get("inventory")) if isinstance(e, dict)]
        inv = {str(e.get("id")): e.get("bizId") for e in invl}
        inv.update({str(e.get("uid")): e.get("bizId") for e in invl if e.get("uid")})
        stories = {str(s.get("id")): s for s in _as_list(data.get("stories")) if isinstance(s, dict)}
        clar = data.get("clarification") if isinstance(data.get("clarification"), dict) else {}
        feat_name = {str(f.get("id")): f.get("name") for f in _as_list(data.get("features")) if isinstance(f, dict)}
        general_ids = {str(f.get("id")) for f in _as_list(data.get("features")) if isinstance(f, dict) and f.get("kind") == "general"}
        qs = data.get("openQuestions") if isinstance(data.get("openQuestions"), list) else clar.get("openQuestions")
        for q in _as_list(qs):
            if not isinstance(q, dict):
                if q not in (None, ""):
                    unreadable.append(f"{n}: a question that is not a record")          # reported by validate(), never dropped silently
                continue
            try:
                text = _clean(q.get("question") or q.get("detail"))
                if not text:
                    continue
                qid = str(q.get("id") or "")
                about = q.get("about") if isinstance(q.get("about"), dict) else {}
                raw_id = about.get("id") if about else q.get("about")
                about_id = str(raw_id) if isinstance(raw_id, (str, int)) else None            # a record reference, or just a story id; anything else is not an id
                story = stories.get(about_id) if about_id else None
                ui = q.get("uiGap") if isinstance(q.get("uiGap"), dict) else {}
                q = {**q, "uiGap": ui, "missing": _as_list(q.get("missing")), "relatedIds": _as_list(q.get("relatedIds")), "relatedRules": _as_list(q.get("relatedRules"))}
                qtype = q.get("questionType") or ""
                ctx = _context(q, story, qtype)
                known, why_parts = _context_parts(q, story, qtype)
                prio, basis = _priority(q, text, ctx, qtype, story)
                short, moved = qtext.crisp(q, text, (story or {}).get("title") or "")
                if moved:                                                            # the shortened ask would lose sentences the report does not show elsewhere: keep the question as written (16 Dec 2026)
                    short, moved = qtext._strip_prefix(text) or text, ""
                short = _full_section(short, about)
                det = qtext.details(q) or str(q.get("decisionNeeded") or "").strip()                      # the question's own statement of what to decide, when no screen facts break it down
                raw_lines = [x.strip() for x in str(q.get("question") or "").split("\n") if x.strip()]
                if qtype == "scope-confirmation" and len(raw_lines) > 1:          # the question is one sentence; the items it is about are listed apart, in the document's own words
                    short, moved, det = "Should any of these items be brought into this release, or do they stay out of it?", "", "Items:\n" + "\n".join(raw_lines[1:])
                    known = ["The document puts these out of scope or with another owner (each is listed with its reason in the OUT OF SCOPE box below the questions)."]
                listed = raw_lines[1:] if qtype == "scope-confirmation" and len(raw_lines) > 1 else []      # the items the question is about, in the document's own words
                if qtype == "approval-request" and q.get("items"):
                    wanted = {str(x) for x in q["items"]}
                    listed = [e.get("originalText") or "" for e in invl if str(e.get("bizId")) in wanted]
                    if not det:
                        det = qtext.approval_items(listed)
                said = _said(q, listed)
                if moved:
                    ctx = _sentence(ctx + " " + _sentence(moved)) if ctx else _sentence(moved)
                    known = known + [moved]
                ev = []
                screens = ", ".join(str(x) for x in _as_list(ui.get("screens")))
                for e in (q.get("source"), screens):
                    if e and _clean(e) not in ev and not any(_clean(e) in x for x in ev):
                        ev.append(_clean(e))
                ref = about.get("ref") if isinstance(about.get("ref"), dict) else {}
                loc = ", ".join(str(ref[k]) for k in ("section", "screen", "sheet", "page") if ref.get(k))
                if loc and not any(loc in e for e in ev):
                    ev.append(loc)
                origin = str(q.get("originSkill") or "")
                ans = answer_for(n, qid) or (answer_for(origin, qid) if origin and origin != n else "")      # a question carried forward with its id and origin skill keeps the answer given at its origin (17 Dec 2026)
                feature = feat_name.get(str(q.get("featureId"))) or (story or {}).get("epic") or ""
                if str(q.get("featureId")) in general_ids or not q.get("featureId"):        # a rule that belongs to no one feature is filed under the topic of the question
                    feature = str(q.get("category") or feature or "")
                rel_names = [str(x) for x in (q.get("relatedFeatureNames") or []) if x] or [feat_name[str(x)] for x in (q.get("relatedFeatureIds") or []) if str(x) in feat_name]
                if rel_names:                                                                # the features the question is about, not the one next to its evidence
                    feature = " / ".join(dict.fromkeys(rel_names))
                elif q.get("relatedFeatureIds") == [] and q.get("originSkill"):
                    feature = str(q.get("category") or "") or ("" if q.get("gapKind") else feature)
                items.append({"skill": n, "skillName": names.get(n, n), "id": qid, "originId": qid, "text": short or text, "full": text, "context": ctx, "known": known, "said": said, "whyParts": why_parts, "decide": det or "", "feature": feature, "basis": basis, "priority": prio, "reqs": _req_ids(q, inv.get(about_id), story),
                              "evidence": ev or [], "sourceIds": [f"{qid} ({names.get(n, n)})"] if qid else [f"({names.get(n, n)})"], "status": _status(q, ans),
                              "answer": (ans if _real_answer(ans) else (q.get("answer") if _real_answer(q.get("answer")) else "")) or "",
                              "qtype": qtype, "aspect": str(q.get("aspect") or "").strip().lower(), "category": str(q.get("category") or ""),
                              "history": [h for h in (((history_for(n, qid) or (history_for(origin, qid) if origin and origin != n else [])) if history_for else []) or []) if str(h.get("answer") or "").strip() and not str(h["answer"]).strip().lower().startswith(CONTROL_ANSWERS)]})
            except (AttributeError, TypeError, ValueError):
                unreadable.append(f"{n}: question {q.get('id', '?') if isinstance(q, dict) else '?'} has an unexpected shape")
        n_conf = 0
        for c in _as_list(clar.get("contradictions")):
            if not isinstance(c, dict) or str(c.get("status", "unresolved")) != "unresolved":
                continue
            l, r = (c.get("left") if isinstance(c.get("left"), dict) else {}), (c.get("right") if isinstance(c.get("right"), dict) else {})
            if not (l.get("text") and r.get("text")):
                continue
            l, r = _readable_side(l, data), _readable_side(r, data)        # never an internal statement id in a question (16 Dec 2026, issue 2)
            vals = ", ".join(map(str, _as_list(c.get("differingValues"))))
            who = f' {l.get("id")} and {r.get("id")}' if l.get("id") and r.get("id") else ""
            n_conf += 1
            subject = (' on "' + vals + '"') if vals else ""
            items.append({"skill": n, "skillName": names.get(n, n), "id": f"CF-{n_conf:02d}", "known": [f'{l.get("id", "")} says: "{_first_sentence_block(l["text"], 200)}"', f'{r.get("id", "")} says: "{_first_sentence_block(r["text"], 200)}"'],
                          "said": [f'{x.get("id")} says: {_sentence(x["text"])}' if x.get("id") else _sentence(x["text"]) for x in (l, r)],
                          "whyParts": ["Both cannot be implemented as written."], "decide": "", "feature": "",
                          "text": f'{l.get("id", "") or "One statement"} and {r.get("id", "") or "another"} contradict each other{subject}. Which statement is authoritative?', "full": f'Two statements{who} disagree{(" on " + vals) if vals else ""}. Which one applies? {l.get("text")} {r.get("text")}',
                          "context": f'{l.get("id", "")} says: "{_first_sentence_block(l["text"], 160)}" while {r.get("id", "")} says: "{_first_sentence_block(r["text"], 160)}". Both cannot be implemented as written.',
                          "basis": "two sources state different values", "priority": "High", "reqs": [x for x in (l.get("_canon"), r.get("_canon")) if x],
                          "evidence": [_clean(x) for x in (l.get("source"), r.get("source")) if x], "sourceIds": [f"CF-{n_conf:02d} ({names.get(n, n)})"], "status": "Open", "answer": "", "qtype": "conflict"})
    return items, considered, unreadable


# Words that decide what a question asks: if two otherwise similar questions differ in one of these (or in any number), they are different questions.
DECISIVE = frozenset("""before after not no never only all any each every must may should shall can cannot min minimum max maximum more less most least over under above below within beyond
first last earlier later enable enabled disable disabled allow allowed deny denied include included exclude excluded read write create delete edit view approve reject open close""".split())


def _decisive_difference(a, b):
    """True when the tokens that differ between two questions include a number or a decisive word: 'after 3 failed attempts' and 'after 5 failed attempts' are not one question."""
    return any(any(ch.isdigit() for ch in t) or t in DECISIVE for t in (a ^ b))


def consolidate(items, threshold=0.85):
    """Merge questions that say the same thing; every source id, skill, requirement and evidence reference is kept. -> list of consolidated dicts (with 'members')."""
    out = []
    for it in items:
        tk = _tokens(it.get("full") or it["text"])
        target = None
        for c in out:
            ck = c["_tokens"]
            if (tk and ck and it.get("aspect", "") == c.get("aspect", "") and len(tk & ck) / len(tk | ck) >= threshold
                    and (tk == ck or not _decisive_difference(tk, ck))):       # parts of one decision that were split on purpose stay separate; so do questions that differ in a number or a decisive word
                target = c
                break
        if target is None:
            c = {k: (list(v) if isinstance(v, list) else v) for k, v in it.items()}
            c["_tokens"] = tk
            c["skills"] = [it["skillName"]]
            c["members"] = [(it["skill"], it["id"])]
            c["contexts"] = [it["context"]] if it["context"] else []
            c.setdefault("known", [])
            c.setdefault("whyParts", [])
            c["bases"] = [it["basis"]]
            out.append(c)
            continue
        if it["skillName"] not in target["skills"]:
            target["skills"].append(it["skillName"])
        target["members"].append((it["skill"], it["id"]))
        for k in ("reqs", "evidence", "sourceIds", "said"):
            for x in it.get(k) or []:
                target.setdefault(k, [])
                if x not in target[k]:
                    target[k].append(x)
        if it["context"] and it["context"] not in target["contexts"]:
            target["contexts"].append(it["context"])
        if PRIORITIES.index(it["priority"]) < PRIORITIES.index(target["priority"]):
            target["priority"] = it["priority"]
            target["bases"] = [it["basis"]]
        rank = {"Open": 0, "Clarified": 1, "Closed": 2}
        if rank[it["status"]] < rank[target["status"]]:
            target["status"] = it["status"]
        if it["answer"] and not target["answer"]:
            target["answer"] = it["answer"]
        for h in it.get("history", []):
            if h not in target.setdefault("history", []):
                target["history"].append(h)
    for i, c in enumerate(out, 1):
        c["qid"] = f"Q{i}"                                # first-seen order: an id stays the same when the run grows
    return out


def decision_status(c):
    """What the recorded answers amount to: no answer, an answer, an answer that is a placeholder, or an answer that was changed. Nothing is inferred beyond what was recorded."""
    hist = c.get("history") or []
    real = [h for h in hist if _real_answer(h["answer"])]
    if not hist and not c.get("answer"):
        return ""
    if not real and not _real_answer(c.get("answer")):
        return "Ambiguous answer: needs follow-up"
    if len({re.sub(r"\s+", " ", h["answer"]).strip().lower() for h in real}) > 1:
        return "Answer changed: impact to assess"
    return "Answer recorded: not yet analysed"


def _when(h):
    return ", ".join(x for x in (str(h.get("by") or ""), str(h.get("at") or "").replace("T", " ")) if x)


def rows(consolidated, resolve=None, individual=False):
    """Table rows in the order of `columns(individual, any Details)`: Priority, ID (1, 2, 3 ...), Question (one plain question, one decision), Details (what the source says), and in an
    end-to-end run Related Requirement IDs and Raised by. The answer and the status are not columns: they stay in the workflow record."""
    heads = columns(individual, any(source_summary(c) for c in consolidated))
    out = []
    for number, c in enumerate(consolidated, 1):
        cell = {"Priority": c["priority"], "ID": brr.Num(number), "Question": c["text"], "Details": source_summary(c),
                "Related Requirement IDs": ", ".join(x for x in c.get("reqs", []) if not DOWNSTREAM_ID.match(str(x))), "Raised by": ", ".join(c["skills"])}
        out.append([cell[h] for h in heads])
    return out, {}


def validate(items, consolidated, considered, expected_skills, unreadable, table_rows, resolve):
    """-> (problems, notes). A problem is something wrong with the register; a note is information (a reference that could not be linked)."""
    problems, notes = [], []
    if unreadable:
        problems.append("could not be read or processed, so these questions are missing: " + "; ".join(unreadable))
    missing_skills = [s for s in expected_skills if s not in considered and s not in unreadable]
    if missing_skills and any(True for _ in missing_skills):
        pass                                                         # a skill without an output has no questions to give: not a problem
    ids = [r[COL["id"]] for r in table_rows]
    if len(ids) != len(set(ids)):
        problems.append("duplicate Question IDs")
    src = {(it["skill"], it["id"], it["text"]) for it in items}
    kept = set()
    for c in consolidated:
        kept.update(c["members"])
    lost = [(s, i) for (s, i, t) in src if (s, i) not in kept]
    if lost:
        problems.append(f"{len(lost)} source question(s) disappeared during consolidation: " + ", ".join(f"{s}:{i}" for s, i in lost[:5]))
    for r, c in zip(table_rows, consolidated):
        rid_ = str(int(r[COL["id"]]))
        ctx_ = " ".join(c.get("contexts") or [])
        if len(ctx_) < 40 or ctx_.startswith("Raised by the skill from the source"):
            problems.append(f"{rid_} has no meaningful context")
        if r[COL["priority"]] not in PRIORITIES:
            problems.append(f"{rid_} has an invalid priority")
        if c["status"] not in STATUSES:
            problems.append(f"{rid_} has an invalid status")
        if c["status"] == "Clarified" and not c.get("answer"):
            problems.append(f"{rid_} is Clarified without a recorded answer")
        if not c.get("skills"):
            problems.append(f"{rid_} lost its source skill")
        for rid in c["reqs"]:
            if not resolve(rid):
                notes.append(f"{rid_}: {rid} is not a row of any worksheet")
    return problems, notes


DIFF_TITLE = "Differences / conflicts in the given sources"
DIFF_HEAD = ["No.", "Type", "Area", "What differs", "Question to confirm", "First source says", "Second source says", "What it means for the requirements"]
DIFF_EFFECT = {True: "Conflict: the requirements that rest on this cannot be settled until it is answered", False: "Needs confirmation: is it required or not"}


def build(st_order, arts, names, load, answer_for, skill_sheets, history_for=None, scope_items=None, diffs=None, individual=False):
    """-> (sheet tuple or None, info). The sheet exists when at least one question or one difference between the sources exists. `skill_sheets` is {skill: sheet tuple} so a requirement id can link to its row.
    `diffs` (srcdiff rows) are the first section: where the supplied sources differ or conflict, each with the question to confirm; the open questions follow.
    `individual`: a one-skill run, whose register has no Related Requirement IDs or Raised by column."""
    items, considered, unreadable = collect(st_order, arts, names, load, answer_for, history_for)
    diffs = list(diffs or [])
    if not items and not unreadable and not diffs:
        return None, {"count": 0, "open": 0, "clarified": 0, "closed": 0, "sources": 0, "problems": [], "notes": [], "considered": considered, "differences": {"count": 0, "conflicts": 0, "differences": 0, "blocking": 0}}
    index = {}
    for sh in skill_sheets.values():
        for r_i, row in enumerate(sh[1], 1):
            if row and isinstance(row[0], str) and row[0] and row[0] not in index and r_i > 1:
                index[row[0]] = (sh[0], r_i)
    resolve = lambda rid: index.get(str(rid))
    cons = sorted(consolidate(items), key=lambda c: (PRIORITIES.index(c["priority"]) if c["priority"] in PRIORITIES else len(PRIORITIES), str(c.get("id") or c["qid"])))      # Critical first, then by id
    body, links = rows(cons, resolve, individual)
    heads = columns(individual, any(source_summary(c) for c in cons))
    problems, notes = validate(items, cons, considered, st_order, unreadable, body, resolve)
    numbers = {}
    for n, c in enumerate(cons, 1):                           # the number a question has on the sheet, by the id each skill gave it (other sheets refer to it by this number)
        for skill, qid in c["members"]:
            numbers.setdefault(skill, {})[qid] = str(n)
    from . import srcdiff
    info = {"differences": srcdiff.summary(diffs), "count": len(cons), "open": sum(1 for c in cons if c["status"] == "Open"), "clarified": sum(1 for c in cons if c["status"] == "Clarified"), "closed": sum(1 for c in cons if c["status"] == "Closed"),
            "sources": len(items), "problems": problems, "notes": notes, "considered": considered, "numbers": numbers}
    ncol = len(heads)
    prefix = []
    if diffs:                                                   # section 1: differences / conflicts in the given sources; section 2 (the questions) starts under its own title
        prefix = [[DIFF_TITLE] + [""] * (ncol - 1), DIFF_HEAD + [""] * (ncol - len(DIFF_HEAD))]
        for n, d in enumerate(diffs, 1):
            prefix.append([brr.Num(n), d["kind"], d["area"], d["what"], d["question"], f'{d["a"]["source"]}: {d["a"]["says"]}', f'{d["b"]["source"]}: {d["b"]["says"]}', DIFF_EFFECT[bool(d.get("blocking"))], ""])
        prefix += [[""] * ncol, ["Open questions"] + [""] * (ncol - 1)]
    head = len(prefix) + 1
    table = prefix + [heads] + body
    heights = {head: 24}
    boxed = bool(diffs or scope_items)                                    # the sections above and below the register are laid out on the full nine columns
    widths = [max(_WIDTH_OF[h], WIDTHS[k]) if boxed else _WIDTH_OF[h] for k, h in enumerate(heads)] + WIDTHS[len(heads):]
    width = dict(zip("ABCDEFGHIJK", widths))
    width.update({"BC": width["B"] + width["C"], "DE": width["D"] + width["E"], "FG": width["F"] + width["G"]})

    def lines_of(cells):
        return max(max(sum(-(-max(len(x), 1) // int(width[col] * 1.05)) for x in str(v).split("\n")) for col, v in cells), 1)
    wrapped = [("ABCDEFGHIJK"[k], k) for k, h in enumerate(heads) if h in ("Question", "Details", "Related Requirement IDs")]
    for i, r in enumerate(body):
        heights[head + 1 + i] = min(15 * lines_of([(col, r[k]) for col, k in wrapped]) + 4, 409)
    last = head + len(body)
    row_styles = {head: 6}
    merge = []
    if diffs:
        row_styles.update({1: 6, 2: 6, len(prefix) - 1: 2, len(prefix): 6})
        heights.update({1: 24, len(prefix): 24})
        merge += ["A1:I1", f"A{len(prefix)}:I{len(prefix)}"]
        for k in range(len(diffs)):
            r = prefix[2 + k]
            heights[3 + k] = min(15 * lines_of([("D", r[3]), ("E", r[4]), ("F", r[5]), ("G", r[6]), ("H", r[7])]) + 4, 409)
    if scope_items:                                           # a separate box under the questions: what the documents put out of scope, with their own reason. Nothing here is asked.
        table.append([""] * ncol)
        title_row = len(table) + 1
        table.append(["OUT OF SCOPE", "", "", "Listed with the document's own reason. No question is asked about these items."] + [""] * (ncol - 4))
        row_styles[title_row] = 6
        heights[title_row] = 24
        merge += [f"A{title_row}:C{title_row}", f"D{title_row}:I{title_row}"]
        table.append(["No.", "Kind", "", "Out-of-scope item", "", "Why it is out of scope (the document's wording)", "", "Source", ""])
        row_styles[title_row + 1] = 6
        merge += [f"B{title_row + 1}:C{title_row + 1}", f"D{title_row + 1}:E{title_row + 1}", f"F{title_row + 1}:G{title_row + 1}"]
        for k, it in enumerate(scope_items):
            r = [brr.Num(k + 1), it["kind"], "", it["item"], "", it["reason"], "", it["location"] or it["source"], ""]
            table.append(r)
            at = title_row + 2 + k
            merge += [f"B{at}:C{at}", f"D{at}:E{at}", f"F{at}:G{at}"]
            heights[at] = min(15 * lines_of([("BC", r[1]), ("DE", r[3]), ("FG", r[5]), ("H", r[7])]) + 4, 409)
    opts = {"filter_row": head, "filter_last": head + len(body), "filter": True, "filter_cols": ncol, "row_styles": row_styles, "body_style": 5, "row_heights": heights, "merge": merge,
            "validations": [{"sqref": f"{PRI_COL}{head + 1}:{PRI_COL}{last}", "list": list(PRIORITIES)}],
            "cf": [{"col": PRI_COL, "kind": "enum", "from": head + 1, "to": last, "map": {"Critical": 6, "High": 7, "Medium": 8, "Low": 9}}]}
    return (TITLE, table, widths, None, opts), info
