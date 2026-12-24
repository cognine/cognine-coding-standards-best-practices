"""Differences and conflicts between the UI sources given to one run (a running app and a mockup, two mockups, two captures of one app).

Nothing here is decided: every row only states what each source shows and asks the person which is right. Two kinds:
  Conflict    both sources show the same thing and disagree (the options of a filter, a default value, a mandatory mark, the columns of a table). Requirements that rest on it cannot be settled
              until it is answered, so a conflict is `blocking`.
  Difference  one source shows something the other does not (a screen, a control, a column, a status), or marks as new what the other already has. It needs a yes or no ("is it required?"), it
              is not `blocking`.
Screens are matched by name (qualifiers like "Mockup" are ignored); data that only differs because it is sample data (the list of sprints, clients, people) is not compared.
Generic: no screen, label or word of any product is built in.
"""
import re

QUALIFIERS = {"mockup", "prototype", "design", "wireframe", "app", "application", "current", "next", "iteration", "screen", "page", "dialog", "panel", "view", "the"}
PLACEHOLDER = re.compile(r"(?i)^\s*(all\b.*|any\b.*|select\b.*|choose\b.*|none|—+|-+|\.+|)\s*$")
FILTER_TYPES = {"combobox", "select", "listbox"}
SEARCH = re.compile(r"(?i)\b(search|find)\b")
PAGER = re.compile(r"(?i)\b(page size|page number|first page|last page|next page|previous page|rows per page|items per page)\b")
ACTION_TYPES = {"button", "link", "tab", "menuitem"}


def _alnum(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def _stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _tokens(text, drop=()):
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", re.sub(r"\(.*?\)", " ", str(text or "").lower())) if w not in drop and len(w) > 1}


def _similar(a, b, threshold=0.5):
    ta, tb = _tokens(a, QUALIFIERS), _tokens(b, QUALIFIERS)
    if not ta or not tb:
        return False
    inter = len(ta & tb)
    return inter / len(ta | tb) >= threshold or (inter == min(len(ta), len(tb)) and min(len(ta), len(tb)) >= 1 and inter / max(len(ta), len(tb)) >= 0.5)


def _score(x, y):
    """How alike two screen names are: 1 for the same words (qualifiers like Mockup ignored), 0.6 for mostly the same words, 0 for different screens."""
    if _tokens(x, QUALIFIERS) == _tokens(y, QUALIFIERS):
        return 1.0
    return 0.6 if _similar(x, y, 0.6) else 0.0


def _klass(c):
    t = str(c.get("type") or "").lower()
    return "filter" if t in FILTER_TYPES else "table" if t == "table" else "action" if t in ACTION_TYPES else "input" if t in ("textbox", "textarea", "spinbutton", "checkbox", "radio", "switch", "searchbox") else "other"


def _opts(c):
    return [o for o in (c.get("options") or []) if not PLACEHOLDER.match(str(o))]


def _list(items, n=8):
    items = [str(x) for x in items]
    return ", ".join(items[:n]) + (f" and {len(items) - n} more" if len(items) > n else "")


def _known(v):
    return str(v or "").strip() not in ("", "Not specified in the supplied sources.") and not PLACEHOLDER.match(str(v))


def compare(screens, controls, requirements=()):
    """-> list of rows {id, kind, area, what, a, b, question, blocking, requirementIds}. [] when fewer than two UI sources are present."""
    sources = []
    for s in screens:
        key = s.get("source")
        if key and key not in [x[0] for x in sources]:
            sources.append((key, s.get("sourceLabel") or key))
    if len(sources) < 2:
        return []
    label_of = dict(sources)
    by_src = {k: [s for s in screens if s.get("source") == k] for k, _ in sources}
    ctl = {}
    for c in controls:
        ctl.setdefault(c.get("screenId"), []).append(c)
    req_of = {}
    for r in requirements:
        if r.get("controlId"):
            req_of.setdefault(r["controlId"], []).append(r["id"])
    rows = []

    def add(kind, area, what, a, b, question, ctrls=()):
        ids = sorted({i for c in ctrls for i in req_of.get(c.get("id"), [])})
        rows.append({"id": f"SD-{len(rows) + 1:02d}", "kind": kind, "area": area, "what": what, "a": a, "b": b, "question": question, "blocking": kind == "Conflict", "requirementIds": ids})

    def anywhere(src, label, klass):                                   # the same control on ANY screen of that source
        return next((c for s in by_src[src] for c in ctl.get(s["id"], []) if _klass(c) == klass and (_alnum(c["label"]) == _alnum(label) or _similar(c["label"], label, 0.67))), None)

    for ai in range(len(sources)):
        for bi in range(ai + 1, len(sources)):
            (sa, la), (sb, lb) = sources[ai], sources[bi]
            pairs, used = [], set()
            for a in by_src[sa]:
                cands = [(_score(a["baseName"], b["baseName"]), b) for b in by_src[sb] if b["id"] not in used]
                best = max(cands, key=lambda x: x[0], default=(0, None))
                if best[0] > 0:
                    pairs.append((a, best[1]))
                    used.add(best[1]["id"])
            matched_a = {a["id"] for a, _ in pairs}
            only_a = [a for a in by_src[sa] if a["id"] not in matched_a and ctl.get(a["id"])]
            only_b = [b for b in by_src[sb] if b["id"] not in used and ctl.get(b["id"])]
            for who, other, lst, ls, lo, sk in (("A", "B", only_a, la, lb, sa), ("B", "A", only_b, lb, la, sb)):
                if lst:
                    names = [s["baseName"] for s in lst]
                    add("Difference", "Screens", f"Screens only in {ls}", {"source": ls, "says": "shows " + _list(names)}, {"source": lo, "says": "has no screen of that name"},
                        f"{_list(names)} appear(s) only in {ls}. Is each a screen the product needs, or is it the same as a screen of {lo} under another name (which one)?",
                        [c for s in lst for c in ctl.get(s["id"], [])])
            for a, b in pairs:
                area = a["baseName"]
                ca = [c for c in ctl.get(a["id"], []) if not PAGER.search(str(c.get("label") or ""))]          # pagination is layout, not a business control
                cb = [c for c in ctl.get(b["id"], []) if not PAGER.search(str(c.get("label") or ""))]
                if not ca or not cb:                                   # a screen nothing was read on (or an empty state) cannot be compared: what was not read is not a difference
                    continue
                for klass, noun in (("filter", "filters or dropdowns"), ("input", "input fields"), ("action", "actions"), ("table", "tables")):
                    xa, xb = [c for c in ca if _klass(c) == klass], [c for c in cb if _klass(c) == klass]
                    if klass == "table" and len(xa) == 1 and len(xb) == 1:
                        pair = [(xa[0], xb[0])]
                        left_a, left_b = [], []
                    else:
                        pair, left_a, left_b = [], list(xa), list(xb)
                        for c in list(xa):
                            m = next((d for d in left_b if _alnum(d["label"]) == _alnum(c["label"]) or (klass == "input" and SEARCH.search(c["label"]) and SEARCH.search(d["label"]))), None) or next((d for d in left_b if klass == "filter" and _opts(c) and set(map(_alnum, _opts(c))) & set(map(_alnum, _opts(d)))), None)
                            if m:
                                pair.append((c, m))
                                left_a.remove(c)
                                left_b.remove(m)
                    for c, d in pair:                                  # the same control in both: do they agree?
                        if klass == "filter":
                            oa, ob = {_alnum(o): o for o in _opts(c)}, {_alnum(o): o for o in _opts(d)}
                            if oa and ob and set(oa) & set(ob) and set(oa) != set(ob):          # no common option = sample data (sprints, clients), not a rule
                                ea, eb = [oa[k] for k in oa if k not in ob], [ob[k] for k in ob if k not in oa]
                                add("Conflict", area, f'Options of "{c["label"]}" differ', {"source": la, "says": "lists " + _list([oa[k] for k in oa]) + (f" (also: {_list(ea)})" if ea and eb else "")},
                                    {"source": lb, "says": "lists " + _list([ob[k] for k in ob])},
                                    f'The "{c["label"]}" list on {area} differs: {_list(ea) or "nothing"} only in {la}; {_list(eb) or "nothing"} only in {lb}. Which list is correct?', [c, d])
                            if _known(c.get("default")) and _known(d.get("default")) and _alnum(c["default"]) != _alnum(d["default"]) and set(oa) & set(ob):
                                add("Conflict", area, f'Default of "{c["label"]}" differs', {"source": la, "says": f'starts as "{c["default"]}"'}, {"source": lb, "says": f'starts as "{d["default"]}"'},
                                    f'"{c["label"]}" on {area} starts as "{c["default"]}" in {la} and "{d["default"]}" in {lb}. Which is the rule?', [c, d])
                        if klass == "table":
                            ta = {_alnum(x): x.strip() for x in str(c.get("detail") or "").split(",") if x.strip()}
                            tb = {_alnum(x): x.strip() for x in str(d.get("detail") or "").split(",") if x.strip()}
                            only_ta = [ta[k] for k in ta if k not in tb and not any(_similar(ta[k], v, 0.5) for v in tb.values())]
                            only_tb = [tb[k] for k in tb if k not in ta and not any(_similar(tb[k], v, 0.5) for v in ta.values())]
                            if ta and tb and (only_ta or only_tb):
                                add("Conflict", area, "Table columns differ", {"source": la, "says": "columns " + _list(ta.values())}, {"source": lb, "says": "columns " + _list(tb.values())},
                                    f"The table on {area} has different columns: {_list(only_ta) or 'none'} only in {la}; {_list(only_tb) or 'none'} only in {lb}. Which columns are required?", [c, d])
                        if bool(_known(c.get("mandatory")) and c.get("mandatory") != "Not specified in the supplied sources.") != bool(_known(d.get("mandatory")) and d.get("mandatory") != "Not specified in the supplied sources.") and klass in ("filter", "input"):
                            m_a = _known(c.get("mandatory"))
                            add("Conflict", area, f'Mandatory mark of "{c["label"]}" differs', {"source": la, "says": "marked mandatory" if m_a else "not marked mandatory"},
                                {"source": lb, "says": "not marked mandatory" if m_a else "marked mandatory"}, f'Is "{c["label"]}" on {area} mandatory? {la} and {lb} disagree.', [c, d])
                    for side, left, src_o, lbl_this, lbl_other in (("A", left_a, sb, la, lb), ("B", left_b, sa, lb, la)):
                        gone = []
                        for c in left:
                            m = anywhere(src_o, c["label"], klass)
                            if m is None:
                                gone.append(c)
                        if gone:
                            labels = [c["label"] for c in gone]
                            add("Difference", area, f"{noun.capitalize()} only in {lbl_this}", {"source": lbl_this, "says": "has " + _list(labels)},
                                {"source": lbl_other, "says": f"does not show {'it' if len(labels) == 1 else 'them'} on {area}"},
                                f'{_list(labels)} on {area} appear(s) only in {lbl_this}. Is {"it" if len(labels) == 1 else "each"} required?', gone)
    # a control or column marked new in one source that the other source already has
    for ai in range(len(sources)):
        for bi in range(len(sources)):
            if ai == bi:
                continue
            (sn, ln), (so, lo) = sources[ai], sources[bi]
            flagged = []
            for s in by_src[sn]:
                for c in ctl.get(s["id"], []):
                    tags = [t for t in c.get("tags") or [] if re.search(r"(?i)\bnew\b|broader|extended|updated", str(t))]
                    if not tags:
                        continue
                    [(t, anywhere(so, t.split(":")[0].strip(), _klass(c))) for t in (tags if _klass(c) == "table" else [None])]
                    if _klass(c) == "table":
                        for t in tags:
                            col = t.split(":")[0].strip()
                            if any(_similar(col, x, 0.5) for o in by_src[so] for d in ctl.get(o["id"], []) if _klass(d) == "table" for x in str(d.get("detail") or "").split(",")):
                                flagged.append((f'column "{col}"', t, s["baseName"], c))
                    elif anywhere(so, c["label"], _klass(c)):
                        flagged.append((f'"{c["label"]}"', ", ".join(tags), s["baseName"], c))
            for what, tag, area, c in flagged:
                add("Difference", area, f"{what} is marked as new in {ln} but {lo} already has it", {"source": ln, "says": f"marks {what} as {tag.split(':')[-1].strip()}"}, {"source": lo, "says": f"already shows {what}"},
                    f"{ln} marks {what} on {area} as new, but {lo} already has it. Is it new work, or already built?", [c])
    # statuses named in one source only
    phrases = {}
    for s in screens:
        for c in ctl.get(s["id"], []):
            for o in list(c.get("options") or []) + [c.get("label"), c.get("detail")]:
                t = _alnum(o)
                if t in STATUS_WORDS:
                    phrases.setdefault(t, set()).add(s.get("source"))
    solo = {}
    for t, srcs in phrases.items():
        if len(srcs) == 1:
            solo.setdefault(next(iter(srcs)), []).append(t)
    for src, ts in solo.items():
        other = [lb for k, lb in sources if k != src]
        add("Difference", "Statuses", f"Statuses only in {label_of[src]}", {"source": label_of[src], "says": "shows " + _list([x.upper() for x in ts])}, {"source": other[0] if other else "", "says": "does not show them as options or labels"},
            f"{_list([x.upper() for x in ts])} appear(s) only in {label_of[src]}. Is each a status the product needs?")
    return rows


STATUS_WORDS = {"not started", "in progress", "completed", "pending", "approved", "rejected", "draft", "submitted", "closed", "cancelled", "canceled", "failed", "blocked", "overdue", "on hold",
                "changes requested", "re review ready", "in review", "under review", "resolved", "expired", "paused", "declined", "reopened", "archived", "pending initiation", "not required"}


def summary(rows):
    c = sum(1 for r in rows if r["kind"] == "Conflict")
    return {"count": len(rows), "conflicts": c, "differences": len(rows) - c, "blocking": c}
