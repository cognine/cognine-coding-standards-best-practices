"""Requirements Discovery: what the documents put out of scope (and why), and the questions that follow from scope and from the document contradicting itself.

Everything here is read from the supplied wording; nothing is added.
  * `out_of_scope`            - every item the documents place outside the release: the "Out of scope / external ownership" cells of a scope table, dependencies owned by another application,
                                and requirement statements that say "out of scope", "later phase", "external to" ... Each item carries the document's own reason (its wording) and where it is.
  * `scope_questions`         - a screen or a button, tab or viewpoint label the application shows whose subject the documents put out of scope or in a later phase.
                                requirements say is not available yet or not used.
  * `inconsistent_statements` - one statement that removes a value and keeps it ("remove None ... including None") while another says it is removed.
  * `narrow_ui_questions`     - a question about a screen element is narrowed to what the document does NOT already say: the rules that do cover it are attached, so the report never claims
                                "no source defines this" when one does.
"""
import re
from collections import Counter

from .classify import INTERNAL, BOUNDARY  # noqa: F401  (INTERNAL is kept so the internal-deferral rule has one home)

REQ_CATS = ("Functional Requirement", "Business Rule", "Non-Functional Requirement")
OOS_RX = re.compile(r"\bout of scope\b|\bsubsequent phases?\b|\blater phases?\b|\bnot in scope\b|\bin (?:the )?initial release\b|\bseparate change request\b|\bexternal to\b|\bowned by existing\b", re.I)
_STOP = set("the a an and or of to is be for in on by with that this are can must only user users not may will shall from as at it its their there should have has been into also each every any all new existing".split())


def _clean(t):
    return " ".join(str(t or "").split())


def _short(t, n=140):
    t = _clean(t)
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;: ") + "..."


def _stems(t):
    return {w.rstrip("s")[:6] for w in re.findall(r"[a-z]{3,}", str(t).lower()) if w not in _STOP}


def _where(e):
    ref = e.get("ref") or {}
    loc = ref.get("section") or (f"line {ref['line']}" if ref.get("line") else "") or (f"row {ref['row']}" if ref.get("row") else "")
    return f"{e['source']}, {loc}" if loc else e["source"]


def _sentence_with(text, pos):
    """The sentence of `text` that contains position `pos`."""
    start = 0
    for m in re.finditer(r"(?<=[.;])\s+", text):
        if m.end() > pos:
            return text[start:m.start()].strip()
        start = m.end()
    return text[start:].strip()


def out_of_scope(inventory):
    """-> list of {id, item, reason, source, location, sourceIds, kind}. The reason is the document's own wording; a scope-table item also names the rule that explains why, when one exists."""
    stmts = [e for e in inventory if e.get("origin") != "ui mockup to be built"]
    explainers = [e for e in stmts if e.get("category") in REQ_CATS + ("Dependency",) and OOS_RX.search(e["originalText"])]
    out, seen = [], set()

    def add(kind, item, reason, e):
        key = _clean(item).lower()
        if not item or key in seen:
            return
        seen.add(key)
        out.append({"id": f"OS-{len(out) + 1:02d}", "item": _clean(item), "reason": _clean(reason), "source": e["source"], "location": _where(e), "sourceIds": [e.get("bizId") or e["id"]], "kind": kind})

    for e in stmts:
        t, cat = e["originalText"], e.get("category")
        if cat == "Scope / Exclusion":
            m = re.search(r"out of scope(?: / external ownership)?\s*:\s*(.+)$", t, re.I | re.S)
            if not m:
                mm = OOS_RX.search(t) or BOUNDARY.search(t)          # a plain statement that puts something outside the release
                if mm:
                    sent = _sentence_with(t, mm.start())
                    add("stated in a requirement", _short(sent, 140), f'The document states: "{_short(sent, 240)}"', e)
                continue
            item = _clean(m.group(1))
            why = [f'The document lists it under "Out of scope / external ownership" in {e.get("ref", {}).get("section") or "its scope table"}.']
            want = _stems(item)
            best = max(((len(want & _stems(x["originalText"])), x) for x in explainers if x is not e), key=lambda p: p[0], default=(0, None))
            if best[0] >= 2:
                why.append(f'It is also stated in {best[1].get("bizId") or best[1]["id"]}: "{_short(best[1]["originalText"], 200)}"')
            add("scope table", item, " ".join(why), e)
        elif cat == "Dependency":
            add("owned elsewhere", _short(_sentence_with(t, 0), 170), f'The document says another application owns it: "{_short(t, 240)}"', e)
        elif cat in REQ_CATS and OOS_RX.search(t):
            m = OOS_RX.search(t)
            sent = _sentence_with(t, m.start())
            add("stated in a requirement", _short(sent, 140), f'The document states: "{_short(sent, 240)}"', e)
    return out


def _screens(ui_recs):
    names = {}
    for r in ui_recs:
        s = str(((r.get("ref") or {}).get("screen")) or (r.get("fields") or {}).get("screen") or "").strip()
        if s:
            names[s.lower()] = s
    return list(names.values())


def _labels(ui_recs):
    return {_clean(r.get("text") or r.get("title")).lower() for r in ui_recs}


def _q(question, why, e_list, rel=None, kind=""):
    e = e_list[0]
    ids = [x.get("bizId") for x in e_list if x.get("bizId")]
    return {"kind": "client-clarification", "questionType": "missing-decision", "question": question, "source": _where(e), "askWho": "Product Owner / business analyst", "status": "open",
            "about": {"id": e["id"], "source": e["source"], "ref": e.get("ref") or {}}, "decisionId": ids[0] if ids else "", "relatedIds": ids, "whyNeeded": why, "options": [], "freeText": True, "answer": None, **({"gapKind": kind} if kind else {})}


def _label_candidates(ui_recs):
    """Every screen name and every button, tab or menu label the application shows: (label, kind)."""
    out, seen = [], set()
    shape = lambda r: re.sub(r"[\d#]+", "", _clean(r.get("text") or r.get("title")).lower()).strip()
    repeated = {k for k, n in Counter(shape(r) for r in ui_recs).items() if n >= 3}      # a control repeated for every row (an item action) is not a feature of the release
    for r in ui_recs:
        scr = str(((r.get("ref") or {}).get("screen")) or "").strip()
        if scr and (scr.lower(), "screen") not in seen:
            seen.add((scr.lower(), "screen"))
            out.append((re.sub(r"\s*(?:\(.*?\))?\s*$", "", re.sub(r"\s+(?:screen|page)\s*$", "", scr, flags=re.I)).strip(), "screen"))
        role = str((r.get("fields") or {}).get("role") or "").lower()
        lab = _clean(r.get("text") or r.get("title"))
        if role in ("button", "tab", "menuitem", "link") and lab and not re.search(r"\d", lab) and shape(r) not in repeated and (lab.lower(), "control") not in seen:
            seen.add((lab.lower(), "control"))
            out.append((lab, "control"))
    return out


def scope_questions(inventory, scope_items, ui_recs, asked_text="", limit=6):
    """Questions that follow from scope: a screen or a button, tab or viewpoint label the application shows whose subject the documents put out of
    scope or in a later phase. The wording is the application's own label and the document's own item; no label or phrase is built in."""
    by_id = {e.get("bizId") or e["id"]: e for e in inventory}
    out, seen = [], set()
    for label, kind in _label_candidates(ui_recs):
        words = _stems(label) - _GENERIC
        if not words:
            continue
        need = max(1, -(-len(words) // 2)) if kind == "screen" else len(words)      # a screen name may match in part; a button or viewpoint label must match in full (a shared common word is not a match)
        hit = next((s for s in scope_items if len(words & (_stems(s["item"]) - _GENERIC)) >= need), None)
        if hit is None or (label.lower(), hit["id"]) in seen or f'is the {label.lower()}' in asked_text.lower():
            continue
        e = by_id.get(hit["sourceIds"][0])
        if e is None:
            continue
        seen.add((label.lower(), hit["id"]))
        shown = f"{label} screen" if kind == "screen" else f'"{label}"'
        out.append(_q(f'Is {shown} part of this release? The application shows it, but the document puts "{_short(hit["item"], 100)}" out of scope or in a later phase.',
                      f"Questions and tests about {shown} depend on whether it is in the release.", [e], kind="scope-screen" if kind == "screen" else "viewpoint"))
        if len(out) >= limit:
            break
    return _merge_screens(out)


def _merge_screens(qs):
    """Several questions of the same decision ("Is X screen part of this release?" for each of three screens) become ONE question that lists the screens. Viewpoint questions stay as they are."""
    screens = [q for q in qs if q.get("gapKind") == "scope-screen"]
    if len(screens) < 2:
        return qs
    names = [re.match(r"Is (.+?) part of this release\?", q["question"]).group(1) for q in screens if re.match(r"Is (.+?) part of this release\?", q["question"])]
    if len(names) != len(screens):
        return qs
    first = screens[0]
    merged = dict(first)
    merged["question"] = "Which of these screens are part of this release: " + ", ".join(names) + "? The application shows them, but the document puts related items out of scope or in a later phase."
    merged["relatedIds"] = list(dict.fromkeys(i for q in screens for i in q.get("relatedIds") or []))
    merged["whyNeeded"] = "Questions and tests about these screens depend on whether each is in the release."
    return [merged] + [q for q in qs if q.get("gapKind") != "scope-screen"]


def inconsistent_statements(inventory, ui_recs=()):
    """A statement that both removes and keeps a value ("remove None ... including None"), with any other statement of the same source that says the value is removed.
    -> list of {question, why, entries (the statements involved)}."""
    out = []
    for e in inventory:
        if e.get("category") not in REQ_CATS or e.get("origin") == "ui mockup to be built":
            continue
        m = re.search(r"\bremove\s+(\w+)\b.*?\bincluding\s+\1\b", e["originalText"], re.I | re.S)
        if not m:
            continue
        term = m.group(1)
        others = [x for x in inventory if x is not e and x["source"] == e["source"] and x.get("category") in REQ_CATS
                  and re.search(r"\b" + re.escape(term) + r"\b[^.]{0,60}\b(?:removed|absent)\b|\b(?:removed|absent)\b[^.]{0,40}\b" + re.escape(term) + r"\b", x["originalText"], re.I)]
        extra = f' {others[0].get("bizId") or others[0]["id"]} says: "{_short(others[0]["originalText"], 110)}".' if others else ""
        for r in ui_recs:                                                # what the application itself shows for this value is evidence too
            f = r.get("fields") or {}
            if any(str(o).strip().lower() == term.lower() for o in (f.get("options") or [])):
                scr = str((r.get("ref") or {}).get("screen") or "").strip()
                extra += f' The application also shows "{term}" in the list "{_short(r.get("text") or r.get("title"), 40)}"' + (f" on {scr}" if scr else "") + "."
                break
        sent = _sentence_with(e["originalText"], m.start())
        out.append({"entries": [e] + others[:1], "term": term,
                    "question": f'Is "{term}" removed from the list or kept? One statement says "{_short(sent, 120)}", which both removes and keeps it.{extra}',
                    "why": f'The document contradicts itself on "{term}", so the list, its validation and its tests cannot be written.'})
    return out


_TOPIC = {"filters": re.compile(r"\bfilters?\b", re.I), "status": None, "notifications": re.compile(r"\bnotif\w*", re.I)}


def narrow_ui_questions(client_qs, inventory):
    """Attach to a screen-element question the document rules that already cover part of it (and mark it `narrowed`), so the question asks only for the remainder."""
    docs = [e for e in inventory if e.get("category") in REQ_CATS and e.get("origin") != "ui mockup to be built" and not str(e["source"]).lower().startswith("ui-evidence")]
    for q in client_qs:
        ui = q.get("uiGap")
        if not isinstance(ui, dict) or q.get("relatedRules"):
            continue
        cat = str(ui.get("category") or "").lower()
        if cat not in _TOPIC:
            continue
        if cat == "status":
            labels = [x.lower() for x in re.findall(r'"([^"]{2,40})"', str(ui.get("known") or ""))]
            scored = sorted(((sum(1 for lb in set(labels) if lb in e["originalText"].lower()), e) for e in docs), key=lambda p: -p[0])
            hits = [e for n, e in scored if n >= 2][:2]
        else:
            hits = [e for e in docs if _TOPIC[cat].search(e["originalText"])][:2]
        if not hits:
            continue
        q["relatedRules"] = [{"id": e.get("bizId") or e["id"], "text": e["originalText"]} for e in hits]
        q["narrowed"] = True
        q["relatedIds"] = list(dict.fromkeys(list(q.get("relatedIds") or []) + [r["id"] for r in q["relatedRules"]]))
        q["whyNeeded"] = "The document already states part of this (see the related rule); only the remainder is open."
    return client_qs


_GENERIC = {"projec", "review", "client", "work", "item", "docume", "releas", "phase", "scope", "extern", "intern", "applic", "requir", "owned", "tool", "state"}
SCOPE_OPTIONS = ["Stays out of scope", "Bring into this release", "Needs a separate request"]


def scope_confirmation_questions(inventory, scope_items):
    """One question per group of out-of-scope items asking whether any should be treated as a requirement. Items of one document are grouped when they share a distinctive word or one cites
    the other; items of different documents are never grouped. The list in each question is the documents' own wording."""
    n = len(scope_items)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    stems = [_stems(it["item"]) - _GENERIC for it in scope_items]
    for i in range(n):
        for j in range(i + 1, n):
            a, b = scope_items[i], scope_items[j]
            if a["source"] != b["source"]:
                continue
            cites = any(sid and sid in b["reason"] for sid in a["sourceIds"]) or any(sid and sid in a["reason"] for sid in b["sourceIds"])
            if stems[i] & stems[j] or cites:
                parent[find(j)] = find(i)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(scope_items[i])
    by_id = {e.get("bizId") or e["id"]: e for e in inventory}
    out = []
    for g in groups.values():
        e = by_id.get(g[0]["sourceIds"][0])
        if e is None:
            continue
        lines = chr(10).join("- " + (lambda z: z if z.endswith("...") else z.rstrip("."))(_short(x["item"], 170)) + " (" + ", ".join(x["sourceIds"]) + ")" for x in g)
        ids = [s for x in g for s in x["sourceIds"]]
        q = _q(f"The document puts the following out of scope or with another owner. Should any of it be treated as a requirement for this release, or does it stay out?{chr(10)}{lines}",
               "Scope decides what is built and tested. Nothing outside the stated scope is planned or tested unless the business brings it in.", [e])
        q.update(questionType="scope-confirmation", gapKind="scope-confirmation", options=list(SCOPE_OPTIONS), relatedIds=list(dict.fromkeys(ids)), category="Business purpose and scope")
        out.append(q)
    return out
