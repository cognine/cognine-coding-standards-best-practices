"""Readable, skill-specific worksheets for the run report.

One builder per skill. Each reads the skill's own JSON output (or the Playwright zip) and returns (headers, rows, widths, opts) with ONE meaningful result per row,
business wording, and the requirement / story / test IDs and source references kept. Raw extraction ids, JSON paths, screenshot paths and processing logs are never
written. A builder returns None when the output has no shape it understands: the caller then falls back to the generic table, never to an empty sheet.

Nothing is invented: every cell is a recorded value, or a plain-language rewording of one. Findings that the report layer leaves out (for example a missing
acceptance criterion where the document keeps its criteria in dedicated sections) stay in the skill's JSON output; they are never deleted from it.
"""
import json
import os
import re
import zipfile

from . import casesteps, storytrace
from .records import REQ_ID

# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
_CODE_RX = re.compile(r"^\s*(" + REQ_ID.pattern + r")(?=\W|$)", re.I)
_SECNUM_RX = re.compile(r"^\s*(\d+)\.\s")
_WS = re.compile(r"\s+")


def _clean(s):
    return _WS.sub(" ", str(s or "").replace("�", "-").replace("—", "-")).strip()


def _section(ref):
    return _clean((ref or {}).get("section") or (ref or {}).get("screen") or (ref or {}).get("sheet") or "") if isinstance(ref, dict) else ""


def _module_name(section):
    """'FR-01  Work-item discovery' -> 'Work-item discovery'; '7. Data, validation and integration' -> 'Data, validation and integration'."""
    s = _clean(section)
    s = re.sub(r"^" + REQ_ID.pattern + r"\s*[-:]?\s*", "", s, flags=re.I)
    s = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", s)                   # "7.6 Add Comment" and "7. Data" both lose their numbering
    return s or _clean(section)


def _biz_id(entry_id, section, text=""):
    """The business ID the reader knows: US-17-02, FR-01, NT-03 ... from the id or the section heading; a numbered section becomes 'Sec 7'."""
    for cand in (entry_id, section, text):
        m = _CODE_RX.match(str(cand or ""))
        if m:
            return m.group(1).upper()
    m = _SECNUM_RX.match(str(section or ""))
    if m:
        return f"Sec {m.group(1)}"
    return ""


_LABEL_LIST = re.compile(r"^([A-Z][^:;|]{2,70}):\s+(.+)$")
_LETTERED = re.compile(r"\s*(?:\(([a-z]|[ivx]{1,4}|\d{1,2})\)|\b([a-z])\))\s+")


def _items_of(body):
    """The items of a list written inline: 'a; b; c', '(a) x (b) y' or 'a) x b) y'. [] when the text is not a list."""
    if len(_LETTERED.findall(body)) >= 2:
        parts = [x.strip(" ;,.") for x in _LETTERED.split(body) if x and x.strip(" ;,.") and not re.fullmatch(r"[a-z]|[ivx]{1,4}|\d{1,2}", x.strip())]
        return [x for x in parts if x]
    if "; " in body:
        return [x.strip(" ;.") for x in body.split("; ") if x.strip(" ;.")]
    return []


def bullets(text):
    """A requirement or story written as one run-on line becomes a short heading and one bullet per item ('A: x; y | B: z' -> 'A:' / '- x' / '- y' / 'B:' / '- z'). Text that is not a list is only cleaned.
    No word is changed or dropped: only the separators become line breaks."""
    t = _clean(text)
    if not t:
        return ""
    t = re.sub(r"^(?:User story|Story|Requirement)\s*[:\-]\s+", "", t, flags=re.I)
    segs = [x.strip() for x in t.split(" | ")] if " | " in t else [t]
    out = []
    for seg in segs:
        m = _LABEL_LIST.match(seg)
        items = _items_of(m.group(2)) if m else _items_of(seg)
        if m and len(items) >= 2:
            out.append(m.group(1).strip() + ":")
            out += ["\u2022 " + x for x in items]
        elif len(items) >= 3 and not m:
            out += ["\u2022 " + x for x in items]
        else:
            out.append(seg)
    return "\n".join(out)


def _short(s, n=110):
    s = _clean(s)
    return s if len(s) <= n else s[: n - 3].rstrip() + "..."


def _load(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            d = json.load(h)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# Requirements Discovery:  Requirement ID | Screen/Module | Requirement | Type | Source
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
_TYPE_NAME = {"requirement": "Requirement", "user-story": "User story", "acceptance-criterion": "Acceptance criterion", "statement": "Supporting statement"}


def _ui_statements(path, source):
    """One statement per screen and capability group, from the browser evidence file. Labels are consolidated; no label, control or file path is a row of its own."""
    ev = _load(os.path.join(os.path.dirname(path), source))
    if not ev or not isinstance(ev.get("units"), list):
        return []
    app = _clean(ev.get("name") or "the application")
    screens = {}
    for u in ev["units"]:
        ref = u.get("ref") or {}
        screens.setdefault(ref.get("screen") or "Application", []).append(u)
    out = []
    for screen, units in screens.items():
        els = [u for u in units if u.get("kind") == "element"]
        role = lambda *r: [_clean(u.get("text")) for u in els if (u.get("data") or {}).get("role") in r and _clean(u.get("text"))]
        pairs = lambda *r: [((u.get("data") or {}).get("role"), _clean(u.get("text"))) for u in els if (u.get("data") or {}).get("role") in r and _clean(u.get("text"))]
        filters, figures, tables, toggles, buttons = role("combobox"), role("text"), role("table"), role("toggle"), role("button")
        filters = [re.sub(r"\s*\(.*?selected\)", "", f) for f in filters]
        [_clean(u.get("text")) for u in units if u.get("kind") == "navigation"]
        src = f"{app} application, {screen} screen"

        def add(text, typ="Screen capability", members=()):
            out.append((screen, text, typ, src, [(screen, r_, l_) for r_, l_ in members]))       # members: the observed controls this statement consolidates
        if figures:
            add(f"The {screen} screen shows these headline figures: " + ", ".join(dict.fromkeys(figures)) + ".", members=pairs("text"))
        if filters:
            add(f"The {screen} screen can be narrowed using these filters: " + ", ".join(dict.fromkeys(filters)) + ".", members=pairs("combobox"))
        if toggles:
            add(f"The {screen} screen lets the user switch viewpoint: " + "; ".join(dict.fromkeys(toggles)) + ".", members=pairs("toggle"))
        for t in dict.fromkeys(tables):
            add(f"The {screen} screen presents a table: {t}.", members=[("table", t)])
        extra = [b for b in buttons if b.lower() not in ("reset",)]
        if "Reset" in buttons or any(b.lower() == "reset" for b in buttons):
            add(f"The {screen} screen lets the user reset all filters.", members=[("button", b) for b in buttons if b.lower() == "reset"])
        for b in dict.fromkeys(extra):
            add(f"The {screen} screen has a control: {b}.", members=[("button", b)])
        for u in units:
            if u.get("kind") == "interaction":
                m = re.match(r"click sidebar item (.+?) -> (.+)$", _clean(u.get("text")), re.I)    # an observed behaviour: it consolidates no requirement record (no members)
                add((f"Choosing '{m.group(1)}' in the side menu opens: {m.group(2)}" if m else _clean(u.get("text")).replace("->", "-")).rstrip(".") + ".", "Observed behaviour")
    return out


_Q_KINDS = ("missing-information", "ambiguity", "unsupported-statement", "assumption", "contradiction")


def _src_ref(e):
    sec = _section(e.get("ref"))
    return f"{e.get('source', '')}" + (f", {sec}" if sec else "")


_UI_ITEM = re.compile(r"^(?P<screen>[^:]{1,60}): (?P<role>[A-Za-z]+) '(?P<label>[^']*)'")


def ui_consolidated(path, inventory):
    """The consolidated UI requirements of a discovery output, numbered UI-001 ... exactly as the Requirements Discovery sheet shows them, each with the ORIGINAL requirement ids
    (the inventory ids, ART-...-U5) it consolidates: [{id, screen, text, source, sourceIds, unmatched}]. `unmatched` lists observed members that no inventory record carries
    (reported, never guessed). A statement with no member (an observed behaviour) has no source requirement and says so."""
    inv = inventory if isinstance(inventory, list) else []
    ui_sources = sorted({e.get("source") or "" for e in inv if (isinstance(e.get("ref"), dict) and "jsonPath" in e["ref"]) or str(e.get("source") or "").lower().startswith("ui-evidence")})
    by_key = {}
    for e in inv:
        m = _UI_ITEM.match(str(e.get("originalText") or ""))
        if m:
            by_key.setdefault((m.group("screen").strip(), m.group("role").lower(), m.group("label").strip()), []).append(e.get("id"))
    out, n = [], 0
    for src in ui_sources:
        for screen, text, typ, source, members in _ui_statements(path, src):
            n += 1
            ids, unmatched = [], []
            for scr, role, label in members:
                found = by_key.get((scr, str(role).lower(), label))
                if found:
                    ids += [i for i in found if i not in ids]
                else:
                    unmatched.append(f"{role} '{label}'")
            out.append({"id": f"UI-{n:03d}", "screen": screen, "text": text, "type": typ, "source": source, "sourceIds": ids, "unmatched": unmatched})
    return out


_TYPE_OF = {"Functional Requirement": "Requirement", "Business Rule": "Business Rule", "Non-Functional Requirement": "Non-Functional Requirement", "Acceptance Criterion": "Acceptance Criterion",
            "User Story": "User Story", "Dependency": "Dependency", "Proposed Decision": "Proposed Decision (not approved)", "Unresolved Business Decision": "Open Decision"}
DISCOVERY_HEAD = ["Requirement ID", "Requirement Type", "Responsibility", "Feature", "Requirement / Story / Feature", "Actor", "Original wording", "Source", "Evidence", "Open questions"]
DISCOVERY_WIDTHS = [14, 22, 20, 28, 78, 18, 50, 36, 26, 14]


def discovery_single(data, out_of_scope=()):
    """THE Requirements Discovery sheet: one flat, filterable table that holds everything the skill found about the requirements, in the order a reader follows them: business context,
    then each feature followed by its requirements (stories, rules, acceptance criteria, dependencies), then what is out of scope. Requirement Type says what the row is (Feature,
    Requirement, Business Rule, User Story, Acceptance Criterion, Out of Scope ...); Responsibility says where it is built (UI / Frontend, Backend, Integration, Exception Handling,
    Data, Workflow, Security ...). Every cell is the model's own text, so the sheet agrees with the JSON."""
    from . import features as _f
    feats = data.get("features") or []
    inv = [e for e in data.get("inventory") or [] if isinstance(e, dict)]
    by_id = {e["id"]: e for e in inv}
    atoms_by_feature = {}
    for a in data.get("requirements") or []:
        atoms_by_feature.setdefault(a.get("featureId"), []).append(a)
    atom_entries = {a.get("entryId") for a in data.get("requirements") or []}
    others_by_feature = {}
    for e in inv:                                                           # statements that are not atomised: criteria, stories, dependencies, proposals, open decisions
        if e["id"] not in atom_entries and e.get("category") in _TYPE_OF:
            others_by_feature.setdefault(e.get("featureId"), []).append(e)
    rows = []

    def where(src):
        return f'{src.get("source", "")}, {src.get("where", "")}'.strip(", ")

    bc = data.get("businessContext") or {}
    for label, key in (("Purpose / summary", "summary"), ("Business problem", "problem"), ("Business outcome", "outcomes")):
        for n, it in enumerate(bc.get(key) or [], 1):
            rows.append([f"BC-{len(rows) + 1:02d}", "Business Context", "", "", f"{label}: {it['text']}", "", "", where(it["ref"]), "Explicit", ""])
    order = [f for f in feats if f.get("kind") != "general"] + [f for f in feats if f.get("kind") == "general"]
    for f in order:
        kids = len(atoms_by_feature.get(f["id"], [])) + len(others_by_feature.get(f["id"], []))
        rows.append([f["id"], "Feature", "", f["name"], f.get("purpose") or f'{f["name"]}: {kids} requirement item{"" if kids == 1 else "s"} below', ", ".join(f.get("actors") or []), "", "; ".join(f.get("sources") or []), "",
                     "; ".join(f.get("questionIds") or [])])
        shown_parent = set()
        for a in atoms_by_feature.get(f["id"], []):
            ent = by_id.get(a.get("entryId")) or {}
            typ = _TYPE_OF.get(ent.get("category"), "Requirement")
            layer = a["primaryClass"] if a["primaryClass"] != _f.UNCLASSIFIED else "Not classified"
            actor = a["actor"] if a["actor"] != NS else ""
            orig = "" if a["originalText"] == a["statement"] or a["originalText"].rstrip(".") == a["statement"].rstrip(".") else a["originalText"]
            if a.get("parentId"):                                            # a statement split into several: its original wording is shown once, on the first part
                orig = "" if a["parentId"] in shown_parent else a["originalText"]
                shown_parent.add(a["parentId"])
            rows.append([a["id"], typ, layer, f["name"], a["statement"], actor, orig, where(a["sources"][0]), f'{a["evidenceClass"]} / {a["verificationStatus"]}', "; ".join(a["relatedQuestionIds"])])
        for e in others_by_feature.get(f["id"], []):
            lay = _f.classify_responsibility(e)[0]
            rows.append([e.get("bizId") or e["id"], _TYPE_OF[e["category"]], "" if lay == _f.UNCLASSIFIED else lay, f["name"], _clean(e.get("originalText")), "", "",
                         where(_f._ref_of(e)), f'{e.get("evidenceClass") or "Explicit"} / {e.get("verificationStatus") or "Stated in the source"}', ""])
    known = {f["id"] for f in feats}
    for a in [x for k, v in atoms_by_feature.items() if k not in known for x in v]:          # an item no feature holds is still a row of the sheet, never dropped
        ent = by_id.get(a.get("entryId")) or {}
        rows.append([a["id"], _TYPE_OF.get(ent.get("category"), "Requirement"), a["primaryClass"] if a["primaryClass"] != _f.UNCLASSIFIED else "Not classified", "", a["statement"],
                     a["actor"] if a["actor"] != NS else "", "" if a["originalText"].rstrip(".") == a["statement"].rstrip(".") else a["originalText"], where(a["sources"][0]),
                     f'{a["evidenceClass"]} / {a["verificationStatus"]}', "; ".join(a["relatedQuestionIds"])])
    for e in [x for k, v in others_by_feature.items() if k not in known for x in v]:
        lay = _f.classify_responsibility(e)[0]
        rows.append([e.get("bizId") or e["id"], _TYPE_OF[e["category"]], "" if lay == _f.UNCLASSIFIED else lay, "", _clean(e.get("originalText")), "", "", where(_f._ref_of(e)),
                     f'{e.get("evidenceClass") or "Explicit"} / {e.get("verificationStatus") or "Stated in the source"}', ""])
    for it in out_of_scope or []:
        rows.append([it["id"], "Out of Scope", "", "", it["item"], "", it["reason"], it["location"] or it["source"], "Explicit / Stated in the source", ""])
    return (DISCOVERY_HEAD, rows, DISCOVERY_WIDTHS, {"filter": True})


def discovery(data, path):
    """What the reader sees: Requirement ID (R1, R2 ... one per distinct requirement) | Type | Requirement / Story (bullets for a list) | Source | Source ID(s) (the id the source document uses).
    Record kind, Basis and Parent Reference stay available to the counting rules (`_discovery_rows`) but are not columns."""
    if has_model(data):                                                      # the canonical model is present: ONE clear register of everything found
        from . import scopeqs
        from . import discovery_sheet
        return discovery_sheet.build(data, scopeqs.out_of_scope([e for e in data.get("inventory") or [] if isinstance(e, dict) and e.get("originalText")]))
    full = _discovery_rows(data, path)
    if full is None:
        return None
    heads, rows = full[0], full[1]
    if len(heads) < 8:                                                       # an old discovery file: the readable statement list as it was
        return full
    disp = display_ids(data, path)
    out = []
    for r in rows:
        rid, typ, kind, basis, text, _parent, src, srcids, ev_status = r
        is_q = kind == "Open question"
        shown = rid if is_q else disp.get(str(rid), rid)
        t = typ
        if kind == "Extracted statement" and "Proposed" in basis:
            t = f"{typ} (proposed, not approved)"
        elif kind == "Extracted statement" and "Unresolved" in basis:
            t = f"{typ} (unresolved)"
        orig = "" if is_q else str(rid)
        ids = [x.strip() for x in str(srcids or "").split(",") if x.strip() and not x.strip().startswith("(")]       # the original record ids stay: they are how a row is traced back to the extraction
        out.append([shown, t, bullets(text), src, "; ".join(dict.fromkeys(x for x in [orig] + ids if x and x != shown)), ev_status])
    return (["Requirement ID", "Type", "Requirement / Story", "Source", "Source ID(s)", "Evidence status"], out, [14, 30, 90, 46, 28, 22], {"filter": True})


def display_ids(data, path):
    """{original id -> R#} for the requirement rows of a discovery output: one R# per distinct requirement id, in the order the sheet lists them. Only what the reader sees changes: the ids
    the traceability record, the stories and the engine use are untouched, so no coverage figure can change."""
    index = data.get("referenceIndex") if isinstance(data.get("referenceIndex"), dict) else None
    out = dict(index) if index else {}                              # the canonical register of the Discovery output: every alias (source id, statement id, key, atom id) -> the ONE canonical id
    if not index:                                                   # an older output has no register: the id the document gave the statement, else the plugin's own id; never an invented number
        for e in data.get("inventory") or []:
            if isinstance(e, dict) and e.get("category") not in ("Technical Evidence / Metadata",):
                shown = e.get("bizId") or e.get("id")
                for k in (e.get("id"), e.get("uid"), e.get("bizId")):
                    if k:
                        out.setdefault(str(k), str(shown))
    inv = data.get("inventory") if isinstance(data.get("inventory"), list) else []
    try:                                                            # observed screen controls the reader sees as ONE consolidated requirement: that id stands for all of its source records
        for c in ui_consolidated(path, inv):
            out[str(c["id"])] = str(c["id"])
            for sid in c["sourceIds"]:
                out[str(sid)] = str(c["id"])
    except Exception:                                               # noqa: BLE001
        pass
    return out


def _discovery_rows(data, path):
    inv = data.get("inventory") if isinstance(data.get("inventory"), list) else []
    if inv and not any("category" in i for i in inv):
        return _discovery_legacy(data, path)
    rows, ui_sources = [], set()
    for e in inv:
        src = e.get("source") or ""
        if (isinstance(e.get("ref"), dict) and "jsonPath" in e["ref"]) or src.lower().startswith("ui-evidence"):
            ui_sources.add(src)
            continue
        if e.get("category") == "Technical Evidence / Metadata":
            continue
        basis = {"proposed": "Proposed in the document (not approved)", "confirmed": "Confirmed decision stated in the document",
                 "unresolved": "Unresolved decision in the document"}.get(e.get("decisionStatus"), "Stated in a supplied document")
        rows.append([e.get("bizId") or e.get("id"), "Item title" if e.get("isTitle") else e.get("category"), "Extracted statement", basis, _clean(e.get("originalText")), e.get("parentRef", ""), _src_ref(e), e.get("id")])    # the ORIGINAL record id is always shown
    # What the screens are: a candidate requirement ONLY because the person chose 'Requirements to build'; otherwise an observation. Never a confirmed requirement.
    as_req = bool(data.get("uiAsRequirements"))
    ui_type, ui_kind, ui_basis = (("UI requirement (candidate)", "Screen requirement", "Candidate: observed on a supplied screen and read as a requirement to build; not confirmed") if as_req
                                  else ("UI observation", "Screen observation", "Observed on a supplied screen; evidence only, not a requirement"))
    ui_rows = [[c["id"], ui_type, ui_kind, ui_basis, c["text"], c["screen"], c["source"], ", ".join(c["sourceIds"]) or "(none recorded: observed behaviour)"] for c in ui_consolidated(path, inv)]
    rows = rows + ui_rows
    arch = data.get("architecture") if isinstance(data.get("architecture"), dict) else None
    if arch:                                                       # an architecture diagram: what it STATES, what is only INFERRED from it, and how it was read
        def _pg(pages):
            return ", ".join(pages[:3]) + (f" (+{len(pages) - 3} more)" if len(pages) > 3 else "")
        stated = lambda pages: "Stated on the diagram" + (f" (pages: {_pg(pages)})" if pages else "")
        for c in arch.get("components", []):
            rows.append([c["id"], "Data segment" if c.get("kind") == "data segment" else "Architecture component", "Architecture element", stated(c.get("pages", [])), c["name"], _pg(c.get("pages", [])), c.get("source", ""), ""])
        for f in arch.get("dataFlows", []):
            txt = f["label"] + (f" ({f['protocol']}" + (f"; {f['detail']}" if f.get("detail") else "") + ")" if f.get("protocol") else (f" ({f['detail']})" if f.get("detail") else ""))
            rows.append([f["id"], "Data flow", "Architecture element", stated(f.get("pages", [])), txt, _pg(f.get("pages", [])), f.get("source", ""), f.get("endpoints", "")])
        for s in arch.get("steps", []):
            rows.append([s["id"], "Processing step", "Architecture element", stated([s["page"]]), f"Step {s['number']}: {s['text']}", s["page"], s.get("source", ""), ""])
        for r_ in arch.get("rules", []):
            rows.append([r_["id"], "Architecture rule", "Architecture element", stated([r_["page"]]), r_["text"], r_["page"], r_.get("source", ""), ""])
        for d in arch.get("dataStructures", []):
            rows.append([d["id"], "Data structure", "Architecture element", stated([d["page"]]), d["text"], d["page"], d.get("source", ""), ""])
        for d in arch.get("unclassifiedText", []):
            rows.append([d["id"], "Diagram text (unclassified)", "Architecture element", d["basis"], d["text"], d["page"], d.get("source", ""), ""])
        for c in arch.get("candidateRequirements", []):
            rows.append([c["id"], "Candidate requirement (inferred)", "Candidate requirement", c["basis"], c["text"], c["page"], c.get("source", ""), c["from"]])
        for k, o in enumerate((arch.get("viewerNavigation") or {}).get("interactions", []), 1):
            rows.append([f"VN-{k:03d}", "UI interaction (observed)", "Observed interaction", o["basis"], _clean(o["text"]), o.get("page", ""), o.get("source", ""), ""])
    # What the screens were observed to do (an interaction really performed, with what was seen) and the decisions the sources leave open: in THIS sheet, not only in Conversation.
    for o in (data.get("sections") or {}).get("uiObservationInventory") or []:
        if o.get("kind") == "interaction" and o.get("label"):
            rows.append([o.get("id"), "UI interaction (observed)", "Observed interaction", "Performed and observed in the browser", _clean(o["label"]), o.get("screen", ""), o.get("evidenceFile", ""), ""])
    for q in data.get("openQuestions") or []:
        if isinstance(q, dict) and q.get("kind") == "client-clarification":
            ui = q.get("uiGap") or {}
            rows.append([q.get("id"), "Open question - " + str(q.get("questionType") or "question"), "Open question", "Unresolved: needs an authorized answer", _clean(q.get("question")),
                         ", ".join(ui.get("screens") or []), _clean(q.get("source")), ", ".join(ui.get("controlIds") or q.get("relatedIds") or [])[:300]])
    if not rows:
        return None
    from . import classify
    by_rec = {e.get("id"): (e.get("evidenceStatus") or classify.evidence_status(e)[0]) for e in inv}
    fixed = {"Screen requirement": "Proposed", "Screen observation": "Source-confirmed", "Observed interaction": "Source-confirmed", "Architecture element": "Source-confirmed",
             "Candidate requirement": "Analysis-derived", "Open question": "Pending clarification"}
    rows = [list(r) + [fixed.get(r[2]) or by_rec.get(r[7]) or "Source-confirmed"] for r in rows]          # how well the source supports the row; "Source-confirmed" only when nothing says otherwise
    return (["Requirement ID", "Type", "Record kind", "Basis", "Requirement / Story", "Parent Reference", "Source", "Source Requirement ID(s)", "Evidence status"], rows, [16, 30, 22, 44, 90, 28, 46, 44, 22], {"filter": True})


def doc_counts(data, path):
    """The one counting rule for a discovery output, shared by the Summary, the sheet and the tests.
    statements = one per source item (documentStatements + uiStatements): the JSON summary's `statements`. Open questions are NOT statements.
    worksheetRows = document statements + the groups the UI statements are consolidated into + architecture elements + candidate requirements + observed interactions + open questions."""
    r = _discovery_rows(data, path) if isinstance(data, dict) else None
    inv = data.get("inventory") if isinstance(data, dict) and isinstance(data.get("inventory"), list) else []
    if not r or (not inv and not data.get("architecture")):
        return None
    kinds = {}
    for row in r[1]:
        kinds[row[2]] = kinds.get(row[2], 0) + 1
    ui_stmts = sum(1 for e in inv if (isinstance(e.get("ref"), dict) and "jsonPath" in e["ref"]) or str(e.get("source") or "").lower().startswith("ui-evidence"))
    return {"statements": len(inv), "uiStatements": ui_stmts, "documentStatements": len(inv) - ui_stmts, "extracted": kinds.get("Extracted statement", 0),
            "screenGroups": kinds.get("Screen requirement", 0) + kinds.get("Screen observation", 0), "interactions": kinds.get("Observed interaction", 0),
            "architecture": kinds.get("Architecture element", 0), "candidates": kinds.get("Candidate requirement", 0),
            "questions": kinds.get("Open question", 0), "worksheetRows": len(r[1])}


def clarifications(data):
    """Question ID | Client Question | Source Reference: only the genuine client questions the skill wrote. None when there are none (no empty sheet)."""
    qs = [q for q in (data.get("openQuestions") or []) if isinstance(q, dict) and q.get("kind") == "client-clarification"]
    if not qs:
        return None
    if any(q.get("questionType") for q in qs):                    # approval requests, missing decisions and partly answered decisions are told apart
        return (["Question ID", "Client Question", "Source Reference", "Question Type"], [[q.get("id"), _clean(q.get("question")), _clean(q.get("source")), q.get("questionType", "")] for q in qs], [14, 100, 48, 22], {"filter": True})
    return (["Question ID", "Client Question", "Source Reference"], [[q.get("id"), _clean(q.get("question")), _clean(q.get("source"))] for q in qs], [14, 100, 48], {"filter": True})


def _discovery_legacy(data, path):
    """Older discovery files (written before statements carried a category): the readable statement list without questions."""
    inv = data.get("inventory") if isinstance(data.get("inventory"), list) else []
    rows = []
    for it in inv:
        typ = _TYPE_NAME.get(it.get("type"))
        if typ is None or str(it.get("source", "")).lower().startswith("ui-evidence"):
            continue
        sec = _section(it.get("ref"))
        rows.append([_biz_id(it.get("id"), sec, it.get("originalText")) or it.get("id"), typ, _clean(it.get("originalText")), "", _src_ref(it), it.get("id")])
    if not rows:
        return None
    return (["Requirement ID", "Type", "Requirement / Story", "Parent Reference", "Source", "Source Requirement ID(s)"], rows, [16, 30, 90, 28, 46, 44], {"filter": True})


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# Specification Analysis:  Finding ID | Requirement ID | Finding | Recommendation   (genuine gaps only)
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
def analysis(data, path, disp=None):
    rows = analysis_findings(data, disp)
    if not rows:
        rows = [["", "", "No genuine gaps were found in the supplied requirements.", "", "", ""]]
    else:
        rows = [[f"S{i}", r[1], r[2], r[3], r[4], r[5]] for i, r in enumerate(rows, 1)]
    return (["Spec ID", "Requirement ID", "Finding", "Recommendation", "Finding type", "Requirement"], rows, [10, 18, 80, 62, 22, 60], {"filter": True})


def analysis_findings(data, disp=None):
    """The findings the Specification Analysis sheet lists, one row each (no placeholder row). The ONE source of the finding count: the sheet, the file's own figures and the Summary all use it."""
    spec = ((data.get("specification") or {}).get("requirements")) or []
    issues = ((data.get("analysis") or {}).get("issues")) or []
    by_uid = {s.get("uid"): s for s in spec}
    by_id = {s.get("id"): s for s in spec}
    has_ac_sections = {}
    for s in spec:
        if s.get("type") == "acceptance-criterion":
            has_ac_sections[s.get("source")] = True
    groups = {}                                                        # (section or business id, finding kind) -> [entries]: the same finding on several requirements of one section is ONE row
    ids_of = {}                                                        # the same key -> the business ids it covers
    order = []
    for it in issues:
        e = by_uid.get(it.get("uid")) or by_id.get(it.get("id")) or {}
        sec = _section(e.get("ref") or it.get("ref"))
        typ = e.get("type", "")
        kind, detail = it.get("kind"), _clean(it.get("detail"))
        bid = _biz_id(e.get("id") or it.get("id"), sec, e.get("text")) or _clean(it.get("id"))
        canon = e.get("canonicalId") or it.get("requirementId") or next((disp[str(x)] for x in (e.get("uid"), e.get("id"), it.get("id")) if x and disp and str(x) in disp), None)
        if canon:
            bid = canon
        elif re.match(r"^ART-\d+", bid or ""):                         # an internal extraction id means nothing to a reader: the requirement's own wording sits in its own column
            bid = ""
        scope = "§" + (_module_name(sec) or "the document")             # findings that read the same on every requirement of a section are one finding for the section
        key = None
        if kind == "missing-acceptance-criteria":
            has_code = bool(_CODE_RX.match(sec) or _CODE_RX.match(str(e.get("id", ""))))
            if typ == "user-story" or (typ == "requirement" and has_code and not has_ac_sections.get(e.get("source"))):
                key = (scope, "ac")
        elif kind == "testability-gap":
            gaps = e.get("testabilityGaps") or [detail]
            vague = [g for g in gaps if g.startswith("vague terms")]
            if vague:
                key = (bid, "vague", vague[0].split(":", 1)[-1].strip())
            elif any("no observable outcome" in g for g in gaps) and typ in ("requirement", "user-story") and not e.get("acceptanceCriteria"):
                key = (scope, "outcome")
        elif kind == "unsupported-assumption":
            key = (scope, "assumption")
        elif kind == "dependency":
            key = (scope, "dependency")
        elif kind == "conflict":
            key = (bid, "conflict", detail)
        if key is None:
            continue
        if key not in groups:
            groups[key] = []
            ids_of[key] = []
            order.append(key)
        groups[key].append(e)
        if bid and bid not in ids_of[key]:
            ids_of[key].append(bid)
    # a user story with no criteria already has the 'no observable outcome' problem: one finding is enough
    for k in list(order):
        if k[1] == "outcome" and (k[0], "ac") in groups:
            order.remove(k)
            del groups[k]
    msgs = {
        "ac": ("No acceptance criteria are written for {name}, so the behaviour cannot yet be tested.", "Add acceptance criteria in Given / When / Then form, agreed with the Product Owner."),
        "ac-drafted-later": ("For {name} the behaviour is stated, but no acceptance criteria are written yet.", "Acceptance criteria are drafted from this behaviour in User Story Generation: confirm them there. Nothing about the behaviour itself is missing."),
        "outcome": ("For {name} the result the user or system must produce is not stated.", "State the observable result so the behaviour can be tested."),
        "vague": ("{name} uses wording that cannot be measured ({extra}).", "Replace the wording with a measurable target or rule."),
        "assumption": ("For {name} an assumption is written and has not been confirmed.", "Confirm the assumption with the business owner, or remove it."),
        "dependency": ("For {name} something it depends on is not named.", "Name the system, team or requirement it depends on."),
        "conflict": ("{name} may conflict with another requirement: {extra}.", "Decide which statement applies and correct the other."),
    }
    singular = {                                                       # one requirement: the sentence names it and says what it lacks
        "ac": ("{name} has no acceptance criteria, so it cannot yet be tested.", msgs["ac"][1]),
        "ac-drafted-later": ("{name} states its behaviour, but no acceptance criteria are written for it yet.", msgs["ac-drafted-later"][1]),
        "outcome": ("{name} does not say what result the user or system must produce.", msgs["outcome"][1]),
        "assumption": ("{name} is written as an assumption and has not been confirmed.", msgs["assumption"][1]),
        "dependency": ("{name} depends on something that is not named.", msgs["dependency"][1]),
    }
    ftypes = {"ac": "Missing acceptance criteria", "ac-drafted-later": "Missing acceptance criteria", "outcome": "Testability gap", "vague": "Ambiguous requirement", "assumption": "Unresolved business decision",
              "dependency": "Incomplete specification", "conflict": "Unresolved business decision"}
    items = []                                                         # one finding each: [kind, ids, scope label, first entry]
    for k in order:
        ents = groups[k]
        kind_ = k[1]
        if kind_ == "ac" and "no observable outcome" not in " ".join(str(g) for e_ in ents for g in (e_.get("testabilityGaps") or [])):
            kind_ = "ac-drafted-later"                                       # the behaviour is explicit; only the criteria have not been written yet
        items.append([kind_, ids_of[k] if k[0].startswith("§") else ([k[0]] if k[0] else []), k[0][1:] if k[0].startswith("§") else _module_name(_section(ents[0].get("ref"))), ents[0], k[2] if len(k) > 2 else "", k[0].startswith("§")])
    # a source that states no acceptance criteria anywhere: one finding for the whole document, not one per section
    ac_items = [it for it in items if it[0] in ("ac", "ac-drafted-later") and it[5]]
    if len(ac_items) >= 3 and not any(has_ac_sections.values()):
        merged_ids = list(dict.fromkeys(i_ for it in ac_items for i_ in it[1]))
        first = ac_items[0]
        items = [it for it in items if it not in ac_items]
        items.insert(0, ["ac-document", merged_ids, f"{len(ac_items)} sections", first[3], "", True])
    rows = []
    for kind_, ids, label, e, extra, scoped in items:
        if kind_ == "ac-document":
            span = _id_span(ids)
            finding = f"The sources state no acceptance criteria for any requirement: {len(ids)} requirements ({span}) in {label} have none."
            rec = "Acceptance criteria are drafted from the stated behaviour in User Story Generation: confirm them there. Nothing about the behaviour itself is missing."
            ftype = "Missing acceptance criteria"
        else:
            lab = "" if label == "the document" else label
            if scoped:
                name = (f"{ids[0]} ({lab})" if lab else ids[0]) if len(ids) == 1 else (f"{len(ids)} requirements in {label} ({_id_span(ids)})" if ids else f"the requirements in {label}")
            else:
                name = f"{ids[0]} ({lab})" if (ids and lab) else (ids[0] if ids else label)
            many = scoped and len(ids) != 1
            finding, rec = msgs[kind_] if many or kind_ in ("vague", "conflict") else singular[kind_]
            finding = finding.format(name=name, extra=extra)
            ftype = ftypes.get(kind_, "Testability gap")
        shown = _id_span(ids) if ids else ""
        rows.append([f"AF-{len(rows) + 1:03d}", shown, finding, rec, ftype, _clean(e.get("text") or "")[:160]])
    return rows


def _id_span(ids):
    """['FR-01', 'FR-02', 'FR-03', 'FR-07'] -> 'FR-01 to FR-03, FR-07': a run of three or more consecutive numbers of one prefix is written as a range."""
    parsed = []
    for i in ids:
        m = re.match(r"^(.*?)(\d+)$", str(i))
        parsed.append((m.group(1), int(m.group(2)), len(m.group(2)), str(i)) if m else (None, None, None, str(i)))
    out, n = [], 0
    while n < len(parsed):
        p, num, width, text = parsed[n]
        run = n
        while p is not None and run + 1 < len(parsed) and parsed[run + 1][0] == p and parsed[run + 1][1] == parsed[run][1] + 1:
            run += 1
        out.append(f"{text} to {parsed[run][3]}" if run - n >= 2 else ", ".join(x[3] for x in parsed[n:run + 1]))
        n = run + 1
    return ", ".join(out)


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# User Stories (decided 16 Dec 2026):  Epic | Story ID | User story title | Part | Text
#   each story has two rows: "Description" (its business outcome) and "Acceptance criteria" (all its criteria in one cell, in the style the person chose: BDD with bold
#   Given / When / Then on their own lines, or numbered functional points). Story IDs are numbered 001, 002 ... through the sheet; the stories file keeps its own ids.
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
NO_EPIC = "(no epic: the sources give no specific heading)"
STORY_HEADS = ["Epic", "Story ID", "User story title", "Part", "Text"]
MISSING_BENEFIT = "[MISSING: business benefit]"
_WRAPPED_OBJECTIVE = re.compile(r"^it meets the stated [^:]{1,60}:\s*", re.I)      # "it meets the stated objective: X" -> X


def epic_labels(stories_):
    """{epic name: "Epic-<n> <name>"} in the order the epics first appear; the label the story sheet and the Context sheet both use."""
    out = {}
    for s in stories_ or []:
        e = s.get("epic") if isinstance(s, dict) else None
        if e and e not in out:
            out[e] = f"Epic-{len(out) + 1} {e}"
    return out


def story_outcome(s):
    """The business outcome of a story, from its own record: the benefit the source states; else the stated objective it was derived from, marked as derived and not confirmed;
    else [MISSING: business benefit]. Nothing is filled in."""
    b = (s.get("derivation") or {}).get("benefit") or {}
    value = _clean(b.get("value") or "")
    cls = str(b.get("class") or "")
    if not value or cls == "unresolved" or "[MISSING" in value:
        story = _clean(s.get("story"))
        tail = story.split(" so that ", 1)[1] if " so that " in story else ""
        value, cls = (tail, "stated") if tail and "[MISSING" not in tail else ("", cls)
    if not value:
        return MISSING_BENEFIT
    value = _WRAPPED_OBJECTIVE.sub("", value).rstrip(". ")
    value = value[0].upper() + value[1:] + "."
    if cls in ("derived", "assumed", "suggested"):
        basis = re.sub(r"^(?:derived|assumed|suggested):\s*", "", _clean(b.get("basis") or ""))
        value += f" (Derived from {basis}; not confirmed.)" if basis else " (Derived; not confirmed.)"
    return value


def story_title(s):
    """The story's title in full. A title the engine shortened (it ends in "..." or "\u2026") is replaced by the capability the story states, so nothing is cut on the sheet."""
    title = _clean(s.get("title") or "")
    if not title or title.endswith(("...", "\u2026")):
        story = _clean(s.get("story") or "")
        capability = re.split(r",?\s+so that\s+", story, maxsplit=1)[0]
        title = capability or title.rstrip(".\u2026 ")
    return title.rstrip(". ")


_CHECKBOX = re.compile(r"^\s*(?:\[\s*[xX\u2713\u2714]?\s*\]|[\u2610\u2611\u2612])\s*")


def _criteria_of(s):
    items = [i for i in (s.get("acceptanceCriteriaItems") or []) if isinstance(i, dict) and str(i.get("text") or "").strip()]
    if items:
        return [_CHECKBOX.sub("", _clean(i["text"])) for i in items]
    ac = str(s.get("acceptanceCriteria") or "")
    if not ac or ac.startswith("[MISSING"):
        return []
    return [re.sub(r"^\s*(?:\d+[.)]|[-*\u2022])\s*", "", x).strip() for x in ac.splitlines() if x.strip()]


def stories(data, path, idmap=None, disp=None):
    from . import ac_style
    items = [s for s in (data.get("stories") or []) if isinstance(s, dict)] if isinstance(data.get("stories"), list) else []
    if not items:
        return None
    style = data.get("acceptanceCriteriaStyle") if data.get("acceptanceCriteriaStyle") in ac_style.STYLES else None      # an older output: criteria as written
    labels = epic_labels(items)
    order = list(labels) + ([NO_EPIC] if any(not s.get("epic") for s in items) else [])
    rows, n = [], 0
    for e in order:
        for s in [x for x in items if (x.get("epic") or NO_EPIC) == e]:
            n += 1
            sid, label = f"{n:03d}", labels.get(e, NO_EPIC)
            title = story_title(s)
            rows.append([label, sid, title, "Description", story_outcome(s)])
            rows.append([label, sid, title, "Acceptance criteria", s.get("acceptanceCriteriaStyled") if style and s.get("acceptanceCriteriaStyled") else ac_style.cell(_criteria_of(s), style)])
    return (list(STORY_HEADS), rows, [34, 10, 50, 20, 100], {"filter": True, "figures": {"epics": len(labels)}})


def context_sheet(discovery, story_data):
    """The Context sheet: the roles the sources name (with their responsibilities), the epics of the stories (labelled Epic-1, Epic-2 ... as on the story sheet). Built only from the outputs; None when
    there is neither a discovery nor a stories output."""
    if not isinstance(discovery, dict) and not isinstance(story_data, dict):
        return None
    rows = [["Roles", "", ""]]
    actors = (discovery or {}).get("actors") or []
    for a in actors:
        if isinstance(a, dict) and a.get("name"):
            rows.append(["", a["name"], _clean(a.get("responsibilities") or "Not specified in the supplied sources.")])
    if not actors and isinstance(discovery, dict):
        rows.append(["", "None stated", "The supplied sources name no roles."])
    elif not actors:                                                          # no Discovery output: roles were not assessed, which is not the same as "none stated"
        rows.append(["", "Not assessed", "No Requirements Discovery output was run or supplied for these stories, so the roles of the sources were not collected."])
    rows.append(["", "", ""])
    rows.append(["Epics", "", ""])
    story_list = [s for s in ((story_data or {}).get("stories") or []) if isinstance(s, dict)]
    labels = epic_labels(story_list)
    objective = {}
    for s in story_list:
        if s.get("epic") and s["epic"] not in objective:
            objective[s["epic"]] = (s.get("epicObjective") or {}).get("text") if isinstance(s.get("epicObjective"), dict) else ""
    for name, label in labels.items():
        if objective.get(name):
            rows.append(["", label, objective[name]])
    no_obj = [label for name, label in labels.items() if not objective.get(name)]
    if no_obj:                                                                # one line for every epic whose sources state no objective, not one empty row each
        rows.append(["", f"No stated objective ({len(no_obj)} of {len(labels)} epics)", ", ".join(no_obj)])
    if not labels:
        rows.append(["", "None yet", "No user stories have been drafted in this run."])
    return ("Context", [["Section", "Item", "Description"]] + rows, [16, 40, 110], None, {})


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# Test Scenarios / Test Cases / Test Data
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
def scenarios(data, path):
    sc = data.get("scenarios")
    if not isinstance(sc, list) or not sc:
        return None
    exp = {}
    for t in data.get("testCases") or []:
        exp.setdefault(t.get("scenarioId"), _clean(t.get("expected")))
    rows = [[s.get("id"), " / ".join(x for x in (s.get("featureId"), s.get("acId")) if x) or _clean(s.get("sourceRef")), _clean(s.get("title")),
             exp.get(s.get("id"), "") or _clean(s.get("expected")), s.get("priority", "")] for s in sc]
    return (["Scenario ID", "Requirement/Story ID", "Scenario", "Expected Outcome", "Priority"], rows, [14, 24, 70, 70, 10], {"filter": True, "cf": [{"col": "E", "kind": "priority"}]})


def _case_value(c, *keys):
    for k in keys:
        v = c.get(k) if isinstance(c, dict) else None
        if v not in (None, "", [], {}):
            return _clean(casesteps._text(v))
    return ""


def _case_module(c):
    return _case_value(c, "module", "feature", "featureName", "featureId", "epic", "area")


def _case_source(c):
    """The source references the case states, as written (requirement, story, criterion ids or a section reference); nothing derived."""
    refs = []
    for k in ("requirementIds", "requirementId", "storyId", "storyIds", "acId", "acIds", "sourceReqs", "sourceRef"):
        v = c.get(k)
        for x in (v if isinstance(v, (list, tuple)) else [v]):
            t = _clean(casesteps._text(x))
            if t and t not in refs:
                refs.append(t)
    return "; ".join(refs)


# The test-case sheet follows the ISTQB-style layout of a test case register: the case fields once, on its first row, then ONE row per step with that step's
# expected result. A column is shown when at least one case of the file has a value for it (an always-empty column is noise, never a placeholder).
TC_COLUMNS = [("Module", 22, _case_module), ("Scenario ID", 14, lambda c: _case_value(c, "scenarioId", "scenarioIds")), ("Test Case ID", 14, lambda c: _case_value(c, "id")),
              ("Test Case Description", 46, lambda c: _case_value(c, "title", "description", "name")), ("Priority", 10, lambda c: _case_value(c, "priority")),
              ("Preconditions", 40, lambda c: _case_value(c, "preconditions", "prerequisite", "precondition")), ("Test Data", 36, lambda c: _case_value(c, "testData", "data")),
              ("Test Steps", 56, None), ("Expected Result", 56, None), ("Source Reference", 24, _case_source),
              ("Automation Candidate", 12, lambda c: _case_value(c, "automationCandidate", "automation", "automatable"))]


def testcases(data, path):
    tc = [t for t in (data.get("testCases") or []) if isinstance(t, dict)]
    if not tc:
        return None
    case_cols = [(h, w, fn) for h, w, fn in TC_COLUMNS if fn is not None]
    present = {h for h, _w, fn in case_cols if any(fn(c) for c in tc)}
    present |= {"Test Steps", "Expected Result"}
    steps_of = {id(c): casesteps.step_rows(c) for c in tc}
    if any(r["data"] for rows_ in steps_of.values() for r in rows_):
        present.add("Test Data")
    cols = [(h, w, fn) for h, w, fn in TC_COLUMNS if h in present]
    rows = []
    for c in tc:
        steps = steps_of[id(c)] or [{"n": 1, "action": "", "expected": "", "data": ""}]
        for i, s in enumerate(steps):
            row = []
            for h, _w, fn in cols:
                if h == "Test Steps":
                    row.append(f"{s['n']}. {s['action']}" if s["action"] else "")
                elif h == "Expected Result":
                    row.append(s["expected"])
                elif h == "Test Data" and s["data"]:
                    row.append(s["data"] if i else "; ".join(x for x in (fn(c), s["data"]) if x))
                else:
                    row.append(fn(c) if i == 0 else "")
            rows.append(row)
    heads = [h for h, _w, _f in cols]
    opts = {"filter": True}
    if "Priority" in heads:
        opts["cf"] = [{"col": chr(ord("A") + heads.index("Priority")), "kind": "priority"}]
    return (heads, rows, [w for _h, w, _f in cols], opts)


def testdata(data, path, lookup):
    ds = data.get("datasets")
    if not isinstance(ds, list) or not ds:
        return None
    rows = []
    for d in ds:
        tc = lookup.get(d.get("testCase"), {})
        value = d.get("value")
        shown = "(empty)" if value in ("", None) else str(value)
        what = f"{d.get('field', '')} = {shown}" + (f" ({d.get('category')})" if d.get("category") else "")
        rows.append([d.get("id"), tc.get("scenarioId", ""), f"{what}. Used for {d.get('testCase', '')}." if d.get("testCase") else what, (_clean(tc.get("expected")) if d.get("category") == "positive" else "") or (f"Data condition: {_clean(d.get('note'))}" if d.get("note") else "")])
    return (["Data ID", "Scenario ID", "Test Data", "Expected Result"], rows, [12, 14, 70, 70], {"filter": True})


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# Deduplication / Playwright / Failure analysis / Traceability
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
def dedup(data, path):
    f = data.get("findings")
    if not isinstance(f, list):
        return None
    rows, seen = [], set()
    for x in f:
        a, b = x.get("left") or {}, x.get("right") or {}
        pair = frozenset((a.get("id"), b.get("id")))
        if pair in seen:
            continue
        seen.add(pair)
        cat = _clean(x.get("category")).replace("-", " ")
        rows.append([a.get("id"), b.get("id"), _clean(a.get("title")), f"{x.get('recommendation', '')}: {cat} ({round(100 * (x.get('similarity') or 0))}% similar). {_clean(x.get('rationale'))}"])
    if not rows:
        rows = [["", "", "No duplicate or overlapping items were found.", ""]]
    return (["Item ID", "Duplicate Of", "Duplicate Item", "Recommendation"], rows, [14, 14, 60, 90], {"filter": True})


def playwright(zpath):
    try:
        z = zipfile.ZipFile(zpath)
    except (OSError, zipfile.BadZipFile):
        return None
    rows = []
    for n in z.namelist():
        if not n.endswith((".spec.ts", ".spec.js")):
            continue
        body = z.read(n).decode("utf-8", "replace")
        for m in re.finditer(r"\btest(?:\.(?!step\b)\w+)?\(\s*(['\"`])(.+?)\1", body):
            desc = _clean(m.group(2))
            tc = re.search(r"\bTC-\d+\b", desc)
            rows.append([tc.group(0) if tc else "", os.path.basename(n), desc, "Generated, not yet executed"])
    if not rows:
        return None
    return (["Test Case ID", "Spec File", "Test Description", "Automation Status"], rows, [14, 28, 90, 28], {"filter": True, "cf": [{"col": "D", "kind": "status"}]})


def _is_engine_output(data):
    """The parsed execution results (scripts/parse_junit.py schema), alone or inside the execution report: an outcome, the totals and the failures."""
    return isinstance(data.get("outcome"), str) and isinstance(data.get("totals"), dict)


def _execution_summary_rows(data):
    """The run's outcome and figures as rows ("Run summary"): outcome, tests / passed / failed / flaky / skipped / not implemented, pass rate of the tests that ran, and the engine's warnings."""
    t = data.get("totals") or {}
    n = lambda k: t.get(k) if isinstance(t.get(k), int) else 0
    rate = t.get("passRate")
    rate_text = f"{round(100 * rate, 1)}% of the {n('executed')} that ran" if isinstance(rate, (int, float)) else "not computable (no test ran)"
    rows = [["Run summary", f"Outcome: {data.get('outcome')}", "", ""],
            ["Run summary", f"Tests {n('tests')}: passed {n('passed')}, failed {n('failed')}, errors {n('errors')}, flaky {n('flaky')}, skipped {n('skipped')} ({n('notImplemented')} not implemented / fixme); executed {n('executed')}", "", ""],
            ["Run summary", f"Pass rate: {rate_text}", "", ""]]
    rows += [["Run summary", "Warning: " + _clean(w), "", ""] for w in (data.get("warnings") or []) if w]
    return rows


def _test_key(x):
    return str(x.get("tcId") or "").strip() or str(x.get("title") or "").strip()


def _engine_row(x, flaky=False, final=None):
    """One failing (or flaky) test of the engine's output: TC id (or its title when it names none), what failed, its class and what to do about it. The analyst's FINAL
    classification (execution report `classifications`) is shown when there is one, marked provisional when it is; otherwise the engine's SUGGESTED class with its confidence."""
    msg = " ".join(str(x.get("message") or "").split())
    if final:
        cls = _clean(final.get("class") or "") + (" (provisional)" if final.get("provisional") else "")
        cause = _clean(final.get("rootCause") or "")
        root = cls + (": " + cause if cause else "")
        action = _clean(final.get("action") or final.get("recommendedAction") or "")
    else:
        cls = _clean(x.get("suggestedClass") or "")
        conf = f" ({x['confidence']} confidence)" if x.get("confidence") else ""
        why = _clean(x.get("suggestedWhy") or "")
        root = ("Suggested: " + cls + conf + (": " + why if why else "")) if cls else ""
        action = _clean(x.get("verdict") or "")
    return [_clean(x.get("tcId") or "") or "(no TC id)",
            ("FLAKY: " if flaky else "") + _clean(x.get("title") or "") + (" | " + msg[:240] + ("..." if len(msg) > 240 else "") if msg else ""),
            root, action]


def failures(data, path):
    engine = _is_engine_output(data)
    items = None
    for k in ("failures", "classified", "results", "analysis", "failureAnalysis"):
        v = data.get(k)
        if isinstance(v, list) and v:
            items = v
            break
    if not items and not (engine and data.get("totals", {}).get("tests")):
        return None
    rows = []
    if engine:                                                         # the parsed results (alone, or inside the execution report): the outcome and totals, then every failure and flaky test with its class
        final = {_test_key(c): c for c in (data.get("classifications") or []) if isinstance(c, dict) and _test_key(c)}
        rows = _execution_summary_rows(data)
        rows += [_engine_row(x, final=final.get(_test_key(x))) for x in (data.get("failures") or []) if isinstance(x, dict)]
        rows += [_engine_row(x, True, final.get(_test_key(x))) for x in (data.get("flaky") or []) if isinstance(x, dict)]
        items = []
    for x in items or []:
        if not isinstance(x, dict):
            continue
        g = lambda *ks: next((_clean(x[k]) for k in ks if x.get(k)), "")
        rows.append([g("testCaseId", "tcId", "testId", "id", "test"), g("failure", "error", "message", "title", "reason"),
                     g("rootCause", "classification", "category", "cause"), g("recommendedAction", "proposedFix", "fix", "recommendation", "action")])
    return (["Test Case ID", "Failure", "Root Cause", "Recommended Action"], rows, [16, 70, 40, 70], {"filter": True}) if rows else None


def traceability(data, path, lookup, stories_ref):
    matrix = data.get("matrix")
    if not isinstance(matrix, list) or not matrix:
        return None
    src_label = str(data.get("sourceLabel") or "")
    rows = []
    for m in matrix:
        sid = m.get("source", "")
        status = m.get("status", "")
        targets = list(m.get("targets") or []) or list(m.get("candidates") or [])
        req = stories_ref.get(sid, "") if "story" in src_label else (sid if "requirement" in src_label else "")
        story = sid if "story" in src_label or "stories" in src_label else ""
        if not targets:
            rows.append([req or (sid if not story else ""), story, "", "", status or "Not covered"])
            continue
        for t in targets:
            tid = t.get("id") if isinstance(t, dict) else t
            rows.append([req or (sid if not story else ""), story, lookup.get(tid, {}).get("scenarioId", ""), tid, status])
    return (["Requirement ID", "Story ID", "Scenario ID", "Test Case ID", "Coverage Status"], rows, [18, 14, 14, 16, 22], {"filter": True, "cf": [{"col": "E", "kind": "status"}]})


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
BUILDERS = {
    "requirements-discovery": discovery, "requirements-analysis": analysis, "user-story-finalization": stories,
    "test-scenario-design": scenarios, "test-case-generation": testcases, "deduplication-validation": dedup, "test-failure-analysis": failures,
}


def lookups(paths):
    """Test case id -> record, from every test-case artifact of the run (used to fill Scenario ID / Expected Result in other skills' sheets)."""
    tcs, story_req, idmap = {}, {}, {}
    for p in paths:
        d = _load(p) if p.lower().endswith(".json") else None
        if not d:
            continue
        for t in d.get("testCases") or []:
            if isinstance(t, dict) and t.get("id"):
                tcs.setdefault(t["id"], t)
        if isinstance(d.get("inventory"), list) and d["inventory"]:                       # a discovery output: original requirement id -> the consolidated id the reader sees
            for c in ui_consolidated(p, d["inventory"]):
                for i in c["sourceIds"]:
                    idmap.setdefault(i, c["id"])
            for e in d["inventory"]:
                if e.get("bizId") and e.get("id") and e["bizId"] != e["id"] and not str(e["id"]) in idmap:
                    idmap[e["id"]] = e["bizId"]
    tcs["__idmap__"] = idmap
    disp = {}
    for p in paths:                                                                    # the LATEST discovery output decides the R# numbering
        d = _load(p) if p.lower().endswith(".json") else None
        if d and isinstance(d.get("inventory"), list) and d["inventory"] and any("category" in i for i in d["inventory"] if isinstance(i, dict)):
            disp = display_ids(d, p)
    tcs["__disp__"] = disp
    return tcs, story_req


def build(skill, path, lookup=None, stories_ref=None):
    """(headers, rows, widths, opts) for one output file of one skill, or None."""
    lookup = lookup or {}
    if path.lower().endswith(".zip"):
        return playwright(path) if skill == "playwright-generation" else None
    data = _load(path)
    if data is None:
        return None
    if skill == "test-data-generation":
        return testdata(data, path, lookup)
    if skill == "requirements-traceability":
        return traceability(data, path, lookup, stories_ref or {})
    if skill == "user-story-finalization":
        return stories(data, path, lookup.get("__idmap__") or None, lookup.get("__disp__") or None)
    if skill == "requirements-analysis":
        return analysis(data, path, lookup.get("__disp__") or None)
    fn = BUILDERS.get(skill)
    return fn(data, path) if fn else None


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
# Requirements Discovery: the registers and the Word report, built from the canonical JSON only (an older output without the model gives nothing)
# ----------------------------------------------------------------------------------------------------------------------------------------------------------
NS = "Not specified in the supplied sources."
_PRIORITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}


def _cell(v):
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v if x not in (None, ""))
    return "" if v is None else v


def has_model(data):
    return isinstance(data, dict) and bool(data.get("requirements") or data.get("features"))


_REPORT_FEATURE_KEYS = ("id", "name", "kind", "actors", "requirementIds", "questionIds", "sources")
_REPORT_REQUIREMENT_KEYS = ("id", "statement", "featureId", "primaryClass", "evidenceClass")


def report_model_ok(data):
    """True when a Discovery output carries the complete canonical model the Discovery report (discovery_blocks) is written from: every feature and requirement with
    the fields that report reads. An older or partial output (an earlier engine version, a hand-made file) is shown by the generic per-skill view instead."""
    if not has_model(data):
        return False
    feats, reqs = data.get("features") or [], data.get("requirements") or []
    return (isinstance(feats, list) and isinstance(reqs, list)
            and all(isinstance(f, dict) and all(k in f for k in _REPORT_FEATURE_KEYS) for f in feats)
            and all(isinstance(r, dict) and all(k in r for k in _REPORT_REQUIREMENT_KEYS) for r in reqs))


def _purpose_lines(data, bc, quote):
    """What the application is for. A role's description ("As a X, your role is ...") is never offered as the purpose: when the sources state none, the line says so."""
    ov = data.get("featureOverview")
    if ov:
        return [e["text"] for e in (ov.get("applicationPurpose") or {}).get("evidence") or []] or [NS]
    return quote((data.get("documentPurpose") or {}).get("whatIsBuilt") or bc.get("summary") or [])


def _understanding_blocks(data, feats):
    """Sections 16 to 21, only for the parts the output has (an older output simply ends at section 15)."""
    B = []
    table = lambda head, rows: B.append(("table", [head] + [[_cell(c) for c in r] for r in rows]))
    m = data.get("roleMatrix")
    if m and m.get("roles"):
        B.append(("h1", "16. Role and permission matrix"))
        B.append(("p", m.get("note", "")))
        cell = {(c["role"], c["action"]): c for c in m["cells"]}
        short = {"Allowed": "Allowed", "Prohibited": "Not allowed", "Conditional": "Conditional", "Conflicting": "CONFLICT", "Unknown": "Unknown"}

        def txt(c):
            label = c.get("stateLabel") or (short.get(c["state"], "") + (" (derived)" if c["state"] != "Unknown" and c["basis"] == "derived" else ""))
            return label + (": " + c["condition"] if c.get("condition") else "")
        table(["Action"] + [r["name"] for r in m["roles"]], [[a["name"]] + [txt(cell[(r["id"], a["id"])]) for r in m["roles"]] for a in m["actions"]] or [[NS]])
        for c in m.get("conflicts") or []:
            aname = next((a["name"] for a in m["actions"] if a["id"] == c["action"]), c["action"])
            B.append(("p", f'Conflict about "{aname}": ' + "; ".join(f'{s["ref"].get("source", "")} says "{s["who"]}"' for s in c["statements"])))
    sm = data.get("stateModel")
    if sm and sm.get("transitions"):
        B.append(("h1", "17. State model and transitions"))
        table(["From", "To", "Trigger", "Feature", "Source"], [[t["from"] or "(not stated)", t["to"], t["trigger"] or "not stated", t["featureId"] or "", (t["ref"] or {}).get("source", "")] for t in sm["transitions"]])
        B.append(("bullets", [f'{x["name"]}: {x["kind"]}' for x in sm.get("states") or []] + [g["text"] for g in sm.get("gaps") or []]))
    dep = data.get("dependencies")
    if dep and (dep.get("buildOrder") or dep.get("dependsOn")):
        B.append(("h1", "18. Feature dependencies and build order"))
        B.append(("p", "Suggested order: " + " > ".join(f'{fid} {feats[fid]["name"]}' if fid in feats else fid for fid in dep.get("buildOrder") or []) + (f'   Cycles: {", ".join(dep["cycles"])}' if dep.get("cycles") else "")))
        table(["Feature", "Needs first", "Because"], [[d["feature"], ", ".join(r["feature"] for r in d["requires"]), "; ".join(r["because"] for r in d["requires"])] for d in dep.get("dependsOn") or []] or [[NS, "", ""]])
        if data.get("impacts"):
            table(["From", "Affects", "Through"], [[i["from"], i["to"], i["via"]] for i in data["impacts"]])
    rd = data.get("readiness")
    if rd:
        B.append(("h1", "19. Implementation readiness"))
        table(["Feature", "Readiness", "Blocked by", "Open questions", "Gaps"], [[f'{r["featureId"]} {r["name"]}', r["state"] + (" (roles unconfirmed)" if r.get("rolesDerived") else ""), ", ".join(r["blockedBy"]), ", ".join(r["openQuestions"]), "; ".join(r["gaps"])] for r in rd])
    fs = data.get("featureSpecs")
    if fs:
        B.append(("h1", "20. Specification by area"))
        for s2 in fs:
            B.append(("h2", f'{s2["featureId"]}  {s2["name"]}  ({s2["areasSpecified"]} of {s2["areasTotal"]} areas specified)'))
            table(["Area", "Status", "From the sources", "Gap"], [[a, v["status"], "; ".join(i["text"] for i in v["items"][:3]), "; ".join(g["text"] for g in v["gaps"])] for a, v in s2["areas"].items()])
    q = data.get("requirementQuality")
    if q:
        B.append(("h2", "Requirement quality"))
        B.append(("p", f'{q.get("ok", 0)} requirement(s) show no quality concern; {q.get("vague", 0)} use vague wording, {q.get("compound", 0)} hold more than one requirement, {q.get("notTestable", 0)} state no observable outcome.'))
    ov = data.get("featureOverview")
    if ov:
        B.append(("h1", "22. Feature overview"))
        ap, bo = ov.get("applicationPurpose") or {}, ov.get("businessObjectives") or {}
        B.append(("p", "Application purpose: " + str(ap.get("text") or "Not specified in the supplied sources.")))
        B.append(("p", "Business objectives: " + str(bo.get("text") or "Not specified in the supplied sources.")))
        table(["Role", "Responsibility (source wording)"], [[r.get("role") or "", r.get("text") or ""] for r in ov.get("roleResponsibilities") or []] or [[NS, ""]])
        table(["Feature", "Sub-features", "Requirements"], [[f'{x["featureId"]} {x["name"]}', "; ".join(x.get("subfeatures") or []) or "none", x.get("requirementCount")] for x in ov.get("featuresAndSubfeatures") or []])
    an = data.get("sourceAnomalies")
    if an:
        B.append(("h1", "23. Source anomalies (not questions)"))
        table(["Kind", "Ids", "Source", "Note"], [[a.get("kind"), ", ".join(str(i) for i in a.get("ids") or []), a.get("source"), a.get("note")] for a in an])
    vl = data.get("validation")
    if vl:
        B.append(("h1", "24. Validation gates"))
        table(["Gate", "Status", "Failures"], [[g["gate"], g["status"], "; ".join(g["failures"][:5])] for g in vl.get("gates") or []])
    u = data.get("understanding")
    if u:
        B.append(("h1", "21. Written explanation (checked against the sources)"))
        if u.get("projectOverview"):
            B.append(("p", u["projectOverview"]["text"]))
        for fe in u.get("featureExplanations") or []:
            B.append(("h2", f'{fe["featureId"]}  {feats[fe["featureId"]]["name"] if fe["featureId"] in feats else ""}'))
            B.append(("p", fe["text"] + f'   [{fe["basis"]}]'))
    return B


def discovery_blocks(data, inputs=(), out_of_scope=()):
    """The Word report as blocks: ("h1"|"h2"|"p"|"bullets"|"table", content). A reader sees what is being built, what is established, what is not, and what must be decided; identifiers stay available
    in tables. Every statement is the model's own text; a part with nothing in the sources says so."""
    if not has_model(data):
        return []
    from . import qtext
    B = []
    rank = {"feature": 0, "change request": 1, "screen": 2, "general": 3}
    feats = {f["id"]: f for f in sorted(data.get("features") or [], key=lambda f: rank.get(f["kind"], 4))}       # the document's own features first
    reqs, questions = data.get("requirements") or [], (data.get("clarification") or {}).get("openQuestions") or data.get("openQuestions") or []
    table = lambda head, rows: B.append(("table", [head] + [[_cell(c) for c in r] for r in rows]))
    prio = lambda q: _PRIORITY_ORDER.get(q.get("priority"), 9)
    ask = lambda q: (qtext.crisp(q, str(q.get("question")))[0] or str(q.get("question"))).splitlines()[0]          # the short, direct form of the question
    counts = {k: sum(1 for q in questions if q.get("priority") == k) for k in _PRIORITY_ORDER}
    cls_n = len({r["primaryClass"] for r in reqs})
    B += [("h1", "1. Executive summary"),
          ("p", f'This report covers {len(data.get("sources") or [])} source(s). They contain {len(reqs)} atomic requirement(s) in {len([f for f in feats.values() if f["kind"] != "general"])} feature(s), '
                f'classified into {cls_n} responsibility class(es). {len(questions)} question(s) are open: {counts["Critical"]} Critical, {counts["High"]} High, {counts["Medium"]} Medium, {counts["Low"]} Low.'),
          ("h2", "Decisions that block implementation"),
          ("bullets", [f'{q["id"]} ({q.get("priority")}): {ask(q)}' for q in sorted(questions, key=prio) if q.get("priority") in ("Critical", "High")][:8] or ["No Critical or High question is open."])]
    # No business-problem, business-outcome, document-purpose, actors/roles or scope sections (report standard, 16 Dec 2026): the requirements are presented by
    # feature (section 4). Assumptions and what the sources leave unstated stay, as they change what can be built and tested.
    dp = data.get("documentPurpose") or {}
    B.append(("h1", "2. Assumptions and missing information"))                  # always numbered 1-15: an empty section says so, like every other section of this report
    if not (data.get("derivedAssumptions") or dp.get("missing")):
        B.append(("p", "No assumptions were made and no missing information was identified in the supplied sources."))
    else:
        if data.get("derivedAssumptions"):
            B.append(("h2", "Assumptions made from the structure of the documents (to be confirmed)"))
            B.append(("bullets", [f'{a["id"]}: {a["statement"]} Rule: {a["rule"]} ({a["status"]}; question {a.get("questionId", "")})' for a in data["derivedAssumptions"]]))
        if dp.get("missing"):
            B.append(("h2", "What the sources do not state"))
            B.append(("bullets", dp["missing"]))
    B.append(("h1", "3. Sources reviewed"))
    by_input = {str(i.get("name")): i for i in inputs or [] if isinstance(i, dict)}
    table(["Source", "Kind", "Statements read", "Access status", "Limitations"],
          [[x["name"], x["kind"], x["statements"], (by_input.get(x["name"]) or {}).get("retrieval") or x.get("status", "Read"), x.get("limitations") or (by_input.get(x["name"]) or {}).get("limitations") or "None recorded"]
           for x in data.get("sources") or []])
    B += [("h1", "4. Feature overview")]
    ready = {r["featureId"]: r for r in data.get("readiness") or []}
    if ready:
        table(["No.", "ID", "Feature", "Actors", "Requirements", "Specified", "Readiness", "Open questions"],
              [[f.get("sequence") or "", f["id"], f["name"], f["actors"] or NS, len(f["requirementIds"]), f.get("specifiedness", ""), (ready.get(f["id"]) or {}).get("state", ""), len(f["questionIds"])]
               for f in sorted(feats.values(), key=lambda f: (f.get("sequence") or 10 ** 6, f["id"]))])
    else:
        table(["ID", "Feature", "Kind", "Actors", "Requirements", "Open questions"], [[f["id"], f["name"], f["kind"], f["actors"] or NS, len(f["requirementIds"]), len(f["questionIds"])] for f in feats.values()])
    B.append(("h1", "5. Detailed feature requirements"))
    for f in feats.values():
        B.append(("h2", f'{f["id"]}  {f["name"]}'))
        B.append(("p", "Business purpose: " + (f["purpose"]["text"] if f.get("purpose") else NS + " See the business overview.")))
        B.append(("p", "Actors: " + (", ".join(f["actors"]) if f["actors"] else NS) + "   Sources: " + ", ".join(f["sources"])))
        if "specifiedness" in f:
            trig = f.get("trigger")
            outc = f.get("expectedOutcome")
            B.append(("p", "Where: " + str(f.get("location") or NS) + "   Trigger: " + (trig["text"] if isinstance(trig, dict) else str(trig or NS)) + "   Specified: " + str(f.get("specifiedness"))))
            B.append(("p", "Expected outcome: " + ("; ".join(o["text"] for o in outc) if isinstance(outc, list) and outc else NS)))
            if f.get("inputs"):
                B.append(("p", "Inputs: " + "; ".join(f'{i["label"]} - {i["description"]}' for i in f["inputs"])))
            if f.get("relatedRules"):
                B.append(("p", "Related rules: " + ", ".join(f["relatedRules"])))
            if f.get("steps"):
                B.append(("bullets", [st["text"] for st in f["steps"][:12]]))
        mine = [r for r in reqs if r["featureId"] == f["id"]]
        table(["ID", "Requirement", "Class", "Evidence"], [[r["id"], r["statement"], r["primaryClass"], r["evidenceClass"]] for r in mine] or [[NS, "", "", ""]])
        B.append(("p", "Related questions: " + (", ".join(f["questionIds"]) or "none")))
    B.append(("h1", "6. UI and frontend analysis"))
    for sc in data.get("uiScreens") or []:
        B.append(("h2", f'{sc["id"]}  {sc["name"]}'))
        B.append(("p", "Navigation: " + (", ".join(sc["navigation"]) or NS)))
        table(["Control", "Type", "Default", "Options", "State"], [[c["label"], c["type"], c["default"], c["options"], c["state"]] for c in data.get("uiControls") or [] if c["screenId"] == sc["id"]])
    if not data.get("uiScreens"):
        B.append(("p", "No application screen or mockup was supplied: " + NS))
    rows = [[r["id"], r["statement"], feats[r["featureId"]]["name"] if r["featureId"] in feats else "", r["primaryClass"]] for r in reqs if r["primaryClass"] in ("Backend", "Business Rule")]
    B.append(("h1", "7. Backend analysis"))
    table(["ID", "Requirement", "Feature", "Class"], rows or [[NS, "", "", ""]])
    B.append(("h1", "8. Integrations"))
    table(["ID", "Name", "Purpose", "From", "To", "Errors"], [[i["id"], i["name"], i["purpose"], i["from"], i["to"], i["errors"]] for i in data.get("integrations") or []]
          or [["", "API/integration details were not identified in the supplied sources.", "", "", "", ""]])
    B.append(("h1", "9. Exception handling"))
    table(["ID", "Condition", "Expected response", "User-visible", "Recovery", "Logging"], [[x["id"], x["condition"], x["expectedResponse"], x["userVisible"], x["recovery"], x["logging"]] for x in data.get("exceptionHandling") or []]
          or [["", "No exception handling requirement was identified in the supplied sources.", "", "", "", ""]])
    B.append(("h1", "10. Workflows"))
    for w in data.get("workflows") or []:
        B.append(("h2", f'{w["id"]}  {w["name"]}'))
        B.append(("bullets", [f'{st["kind"]}: {st["text"]}' for st in w["steps"]]))
    if not data.get("workflows"):
        B.append(("p", "No workflow was identified in the supplied sources."))
    B.append(("h1", "11. Data and non-functional analysis"))
    table(["ID", "Requirement", "Class"], [[r["id"], r["statement"], r["primaryClass"]] for r in reqs if r["primaryClass"] in ("Data", "Security", "Non-Functional", "Reporting and Analytics", "Infrastructure and Deployment")]
          or [[NS, "", ""]])
    B.append(("h1", "12. Conflicts and gaps"))
    cons = (data.get("clarification") or {}).get("contradictions") or []
    table(["Kind", "One side", "The other side"], [[c.get("kind"), f'{c["left"].get("id")}: {c["left"].get("text", "")}', f'{c["right"].get("id")}: {c["right"].get("text", "")}'] for c in cons] or [["", "No conflict was found between the supplied sources.", ""]])
    B.append(("h2", "Limitations of this discovery"))
    B.append(("bullets", data.get("limitations") or ["None recorded."]))
    B.append(("h1", "13. Open questions"))
    for fid in sorted({q.get("featureId") for q in questions}, key=lambda x: (x is None, str(x))):
        B.append(("h2", (f'{fid}  {feats[fid]["name"]}' if fid in feats else "Not tied to one feature")))
        table(["ID", "Priority", "Type", "Question", "What the sources already say", "What is missing"],
              [[q["id"], q.get("priority"), q.get("classification"), str(q.get("question")) if not qtext.crisp(q, str(q.get("question")))[0] else qtext.crisp(q, str(q.get("question")))[0],
                str(q.get("existingInformation"))[:320], str(q.get("gap"))[:240]]
               for q in sorted(questions, key=prio) if q.get("featureId") == fid])
    B.append(("h1", "14. Coverage and traceability"))
    cov = data.get("coverage") or {}
    table(["Area", "Items found", "Status"], [[a["area"], a["found"], a["status"]] for a in cov.get("areas") or []])
    B.append(("p", cov.get("denominator", "")))
    B.append(("p", f'The full source-to-feature-to-requirement-to-question table has {len(data.get("traceability") or [])} row(s); it is in the Excel register "Discovery - Traceability".'))
    B.append(("h1", "15. Recommendations"))
    rec = [r["statement"] for r in reqs if r["evidenceClass"] == "Recommended"]
    B.append(("bullets", rec or ["No recommendation was found in the supplied sources. Recommendations are never presented as requirements."]))
    return B + _understanding_blocks(data, feats)
