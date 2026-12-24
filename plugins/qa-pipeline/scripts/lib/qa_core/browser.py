"""Claude-in-Chrome integration contract.

This module does NOT drive a browser: the browser is driven by Claude through the already-configured
claude-in-chrome tools (the plugin ships no second browser implementation). What lives here is the part that
must be deterministic and honest:

  * plan_for(url)       the ordered tool steps Claude must perform for that URL type;
  * ingest(evidence)    validates the evidence file Claude wrote after really using the browser, computes the
                        status that evidence actually PROVES, and normalizes it into a `ui-design` artifact.

Status ladder (each rung needs its own proof; none implies the next):
  URL_RECEIVED < URL_OPENED < PAGE_INSPECTED < UI_EXTRACTED < ANALYSIS_COMPLETED
ANALYSIS_COMPLETED is never produced here: only a skill that analysed the extracted artifact sets it
(`mark_analysed`). Evidence marked source="mock" is accepted for automated tests but is flagged `mocked`,
gets `real: false`, and can never be reported as a real browser inspection.
"""
import datetime
import json
import os

from . import chronology, model
from .evidence import classify_ui_item, open_questions_for
from .urls import classify_url

LADDER = ["URL_RECEIVED", "URL_OPENED", "PAGE_INSPECTED", "UI_EXTRACTED", "ANALYSIS_COMPLETED"]
AUTH_REQUIRED = "AUTH_REQUIRED"
REAL_SOURCE = "claude-in-chrome"
REAL_SOURCES = (REAL_SOURCE, "playwright-mcp")     # F-03: the skill verifies selectors with Playwright MCP too; its evidence is real browser evidence (tabId optional: MCP may not expose one)

TOOLS = {
    "context": "mcp__claude-in-chrome__tabs_context_mcp",
    "open": "mcp__claude-in-chrome__tabs_create_mcp",
    "navigate": "mcp__claude-in-chrome__navigate",
    "read": "mcp__claude-in-chrome__read_page",
    "text": "mcp__claude-in-chrome__get_page_text",
    "find": "mcp__claude-in-chrome__find",
    "shot": "mcp__claude-in-chrome__computer (action: screenshot)",
}


TICKET_NOTE = ("Ticket, work item or wiki page: it holds requirements, not a screen, and the plugin uses no token. Read it in the signed-in tab (ask the user to sign in if a wall appears), copy the page's own text "
               "(description, acceptance criteria, comments, attachment names, linked items) into one work-item_<id>.md document and pass that file; steps 5-8 below do not apply. See UI-AND-URLS.md section 4.")


def plan_for(url):
    """Steps Claude performs with the claude-in-chrome tools. Pure planning: nothing is opened here."""
    info = classify_url(url)
    if not info["valid"]:
        return {"url": url, "executable": False, "info": info, "steps": [], "reason": "; ".join(info["problems"])}
    steps = [
        f"1. Call {TOOLS['context']} first to see the user's tabs; reuse the existing browser session. If a tab already shows this origin and the user wants it used, reuse it, otherwise open a new tab with {TOOLS['open']}.",
        f"2. {TOOLS['navigate']} to {info['url']}. Record tabId, final URL and page title: that is the proof for URL_OPENED.",
        "3. If the page is a sign-in/permission wall, STOP and ask the user to sign in in that browser tab (or to export the design). Never type credentials, never bypass access. Record authRequired=true.",
        f"4. Inspect: {TOOLS['read']} (accessibility tree: roles, labels, fields, buttons, navigation), {TOOLS['text']} for visible text, {TOOLS['find']} for specific controls. Record what is actually returned: that is the proof for PAGE_INSPECTED.",
        f"5. Capture visual evidence with {TOOLS['shot']} and save the screenshot path in the evidence file.",
        "6. List EVERY primary navigation entry (sidebar, top menu, tabs) in the first page's `navigation`, then open each one and record it as its own page (its own elements, visibleText and screenshot). `browser-ingest` reports every listed screen that has no page of its own. An unlabeled menu button is still a screen: open it and name it from what it shows.",
        "7. For each screen, use its safe controls and record what you SEE: open a menu or dialog, switch a tab, view details, change a filter or viewpoint. Record each as an interaction with `observed`. Never press Save, Submit, Approve, Delete or any control that changes data in a live application, and never trigger JavaScript alerts; leave such controls untried (they are reported as 'not observed', never guessed).",
        "8. Write the evidence file (schema in browser.py docstring / skills/ui-input) and run: qa_core.py browser-ingest <evidence.json>. Read its `coverage`: screens not read and controls never tried are listed; go back and read them, or tell the user what was left out.",
    ]
    note = {
        "figma": "Figma: prototypes expose interactions only by clicking through; a single frame is not the whole application. Read frame names from the layers panel/page text.",
        "balsamiq": "Balsamiq Cloud: read control labels from the rendered mockup; sample text is placeholder content, not requirements.",
        "lucidchart": "Lucidchart on the web: the diagram is a canvas; read it page by page from the signed-in tab (screenshots and any text the tools return), or ask the person for a PDF, SVG or VSDX export, which `architecture <file>` reads exactly.",
        "visio": "Visio on the web / Microsoft 365: canvas content may not be in the accessibility tree; if text is not returned, take screenshots and analyse them visually, or ask for a PDF/SVG/VSDX export.",
        "microsoft365": "Microsoft 365: usually needs the user's sign-in; page/slide/sheet references come from the visible navigation.",
        "sharepoint": "SharePoint: usually needs the user's sign-in; preserve library/page names as references.",
        "drawio": "draw.io: the .drawio/.svg export is parsed exactly by the file adapter; prefer it.",
        "jira": TICKET_NOTE, "confluence": TICKET_NOTE, "ado": TICKET_NOTE,
    }.get(info["type"], "")
    return {"url": info["url"], "executable": True, "info": info, "steps": steps, "note": note,
            "evidenceSchema": EVIDENCE_SCHEMA}


EVIDENCE_SCHEMA = {
    "url": "<requested URL>", "source": "claude-in-chrome (or playwright-mcp when read with the Playwright MCP tools: then no tabId)", "tabId": 123, "openedAt": "ISO time", "finalUrl": "...", "title": "...",
    "label": "a short name for this source as the person knows it, e.g. 'Running app' or 'Mockup' (used to tell two sources apart in the report)",
    "authRequired": False,
    "pages": [{"name": "Login", "url": "...", "screenshot": "path/to/login.png", "textChars": 1200, "navigation": ["Home", "Settings"],
               "visibleText": "optional: the visible text of the screen (get_page_text), kept so status labels, empty states and messages can be analysed",
               "elements": [{"role": "textbox", "label": "Email", "type": "email", "placeholder": "name@example.com", "required": True,
                             "state": "enabled", "text": "", "value": "optional: the CURRENT / default value actually shown (a selected filter, a pre-filled field)",
                             "options": ["optional: the choices actually listed"], "tags": ["optional: a badge or marker printed on the control, e.g. NEW"], "selector": "optional, only if actually observed", "documentedText": "optional visible message or annotation"}]}],
    "interactions": [{"page": "Login", "control": "the control that was used", "action": "click", "observed": "optional: what ACTUALLY happened (omit it when nothing was observed)",
                      "performed": True, "pageUrl": "...", "evidenceRef": "screenshot or evidence reference", "timestamp": "ISO time"}],
    "_rules": "Interactions are recorded only after they were PERFORMED; `observed` is only what was seen, read from the capture taken AFTER the action (check that the screen shows what you are about to write, and name that capture in `evidenceRef`); an `observed` with no `evidenceRef` is reported as not tied to a capture. Field names are exactly these: an interaction that uses other names (target, result, screen ...) is reported as malformed, never guessed.",
}
INTERACTION_FIELDS = {"page", "control", "action", "observed", "performed", "pageUrl", "evidenceRef", "timestamp"}
ELEMENT_FIELDS = {"role", "label", "type", "placeholder", "required", "state", "text", "selector", "documentedText", "value", "options", "controlId", "tags"}
LEGACY_FIELD = {"target": "control", "element": "control", "result": "observed", "outcome": "observed", "screen": "page"}


def validate_evidence(ev):
    """The ONE schema check, used by the producer's guide (browser-plan) and by ingest. Returns (malformed, warnings): each {where, record, reason}.
    `malformed` records are NOT used (and are reported); `warnings` are fields that are ignored or suspicious in a record that is still used. Nothing is repaired or guessed."""
    bad, warn = [], []
    pages = ev.get("pages")
    if pages is not None and not isinstance(pages, list):
        bad.append({"where": "pages", "record": "", "reason": "`pages` must be a list"})
        pages = []
    names = set()
    for pi, p in enumerate(pages or []):
        if not isinstance(p, dict):
            bad.append({"where": f"pages[{pi}]", "record": str(p)[:60], "reason": "a page must be an object"})
            continue
        if not (p.get("name") or p.get("url")):
            bad.append({"where": f"pages[{pi}]", "record": "", "reason": "a page needs a `name` or a `url`"})
            continue
        names.add(str(p.get("name") or p.get("url")))
        if p.get("elements") is not None and not isinstance(p["elements"], list):
            bad.append({"where": f"pages[{pi}].elements", "record": "", "reason": "`elements` must be a list"})
            continue
        for ei, el in enumerate(p.get("elements") or []):
            where = f"pages[{pi}].elements[{ei}]"
            if not isinstance(el, dict):
                bad.append({"where": where, "record": str(el)[:60], "reason": "an element must be an object"})
            elif not (str(el.get("label") or "").strip() or str(el.get("text") or "").strip()):
                bad.append({"where": where, "record": str(el.get("role") or ""), "reason": "an element needs a `label` or `text` (what the control is called)"})
            else:
                extra = sorted(set(el) - ELEMENT_FIELDS)
                if extra:
                    warn.append({"where": where, "record": str(el.get("label") or el.get("text")), "reason": "unknown field(s) ignored: " + ", ".join(extra)})
    known_controls = {_norm(e.get("label") or e.get("text")) for p in (pages or []) if isinstance(p, dict) for e in (p.get("elements") or []) if isinstance(e, dict)}
    known_controls |= {_norm(n.get("label") if isinstance(n, dict) else n) for p in (pages or []) if isinstance(p, dict) for n in (p.get("navigation") or [])}
    known_controls.discard("")
    for ii, it in enumerate(ev.get("interactions") or []):
        where = f"interactions[{ii}]"
        if not isinstance(it, dict):
            bad.append({"where": where, "record": str(it)[:60], "reason": "an interaction must be an object"})
            continue
        legacy = {k: LEGACY_FIELD[k] for k in it if k in LEGACY_FIELD and LEGACY_FIELD[k] not in it}
        label = f"{it.get('action') or ''} {it.get('control') or it.get('target') or ''}".strip()
        if legacy:
            bad.append({"where": where, "record": label, "reason": "uses field(s) " + ", ".join(f"`{k}` (the schema field is `{v}`)" for k, v in legacy.items())})
            continue
        missing = [f for f in ("page", "action") if not str(it.get(f) or "").strip()]
        if missing:
            bad.append({"where": where, "record": label, "reason": "missing " + " and ".join(f"`{m}`" for m in missing)})
            continue
        if it.get("performed") is False:
            bad.append({"where": where, "record": label, "reason": "an interaction that was not performed is not evidence" + ("; it cannot have an observed result" if str(it.get("observed") or "").strip() else "; leave it out")})
            continue
        if it.get("observed") is not None and not isinstance(it["observed"], str):
            bad.append({"where": where, "record": label, "reason": "`observed` must be text"})
            continue
        extra = sorted(set(it) - INTERACTION_FIELDS)
        if extra:
            warn.append({"where": where, "record": label, "reason": "unknown field(s) ignored: " + ", ".join(extra)})
        if names and str(it["page"]) not in names:
            warn.append({"where": where, "record": label, "reason": f"`page` '{it['page']}' is not one of the recorded pages"})
        ctl = _norm(it.get("control"))
        if ctl and known_controls and not any(ctl in k or k in ctl for k in known_controls):
            warn.append({"where": where, "record": label, "reason": f"`control` '{it.get('control')}' is not a control or navigation entry recorded on any page: it cannot be tied to the screen"})
    return bad, warn


CHOICE_ROLES = {"combobox", "listbox", "select", "radiogroup"}
TABLE_ROLES = {"table", "grid", "treegrid"}
INTERACTIVE_ROLES = {"button", "link", "tab", "menuitem", "checkbox", "switch", "radio"}


def _norm(text):
    """Lower-case letters and digits only; a breadcrumb ('Core / Reviews') or a label with a caption ('Reviews (Developer workbench)') is reduced to its screen name."""
    t = str(text or "").split("/")[-1].split("(")[0]
    return "".join(c for c in t.lower() if c.isalnum())


def _same_screen(a, b):
    a, b = _norm(a), _norm(b)
    return len(a) >= 3 and len(b) >= 3 and (a == b or a in b or b in a)


def coverage(ev):
    """How much of the application the evidence really covers, from the evidence alone (nothing is opened here).

    * screens listed in any page's `navigation` that have no recorded page of their own are `screensNotRead`;
    * a single recorded page is reported (`singleScreen`): the capturer must list the primary navigation entries, or say the app has one screen;
    * pages whose buttons/tabs/menu items/links were never used have `untried` controls: what they do is then NOT observed (a control is 'tried' when an interaction names it).
    Returns {screensRecorded, screensListed, screensNotRead, singleScreen, pages: [{page, controls, tried, untried}], warnings}. Warnings are plain sentences."""
    pages = [p for p in (ev.get("pages") or []) if isinstance(p, dict) and (p.get("name") or p.get("url"))]
    names = [str(p.get("name") or p.get("url")) for p in pages]
    listed, seen = [], set()
    for p in pages:
        tabs = [str(e.get("label") or e.get("text") or "") for e in (p.get("elements") or []) if isinstance(e, dict) and str(e.get("role") or "").lower() == "tab"]
        for nav in p.get("navigation") or []:
            label = str(nav.get("label") if isinstance(nav, dict) else nav or "").strip()
            if any(_same_screen(label, t) for t in tabs):                 # a tab inside a screen or dialog is a state of that page, not another screen (its use is checked below)
                continue
            if label and _norm(label) and _norm(label) not in seen:
                seen.add(_norm(label))
                listed.append(label)
    not_read = [n for n in listed if not any(_same_screen(n, name) for name in names)]
    inters = [i for i in (ev.get("interactions") or []) if isinstance(i, dict) and i.get("performed") is not False]
    per_page = []
    used = [str(i.get("control") or "") for i in inters]                  # a control counts as used wherever the click was filed (a bell in the header lives on every screen)
    for p, name in zip(pages, names):
        controls = [str(e.get("label") or e.get("text") or "") for e in (p.get("elements") or []) if isinstance(e, dict) and str(e.get("role") or "").lower() in INTERACTIVE_ROLES]
        controls = [c for c in controls if c.strip()]
        untried = [c for c in controls if not any(_norm(c) and _norm(c) in _norm(u) for u in used)]
        els = [e for e in (p.get("elements") or []) if isinstance(e, dict)]
        no_options = [str(e.get("label") or "") for e in els if str(e.get("role") or "").lower() in CHOICE_ROLES and not e.get("options")]
        no_columns = [str(e.get("label") or "") for e in els if str(e.get("role") or "").lower() in TABLE_ROLES and not e.get("text")]
        per_page.append({"page": name, "controls": len(controls), "tried": len(controls) - len(untried), "untried": untried, "noOptions": no_options, "tablesWithoutColumns": no_columns})
    warnings = []
    untied = [i for i in inters if str(i.get("observed") or "").strip() and not str(i.get("evidenceRef") or "").strip()]
    if untied:
        warnings.append(f"{len(untied)} observed interaction(s) name no capture (`evidenceRef`), so what was seen cannot be checked against a screenshot: " + ", ".join(str(i.get("control") or "") for i in untied[:6]) + (" ..." if len(untied) > 6 else ""))
    if len(pages) == 1 and not not_read:
        warnings.append("only one screen was recorded: list the application's primary navigation entries in `navigation` and read each one, or state that the application has a single screen")
    if not_read:
        warnings.append(f"{len(not_read)} screen(s) listed in the navigation were not read: " + ", ".join(not_read[:8]) + (" ..." if len(not_read) > 8 else "") + ". Open each and record it as its own page")
    for row in per_page:
        if row["controls"] and not row["tried"]:
            warnings.append(f"no control was used on '{row['page']}' ({row['controls']} button/tab/menu control(s)): what they do is not observed")
    for row in per_page:
        if row["noOptions"]:
            warnings.append(f"'{row['page']}': the options of {len(row['noOptions'])} dropdown(s) were not recorded ({', '.join(row['noOptions'][:6])}): open each list and record every option")
        if row["tablesWithoutColumns"]:
            warnings.append(f"'{row['page']}': the columns of {len(row['tablesWithoutColumns'])} table(s) were not recorded ({', '.join(row['tablesWithoutColumns'][:6])}): put the column headings in the table's `text`")
    return {"screensRecorded": len(pages), "screensListed": len(listed), "screensNotRead": not_read, "singleScreen": len(pages) == 1, "pages": per_page, "warnings": warnings}


def achieved_status(ev):
    """(status, real, problems): the highest rung the evidence proves."""
    problems = []
    mocked = ev.get("source") == "mock"
    if ev.get("source") == "html-file":                                   # a mockup read from its HTML: the page content was read, no browser was opened
        if any(p.get("elements") for p in ev.get("pages") or []):
            return "UI_EXTRACTED", True, []
        return "PAGE_INSPECTED", True, ["no controls were found in the HTML"]
    if ev.get("source") not in (*REAL_SOURCES, "mock"):
        problems.append(f"source must be one of {', '.join(REAL_SOURCES)} (or 'mock' in tests), got {ev.get('source')!r}")
        return "URL_RECEIVED", False, problems
    status = "URL_RECEIVED"
    opened = (ev.get("tabId") is not None or ev.get("source") == "playwright-mcp") and (ev.get("finalUrl") or ev.get("title")) and ev.get("openedAt")
    if not opened:
        problems.append("no proof the URL was opened (tabId, finalUrl or title, openedAt)")
        return status, not mocked, problems
    status = "URL_OPENED"
    if ev.get("authRequired") and not any((p.get("elements") or p.get("textChars")) for p in ev.get("pages", [])):
        return AUTH_REQUIRED, not mocked, problems + ["sign-in or permission required and content was not reachable: ask the user to sign in in the browser tab or provide an export"]
    pages = ev.get("pages") or []
    if not any(p.get("elements") or p.get("textChars") for p in pages):
        problems.append("no page content (elements or text) was recorded, so the page is not shown as inspected")
        return status, not mocked, problems
    status = "PAGE_INSPECTED"
    if any(p.get("elements") for p in pages):
        status = "UI_EXTRACTED"
    else:
        problems.append("text was read but no UI elements were recorded, so UI is not shown as extracted")
    return status, not mocked, problems


def keep_screenshot(path, keep_dir):
    """Copy a screenshot into <keep_dir>/evidence/ under a name made from its content hash, so the evidence travels with the run (a temp folder disappears). The same image is stored
    once. Returns {path, evidenceRef, sha256, originalPath, bytes} (the stable location and the original one), or None when the file does not exist: nothing is invented."""
    import hashlib
    import shutil
    if not path or not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    sha = h.hexdigest()
    folder = os.path.join(keep_dir, "evidence")
    os.makedirs(folder, exist_ok=True)
    name = f"{sha[:16]}{os.path.splitext(path)[1].lower() or '.img'}"          # named by content: identical images are one file whatever they were called
    dest = os.path.join(folder, name)
    if not os.path.isfile(dest):                                      # identical content is never copied twice
        shutil.copy2(path, dest)
    return {"path": os.path.abspath(dest), "evidenceRef": f"evidence/{name}", "sha256": sha, "originalPath": path, "bytes": os.path.getsize(dest)}


def ingest(evidence_path_or_dict, keep_dir=None):
    """Validate browser evidence and normalize it. Returns {'artifact', 'status', 'real', 'problems'}. With keep_dir the screenshots are kept inside that folder (see keep_screenshot)."""
    ev, written_at = evidence_path_or_dict, None
    if not isinstance(ev, dict):
        written_at = os.path.getmtime(ev)
        with open(ev, encoding="utf-8-sig") as handle:
            ev = json.load(handle)
    malformed, warnings = validate_evidence(ev)
    bad_at = {m["where"] for m in malformed}
    captured = [p["capturedAt"] for p in ev.get("pages", []) if isinstance(p, dict) and p.get("capturedAt")]
    captured += [os.path.getmtime(p["screenshot"]) for p in ev.get("pages", []) if isinstance(p, dict) and p.get("screenshot") and os.path.isfile(p["screenshot"])]
    # The tool, not the model, owns the clock. A missing or contradictory openedAt is never a failure and never a reason to ask the model for another time:
    # it is replaced by the evidence file's own write time (or now) and the correction is reported as a note, so the model has no reason to invent a time.
    chrono = chronology.check_evidence(ev.get("openedAt"), written_at, captured=captured)    # contradictory times are reported, never accepted silently
    corrections = list(chrono)
    if chrono or not ev.get("openedAt"):
        stamp = chronology.parse(written_at) or datetime.datetime.now()
        if not ev.get("openedAt"):
            corrections.append("openedAt was not given: the time the evidence was recorded is used")
        corrected = stamp.isoformat(timespec="seconds")
        corrections.append(f"openedAt replaced by the recorded time {corrected}")
        ev = dict(ev, openedAt=corrected)
    status, real, problems = achieved_status(ev)
    if malformed:
        problems.append(f"{len(malformed)} malformed evidence record(s) were NOT used: " + "; ".join(f"{m['where']} ({m['reason']})" for m in malformed[:5]) + (" ..." if len(malformed) > 5 else ""))
    info = classify_url(ev.get("finalUrl") or ev.get("url", ""))
    art = model.new_artifact(ev.get("title") or ev.get("url", "browser-evidence"), {"kind": "url", "url": ev.get("url", ""), "finalUrl": ev.get("finalUrl", "")}, "url", "ui-design")
    art["meta"].update(url=info, browserEvidence={"source": ev.get("source"), "tabId": ev.get("tabId"), "openedAt": ev.get("openedAt"), "title": ev.get("title"), "label": ev.get("label") or "",
                                                  "ingestedAt": datetime.datetime.now().isoformat(timespec="seconds"), "timeCorrections": corrections},
                       mocked=not real, malformed=malformed, evidenceWarnings=warnings)
    art["status"].update(urlStatus=status, stage="EXTRACTED" if status == "UI_EXTRACTED" else status, ok=status in ("PAGE_INSPECTED", "UI_EXTRACTED"))
    if not real:
        model.limit(art, "MOCKED browser evidence: this is a test fixture, not a real browser inspection")
    for p in problems:
        model.limit(art, p, ["pass an export (PDF/PNG/SVG)", "sign in in the browser tab and retry"] if status in (AUTH_REQUIRED, "URL_OPENED") else ())
    for pi, page in enumerate(ev.get("pages", [])):
        if not isinstance(page, dict) or f"pages[{pi}]" in bad_at or f"pages[{pi}].elements" in bad_at:
            continue
        ref = {"screen": page.get("name") or page.get("url", ""), "url": page.get("url", "")}
        model.add_unit(art, str(page.get("name") or page.get("url", "")), ref, "screen", url=page.get("url", ""), textChars=page.get("textChars", 0))      # a visited screen is evidence even when it has no controls
        if str(page.get("visibleText") or "").strip():
            model.add_unit(art, str(page["visibleText"])[:20000], ref, "pagetext")
        if page.get("screenshot"):
            kept = keep_screenshot(page["screenshot"], keep_dir) if keep_dir else None
            if kept:
                model.add_unit(art, f"Screenshot of {ref['screen']}", ref, "screenshot", exists=True, **kept)
            else:
                model.add_unit(art, f"Screenshot of {ref['screen']}", ref, "screenshot", path=page["screenshot"], exists=os.path.isfile(page["screenshot"]))
        for nav in page.get("navigation", []) or []:
            model.add_unit(art, nav.get("label") if isinstance(nav, dict) else nav, ref, "navigation", evidenceClass="visual-observation")
        for ei, el in enumerate(page.get("elements", []) or []):
            if f"pages[{pi}].elements[{ei}]" in bad_at:
                continue
            cls = classify_ui_item(el)
            label = el.get("label") or el.get("text") or el.get("placeholder") or ""
            model.add_unit(art, label, ref, "element", role=el.get("role", ""), type=el.get("type", ""), required=bool(el.get("required")),
                           state=el.get("state", ""), placeholder=el.get("placeholder", ""), selector=el.get("selector", ""),
                           documentedText=el.get("documentedText", ""), value=el.get("value", ""), options=list(el.get("options") or []), tags=[str(t) for t in (el.get("tags") or [])], controlId=el.get("controlId", ""), detail=el.get("text", ""),
                           evidenceClass=cls["class"], reason=cls["reason"])
    for ii, it in enumerate(ev.get("interactions", []) or []):
        if f"interactions[{ii}]" in bad_at:
            continue
        observed = str(it.get("observed") or "").strip()
        action, control = str(it["action"]).strip(), str(it.get("control") or "").strip()
        model.add_unit(art, f"{action} {control}".strip() + (f" -> {observed}" if observed else ""), {"screen": it["page"], "url": it.get("pageUrl", "")}, "interaction",
                       control=control, action=action, observed=observed, performed=True, pageUrl=it.get("pageUrl", ""), evidenceRef=it.get("evidenceRef", ""),
                       timestamp=it.get("timestamp") or "", evidenceClass="documented-ui-behavior" if observed else "visual-observation")
    art["meta"]["openQuestions"] = open_questions_for(art["units"])
    cov = coverage(ev) if real and ev.get("source") != "html-file" else {"warnings": []}                      # a mocked fixture is not a capture, so it is not judged for completeness
    art["meta"]["coverage"] = cov
    for w in cov["warnings"]:
        model.limit(art, "UI coverage: " + w)
    return {"artifact": art, "status": status, "real": real, "problems": problems, "corrections": corrections, "coverage": cov}


def mark_analysed(artifact, skill):
    """Only a skill that analysed the extracted artifact may call this; it requires UI_EXTRACTED or an artifact from files."""
    cur = artifact["status"].get("urlStatus")
    if artifact["origin"]["kind"] == "url" and cur != "UI_EXTRACTED":
        raise ValueError(f"cannot mark analysis completed: URL status is {cur}, not UI_EXTRACTED")
    artifact["status"]["urlStatus"] = "ANALYSIS_COMPLETED"
    artifact["status"].setdefault("analysedBy", []).append(skill)
    return artifact
