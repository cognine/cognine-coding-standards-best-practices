"""Crisp questions for the run report.

A question in the report asks ONE thing, in plain words, so a person can answer it without reading the background (the Context column carries the background). Rules (ISTQB-style
requirement review: unambiguous, specific, answerable, one decision per question):
  * one decision per question, in at most two short sentences, ending with a question mark;
  * the subject is named once (the screen, control, rule or story), never as a pasted paragraph;
  * source ids, "(Source: ...)" tails and the long quotation of a related rule go to the Context, never into the question;
  * nothing is invented: every word comes from the original question or from the structured fields next to it.
`crisp(q, text, story_title)` -> (question, extra_context). `extra_context` is whatever was moved out of the question, so no information is lost."""
import re

MAX_LEN = 190


def _clean(s):
    return re.sub(r"\s+", " ", str(s or "").replace("—", "-")).strip()


def _sentences(t):
    return [x.strip() for x in re.split(r"(?<=[.?!])\s+(?=[A-Z\"'(])", _clean(t)) if x.strip()]


def _ask(t):
    t = _clean(t).rstrip(" .;:")
    return t if t.endswith("?") else t + "?"


def _lower_first(a):
    """Lower-case the first letter of a phrase that starts a sentence-case word ("Eligibility governance"), but never a proper name ("Client Reviewer") or an acronym."""
    words = a.split()
    return a[:1].lower() + a[1:] if words and words[0].istitle() and sum(w[:1].isupper() for w in words) == 1 else a


def _join_and(items):
    items = [x for x in items if x]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _strip_prefix(t):
    t = re.sub(r"^(?:Clarification\s+)?[A-Z]{1,3}-\d+\s*(?:\[[^\]]*\])?\s*:\s*", "", _clean(t))
    return re.sub(r"\s*\(Source:[^)]*\)\s*$", "", t).strip()


def _first_quoted(t):
    m = re.match(r'^[\"“]([^\"”]{2,90})[\"”]', _clean(t))
    return m.group(1) if m else ""


def _ui(q, ui, text):
    cat = str(ui.get("category") or "").lower()
    screens = [str(s) for s in (ui.get("screens") or [])]
    where = screens[0] if len(screens) == 1 else (f"{screens[0]} and {len(screens) - 1} other screen{'s' if len(screens) > 2 else ''}" if len(screens) > 1 else "")      # a long list of screens is the context's job
    labels = re.findall(r'"([^"]{2,60})"', str(ui.get("known") or ""))
    lab = _join_and(['"' + x + '"' for x in labels[:3]])
    shown = re.findall(r"'([^']{2,60})'", str(ui.get("known") or ""))
    if cat in ("notifications", "indicators") and shown:                      # the panel itself lists its entries: ask only about what it does not show
        names = _join_and([chr(34) + x + chr(34) for x in shown[:5]])
        return f"Beyond the entries the panel shows ({names}), which other events raise a notification?"
    if q.get("narrowed"):                                                  # the document already covers part of it: ask only for the remainder
        rules = " ".join(str(r.get("text", "")) for r in (q.get("relatedRules") or []) if isinstance(r, dict)).lower()
        if cat == "status":
            rest = [x for x in labels if x.lower() not in rules]
            if rest:
                names = _join_and([chr(34) + x + chr(34) for x in rest[:5]])
                return f"The document defines the review statuses. What do {names} mean on {where or 'the screens'}, and which are only dashboard groupings?"
        if cat in ("notifications", "indicators"):
            return f"Beyond the events the document lists, which other events raise {lab or 'these indicators'}, who sees an entry and when does it count as read?"
        if cat == "filters":
            return f"What should the default values be for the filters on {where or 'the screen'}?"
    if cat == "controls" and labels:
        return f"What does {lab} do on {where or 'the screen'}?"
    if cat == "filters":
        return f"What should the default values be for the filters on {where or 'the screen'}?"
    if cat == "status":
        return f"What does each status label mean on {where or 'the screens'}?"
    if cat in ("navigation", "screens", "screen relationships"):
        return f"What should open when a user selects a row or entry on {where or 'the screen'}?"
    if cat in ("validation", "error handling", "errors"):
        return f"Which validation rules apply to the input on {where or 'the screens'}?"
    if cat in ("notifications", "indicators") or "indicator" in text.lower():
        return f"Which events raise {lab or 'these indicators'}, and must the user act on them?"
    if cat in ("roles", "role", "permissions"):
        who = ((", ".join('"' + x + '"' for x in labels[:3]) + " and the other roles") if len(labels) > 3 else _join_and(['"' + x + '"' for x in labels])) if labels else "each role"
        return f"What may {who} see or do on {where or 'the screen'}?"
    return ""


def crisp(q, text, story_title=""):
    """-> (short question, text moved to the context)."""
    q = q if isinstance(q, dict) else {}
    orig = _strip_prefix(text)
    if not orig:
        return "", ""
    qtype = str(q.get("questionType") or "")
    aspect = _clean(q.get("aspect"))
    ui = q.get("uiGap") if isinstance(q.get("uiGap"), dict) else {}
    # 1. a rule that answers only part of a decision
    if qtype == "partially-resolved" and ui:
        s = _ui(q, ui, orig)                                   # a screen element: ask about the element (its role, control, filter ...), not a pasted list of what the rule leaves out
        if s:
            return s, ""
    if qtype == "partially-resolved" or re.search(r"is still an open decision|is only partly answered|still to be confirmed", orig):
        subject = _first_quoted(orig)
        if not aspect:
            m_ = re.search(r"Not covered by it:\s*(.+?)\.\s", orig + " ")
            aspect = _clean(m_.group(1)) if m_ else ""
        if aspect and subject:
            return _ask(f'What has the business decided about {_lower_first(aspect)} for "{subject}"'), ""
        if aspect:
            return _ask(f"What has the business decided about {_lower_first(aspect)}"), ""
        m = re.search(r"([^.?]*\?)\s*$", orig)
        if m and subject:
            return _ask(f"{subject}: {m.group(1).strip().rstrip('?')}"), ""
    m = re.search(r'leaves this undecided \([\"“][^\"”]*[\"”]\):\s*[\"“](.+?)[\"”]\.?\.?\s*(?:What has been decided[^?]*\?)?\s*$', orig, re.S)
    if m:                                                              # a statement the document itself marks as pending: ask for the decision, quote the statement once
        quote = _clean(m.group(1))
        quote = quote if len(quote) <= 140 else quote[:140].rsplit(" ", 1)[0].rstrip(",;: ") + " ..."
        return _ask(f'What is the business decision on "{quote}"'), ""
    m = re.match(r'^The document proposes\s+[\"“](.+?)[\"”]\s*(?:\(([^)]*)\))?\s*for approval\.', orig)
    if m:
        return _ask(f'Do you approve "{m.group(1)}" as written, or what should change'), ""
    # 2. screens and controls
    if ui:
        s = _ui(q, ui, orig)
        if s:
            return s, ""
    # 3. a story that is incomplete
    m = re.match(r"Story\s+(\S+?)\s+is incomplete\.\s*Please supply:\s*(.+?)\.?$", orig)
    if m:
        what = _join_and([x.strip() for x in m.group(2).split(",") if x.strip()])
        return _ask(f"What {'is' if ',' not in m.group(2) else 'are'} the {what} for " + (f'"{story_title}"' if story_title else m.group(1))), ""
    m = re.match(r"Who is the user role and what is the business benefit of this goal:\s*(.+?)\?\s*What must be true for it to be accepted\??$", orig)
    if m:
        goal = m.group(1).strip()
        short = goal if len(goal) <= 60 else goal[:60].rsplit(" ", 1)[0].rstrip(",;: ") + "..."
        return _ask(f'For "{short}": who is the user role, what is the benefit and what are the acceptance criteria'), (f"Full goal: {goal}." if short != goal else "")
    # 4. a question the diagram asks itself
    m = re.match(r'^The diagram itself asks\s+[\"“](.+?)[\"”]\s*(?:\(page [^)]*\))?\.?\s*What is the answer\?$', orig)
    if m:
        return _ask(m.group(1)), ""
    # 5. any other question: keep the actual ask, move the background out
    sents = _sentences(orig)
    asks = [i for i, x in enumerate(sents) if x.endswith("?")]
    if not asks:
        return _ask(orig if len(orig) <= MAX_LEN else sents[0]), "" if len(orig) <= MAX_LEN else " ".join(sents[1:])
    first_ask = asks[0] if len(sents[asks[0]]) <= MAX_LEN or len(asks) == 1 and len(sents[asks[0]]) <= 2 * MAX_LEN else asks[-1]
    lead = sents[first_ask - 1] if first_ask > 0 and len(sents[first_ask]) < 40 else ""           # "What is the answer?" needs its subject
    pick = ([lead] if lead else []) + [sents[first_ask]]
    short = " ".join(pick)
    rest = [x for i, x in enumerate(sents) if x not in pick]
    if len(short) > MAX_LEN and len(pick) == 1:
        short = sents[first_ask]
    extra = " ".join(rest) if short != orig and len(sents) > len(pick) else ""
    if len(short) > 2 * MAX_LEN and ":" in short and short.split(":", 1)[0].count('"') == 0 and len(short.split(":", 1)[0]) < 120:
        head, tail = short.split(":", 1)                                       # "14 data flows state no protocol: "a", "b", ... How are they secured?": keep the claim and the ask, the list goes to the context
        m = re.search(r"([^.?]*\?)\s*$", tail)
        if m:
            extra = (head + ":" + tail[: m.start()] + " " + extra).strip()
            short = head.strip() + ". " + m.group(1).strip()
    if len(short) > 2 * MAX_LEN:                                              # an over-long ask: keep its tail (the actual question) and move the head to the context
        cut = short[-2 * MAX_LEN:]
        cut = cut[cut.find(" ") + 1:] if " " in cut else cut
        extra = (short[: len(short) - len(cut)].strip() + " " + extra).strip()
        short = cut
    return short, extra


def prompt(text):
    """A question the workflow asked the person (Conversation sheet): the same crisp rule, without the source ids and the pasted background."""
    return crisp({}, text)[0] or _clean(text)


def _bullet(t):
    t = _clean(t).strip(" .;")
    return ("- " + t[:1].upper() + t[1:]) if t else ""


def details(q):
    """The decisions a question bundles, as a short list (one line each), taken from the screen-gap facts the engine recorded for it. Nothing is invented: an item is a piece of
    the question's own "not stated" text. Empty when the question carries no such facts."""
    ui = (q or {}).get("uiGap") if isinstance((q or {}).get("uiGap"), dict) else {}
    unknown = _clean(ui.get("unknown"))
    if not unknown:
        return ""
    items = []
    starters = r"(?:who|what|whether|which|how|when|under|the)\b"
    for part in re.split(r";\s*", unknown):
        masked = re.sub(r"\(([^)]*)\)", lambda m: "(" + m.group(1).replace(",", "\x00") + ")", part)          # a comma inside brackets is not a split point
        for piece in re.split(r",\s+(?:and\s+)?(?=" + starters + r")|\s+and\s+(?=" + starters.replace("|the", "") + r")", masked):
            b = _bullet(piece.replace("\x00", ","))
            if b and b not in items:
                items.append(b)
    return "\n".join(["To decide:"] + items) if len(items) >= 2 else ""


def approval_items(texts, limit=8):
    """What a proposal covers, as a short list: the first sentence of each item the document proposes (cut at 160 characters). Items that only announce the proposal are left out."""
    out = []
    for t in texts:
        first = _sentences(t)[:1]
        line = _clean(first[0] if first else "").rstrip(" .")
        if not line or re.search(r"for approval|approval required|proposed (?:product )?copy", line, re.I):
            continue
        line = line if len(line) <= 160 else line[:157].rsplit(" ", 1)[0].rstrip(",;: ") + "..."
        b = _bullet(line)
        if b and b not in out:
            out.append(b)
    return "\n".join(["To approve:"] + out[:limit]) if len(out) >= 2 else ""
