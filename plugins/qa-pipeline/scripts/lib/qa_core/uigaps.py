"""UI evidence analysis for Requirements Discovery: which business decisions does the observed UI leave open?

This module is part of the discovery pipeline, not a second question engine. It reads the UI records (controls, navigation, interactions, screen text) and returns
  * observations  - the UI observation inventory (what was seen, how it was classified, where it came from), and
  * gaps          - candidate missing decisions, grouped by screen / role / workflow, each with what is known, what is unknown, why it matters and its evidence.
The gaps are handed to classify._questions, the ONE question engine, which resolves them against the confirmed rules of the other sources (resolved / partially resolved / open),
types them (missing-decision, partially-resolved), de-duplicates them and numbers them with every other question.

Principles (all generic: vocabulary is ordinary English, never an application's own labels):
  * an observation is never a requirement; a visible control proves that the control exists, not what it does;
  * a gap is raised only for something the evidence actually shows (a role switcher, an action control, a filter with a recorded default, ...); nothing is asked about what is not there;
  * behaviour the evidence documents (a performed interaction with an observed result, or text shown by the UI itself) is known, not asked again;
  * one question per decision, not per control; the same decision on several screens is ONE question that lists every screen.
"""
import re

UI_TYPES = ("ui-element", "ui-navigation", "ui-interaction", "ui-pagetext", "ui-screen")

# Ordinary English vocabularies used to RECOGNISE what kind of thing a label is. They name no application, role or status of any particular project.
ROLE_NOUNS = {"developer", "reviewer", "manager", "admin", "administrator", "approver", "owner", "lead", "client", "customer", "user", "analyst", "tester", "engineer", "viewer",
              "editor", "operator", "member", "guest", "supervisor", "coordinator", "stakeholder", "peer", "author", "requester", "auditor", "contributor", "moderator", "agent", "buyer", "seller"}
ACTION_VERBS = {"accept", "activate", "add", "adjust", "allocate", "approve", "archive", "assign", "attach", "block", "book", "cancel", "change", "check", "claim", "clone", "close", "complete",
                "configure", "confirm", "connect", "copy", "create", "deactivate", "decline", "delegate", "delete", "deploy", "detach", "disable", "dispatch", "download", "duplicate", "edit",
                "enable", "enroll", "escalate", "export", "finish", "flag", "follow", "forward", "generate", "grant", "hold", "import", "initiate", "invite", "join", "launch", "link", "lock", "mark",
                "merge", "move", "mute", "notify", "open", "order", "pause", "pin", "place", "post", "print", "process", "promote", "publish", "purchase", "raise", "reassign", "recall",
                "refund", "register", "reject", "release", "remove", "rename", "reopen", "reply", "request", "reserve", "resolve", "restore", "resubmit", "resume", "retry", "return", "revert",
                "review", "revoke", "run", "save", "scan", "schedule", "send", "share", "sign", "skip", "snooze", "split", "start", "stop", "submit", "subscribe", "suspend", "sync", "tag", "take",
                "transfer", "unassign", "unlink", "unlock", "update", "upload", "verify", "void", "withdraw"}
NOT_AN_ACTION = {"close", "cancel", "ok", "back", "next", "previous", "prev", "more", "menu", "show", "hide", "expand", "collapse", "reset", "clear", "apply", "refresh"}
STATUS_PHRASES = ["not started", "in progress", "completed", "pending", "approved", "rejected", "draft", "submitted", "closed", "cancelled", "canceled", "failed", "blocked", "overdue",
                  "awaiting", "on hold", "changes requested", "in review", "under review", "resolved", "expired", "paused", "declined", "reopened", "archived", "done", "open", "active", "inactive"]
NOTIFY = re.compile(r"(?i)\b(notif\w*|alerts?|bell|unread|badge|inbox|reminders?|warning)\b|\b\d+\s+(?:new|unread)\b")
DATE_LABEL = re.compile(r"(?i)\b(date|range|period|from|until|since|month|year|week|day|time)\b")
RESET_LABEL = re.compile(r"(?i)^\s*(reset|clear)\b")
SEARCH_LABEL = re.compile(r"(?i)\b(search|find)\b")
PAGER = re.compile(r"(?i)\b(page size|page number|first page|last page|next page|previous page|rows per page|items per page)\b")      # pagination controls: not filters, inputs or actions of the business
NOT_ROLE_WORDS = {"stage", "stages", "flow", "feedback", "review", "request", "requests", "queue"}                                    # "In Peer Stage", "Peer Review", "Client Feedback" name a stage or a flow, not a person's role
SORT_LABEL = re.compile(r"(?i)\b(sort|order by)\b")
GENERIC_DEFAULT = re.compile(r"(?i)^\s*(all\b.*|any\b.*|none|select\b.*|choose\b.*|--.*|)\s*$")
INPUT_ROLES = {"textbox", "textarea", "spinbutton", "input", "datepicker", "checkbox", "radio", "switch", "slider", "file"}
ACTION_ROLES = {"button", "link", "menuitem", "icon"}
SWITCH_ROLES = {"button", "toggle", "tab", "radio", "link", "menuitem", "option"}
FILTER_ROLES = {"combobox", "select", "listbox"}


def _screen(r):
    return str((r.get("ref") or {}).get("screen") or "Application").strip() or "Application"


def _f(r):
    return r.get("fields") or {}


_ROW_ID = re.compile(r"(?:\s*[-#:]?\s*\b[A-Z]{2,6}-?\d+\b|\s*#\d+\b)+\s*$")


def _label(r):
    s = str(r.get("text") or r.get("title") or "").strip()
    return _ROW_ID.sub("", s).strip() or s                   # "Edit review PBI-5501" -> "Edit review": the record id is data, not the control's name


def _words(s):
    return re.findall(r"[A-Za-z]+", str(s).lower())


def _role(r):
    return str(_f(r).get("role") or "").lower()


def _key(labels):
    return frozenset(str(x).strip().lower() for x in labels)


def _list(labels, limit=8):
    shown = [f'"{x}"' for x in labels[:limit]]
    return ", ".join(shown) + (f" and {len(labels) - limit} more" if len(labels) > limit else "")


class _Phrase(str):
    def capitalize(self):                                   # first letter only: str.capitalize() would lower-case the screen names
        return _Phrase(self[:1].upper() + self[1:])


def _where(screens):
    s = sorted(screens)
    return _Phrase(("the " + s[0] + " screen") if len(s) == 1 else "the " + ", ".join(s[:-1]) + " and " + s[-1] + " screens")


def _obs_of(r):
    return {"id": r["id"], "screen": _screen(r), "role": _role(r) or r["type"].replace("ui-", ""), "label": _label(r)[:120], "evidenceClass": _f(r).get("evidenceClass", ""),
            "origin": _f(r).get("uiOrigin", ""), "evidenceRef": _f(r).get("evidenceRef", ""), "evidenceFile": r.get("source", "")}


# Natural phrasings a business rule would use for each topic: the question engine matches word SEQUENCES, so a topic is tried under each phrasing and the strongest match wins.
ALTS = {"status": ["status transitions", "status meanings", "workflow statuses"], "filters": ["filter defaults", "default filter", "filter behaviour"],
        "notifications": ["notification events", "notification triggers"], "validation": ["input validation", "validation rules", "error messages"],
        "navigation": ["screen navigation", "navigation destinations"]}
_AGREE = {"show(s)": ("shows", "show"), "offers": ("offers", "offer"), "has": ("has", "have")}


def _grammar(text):
    """The verb after a screen phrase agrees with it: "the Reviews screen shows", "the Reviews and My Work screens show"."""
    def fix(m):
        one, many = _AGREE[m.group(3)]
        return f"{m.group(1)}{m.group(2)} {one if m.group(2) == 'screen' else many}"
    return re.sub(r"(\b[^.:;]*?)(screens?) (show\(s\)|offers|has)(?=\s)", fix, text)


def observations(ui):
    """The UI observation inventory: every observed control / navigation entry / performed interaction, with its classification and provenance. An observation is NOT a requirement."""
    out = []
    for r in ui:
        if r["type"] not in ("ui-element", "ui-navigation", "ui-interaction", "ui-pagetext"):
            continue
        d = _f(r)
        cls = d.get("evidenceClass", "")
        documented = bool(d.get("documentedText")) or (r["type"] == "ui-interaction" and bool(d.get("observed")))
        out.append({"id": r["id"], "screen": _screen(r), "kind": ("interaction" if r["type"] == "ui-interaction" else "navigation" if r["type"] == "ui-navigation" else "screen text" if r["type"] == "ui-pagetext" else (_role(r) or "element")),
                    "label": (f"visible text of {_screen(r)}" if r["type"] == "ui-pagetext" else _label(r))[:160], "observed": _label(r) if r["type"] == "ui-interaction" else "", "value": str(d.get("value") or ""),
                    "classification": "Inferred Behaviour" if cls in ("inferred-behavior", "unconfirmed-assumption") else "UI Observation",
                    "evidenceClass": cls, "behaviourDocumented": documented, "origin": d.get("uiOrigin", ""), "observedAt": d.get("observedAt", ""),
                    "evidenceFile": r.get("source", ""), "evidenceRef": d.get("evidenceRef", "") or d.get("timestamp", ""), "performed": bool(d.get("performed")) if r["type"] == "ui-interaction" else None,
                    "note": "a visible control or observed result: it is evidence of what exists, not a requirement and not proof of live behaviour" if d.get("uiOrigin") != "live-application"
                            else "observed in the live application at the time of the evidence; not a requirement"})
    return out


def analyse(recs):
    """-> {"observations", "gaps", "limitations", "evidence"}. Pure: nothing is written, nothing is invented."""
    ui = [r for r in recs if r["type"] in UI_TYPES]
    mal = [r for r in recs if r["type"] == "ui-malformed"]
    if not ui and not mal:
        return {"observations": [], "gaps": [], "limitations": [], "evidence": []}
    els = [r for r in ui if r["type"] == "ui-element"]
    navs = [r for r in ui if r["type"] == "ui-navigation"]
    inter = [r for r in ui if r["type"] == "ui-interaction"]
    texts = [r for r in ui if r["type"] == "ui-pagetext"]
    screens = {_screen(r) for r in ui}
    observed_result = {}                                   # (screen, control label) -> what was observed after really using it
    for r in inter:
        d = _f(r)
        if d.get("observed"):
            observed_result[(_screen(r), str(d.get("control") or "").strip().lower())] = d["observed"]
            observed_result[("*", str(d.get("control") or "").strip().lower())] = d["observed"]

    def documented(r):
        return bool(_f(r).get("documentedText")) or (_screen(r), _label(r).lower()) in observed_result

    gaps = []

    def gap(category, scr, labels, obs, title, need, known, unknown, why, impact, question, key=None, extra=None):
        gaps.append({"category": category, "screens": set(scr), "_w": _where(scr).capitalize(), "alts": ALTS.get(category, []), "labels": list(labels), "observations": list(obs), "title": title, "need": need, "known": known, "unknown": unknown, "why": why,
                     "impact": impact, "question": question, "key": key or (category, _key(labels)), **(extra or {})})

    # ---- A. roles and permissions ---------------------------------------------------------------------------------------------------------------------------------
    def role_label(r):                                           # a person's menu entry names the person; the role is the line under it
        det = str(_f(r).get("detail") or "").strip()
        return det if _role(r) == "menuitem" and det and set(_words(det)) & ROLE_NOUNS else _label(r)
    role_els = [r for r in els if _role(r) in SWITCH_ROLES and 0 < len(_words(role_label(r))) <= 5 and set(_words(role_label(r))) & ROLE_NOUNS and not set(_words(role_label(r))) & NOT_ROLE_WORDS
                and not SEARCH_LABEL.search(role_label(r))]
    role_labels = sorted({role_label(r) for r in role_els}, key=str.lower)
    if len(role_labels) >= 2:
        scr = {_screen(r) for r in role_els}
        gap("roles", scr, role_labels, [_obs_of(r) for r in role_els], f"{' '.join(role_labels)} role permissions", f"capabilities and restrictions of {', '.join(role_labels)}",
            f"{_where(scr)} show(s) the roles or viewpoints {_list(role_labels)}.",
            "which capabilities, data scope and restrictions apply to each role, what each role may not do, and whether selecting one changes permissions or only what is displayed",
            "access control is a business decision; a role that appears on screen is not a permission",
            "role-based test scenarios, data-visibility checks and negative access tests cannot be designed",
            f"{_where(scr).capitalize()} show(s) the roles or viewpoints {_list(role_labels)}, but no source states what each may see or do. Which capabilities, data scope and restrictions "
            "apply to each role, and does selecting one change permissions or only the view?", key=("roles",))
    role_ids = {r["id"] for r in role_els} if len(role_labels) >= 2 else set()

    # ---- C. filters and defaults ----------------------------------------------------------------------------------------------------------------------------------
    flt = [r for r in els if _role(r) in FILTER_ROLES and not PAGER.search(_label(r))]
    searches = [r for r in els if _role(r) == "searchbox" or (SEARCH_LABEL.search(_label(r)) and _role(r) in INPUT_ROLES | FILTER_ROLES)]
    sorts = [r for r in els if SORT_LABEL.search(_label(r))]
    resets = [r for r in els if _role(r) in ACTION_ROLES and RESET_LABEL.search(_label(r))]
    by_screen = {}
    for r in flt + searches + sorts + resets:
        by_screen.setdefault(_screen(r), []).append(r)
    for scr, group in by_screen.items():
        fl = [r for r in group if r in flt]
        if not fl and not searches:
            continue
        if re.search(r"\b(form|dialog|modal|popup)\b", str(scr), re.I):
            continue                                              # the dropdowns of a form or dialog are inputs to fill in (validation questions), not filters of a list
        facets, sentences = [], []
        labels = sorted({_label(r) for r in fl}, key=str.lower)
        for r in fl:
            val = str(_f(r).get("value") or "").strip()
            if val and not GENERIC_DEFAULT.match(val) and not documented(r):
                facets.append(f"the default selection of {_label(r)}")
                sentences.append(f'the filter "{_label(r)}" is shown with the value "{val}": is that a fixed business rule, a configurable default or a design placeholder?')
            if DATE_LABEL.search(_label(r)) and not documented(r):
                facets.append(f"the available and default periods of {_label(r)}")
                if not (val and not GENERIC_DEFAULT.match(val)):
                    sentences.append(f'for the date or period filter "{_label(r)}", which ranges are allowed and what is the default?')
        if len(fl) >= 2 and not any(documented(r) for r in fl):
            facets.append("whether the filters depend on each other and how they combine")
            sentences.append("do the filters depend on each other (for example narrowing one another's options) and how do they combine?")
        rs = [r for r in group if r in resets]
        if rs and not any(documented(r) for r in rs):
            facets.append("what Reset restores")
            sentences.append("what does the reset control restore: the default selection or an empty one?")
        for r in group:
            if r in searches and not documented(r):
                facets.append(f"how {_label(r)} matches (fields searched, partial or exact)")
                sentences.append(f'how does "{_label(r)}" match (which fields, partial or exact matching)?')
            if r in sorts and not documented(r):
                facets.append(f"the sort order of {_label(r)}")
                sentences.append(f'what is the sort order and can the user change it ("{_label(r)}")?')
        facets, sentences = list(dict.fromkeys(facets)), list(dict.fromkeys(sentences))
        if facets:
            facets += ["whether the filters apply immediately or after a button", "whether the selections are remembered when the user leaves and returns"]
            obs = [_obs_of(r) for r in group]
            ls = labels or sorted({_label(r) for r in group}, key=str.lower)
            gap("filters", {scr}, ls, obs, "filter defaults and behaviour", ", ".join(facets),
                f"{_where({scr}).capitalize()} offers the filters {_list(ls)}.", "; ".join(facets),
                "filter defaults and combination rules decide what data users see first and how results are produced", "expected results of filter test cases and default-state checks are undefined",
                f"{_where({scr}).capitalize()} offers the filters {_list(ls)}. The sources do not establish their behaviour: " + " ".join(s[0].upper() + s[1:] for s in sentences)
                + " What has the business decided?", key=("filters", _key(ls), tuple(sorted(facets))))

    # ---- B. controls and actions ----------------------------------------------------------------------------------------------------------------------------------
    nav_labels = {_label(r).lower() for r in navs} | {n.lower() for n in screens}
    for scr in sorted(screens):
        acts = []
        for r in els:
            if _screen(r) != scr or _role(r) not in ACTION_ROLES or r["id"] in role_ids or documented(r):
                continue
            lab = _label(r)
            w = _words(lab)
            if not w or w[0] in NOT_AN_ACTION or lab.lower() in nav_labels or RESET_LABEL.search(lab) or NOTIFY.search(lab) or SEARCH_LABEL.search(lab) or PAGER.search(lab):
                continue
            if w[0] in ACTION_VERBS:
                acts.append(r)
        if acts:
            labels = sorted({_label(r) for r in acts}, key=str.lower)
            one = len(labels) == 1
            gap("controls", {scr}, labels, [_obs_of(r) for r in acts], f"{' '.join(labels)} action", "what each action does, who may use it and the conditions for it",
                f'{_where({scr}).capitalize()} offers the action{"" if one else "s"} {_list(labels)}.', "what " + ("it" if one else "each one") + " does (acts immediately, creates a request or needs approval), who may use it, under what conditions, in which review statuses it is available and whether a reason is recorded",
                "the consequence of an action is a business rule; the label alone does not state it", "action test cases, preconditions and expected results cannot be written",
                (f'{_where({scr}).capitalize()} offers the action "{labels[0]}", but no source says what it does. Does it act immediately, create a request or need approval; who may use it, and under what conditions?'
                 if one else f"{_where({scr}).capitalize()} offers the actions {_list(labels)}, but no source says what each one does. For each: does it act immediately, create a request or need approval; "
                             "who may use it; under what conditions?"), key=("controls", _key(labels)))

    # ---- D. statuses and workflow ---------------------------------------------------------------------------------------------------------------------------------
    pool = [(r, _label(r) if r["type"] != "ui-pagetext" else r["text"]) for r in texts] + [(r, " ".join(str(x) for x in (_label(r), _f(r).get("documentedText", ""), _f(r).get("detail", ""), " ".join(map(str, _f(r).get("options") or [])), _f(r).get("value", "")))) for r in els]
    found, where = {}, set()
    for r, txt in pool:
        for ph in STATUS_PHRASES:
            if re.search(r"(?i)(?<![A-Za-z])" + re.escape(ph) + r"(?![A-Za-z])", txt):
                found.setdefault(ph, set()).add(r["id"])
                where.add(_screen(r))
    strong = sorted(p for p in found if p not in ("open", "active", "inactive", "done"))
    if len(strong) >= 3 or (len(found) >= 4 and len(strong) >= 2):
        labels = sorted(found, key=lambda p: STATUS_PHRASES.index(p))
        ids = sorted({i for p in found for i in found[p]})
        by_id = {r["id"]: r for r in ui}
        gap("status", where, [p.title() for p in labels], [_obs_of(by_id[i]) for i in ids if i in by_id][:30], "status meanings and workflow transitions",
            "the meaning of each status, which transitions are allowed, who can trigger them and which statuses block an action",
            f"{_where(where).capitalize()} show(s) the status labels {_list([p.title() for p in labels])}.", "what each status means, which are review statuses and which are only dashboard groupings, the allowed transitions, who may trigger them and what each status blocks",
            "status rules are business rules; the order or colour of labels on screen does not define a workflow", "status-transition and negative-transition test cases cannot be designed",
            f"{_where(where).capitalize()} show(s) the status labels {_list([p.title() for p in labels])}, but no source defines them. What does each status mean, which transitions are allowed, "
            "who can trigger them and which statuses block an action?", key=("status",))
    disabled = [r for r in els if str(_f(r).get("state", "")).lower() in ("disabled", "readonly", "read-only") and not documented(r)]
    if disabled:
        labels = sorted({_label(r) for r in disabled}, key=str.lower)
        scr = {_screen(r) for r in disabled}
        gap("status", scr, labels, [_obs_of(r) for r in disabled], f"{' '.join(labels)} enabling conditions", "the conditions that enable " + ", ".join(labels),
            f"{_where(scr).capitalize()} show(s) {_list(labels)} as disabled or read-only.", "the condition under which each becomes available",
            "a disabled control implies a rule that the design does not state", "enabled / disabled state checks have no defined trigger", f"{_where(scr).capitalize()} show(s) {_list(labels)} "
            "as disabled or read-only. Under what conditions does each become enabled?", key=("disabled", _key(labels)))

    # ---- E. notifications and indicators --------------------------------------------------------------------------------------------------------------------------
    notes = [r for r in els if NOTIFY.search(_label(r)) and not documented(r)]
    if notes:
        labels = sorted({re.sub(r"\s*,?\s*\d+\s+(new|unread)\b.*$", "", _label(r), flags=re.I).strip() or _label(r) for r in notes}, key=str.lower)
        scr = {_screen(r) for r in notes}
        # What the panel itself shows is observed, not unknown: the entries it lists and, when it says so, that opening an entry marks it read.
        entries = sorted({_label(r) for r in els if re.search(r"notification", _screen(r), re.I) and _role(r) == "button" and not NOTIFY.search(_label(r))}, key=str.lower)
        read_when_opened = any(re.search(r"marked (?:as )?read when opened", str(x.get("text") or ""), re.I) for x in texts)
        seen = (f" The notification panel lists these entries: {', '.join(chr(39) + e + chr(39) for e in entries)}." if entries else "") + (" It states that notifications are marked read when opened." if read_when_opened else "")
        unknown = ("whether these are the only events that raise an entry, who sees an entry, whether clicking one opens the review and how long entries are kept" if entries else
                   "which events raise them, what they represent, whether the user is expected to act, who sees an entry and when it counts as read, whether clicking it opens the review and how long entries are kept")
        gap("notifications", scr, labels, [_obs_of(r) for r in notes], "notification events and triggers", "the events that raise them, what they represent and any action expected of the user",
            f"{_where(scr).capitalize()} show(s) the indicator(s) {_list(labels)}." + seen, unknown,
            "an indicator implies an event model that the screen alone does not define", "notification triggers, counts and read / unread behaviour cannot be tested",
            f"{_where(scr).capitalize()} show(s) the indicator(s) {_list(labels)}, but no source says what raises them. Which events trigger them, what do they represent, and is the user expected to act on them?",
            key=("notifications",))

    # ---- F. navigation and screen relationships -------------------------------------------------------------------------------------------------------------------
    nav_items = {}
    for r in navs + [r for r in els if _role(r) in ("tab", "menuitem") and role_label(r) == _label(r)]:          # an entry that picks a person's role is a viewpoint (asked under roles), not a destination
        nav_items.setdefault(_label(r), []).append(r)
    unseen = {lab: rs for lab, rs in nav_items.items() if lab.lower() not in {s.lower() for s in screens} and (("*", lab.lower()) not in observed_result)}
    tables_with_actions = [r for r in els if _role(r) == "table" and re.search(r"(?i)\b(actions?|details?|view|open)\b", str(_f(r).get("detail") or ""))]
    row_unknown = bool(tables_with_actions) and not any("row" in str(_f(r).get("action", "")).lower() or "row" in str(_f(r).get("control", "")).lower() for r in inter)
    row_seen = [str(_f(r).get("observed")) for r in inter if _f(r).get("observed") and re.search(r"(?i)\b(actions?|menu)\b", str(_f(r).get("control") or ""))]
    if unseen or row_unknown:
        labels = sorted(unseen, key=str.lower)
        obs = [_obs_of(r) for rs in unseen.values() for r in rs] + [_obs_of(r) for r in tables_with_actions if row_unknown]
        scr = {o["screen"] for o in obs}
        facets = (["the destination of " + ", ".join(labels)] if labels else []) + (["what selecting a table row or its action opens"] if row_unknown else [])
        parts = []
        if labels:
            parts.append(f"the navigation entries {_list(labels)} are shown, but where each leads is not recorded or described")
        if row_unknown:
            parts.append("tables offer row actions, but what they open is not described" if not row_seen else
                         "tables offer row actions; using one showed: " + row_seen[0].rstrip(".") + ", but what each offered option opens or does, and when one is unavailable, is not described")
        gap("navigation", scr, labels or ["table row actions"], obs, "navigation destinations and screen flow", ", ".join(facets),
            f"{_where(scr).capitalize()} show(s) navigation and row actions.", "; ".join(facets) + ", and how the user returns",
            "navigation and detail screens are part of the workflow; a menu label does not define its destination", "screen-flow and back-navigation test scenarios cannot be designed",
            f"{_where(scr).capitalize()}: " + "; ".join(parts) + ". Where does each lead, what does selecting a row open (where applicable), and how does the user return?",
            key=("navigation", _key(labels), row_unknown))

    # ---- G. validation and error handling -------------------------------------------------------------------------------------------------------------------------
    inputs = [r for r in els if _role(r) in INPUT_ROLES and not SEARCH_LABEL.search(_label(r)) and not PAGER.search(_label(r)) and not documented(r)]
    if inputs:
        labels = sorted({_label(r) for r in inputs}, key=str.lower)
        scr = {_screen(r) for r in inputs}
        req = sorted({_label(r) for r in inputs if _f(r).get("required")}, key=str.lower)
        gap("validation", scr, labels, [_obs_of(r) for r in inputs], "input validation rules and error messages", "validation rules, limits and error messages for " + ", ".join(labels),
            f"{_where(scr).capitalize()} has the input(s) {_list(labels)}" + (f" ({_list(req)} marked required)." if req else "."), "the validation rules (formats, limits, which are required) and the error messages for invalid input",
            "validation is a business rule; a field and its marker do not define it", "boundary, negative and error-message test cases cannot be derived",
            f"{_where(scr).capitalize()} has the input(s) {_list(labels)}. No source states the validation rules (required fields, formats, limits) or the error messages for invalid input. What are they?",
            key=("validation", _key(labels)))

    # ---- consolidation: the same decision on several screens is ONE gap that lists every screen -------------------------------------------------------------------
    merged, order = {}, []
    for g in gaps:
        k = g["key"]
        if k in merged:
            m = merged[k]
            m["screens"] |= g["screens"]
            seen = {o["id"] for o in m["observations"]}
            m["observations"] += [o for o in g["observations"] if o["id"] not in seen]
            continue
        merged[k] = g
        order.append(k)
    final = []
    for n, k in enumerate(order, start=1):
        g = merged[k]
        g["id"] = f"UG-{n:02d}"
        g["screens"] = sorted(g["screens"])
        if len(g["screens"]) > 1:                                    # the question names EVERY screen the decision applies to
            for f_ in ("question", "known"):
                g[f_] = g[f_].replace(g["_w"], _where(g["screens"]).capitalize(), 1)
        g["controlIds"] = [o["id"] for o in g["observations"]]
        for f_ in ("question", "known"):
            g[f_] = _grammar(g[f_])
        final.append(g)

    # ---- limitations and provenance --------------------------------------------------------------------------------------------------------------------------------
    limits = []
    origins = {_f(r).get("uiOrigin") for r in ui}
    if "design-file" in origins:
        limits.append("Design / mockup evidence: what it shows is not proof of live behaviour.")
    for note in sorted({str(_f(r).get("scriptsNote") or "") for r in ui} - {""}):
        limits.append(note)
    if "mock-evidence" in origins:
        limits.append("Mock evidence (a test fixture) is not a real inspection of an application.")
    if flt and not any(str(_f(r).get("value") or "").strip() for r in flt):
        limits.append("No current or default value was recorded for any filter, so default-selection questions could not be raised (record `value` for each selected control).")
    if els and not texts:
        limits.append("No visible screen text was recorded, so status labels, empty states and messages could not be analysed (record `visibleText` for each screen).")
    if "live-application" in origins and not inter:
        limits.append("No interaction was performed and recorded, so no behaviour was observed: every behaviour question stays open.")
    for m in mal:
        limits.append(f"Malformed evidence record not used: {_f(m).get('where', '')} ({_f(m).get('reason', '')}).")
    ev = {}
    for r in ui + mal:
        e = ev.setdefault(r.get("source", ""), {"file": r.get("source", ""), "origin": _f(r).get("uiOrigin", ""), "observedAt": _f(r).get("observedAt", ""), "screens": set(), "controls": 0,
                                                  "interactions": 0, "malformed": 0, "screenshots": set()})
        e["screens"].add(_screen(r))
        e["controls"] += r["type"] == "ui-element"
        e["interactions"] += r["type"] == "ui-interaction"
        e["malformed"] += r["type"] == "ui-malformed"
        if _f(r).get("evidenceRef"):
            e["screenshots"].add(_f(r)["evidenceRef"])
    evidence = [{**e, "screens": sorted(e["screens"]), "screenshots": sorted(e["screenshots"])} for e in ev.values()]
    return {"observations": observations(ui), "gaps": final, "limitations": limits, "evidence": evidence}
