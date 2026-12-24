"""Architecture-diagram analysis for browser evidence (a diagram read page by page, e.g. a Visio file in a viewer).

A diagram is NOT a user interface: its components are architecture elements, its labelled lines are data flows, its numbered notes are processing steps.
This module reads the records the browser evidence produced (components, the visible text of each page, the interactions that were performed) and returns what the
diagram actually says, every item with the page it came from:

  components, dataFlows, steps, rules, dataStructures      - STATED on the diagram (original wording kept)
  candidateRequirements                                    - INFERRED: a behaviour the diagram describes, offered as a candidate; never stated as a requirement, never approved
  questions                                                - what the diagram leaves open or contradicts (a literal "?" on the diagram, "not yet created", two different schedules,
                                                             a step number used twice, a cut-off item, flows with no protocol)
  viewerNavigation                                         - tab clicks in the viewer: evidence of how the file was read, not application behaviour

Nothing is invented: wording is copied from the evidence, and an endpoint of a flow is never guessed (the text of a canvas does not say where an arrow points)."""
import re

PROTOCOLS = r"HTTPS?|SFTP|FTPS?|SSL|TLS|SMTP|AMQP|JDBC|ODBC|REST|SOAP|TCP|UDP|LDAP|SSH|MQ"
PROTO_RX = re.compile(r"\b(" + PROTOCOLS + r")\b", re.I)                      # "https" and "HTTPS" are the same protocol
SCHEDULE_RX = re.compile(r"\bevery\s+(?:(\d+)\s*)?(min(?:ute)?s?|hours?|hrs?|days?|weeks?)\b", re.I)
UNBUILT_RX = re.compile(r"\b(not yet (?:created|built|implemented|available)|to be (?:created|built|decided)|TBD|TBC|not implemented)\b", re.I)
RETRY_RX = re.compile(r"\b(\d+)\s+(?:retries|retry|failed attempts?|attempts?)\b|\bretries\b|\bretr(?:y|ies|ied)\b[^.;]{0,40}\b\d+\s+times?\b", re.I)
CONDITION_RX = re.compile(r"\b(only if|if\b.+\bthen\b|otherwise|when .+ occurs?)\b", re.I)
NAMING_RX = re.compile(r"\b(naming convention|file ?name (?:is|format|contains)|separated by)\b", re.I)
PATH_RX = re.compile(r"(?<![\w:])/[\w.\-]+(?:/[\w.\-]+){2,}")
STEP_DASH_RX = re.compile(r"(?:(?<=[.;:]\s)|(?<=^)|(?<=:))(\d+(?:\.\d+)?)\s*[-–]\s+(?=[A-Za-z(])")     # a marker starts a sentence: "... failed. 2 - Next", never "After 3 - x"
STEP_PLAIN_RX = re.compile(r"(?:(?<=[.;:]\s)|(?<=^)|(?<=:\s))(\d+(?:\.\d+)?)\s+(?=[A-Z][a-z])")
STRUCT_RX = re.compile(r"([A-Z][A-Za-z0-9 ,()/]{2,60}?)\s+make(?:s)? up\s+(?:a\s+)?(single\s+[A-Za-z ]+|[A-Za-z ]+)", re.I)
CARD_RX = re.compile(r"\b\d+\s+[A-Z][a-z]+\s+can have\s+[^.]+", re.I)
QUESTION_RX = re.compile(r"\b((?:Is|Are|Was|Were|Does|Do|Did|Has|Have|Had|What|Which|When|Where|Who|Whom|Why|How|Should|Can|Could|Would|Will|Must|May|Shall)\b[^.;?]{3,160}\?)")
LIST_MARK_RX = re.compile(r"(?:^|(?<=\s))([A-Z])\)(?=\s|$|\.)")


def _cut_marker(text):
    """The letter of a list item ('A) ... B) ... C)') that is cut off or empty, else None: nothing (or '(text cut off)') follows the marker before the sentence ends, and a marker of the
    previous letter appears earlier, so 'runs on host (Node A)' is not mistaken for a cut-off list item."""
    marks = list(LIST_MARK_RX.finditer(text))
    for i, mk in enumerate(marks):
        letter = mk.group(1)
        if letter == "A" or chr(ord(letter) - 1) not in {m.group(1) for m in marks[:i]}:
            continue
        content = re.split(r"\.(?:\s|$)", text[mk.end():], 1)[0].strip(" ;")
        if not content or content.lower() == "(text cut off)":
            return letter
    return None


def _flat(text):
    """Page text with every line break turned into a sentence boundary, so numbered lines stay separate steps ("1 Experience layer calls API", "2 Gateway routes message")."""
    t = re.sub(r"[ \t]*[\r\n\u2028\u2029]+[ \t]*", "\n", str(text or "")).strip()
    return re.sub(r"\s+", " ", re.sub(r"(?<=[^.;:\n])\n", ". ", t).replace("\n", " ")).strip()


def _c(s):
    """Shape text from a diagram file carries line breaks and padding: one line, single spaces."""
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _norm(s):
    """The identity of a name: case-folded with single spaces, keeping every letter, digit and symbol of any script (so the names of three different Chinese components, or C++ and C#, stay different)."""
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


def is_diagram_source(recs, source):
    """True when the elements recorded for this evidence source are components (a diagram), not controls of a screen."""
    if any(r["source"] == source and r["type"] in ("component", "connection") for r in recs):
        return True                                                        # a diagram FILE (.vsdx, .drawio ...): its shapes and connections are records of their own
    els = [r for r in recs if r["type"] == "ui-element" and r["source"] == source]
    if len(els) < 3:
        return False
    roles = sum(1 for r in els if str((r.get("fields") or {}).get("role") or "").lower() in ("component", "shape", "connector", "connection"))
    return roles / len(els) >= 0.8


def diagram_sources(recs):
    return sorted({r["source"] for r in recs if (r["type"].startswith("ui-") or r["type"] in ("component", "connection")) and is_diagram_source(recs, r["source"])})


def is_diagram_record(r, sources):
    """A record that belongs to a diagram source and is read as diagram content (never as UI controls or requirement statements)."""
    return r["source"] in sources and (r["type"].startswith("ui-") or r["type"] in ("component", "connection"))


def _page(r):
    ref = r.get("ref") or {}
    return str(ref.get("screen") or ref.get("page") or "").strip()


NOTE_LEN = 48                                                              # a shape whose text is longer than a label is a note on the diagram, read as text


def _sentences(text):
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[a-z0-9)\"'])\.\s+(?=[A-Z0-9])", text)
    return [p.strip().rstrip(".") for p in parts if p.strip()]


def _steps(text):
    """Numbered notes of a page: '1 - Powershell script ...' (dash form) and 'Description of steps: 1 Experience ... 1.1 ...' (plain form)."""
    text = _flat(text)                                                     # idempotent: a caller may pass raw page text with line breaks
    m = re.search(r"(?i)(?:description of )?steps?\s*:\s*(.+)$", text)
    body, rx = (m.group(1), STEP_PLAIN_RX) if m and not STEP_DASH_RX.search(m.group(1)) else (text, STEP_DASH_RX)
    marks = list(rx.finditer(body))
    out = []
    for i, mk in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        chunk = body[mk.end():end].strip(" ;.")
        chunk = re.split(r"(?<=[a-z)])\.\s+[A-Z][a-z]+(?:\s+[A-Za-z]+){0,3}:\s", chunk)[0].strip(" ;.")      # a following labelled note ("Wildcard: ...") is not part of the step
        if chunk and len(chunk) >= 2:                              # "Run" or "FTP" is a step
            out.append((mk.group(1), chunk[:400]))
    return out


def _chains(text):
    """'A -> B -> C' written on the diagram's page: every hop is a flow WITH its stated endpoints."""
    out = []
    for s in re.split(r"(?<=[a-z)])\.\s+(?=[A-Z0-9])|;\s*", text):
        if "->" not in s:
            continue
        s = re.sub(r"(?i)^\s*flows?\s*:\s*", "", s)
        parts = [p.strip(" .") for p in s.split("->")]
        for a, b in zip(parts, parts[1:]):
            if a and b:
                out.append({"label": "", "protocol": "", "detail": "", "from": a, "to": b})
    return out


def _flows(text):
    m = re.search(r"(?i)labelled flows?[^:]{0,40}:\s*(.+?)(?:\.\s+[A-Z]|\.\s*$|$)", text)
    if not m:
        return _chains(text)
    out = _chains(text)
    for item in re.split(r";\s*", m.group(1)):
        item = item.strip(" .")
        if not item:
            continue
        pm = re.search(r"\(([^)]*)\)\s*$", item)
        label = item[:pm.start()].strip() if pm else item
        protos = [x.upper() for x in PROTO_RX.findall(pm.group(1))] if pm else []
        extra = [x.strip() for x in (pm.group(1).split(",") if pm else []) if x.strip() and not PROTO_RX.fullmatch(x.strip())]
        if label and len(label) >= 2:                              # "DB" and "MQ (AMQP)" are flows
            out.append({"label": label, "protocol": ", ".join(protos), "detail": ", ".join(extra)})
    return out


def _schedule(s):
    m = SCHEDULE_RX.search(s)
    if not m:
        return None
    unit = m.group(2).lower()
    n = int(m.group(1) or 1)
    mins = n * (1 if unit.startswith("min") else 60 if unit.startswith(("hour", "hr")) else 1440 if unit.startswith("day") else 10080)
    return "every hour" if mins == 60 else f"every {mins // 60} hours" if mins % 60 == 0 and mins < 1440 else f"every {mins} minutes"


def analyse(recs):
    """recs: the records of ALL inputs. Returns None when no input is a diagram."""
    srcs = diagram_sources(recs)
    if not srcs:
        return None
    mine = [r for r in recs if is_diagram_record(r, srcs)]
    file_flows = []
    notes = {}
    converted = []
    for r in mine:                                                         # diagram FILE: short shape text = component, long shape text = a note (steps, rules), connections = flows WITH their stated ends
        if r["type"] == "component":
            text_ = _c(r["text"])
            if not text_:
                continue
            if len(text_) > NOTE_LEN or STEP_DASH_RX.match(text_) or SCHEDULE_RX.search(text_) or UNBUILT_RX.search(text_):
                notes.setdefault((_page(r), r["source"]), []).append(text_)
            else:
                converted.append({**r, "type": "ui-element", "text": text_})
        elif r["type"] == "connection":
            f = r.get("fields") or {}
            if f.get("source") and f.get("target"):
                file_flows.append({"label": _c(f.get("label")), "protocol": "", "detail": "", "from": _c(f["source"]), "to": _c(f["target"]), "page": _page(r), "source": r["source"]})
        else:
            converted.append(r)
    for (page, src), parts in notes.items():
        converted.append({"id": "N-" + page, "uid": "N-" + page, "type": "ui-pagetext", "title": page, "text": page + ". " + ". ".join(p.rstrip(".") for p in parts), "fields": {}, "ref": {"screen": page}, "source": src})
    mine = converted
    pages = []
    for r in mine:
        if r["type"] == "ui-pagetext" and _page(r) not in [p["name"] for p in pages]:
            pages.append({"name": _page(r), "source": r["source"]})
    for r in mine:
        if _page(r) and _page(r) not in [p["name"] for p in pages] and r["type"] in ("ui-element", "ui-screen"):
            pages.append({"name": _page(r), "source": r["source"]})
    comps = {}
    for r in mine:
        if r["type"] == "ui-element":
            key = _norm(r["text"])
            c = comps.setdefault(key, {"name": r["text"].strip(), "pages": [], "source": r["source"]})
            if _page(r) not in c["pages"]:
                c["pages"].append(_page(r))
    segment_names = set()                                                  # members of "A, B, C make up a Header": data segments, not architecture components
    for r in mine:
        if r["type"] == "ui-pagetext":
            for m in STRUCT_RX.finditer(r["text"]):
                segment_names |= {_norm(x) for x in re.split(r",\s*", m.group(1)) if x.strip()}
    components = [{"id": f"AC-{i:03d}", "name": c["name"], "pages": c["pages"], "source": c["source"], "basis": "Stated on the diagram",
                   "kind": "data segment" if _norm(c["name"]) in segment_names else "component"} for i, c in enumerate(comps.values(), 1)]
    flows, steps, rules, structs, questions, texts = {}, [], [], [], [], []
    unclassified = []
    for f in file_flows:
        k = _norm(f["label"]) + "|" + _norm(f["from"]) + "|" + _norm(f["to"])
        d = flows.setdefault(k, {**f, "pages": []})
        if f["page"] and f["page"] not in d["pages"]:
            d["pages"].append(f["page"])
    for r in [x for x in mine if x["type"] == "ui-pagetext"]:
        page, t = _page(r), _flat(r["text"])                       # one line per sentence: numbered lines stay separate steps
        texts.append((page, t, r["source"]))
        for f in _flows(t):
            k = _norm(f["label"]) or _norm(f.get("from", "") + " to " + f.get("to", ""))
            d = flows.setdefault(k, {**f, "pages": [], "source": r["source"]})
            if page not in d["pages"]:
                d["pages"].append(page)
        for n, s in _steps(t):
            steps.append({"page": page, "number": n, "text": s, "source": r["source"]})
        sentences = _sentences(t)
        for si, s in enumerate(sentences):
            low = s.lower()
            if low.startswith(("labelled flows", "components:", "groups:", "flow:", "numbered steps")) or STEP_DASH_RX.match(s) or STEP_PLAIN_RX.match(s) or "->" in s:
                continue                                                  # lists, steps (reported as steps) and flow chains (reported as flows) are not rules
            kinds = [k for k, rx in (("retry", RETRY_RX), ("schedule", SCHEDULE_RX), ("condition", CONDITION_RX), ("naming", NAMING_RX), ("location", PATH_RX)) if rx.search(s)]
            if kinds:
                rules.append({"page": page, "kinds": kinds, "text": s[:500], "source": r["source"]})
            elif si > 0 and not STRUCT_RX.search(s) and not CARD_RX.search(s) and not re.match(r"(?i)(?:steps?|description of steps)\s*:", s):
                unclassified.append({"page": page, "text": s[:500], "source": r["source"]})     # kept for review: not a step, rule, flow or structure (the first sentence is the page title)
        for m in STRUCT_RX.finditer(t):
            structs.append({"page": page, "text": f"{m.group(1).strip()} make up {m.group(2).strip()}", "source": r["source"]})
        for m in CARD_RX.finditer(t):
            structs.append({"page": page, "text": m.group(0).strip(), "source": r["source"]})
    # de-duplicate stated items that repeat across pages (the same diagram is often shown with a different part highlighted)
    seen_s, uniq_steps = set(), []
    for s in steps:
        k = (_norm(s["text"]), s["number"])
        if k not in seen_s:
            seen_s.add(k)
            uniq_steps.append(s)
    seen_r, uniq_rules = set(), []
    for s in rules:
        k = _norm(s["text"])
        if k not in seen_r:
            seen_r.add(k)
            uniq_rules.append(s)
    seen_t, uniq_structs = set(), []
    for s in structs:
        if _norm(s["text"]) not in seen_t:
            seen_t.add(_norm(s["text"]))
            uniq_structs.append(s)
    data_flows = [{"id": f"DF-{i:03d}", "label": f["label"] or f"{f.get('from')} -> {f.get('to')}", "protocol": f["protocol"], "detail": f["detail"], "pages": f["pages"], "source": f["source"],
                   "basis": "Stated on the diagram",
                   "endpoints": f"{f['from']} -> {f['to']}" if f.get("from") else "not stated: the text of a canvas does not say where a line starts or ends"} for i, f in enumerate(flows.values(), 1)]
    steps_out = [{"id": f"PS-{i:03d}", **s, "basis": "Stated on the diagram"} for i, s in enumerate(uniq_steps, 1)]
    rules_out = [{"id": f"AR-{i:03d}", **s, "basis": "Stated on the diagram"} for i, s in enumerate(uniq_rules, 1)]
    structs_out = [{"id": f"DS-{i:03d}", **s, "basis": "Stated on the diagram"} for i, s in enumerate(uniq_structs, 1)]
    cands = []
    step_text = " ".join(_norm(s["text"]) for s in steps_out)
    for it in steps_out + [x for x in rules_out if _norm(x["text"]) not in step_text]:            # a rule already inside a step is one candidate, not two
        cands.append({"id": f"CR-{len(cands) + 1:03d}", "text": it["text"], "from": it["id"], "page": it["page"], "source": it["source"],
                      "basis": "Inferred candidate requirement: the diagram describes this behaviour; it is not stated as a requirement and has not been approved"})

    def ask(kind, text, why, pages, extra=None):
        questions.append({"kind": kind, "question": text, "whyNeeded": why, "pages": sorted(set(pages)), "relatedIds": (extra or [])})

    # 1. questions written on the diagram itself: any question word, apostrophes allowed; the same question on several pages is asked once with every page named
    own = {}
    for page, t, src in texts:
        for m in QUESTION_RX.finditer(t):
            q = m.group(1).strip()
            own.setdefault(_norm(q), {"q": q, "pages": []})["pages"].append(page)
    for v in own.values():
        pg = sorted(set(v["pages"]), key=v["pages"].index)
        ask("diagram-question", f'The diagram itself asks "{v["q"]}" (page{"s" if len(pg) > 1 else ""} ' + ", ".join(f'"{x}"' for x in pg) + "). What is the answer?", "The diagram leaves its own question unanswered.", pg)
    # 2. things the diagram says do not exist yet
    for it in steps_out + rules_out:
        if UNBUILT_RX.search(it["text"]):
            clause = re.sub(r"\s*\[[^\]]*\]", "", it["text"])[:200]
            ask("not-built", f'Page "{it["page"]}" says: "{clause}". Who will create it, by when, and what must happen until it exists?', "A step depends on something the diagram says is not yet built.", [it["page"]], [it["id"]])
    # 3. two different schedules for what looks like one job
    sched = {}
    for it in steps_out + rules_out:
        sc = _schedule(it["text"])
        if sc:
            sched.setdefault(sc, []).append(it)
    if len(sched) > 1:
        detail = "; ".join(f'"{k}" (page "{v[0]["page"]}")' for k, v in sched.items())
        ask("schedule-conflict", f"The diagram states different schedules: {detail}. Which one is correct?", "Two schedules cannot both be right for the same job; the test and the design depend on it.",
            [p["page"] for v in sched.values() for p in v], [p["id"] for v in sched.values() for p in v])
    # 4. a step number used for different steps on one page
    byp = {}
    for s in steps_out:
        byp.setdefault((s["page"], s["number"]), []).append(s)
    for (page, n), items in byp.items():
        if len(items) > 1 and "." not in n:
            ask("step-order", f'On page "{page}" the step number {n} is used for {len(items)} different steps. What is their order?', "The order of processing is ambiguous.", [page], [i["id"] for i in items])
    # 5. cut-off or empty list items
    for page, t, src in texts:
        letter = _cut_marker(t)
        if letter:
            ask("incomplete-item", f'Page "{page}" has a list item that is cut off or empty ("{letter})"). What does it say?', "An item of the diagram could not be read in full.", [page])
    # 6. flows with no protocol
    noproto = [f for f in data_flows if not f["protocol"]]
    if noproto:
        ask("flow-protocol", f"{len(noproto)} data flow(s) state no protocol or security: " + ", ".join(f'"{f["label"]}"' for f in noproto[:8]) + (" ..." if len(noproto) > 8 else "") + ". How are they transported and secured?",
            "A flow without a stated protocol cannot be tested or secured against a requirement.", [p for f in noproto for p in f["pages"]], [f["id"] for f in noproto])
    inter = [{"page": _page(r), "text": r["text"], "basis": "Performed in the diagram viewer: page navigation, not application behaviour", "source": r["source"]} for r in mine if r["type"] == "ui-interaction"]
    nav_all = [r["text"] for r in mine if r["type"] == "ui-navigation"]
    nav_entries = sorted(set(nav_all))
    seen_u, uniq_unc = set(), []
    for u in unclassified:                                              # the same note on several pages is one item (pages kept by the first occurrence)
        if _norm(u["text"]) not in seen_u:
            seen_u.add(_norm(u["text"]))
            uniq_unc.append({"id": f"DT-{len(uniq_unc) + 1:03d}", **u, "basis": "Stated on the diagram; not classified as a step, rule, flow or data structure: needs review"})
    n_el = sum(1 for r in mine if r["type"] == "ui-element")
    recon = {"evidenceRecords": {"componentMentions": n_el, "pageTexts": sum(1 for r in mine if r["type"] == "ui-pagetext"), "navigationEntries": len(nav_all), "viewerInteractions": len(inter),
                                 "screens": sum(1 for r in mine if r["type"] == "ui-screen")},
             "components": {"mentions": n_el, "unique": len(components), "mergedRepeats": n_el - len(components), "kept": "every page a component appears on is kept"},
             "navigation": {"entries": len(nav_all), "unique": len(nav_entries), "mergedRepeats": len(nav_all) - len(nav_entries), "reason": "the page index repeated on every page is viewer navigation, kept once; it is not a requirement"},
             "diagramText": {"steps": len(steps_out), "rules": len(rules_out), "dataStructures": len(structs_out), "flows": len(data_flows), "unclassified": len(uniq_unc),
                             "note": "nothing is dropped: text that fits no category is kept as unclassified for review"},
             "excluded": [{"what": "repeated page index", "count": len(nav_all) - len(nav_entries), "reason": "same entries on every page"}] if len(nav_all) > len(nav_entries) else []}
    limits = ["The plugin has no OCR or image interpretation: this diagram's components and text were transcribed from screenshots (by the person or the assistant), so reading errors are possible.",
              "Lines and arrows are not interpreted: a flow has stated endpoints only where the text writes a chain (A -> B); otherwise its direction is not known.",
              "For exact components and connections supply the diagram file (.vsdx, .drawio, SVG) and run qa_core.py architecture on it."]
    return {"sources": srcs, "pages": pages, "components": components, "dataFlows": data_flows, "steps": steps_out, "rules": rules_out, "dataStructures": structs_out,
            "unclassifiedText": uniq_unc, "candidateRequirements": cands, "questions": questions, "viewerNavigation": {"pageIndex": nav_entries, "interactions": inter},
            "reconciliation": recon, "limitations": limits,
            "summary": {"pages": len(pages), "components": len(components), "dataFlows": len(data_flows), "processingSteps": len(steps_out), "rules": len(rules_out),
                        "dataStructures": len(structs_out), "unclassifiedText": len(uniq_unc), "candidateRequirements": len(cands), "questions": len(questions), "viewerInteractions": len(inter)},
            "reading": "Stated items are copied from the diagram with their page. Candidate requirements are inferred and unapproved. Flow endpoints are not stated by a canvas and are not guessed."}
