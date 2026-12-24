"""Requirements Discovery: the questions the statements themselves raise, and the conflicts between two sources.

Two checks that use only the supplied wording (nothing is added):
  * `vague_questions` - a requirement whose wording names no measurable or concrete outcome ("more appropriate", "more prominent", "easily noticeable") cannot be built or tested as
    written: ask what is wanted. A rename with no new name is asked as "what should it be renamed to".
  * `conflicts` - two statements from DIFFERENT sources that pull in opposite directions on the same subject (one allows many, the other a single one; one opens a choice to anyone,
    the other limits it to an approved list). The pair is reported as a conflict for a person to resolve; neither side is ever chosen here.
Both are Discovery's own checks, built on neutral helpers only; no other skill is involved.
"""
import re

from .classify import INTERNAL, MARKER_CONVENTION
from .records import REQ_ID

VAGUE_TERMS = re.compile(r"\b(appropriate|meaningful|prominent|noticeable|easily|better|suitable|proper|user-friendly|intuitive|visible enough|more visible|improved?)\b", re.I)
RENAME_NO_TARGET = re.compile(r"\brename\b[^.]*?[\"“]([^\"”]+)[\"”][^.]*?\bto (?:a |an )?(?:more )?(?:appropriate|meaningful|better|suitable|proper)\b", re.I)
_STOP = set("the a an and or of to is be for in on by with that this are can must only user users not may will shall from as at it its their there should have has been into also each every any all new existing".split())

# (what the two sides disagree about, wording of one side, wording of the opposite side). The pairs are plain language contrasts; each is tried in both directions.
CONTRASTS = [
    ("how many times it may be done", re.compile(r"\b(multiple|several|more than one|repeated(?:ly)?|any number of)\b", re.I),
     re.compile(r"\b(single|only one|exactly one|one active|at most one|once)\b", re.I)),
]


def _stems(text):
    return {w.rstrip("s")[:6] for w in re.findall(r"[a-z]{3,}", str(text).lower()) if w not in _STOP}


def _short(text, n=110):
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;: ") + "..."


def _clause(text, terms, n=200):
    """The whole sentence that holds the vague wording; when it is long, only the comma- or semicolon-separated part that holds it. Never cut in the middle of a phrase."""
    t = " ".join(str(text or "").split())
    sents = [x for x in re.split(r"(?<=[.!?])\s+", t) if x]
    pick = next((x for x in sents if any(w in x.lower() for w in terms)), sents[0] if sents else t)
    if len(pick) > n:
        parts = [x.strip() for x in re.split(r"[;,]\s+", pick) if x.strip()]
        pick = next((x for x in parts if any(w in x.lower() for w in terms)), pick)
    return pick.rstrip(" .;:")


def _where(e):
    """The heading a statement sits under, for a question that must stand on its own."""
    sec = str((e.get("ref") or {}).get("section") or "").strip()
    sec = re.sub(r"^(?:[A-Z]{1,4}-\d+(?:-\d+)?)\s*[-:.]?\s*", "", re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", sec)).strip()
    return f' (under "{_short(sec, 60)}")' if sec else ""


def _location(e):
    ref = e.get("ref") or {}
    loc = ref.get("section") or (f"line {ref['line']}" if ref.get("line") else "") or (f"row {ref['row']}" if ref.get("row") else "")
    return f"{e['source']}, {loc}" if loc else e["source"]


def vague_questions(inventory, covered=()):
    """One question per requirement statement whose wording is not concrete. `covered` is the set of record ids that already have a question. -> list of question dicts (no id)."""
    out, seen = [], set(covered)
    for e in inventory:
        if e.get("category") not in ("Functional Requirement", "Business Rule", "Non-Functional Requirement") or e.get("origin") == "ui mockup to be built" or e["id"] in seen:
            continue
        text = e["originalText"]
        if "|" in text and REQ_ID.match(e.get("bizId") or ""):
            continue                                                    # a labelled table row: its columns are separate facts, not prose
        m = RENAME_NO_TARGET.search(text)
        if m:
            question, why = f'What should "{m.group(1)}" be renamed to?', f'The statement "{_short(text, 90)}"{_where(e)} asks for a rename but does not give the new name, so the change cannot be built or checked.'
            terms = ["more appropriate"]
        else:
            terms = sorted({x.lower() for x in VAGUE_TERMS.findall(text)})
            if not terms:
                continue
            shown = ", ".join(f'"{t}"' for t in terms[:3])
            question = f'What exactly is wanted by "{_clause(text, terms)}"? The wording {shown} does not say what to change or how to check it.'
            why = "The statement has no concrete outcome (what is shown or done, where, and how it is checked), so it cannot be built or tested as written."
        seen.add(e["id"])
        out.append({"kind": "client-clarification", "questionType": "missing-decision", "question": question, "source": _location(e), "askWho": "Product Owner / business analyst", "status": "open",
                    "about": {"id": e["id"], "source": e["source"], "ref": e.get("ref") or {}}, "decisionId": e.get("bizId") or "", "relatedIds": [e["bizId"]] if e.get("bizId") else [], "whyNeeded": why,
                    "options": [], "freeText": True, "answer": None, "vagueTerms": terms, "gapKind": "rename" if m else "vague"})
    return out


OPEN_POINT = re.compile(r"\b(?:to be (?:specified|agreed|defined|decided|determined|confirmed)|tbd|tbc)\b", re.I)
# A point the document marks as undecided inside an otherwise confirmed statement ("blocked pending a distinct business decision", "pending sign-off", "remains to confirm").
PENDING_POINT = re.compile(r"\bblocked pending [^.;)]*|\bpending (?:sign-?off|a distinct [^.;)]*|business decision|confirmation)|\b(?:will|to) (?:get|come) back\b[^.;)]*|\bwill (?:revert|follow up)\b[^.;)]*", re.I)


def _sentence_around(text, pos):
    start = 0
    for m in re.finditer(r"(?<=[.;])\s+", text):
        if m.end() > pos:
            return text[start:m.start()].strip()
        start = m.end()
    return text[start:].strip()


def open_point_questions(inventory, covered=(), asked_text=""):
    """A requirement that itself says part of it is still to be specified, agreed or decided: ask for that decision. One question per statement that no question is already about
    (`covered` holds the records questions are about)."""
    out = []
    for e in inventory:
        if e.get("category") not in ("Functional Requirement", "Business Rule", "Non-Functional Requirement") or e.get("origin") == "ui mockup to be built" or e["id"] in covered:
            continue
        text = e["originalText"]
        if INTERNAL.search(text) or MARKER_CONVENTION.search(text):   # an internal deferral, or a sentence that only explains what the marker means ("Items marked [TBD] ..."): not a client decision
            continue
        m = OPEN_POINT.search(text)
        gkind = "pending-agreed"
        if m:
            before = text[:m.start()].rstrip(" ,;:-")
            what = re.split(r"[;.]\s+", before)[-1].strip().rstrip(" [(") or text          # never quote a half bracket: the marker was inside it
            if what.lower().strip(" \"") in asked_text.lower():          # a question already asks about this very subject
                continue
            question = f'What is decided for "{_short(what, 90)}"? The document leaves it "{m.group(0).lower()}".'
        else:
            m = PENDING_POINT.search(text)
            if not m:
                continue
            sent = _sentence_around(text, m.start())
            gkind = "pending-blocked" if re.match(r"blocked", m.group(0), re.I) else "pending-followup" if re.search(r"back|revert|follow up", m.group(0), re.I) else "pending-signoff"
            want = _stems(sent)
            if any(len(want & _stems(re.split(r"\(|“|\"", line.lstrip("“\" "), 1)[0])) >= 2 for line in asked_text.splitlines() if line.strip()):
                continue                                                # a question's own subject (the words before its quotation) is this very decision
            question = f'{e["source"]}{_where(e)} leaves this undecided ("{_short(m.group(0).strip().lower(), 50)}"): "{_short(sent, 140)}". What has been decided, and by whom?'
        out.append({"kind": "client-clarification", "questionType": "missing-decision", "question": question,
                    "source": _location(e), "askWho": "Product Owner / business analyst", "status": "open", "about": {"id": e["id"], "source": e["source"], "ref": e.get("ref") or {}}, "decisionId": e.get("bizId") or "",
                    "relatedIds": [e["bizId"]] if e.get("bizId") else [], "whyNeeded": "The document itself marks this point as still to be decided, so it cannot be built or tested yet.",
                    "options": [], "freeText": True, "answer": None, "gapKind": gkind})
    return out


def uncaptured_terms(inventory, ui_recs):
    """Names the requirements use (a quoted name, or the name in "Rename X to ...") that appear nowhere in the captured screens: the screen, dropdown or form holding them was not opened.
    -> list of terms (empty when no screens were captured: there is then nothing to compare with)."""
    if not ui_recs:
        return []
    seen_text = " ".join(" ".join(str(v) for v in [r.get("text"), r.get("title")] + list((r.get("fields") or {}).values())) for r in ui_recs).lower()
    seen_text = re.sub(r"[^a-z0-9]+", " ", seen_text)
    terms = []
    for e in inventory:
        if e.get("origin") == "ui mockup to be built" or e.get("category") not in ("Functional Requirement", "Business Rule", "Non-Functional Requirement"):
            continue
        found = re.findall(r"[\"" + chr(0x201c) + r"]([^\"" + chr(0x201d) + r"]{3,40})[\"" + chr(0x201d) + r"]", e["originalText"])
        found += re.findall(r"(?i:\brename)\s+(?:the\s+)?(?:existing\s+)?([A-Z][A-Za-z ]{2,40}?)\s+to\b", e["originalText"])
        for t in found:
            t = t.strip()
            if t and re.sub(r"[^a-z0-9]+", " ", t.lower()).strip() not in seen_text and t not in terms:
                terms.append(t)
    return terms


def conflicts(inventory):
    """Pairs of requirement-like statements from different sources that contradict each other on the same subject. -> list of {left, right, subject}. Needs at least two shared content words
    so the two statements are about the same thing."""
    cand = [e for e in inventory if e.get("category") in ("Functional Requirement", "Business Rule", "Non-Functional Requirement", "Acceptance Criterion") and e.get("origin") != "ui mockup to be built"
            and len(e["originalText"]) <= 1000]                      # a whole note held as one statement is never one side of a conflict
    stems = {e["id"]: _stems(e["originalText"]) for e in cand}
    best = {}
    for subject, side_a, side_b in CONTRASTS:
        for a in cand:
            if not side_a.search(a["originalText"]):
                continue
            for b in cand:
                if b["source"] == a["source"] or not side_b.search(b["originalText"]):
                    continue
                shared = stems[a["id"]] & stems[b["id"]]
                if len(shared) >= 2 and len(shared) > best.get((a["id"], subject), (0,))[0]:
                    best[(a["id"], subject)] = (len(shared), a, b, sorted(shared))
    out, groups = [], {}
    for (aid, subject), (_n, a, b, shared) in best.items():
        g = groups.get((b["id"], subject))
        if g is None:                                            # one entry per (opposing statement, subject): statements of one enhancement that say the same thing share it
            g = groups[(b["id"], subject)] = {"left": a, "right": b, "subject": subject, "shared": shared, "alsoLeft": []}
            out.append(g)
        else:
            g["alsoLeft"].append(a)
    return out


_PLAIN_ID = re.compile(r"^([A-Z][A-Z0-9]{0,7}(?:-[A-Z][A-Z0-9]{0,7})*)-(\d+)$")


def _gap_question(rec, question, why, kind, related):
    return {"kind": "client-clarification", "questionType": "missing-decision", "question": question, "source": _location(rec), "askWho": "Product Owner / business analyst", "status": "open",
            "about": {"id": rec["id"], "source": rec["source"], "ref": rec.get("ref") or {}}, "decisionId": str(rec.get("sourceId") or ""), "relatedIds": related, "whyNeeded": why,
            "options": [], "freeText": True, "answer": None, "gapKind": kind}


def id_questions(stmts, covered=()):
    """Deterministic checks on the ids a document defines for its own items, within one source: (1) a number missing inside a series (FR-33 followed by FR-37: were FR-34 to FR-36 removed,
    merged or left out?); (2) one id used for two different items (NT-02 twice, with different wording). Both are questions for the author: nothing is assumed about which is right. `stmts` are the
    statement records (each with `id`, `sourceId`, `source`, `ref`, `text`)."""
    out, by_src = [], {}
    for r in stmts:
        sid = str(r.get("sourceId") or "").upper()
        if sid and _PLAIN_ID.match(sid) and r["id"] not in covered and not str(r.get("type") or "").startswith("ui-"):
            by_src.setdefault(r["source"], []).append((sid, r))
    for source, items in by_src.items():
        first, series, texts = {}, {}, {}
        for sid, r in items:
            first.setdefault(sid, r)
            texts.setdefault(sid, []).append(" ".join(str(r.get("text") or r.get("title") or "").lower().split()))
            m = _PLAIN_ID.match(sid)
            series.setdefault(m.group(1), set()).add(int(m.group(2)))
        for sid, ts in texts.items():
            if len(ts) > 1 and len(set(ts)) > 1:
                rec = first[sid]
                out.append(_gap_question(rec, f'{sid} is used for {len(ts)} different items in {source}. Which item does {sid} identify, and what should the others be called?',
                                         "One id must identify one item, otherwise a story, a test or a trace to it cannot point at the right requirement.", "duplicate-id", [sid]))
        for prefix, nums in series.items():
            ordered = sorted(nums)
            if len(ordered) < 3:
                continue
            for lo, hi in zip(ordered, ordered[1:]):
                if 1 < hi - lo <= 10:
                    a, b = f"{prefix}-{lo:02d}", f"{prefix}-{hi:02d}"
                    gone = f"{prefix}-{lo + 1:02d}" + (f" to {prefix}-{hi - 1:02d}" if hi - lo > 2 else "")
                    rec = next((r for sid, r in items if sid in (a, f"{prefix}-{lo}")), items[0][1])
                    out.append(_gap_question(rec, f"{gone} {'is' if hi - lo == 2 else 'are'} missing between {a} and {b} in {source}. Were they removed, merged into another item, or left out by mistake?",
                                             "A gap in a document's own numbering can mean a requirement was lost; the supplied sources do not say.", "id-gap", [a, b]))
    return out
