"""The Requirements Discovery worksheet: what is being built, the features, and ONE register of every requirement.

Three tables on one sheet, built from the canonical JSON only:
  1. Feature overview     column A the kind of information (Purpose, Business problem, Business outcome), column B what the sources say (bullets for several points)
  2. Features             Feature ID (feature-1 ...), Feature, number of requirements, open question numbers
  3. Requirements         Requirement ID | Responsibility | Feature | Requirement | Open question IDs   (one filterable table; all UI requirements together, all backend together ...)
The screen specifications, the fields and controls and the user actions are requirements of their feature: each is a row of table 3 with its parts as bullet points under a bold heading.
Open questions are NOT on this sheet (they have their own sheet); only their numbers are shown. Every cell is the model's own text: nothing is added here, and a part the sources do not
state says so and, where a question exists for it, names that question.
"""
import math
import os
import sys

from . import features as F

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import build_run_report as brr  # noqa: E402

NS = F.NOT_SPECIFIED
WIDTHS = [22, 30, 30, 90, 40, 22]
HEAD, BODY, PLAIN = 6, 5, 2                          # style ids of build_run_report: bordered column heading, bordered body, plain wrapped text
REQ_HEAD = ["Requirement ID", "Responsibility", "Feature", "Requirement", "Source", "Open question IDs"]
FEATURE_HEAD = ["Feature ID", "Feature", "Requirements", "Open question IDs"]
ORDER = (F.UI, F.WORKFLOW, F.RULE, F.DATA, F.BACKEND, F.INTEGRATION, F.EXCEPTION, F.SECURITY, F.REPORTING, F.NFR_CLASS, F.INFRA, F.CONSTRAINT)
ACTION_TYPES = ("button", "link", "tab", "menuitem", "switch")
GENERAL = "General"
NL = chr(10)
WIDE = sum(WIDTHS[1:])                               # the overview text spans columns B to E


def _val(v):
    """One value as text: a list is joined, nothing or 'not specified' reads as the model's own phrase."""
    if isinstance(v, (list, tuple)):
        v = "; ".join(str(x) for x in v if x not in (None, "", NS))
    return str(v) if v not in (None, "") else NS


def _line(label, value):
    return f"• **{label}:** {_val(value)}"


def _bullets(items):
    items = [str(x) for x in items if x not in (None, "")]
    return items[0] if len(items) == 1 else "\n".join("• " + x for x in items)


def _nums(ids):
    """Question ids as one cell, ascending when they are numbers."""
    out = [str(x) for x in dict.fromkeys(ids or []) if x not in (None, "")]
    return "; ".join(sorted(out, key=lambda x: (0, int(x), "") if x.isdigit() else (1, 0, x)))


def _norm(t):
    return " ".join(str(t).lower().split()).rstrip(". ")


def _lines(text, width):
    return sum(max(1, math.ceil(len(x) / (width * 1.05))) for x in str(text).split("\n"))


def build(data, out_of_scope=()):
    """(headers, rows, widths, opts) of the Requirements Discovery sheet."""
    feats = list(data.get("features") or [])
    fid = {f["id"]: f for f in feats}
    fnum = {f["id"]: f"feature-{i}" for i, f in enumerate(feats, 1)}
    reqs = data.get("requirements") or []
    bc = data.get("businessContext") or {}
    ctrls = data.get("uiControls") or []
    screens = data.get("uiScreens") or []
    questions = (data.get("clarification") or {}).get("openQuestions") or data.get("openQuestions") or []
    frank = {f["id"]: i for i, f in enumerate(feats)}
    fname = lambda i: (fid.get(i) or {}).get("name") or (str(i)[7:] if str(i).startswith("screen:") else GENERAL)

    def screen_questions(s):
        return [q["id"] for q in questions if s["name"] in ((q.get("uiGap") or {}).get("screens") or []) or (s.get("featureId") and q.get("featureId") == s["featureId"])]

    items = []                                                                            # (class rank, feature rank, kind rank, order, responsibility, feature id, text, question ids)

    def add(cls, feature_id, kind, resp, text, qids, source=""):
        items.append((ORDER.index(cls) if cls in ORDER else len(ORDER), frank.get(feature_id, len(feats)), kind, len(items), resp, feature_id, text, list(qids or []), source))

    inv = {e["id"]: e for e in data.get("inventory") or [] if isinstance(e, dict) and e.get("id")}
    actors = [it for it in bc.get("actors") or [] if it.get("text")]                      # the roles table of the document: shown in the overview, not as requirements
    actor_text = {_norm(it["text"]) for it in actors}
    for r in reqs:
        if r.get("controlId") or _norm(r.get("originalText") or r["statement"]) in actor_text:       # a control is a row of its own below, with all that was recorded about it
            continue
        cls = r["primaryClass"]
        src = r["sources"][0] if r.get("sources") else {}
        biz = (inv.get(r.get("entryId")) or {}).get("bizId") or ""
        where = f'{src.get("source", "")}, {src.get("where", "")}'.strip(", ")
        add(cls, r.get("featureId"), 0, cls if cls != F.UNCLASSIFIED else "Not classified", r["statement"], r.get("relatedQuestionIds"), (biz + NL if biz else "") + where)
    scr = {s["id"]: s for s in screens}
    for s in screens:
        parts = [("Navigation entry points", s.get("navigation")), ("Information displayed", s.get("displays")), ("Actions available", s.get("actions"))]
        if s.get("purpose") not in (None, "", NS):
            parts.insert(0, ("Purpose", s["purpose"]))
        add(F.UI, s.get("featureId") or "screen:" + s["name"], 1, F.UI + "; Screen specification", NL.join(_line(lbl, v) for lbl, v in parts), screen_questions(s), f'{s.get("source", "")}, {s["name"]} screen')

    def known(v):
        return v not in (None, "", NS, [])

    for c in ctrls:
        s_ = scr.get(c.get("screenId")) or {}
        rel = [q["id"] for q in questions if c["id"] in (q.get("relatedIds") or [])] + screen_questions(s_)          # what is unknown about a control is asked at its screen
        csrc = c.get("source") or {}
        src = f'{csrc.get("source", "")}, {csrc.get("screen", s_.get("name", ""))} screen'
        if str(c["type"]).lower() in ACTION_TYPES:
            lines, missing = [_line("Action / label", c["label"]), _line("Control type", c["type"])], ["success / failure outcome", "who may use it"]
            if known(c.get("interaction")):
                lines.append(_line("What the application showed when it was used", c["interaction"]))
            else:
                missing.insert(0, "what happens when it is used")
            lines.append(_line("Not specified in the supplied sources", "; ".join(missing)))
            add(F.UI, s_.get("featureId") or "screen:" + str(s_.get("name", "")), 3, F.UI + "; User action", NL.join(lines), rel, src)
        else:
            lines, missing = [_line("Control / label", c["label"]), _line("Control type", c["type"])], []
            is_table = str(c["type"]).lower() == "table"
            if is_table:                                                         # a table has columns; options, default and mandatory do not apply to it
                lines.append(_line("Columns", c.get("detail")) if known(c.get("detail")) else _line("Not specified in the supplied sources", "columns"))
            else:
                for label, v in (("Available options", c.get("options")), ("Default behaviour", c.get("default"))):
                    if known(v):
                        lines.append(_line(label, v))
                    else:
                        missing.append(label.lower())
                state = (["Mandatory"] if known(c.get("mandatory")) else []) + ([f"state: {c['state']}"] if known(c.get("state")) else [])
                if state:
                    lines.append(_line("Mandatory / state", "; ".join(state)))
                else:
                    missing.append("mandatory / state")
                if known(c.get("detail")):
                    lines.append(_line("Also shown on screen", c["detail"]))
            if c.get("tags"):
                lines.append(_line("Marked on screen", c["tags"]))
            if missing:
                lines.append(_line("Not specified in the supplied sources", "; ".join(missing)))
            add(F.UI, s_.get("featureId") or "screen:" + str(s_.get("name", "")), 2, F.UI + "; Field and control", NL.join(lines), rel, src)
    items.sort(key=lambda x: x[:4])

    rows, styles, heights, merges, qcells = [], {}, {}, [], []                            # `rows` is the sheet from its row 2 (row 1 is the heading returned separately)

    def put(row, style=BODY):
        rows.append(list(row) + [""] * (len(WIDTHS) - len(row)))
        styles[len(rows) + 1] = style
        return len(rows) + 1

    def gap():
        put([""], PLAIN)

    # 1. Feature overview: column A the kind of information, column B all of it. Five different things are kept apart and never filled from one another: the purpose of the APPLICATION, the
    # business objectives, the purpose of each DOCUMENT, what each ROLE does, and the scope. A role's description ("As a X, your role is ...") is never the purpose of the application.
    from . import understanding as _u
    ov = data.get("featureOverview") if isinstance(data.get("featureOverview"), dict) else None
    dp = data.get("documentPurpose") if isinstance(data.get("documentPurpose"), dict) else {}
    summary_pts = [it for it in bc.get("summary") or [] if it.get("text")]
    if ov:
        purpose = ov.get("applicationPurpose") or {}
        purpose_pts = [e["text"] for e in purpose.get("evidence") or [] if e.get("text")]
        objectives = [e["text"] for e in (ov.get("businessObjectives") or {}).get("evidence") or [] if e.get("text")]
        roles_resp = [f'{x.get("role") + ": " if x.get("role") else ""}{x.get("text")}' for x in ov.get("roleResponsibilities") or [] if x.get("text")]
    else:                                                                              # an older output: a role's description is still kept out of the application purpose
        purpose_pts = [it["text"] for it in summary_pts if not _u.is_role_description(it["text"])]
        objectives = [it["text"] for it in (bc.get("problem") or []) + (bc.get("outcomes") or []) if it.get("text")]
        roles_resp = [it["text"] for it in summary_pts if _u.is_role_description(it["text"])]
    docs = [f'{d_.get("title") or d_.get("source")}' + (f' (written for the {d_["writtenForRole"]["role"]}, assumed)' if d_.get("writtenForRole") else "") for d_ in dp.get("documents") or []]
    scope_pts = [x.get("text") for x in (dp.get("inScope") or []) + (dp.get("outOfScope") or []) if isinstance(x, dict) and x.get("text")]
    actor_pts = [it["text"] for it in actors if it.get("text")]
    for label, pts, gapnote in (
            ("Purpose", purpose_pts, "no sentence of the sources states what the application is for"),                  # the purpose of the APPLICATION; a document's and a role's purpose have their own rows
            ("Business problem", [it["text"] for it in bc.get("problem") or [] if it.get("text")], ""),
            ("Business outcome", [it["text"] for it in bc.get("outcomes") or [] if it.get("text")], ""),
            ("Business objectives", [] if (bc.get("problem") or bc.get("outcomes")) else objectives, "" if (bc.get("problem") or bc.get("outcomes")) else "the sources state no business problem, objective or outcome"),
            ("Document purpose", docs, ""),
            ("Actors and roles", actor_pts, ""),
            ("Role responsibilities", roles_resp, ""),
            ("Scope", scope_pts, "the sources state no scope")):
        if not pts and not gapnote:
            continue
        text = _bullets(pts) if pts else NS + (f" ({gapnote})" if gapnote else "")
        r = put([label, text])
        merges.append(f"B{r}:F{r}")
        heights[r] = min(15 * _lines(text, WIDE) + 4, 409)
    gap()

    # 2. Features
    count = {}
    for it in items:
        count[it[5]] = count.get(it[5], 0) + 1
    r = put(FEATURE_HEAD, HEAD)
    for f in feats:
        r = put([fnum[f["id"]], f["name"], brr.Num(count.get(f["id"], 0)), _nums(f.get("questionIds"))])
        qcells.append((r - 1, 3))
    extra = [k for k in dict.fromkeys(it[5] for it in items) if str(k).startswith("screen:")]          # a screen the model gave no feature of its own is a feature of this table
    for k in extra:
        put([f"feature-{len(feats) + extra.index(k) + 1}", fname(k), brr.Num(count.get(k, 0)), ""])
    unassigned = sum(n_ for k, n_ in count.items() if k not in fid and not str(k).startswith("screen:"))
    if unassigned:                                                                         # requirements the model gave no feature: the table's total is always the number of rows below
        put(["", "No feature assigned", brr.Num(unassigned), ""])
    gap()

    # 3. Requirements: one table, ascending numbers, grouped by responsibility (all UI together, all backend together ...), then by feature
    head_row = put(REQ_HEAD, HEAD)
    for n, it in enumerate(items, 1):
        r = put([brr.Num(n), it[4], fname(it[5]), it[6], it[8], _nums(it[7])])
        qcells.append((r - 1, 5))
    opts = {"row_styles": {1: HEAD, **styles}, "body_style": BODY, "row_heights": heights, "merge": ["B1:F1"] + merges, "filter_row": head_row, "filter_last": head_row + len(items), "filter_cols": len(WIDTHS),
            "qcells": qcells, "kind": "requirements-discovery", "figures": {"features": len(feats) + len(extra), "requirements": len(items)}}
    return (["Feature overview", "What is being built, as the sources describe it.", "", "", "", ""], rows, WIDTHS, opts)


def renumber(table, opts, numbers):
    """Replace the question ids of the cells that list them with the numbers the Open Questions sheet gives them (`numbers` maps an id to its number)."""
    for r, c in opts.get("qcells") or []:
        if r < len(table) and c < len(table[r]) and table[r][c]:
            table[r][c] = _nums(numbers.get(x.strip(), x.strip()) for x in str(table[r][c]).split(";") if x.strip())
    return table
