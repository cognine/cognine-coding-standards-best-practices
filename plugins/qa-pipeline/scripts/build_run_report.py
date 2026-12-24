#!/usr/bin/env python3
"""Build the timestamped QA run workbook from a run-record JSON (stdlib only).

Usage: python build_run_report.py <run-record.json> [--out <folder>]
       python build_run_report.py --now        prints the real local time as YYYYMMDD_HHMMSS
       python build_run_report.py --template   prints an empty run-record skeleton to fill from observed facts
Writes QA_Plugin_Run_YYYYMMDD_HHMMSS.xlsx next to the record (or in --out).
Never overwrites: if the target exists a _02, _03 ... suffix is used.
Only values present in the record are written; nothing is invented.
Exit codes: 0 ok, 1 bad input.
"""
import os
import sys, json, re, zipfile, datetime

sys.dont_write_bytecode = True   # never leave __pycache__ / .pyc beside the plugin (python -I ignores PYTHONDONTWRITEBYTECODE)
from xml.sax.saxutils import escape

_ILLEGAL_XML = dict.fromkeys(list(range(0, 9)) + [11, 12] + list(range(14, 32)))      # control characters XML 1.0 does not allow: Excel would call the file corrupt
MAX_CELL = 32000                                                                      # Excel's limit is 32,767 characters per cell


def attr(value):
    """Text for an XML ATTRIBUTE in double quotes: &, <, > and the double quote itself are escaped (escape() alone leaves the quote, which ends the attribute early)."""
    return escape(str(value), {'"': "&quot;"})


def cell_text(value):
    """Cell text that is always valid for the workbook: no illegal control characters, and never longer than Excel allows (a cut is marked, never silent)."""
    t = txt(value).translate(_ILLEGAL_XML)
    if not isinstance(value, Num):
        t = t.replace(" | ", "; ").replace(".; ", ". ")          # a table row read as "Term: Group | Meaning: ..." reads as a sentence in the report; the JSON keeps the source's own form
    return t if len(t) <= MAX_CELL else t[: MAX_CELL - 20] + " ... [truncated]"

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from qa_core import contract  # noqa: E402
from qa_core.model import repair_text  # noqa: E402

SKILLS = contract.ORDER   # the canonical order (skills_contract.json)


class Num(float):
    """A number written as a real numeric cell (everything else stays text), so a chart can read it."""


def txt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (list, tuple)):
        return "; ".join(txt(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {txt(x)}" for k, x in v.items())
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", repair_text(str(v)))


def col(n):
    s = ""
    while True:
        n, r = divmod(n, 26)
        s = chr(65 + r) + s
        if n == 0:
            return s
        n -= 1


# Status words -> colour (first match wins, so "not approved" is never green and "not covered" is never covered-green). Colour code: failed/blocked red, skipped purple,
# running/draft/open yellow, ready/generated blue, completed/approved/validated green, not started grey.
STATUS_RULES = [
    (0, ["fail", "blocked", "reject", "invalid", "not covered", "uncovered", "error", "cancel", "missing", "critical", "conflict"]),
    (1, ["skip"]),
    (2, ["draft", "not approved", "open", "pending", "partial", "unreviewed", "weak", "in progress", "running", "waiting", "changes requested", "unresolved"]),
    (5, ["not started"]),
    (3, ["ready", "generated", "new"]),
    (4, ["approved", "completed", "validated", "pass", "covered", "verified", "closed", "answered", "confirmed", "recorded", "done"]),
]
PRIORITY_RULES = [(0, ["p1", "high", "critical", "blocker"]), (2, ["p2", "medium", "major"]), (4, ["p3", "low", "minor"])]


def _cf_xml(rows, cf):
    out, prio = [], 1
    last = max(len(rows), 2)
    for spec in cf or []:
        c = spec["col"]
        first = int(spec.get("from", 2))
        if spec.get("kind") == "enum":                          # exact value -> style: "Critical", "Open" ... (a value is never matched by a word inside another)
            body = []
            for val, dxf in spec["map"].items():
                body.append(f'<cfRule type="cellIs" dxfId="{dxf}" priority="{prio}" operator="equal"><formula>"{escape(val)}"</formula></cfRule>')
                prio += 1
            out.append(f'<conditionalFormatting sqref="{c}{first}:{c}{max(int(spec.get("to", last)), first)}">' + "".join(body) + '</conditionalFormatting>')
            continue
        rules = STATUS_RULES if spec.get("kind", "status") == "status" else PRIORITY_RULES
        body = []
        for dxf, words in rules:
            for w in words:
                body.append(f'<cfRule type="containsText" dxfId="{dxf}" priority="{prio}" stopIfTrue="1" operator="containsText" text="{escape(w)}">'
                            f'<formula>NOT(ISERROR(SEARCH("{escape(w)}",{c}{first})))</formula></cfRule>')
                prio += 1
        out.append(f'<conditionalFormatting sqref="{c}{first}:{c}{max(last, first)}">' + "".join(body) + '</conditionalFormatting>')
    return "".join(out)


WIDTH_MIN, WIDTH_MAX = 8, 70          # characters; text wider than WIDTH_MAX wraps inside the cell (every style wraps, top aligned) and Excel sizes the row to it


def fit_widths(rows, opts=None):
    """Column widths that follow the content: the longest line of each column plus a little room, between WIDTH_MIN and WIDTH_MAX. A row whose first cell
    starts a merged range (a title spanning several columns) does not widen its column. Nothing is fixed per sheet."""
    merged = set()
    for m in (opts or {}).get("merge") or []:
        digits = "".join(ch for ch in str(m).split(":")[0] if ch.isdigit())
        if digits:
            merged.add(int(digits))
    n = max((len(r) for r in rows), default=0)
    w = [WIDTH_MIN] * n
    for r, row in enumerate(rows, 1):
        if r in merged:
            continue
        for c, v in enumerate(row):
            t = f"{float(v):.15g}" if isinstance(v, Num) else cell_text(v)
            longest = max((len(x) for x in t.split("\n")), default=0)
            w[c] = max(w[c], min(WIDTH_MAX, longest + 2))
    return w


def sheet_xml(rows, widths, drawing=False, opts=None):
    """`widths` is accepted for older callers and not used: widths follow the content (fit_widths). No pane is ever frozen."""
    opts = opts or {}
    widths = fit_widths(rows, opts)
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
           '<sheetViews><sheetView workbookViewId="0">'
           + '</sheetView></sheetViews>' + ('<cols>' if widths else '')]
    for i, w in enumerate(widths, 1):
        out.append(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>')
    out.append(('</cols>' if widths else '') + '<sheetData>')
    header_rows = {1} | set(opts.get("headers") or [])
    row_styles = opts.get("row_styles") or {}                    # {row: style id}: title, description and a bordered header for a register-style sheet
    heights = opts.get("row_heights") or {}
    body_style = opts.get("body_style", 2)
    for r, row in enumerate(rows, 1):
        out.append(f'<row r="{r}"' + (f' ht="{heights[r]}" customHeight="1"' if r in heights else '') + '>')
        for c, v in enumerate(row):
            style = row_styles[r] if r in row_styles else (1 if r in header_rows else (body_style if row_styles else 2))
            if isinstance(v, Num):
                out.append(f'<c r="{col(c)}{r}" s="{style}"><v>{float(v):.15g}</v></c>')
                continue
            t = cell_text(v)
            if "**" in t and t.count("**") % 2 == 0 and style not in (1, 3, 6):          # **bold** parts of a body cell become real bold runs (a heading inside a requirement)
                runs = "".join(f'<r><rPr>{"<b/>" if i % 2 else ""}<sz val="11"/><rFont val="Calibri"/></rPr><t xml:space="preserve">{escape(p)}</t></r>' for i, p in enumerate(t.split("**")) if p)
                out.append(f'<c r="{col(c)}{r}" t="inlineStr" s="{style}"><is>{runs}</is></c>')
                continue
            out.append(f'<c r="{col(c)}{r}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{escape(t)}</t></is></c>')
        out.append('</row>')
    tail = []
    width = opts.get("filter_cols") or max((len(r) for r in rows), default=1)
    frow = int(opts.get("filter_row", 1))
    if (opts.get("filter") or opts.get("filter_row")) and len(rows) >= frow:
        tail.append(f'<autoFilter ref="A{frow}:{col(width - 1)}{int(opts.get("filter_last") or len(rows))}"/>')
    if opts.get("merge"):
        tail.append(f'<mergeCells count="{len(opts["merge"])}">' + "".join(f'<mergeCell ref="{m}"/>' for m in opts["merge"]) + '</mergeCells>')
    tail.append(_cf_xml(rows, opts.get("cf")))
    if opts.get("validations"):                                  # dropdown lists: [{"sqref": "G5:G200", "list": ["Critical", ...]}]
        tail.append(f'<dataValidations count="{len(opts["validations"])}">' + "".join(
            f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" errorTitle="Not allowed" error="Choose one of: {attr(", ".join(v["list"]))}" sqref="{v["sqref"]}">'
            f'<formula1>"{escape(",".join(v["list"]))}"</formula1></dataValidation>' for v in opts["validations"]) + '</dataValidations>')
    links = opts.get("links") or []
    if links:
        tail.append("<hyperlinks>" + "".join(f'<hyperlink ref="{ref}" location="{attr(loc)}" display="{attr(disp)}"/>' for ref, loc, disp in links) + "</hyperlinks>")
    out.append('</sheetData>' + "".join(tail) + ('<drawing r:id="rId1"/>' if drawing else '') + '</worksheet>')
    return "".join(out)


def _pie_chart_xml(sheet, chart):
    """A native Excel pie chart (no image, no dependency) over category cells A<first>:A<last> and value cells B<first>:B<last> of its own sheet."""
    r1, r2 = chart["first_row"], chart["last_row"]
    q = "'" + sheet.replace("'", "''") + "'"
    pts = lambda items, fmt: "".join(f'<c:pt idx="{i}"><c:v>{escape(fmt(v))}</c:v></c:pt>' for i, v in enumerate(items))
    dpt = "".join(f'<c:dPt><c:idx val="{i}"/><c:bubble3D val="0"/><c:spPr><a:solidFill><a:srgbClr val="{c}"/></a:solidFill></c:spPr></c:dPt>'
                  for i, c in enumerate(chart.get("colors", [])))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><c:roundedCorners val="0"/><c:chart>'
            f'<c:title><c:tx><c:rich><a:bodyPr/><a:p><a:pPr><a:defRPr sz="1200" b="1"/></a:pPr><a:r><a:rPr lang="en-US" sz="1200" b="1"/><a:t>{escape(chart["title"])}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>'
            '<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/><c:pieChart><c:varyColors val="1"/><c:ser><c:idx val="0"/><c:order val="0"/>'
            f'<c:tx><c:v>Requirements</c:v></c:tx>{dpt}'
            '<c:dLbls><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="1"/><c:showBubbleSize val="0"/><c:showLeaderLines val="1"/></c:dLbls>'
            f'<c:cat><c:strRef><c:f>{q}!${chart.get("cat_col", "A")}${r1}:${chart.get("cat_col", "A")}${r2}</c:f><c:strCache><c:ptCount val="{len(chart["labels"])}"/>{pts(chart["labels"], str)}</c:strCache></c:strRef></c:cat>'
            f'<c:val><c:numRef><c:f>{q}!${chart.get("val_col", "B")}${r1}:${chart.get("val_col", "B")}${r2}</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="{len(chart["values"])}"/>{pts(chart["values"], lambda v: format(float(v), "g"))}</c:numCache></c:numRef></c:val>'
            '</c:ser><c:firstSliceAng val="0"/></c:pieChart></c:plotArea><c:legend><c:legendPos val="r"/><c:overlay val="0"/></c:legend><c:plotVisOnly val="1"/></c:chart></c:chartSpace>')


_DRAWING_HEAD = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">')
_ANCHOR = ('<xdr:twoCellAnchor><xdr:from><xdr:col>{c1}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{r1}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
            '<xdr:to><xdr:col>{c2}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{r2}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
            '<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{id}" name="Chart {n}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
            '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
            '<c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rId{n}"/>'
          '</a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>')


def _drawing_xml(charts):
    return _DRAWING_HEAD + "".join(_ANCHOR.format(c1=c.get("anchor", (3, 1, 11, 18))[0], r1=c.get("anchor", (3, 1, 11, 18))[1], c2=c.get("anchor", (3, 1, 11, 18))[2],
                                                  r2=c.get("anchor", (3, 1, 11, 18))[3], id=i + 1, n=i) for i, c in enumerate(charts, 1)) + '</xdr:wsDr>'


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="4"><font><sz val="11"/><name val="Calibri"/></font>'
          '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><b/><sz val="16"/><color rgb="FF1F4E78"/><name val="Calibri"/></font><font><i/><sz val="10"/><color rgb="FF404040"/><name val="Calibri"/></font></fonts>'
          '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/><bgColor indexed="64"/></patternFill></fill></fills>'
          '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right><top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="7"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
          '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"><alignment vertical="top" wrapText="1"/></xf>'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs>'
          '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
          '<dxfs count="13">'
          '<dxf><font><b/><color rgb="FF9C0006"/></font><fill><patternFill><bgColor rgb="FFFFC7CE"/></patternFill></fill></dxf>'      # 0 red: failed, blocked
          '<dxf><font><b/><color rgb="FF5B21B6"/></font><fill><patternFill><bgColor rgb="FFE9D5FF"/></patternFill></fill></dxf>'      # 1 purple: skipped
          '<dxf><font><b/><color rgb="FF7A5C00"/></font><fill><patternFill><bgColor rgb="FFFFEB9C"/></patternFill></fill></dxf>'      # 2 yellow: running, draft, open
          '<dxf><font><b/><color rgb="FF1F4E9E"/></font><fill><patternFill><bgColor rgb="FFDDEBF7"/></patternFill></fill></dxf>'      # 3 blue: ready, generated
          '<dxf><font><b/><color rgb="FF006100"/></font><fill><patternFill><bgColor rgb="FFC6EFCE"/></patternFill></fill></dxf>'      # 4 green: completed, approved
          '<dxf><font><color rgb="FF595959"/></font><fill><patternFill><bgColor rgb="FFEDEDED"/></patternFill></fill></dxf>'          # 5 grey: not started
          '<dxf><font><b/><color rgb="FFFFFFFF"/></font><fill><patternFill><bgColor rgb="FFC00000"/></patternFill></fill></dxf>'      # 6 Critical: strong warning
          '<dxf><font><b/><color rgb="FFC55A11"/></font><fill><patternFill><bgColor rgb="FFFCE4D6"/></patternFill></fill></dxf>'      # 7 High: warning
          '<dxf><font><color rgb="FF404040"/></font><fill><patternFill><bgColor rgb="FFF2F2F2"/></patternFill></fill></dxf>'          # 8 Medium: neutral
          '<dxf><font><color rgb="FF7F7F7F"/></font><fill><patternFill><bgColor rgb="FFFAFAFA"/></patternFill></fill></dxf>'          # 9 Low: subtle
          '<dxf><font><b/><color rgb="FF7A5C00"/></font><fill><patternFill><bgColor rgb="FFFFEB9C"/></patternFill></fill></dxf>'      # 10 Open: needs attention
          '<dxf><font><b/><color rgb="FF1F4E9E"/></font><fill><patternFill><bgColor rgb="FFDDEBF7"/></patternFill></fill></dxf>'      # 11 Clarified: informational
          '<dxf><font><color rgb="FF548235"/></font><fill><patternFill><bgColor rgb="FFE2EFDA"/></patternFill></fill></dxf>'          # 12 Closed: subtle completed
          '</dxfs></styleSheet>')


TEMPLATE = {
    "runId": "", "timestamp": "<from --now>", "projectName": "", "projectRoot": "",
    "projectType": "", "executionMode": "E2E | Individual Skill", "action": "E2E pipeline | Individual skill",
    "selectedSkill": "", "sources": [], "confirmedSources": [],
    "overallOutcome": "Completed | Skipped | Blocked | Failed | Stopped", "reportLocation": "",
    "proposed": {"action": "", "phases": [{"order": 1, "skill": "", "requiredInputs": "", "optionalInputs": "",
                                           "expectedOutputs": "", "approvalRequired": "", "condition": ""}]},
    "skills": [{"skill": "", "selected": True, "executed": True, "inputsUsed": "",
                "prerequisitesChecked": "READY | NEEDS INPUT | NEEDS CLARIFICATION | BLOCKED",
                "result": "Completed | Skipped | Blocked | Failed | Stopped", "requiredOutput": "",
                "artifactLocation": "", "approvalRequirement": "", "approvalOutcome": "", "reason": "",
                "proposed": "yes | no", "proposedOrder": 1, "decision": "Go Ahead | Skip | Stop",
                "expectedArtifact": "", "validation": "", "handoff": ""}],
    "handoffs": [{"from": "", "to": "", "artifact": "", "validation": ""}],
    "changes": [{"item": "", "path": "", "source": "", "detected": "", "existing": "", "proposed": "",
                 "actualChange": "", "approved": "", "result": "", "evidence": "",
                 "state": "Detected | Proposed | Changed | Unchanged | Not applied"}],
    "artifacts": [{"name": "", "path": "", "type": "", "existingOrGenerated": "", "sourceSkill": "", "reused": "",
                   "changed": "", "approved": "", "preserved": "", "reference": ""}],
    "prerequisites": [{"required": "", "skill": "", "available": "", "validated": "", "missingDetails": "",
                       "userActionRequested": "", "approvalRequirement": "", "approvalOutcome": ""}],
}


def table(items, cols):
    rows = [[h for h, _ in cols]]
    for it in items or []:
        rows.append([it.get(k) if isinstance(it, dict) else it for _, k in cols])
    return rows


def on_disk(rec):
    """Mark each listed artifact path as existing or not, relative to the project root."""
    root = rec.get("projectRoot") or ""
    out = []
    for item in rec.get("artifacts") or []:
        item = dict(item) if isinstance(item, dict) else {"name": item}
        path = item.get("path")
        if path:
            full = path if os.path.isabs(path) else os.path.join(root, path)
            item["onDisk"] = "Yes" if os.path.exists(full) else "NO - file not found"
        out.append(item)
    return out


def _truthy(value):
    return str(value).strip().lower() in ("true", "yes", "1", "y")


def _exists(root, path):
    return bool(path) and os.path.exists(path if os.path.isabs(path) else os.path.join(root, path))


def compare(skill, root):
    """Proposed-versus-actual label for one skill, from the recorded result and the files on disk."""
    result = str(skill.get("result", "")).lower()
    expected = skill.get("expectedArtifact")
    missing = bool(expected) and not _exists(root, expected)
    if not _truthy(skill.get("proposed")):
        return "Executed but not proposed" if _truthy(skill.get("executed")) else "Not proposed"
    if result == "completed":
        if missing:
            return "Proposed, completed, but expected artifact missing"
        if str(skill.get("validation", "")).lower().startswith("invalid"):
            return "Proposed, completed, but output invalid"
        return "Proposed and executed"
    if result == "failed":
        return "Proposed, failed" + (" (expected artifact missing)" if missing else "")
    if result == "blocked":
        return "Proposed but blocked"
    if result == "skipped":
        return "Proposed but skipped"
    if result == "stopped" or str(skill.get("decision", "")).lower() == "stop":
        return "Phase stopped by the user"
    return "Proposed, not executed"


def build(rec):
    rec = dict(rec)
    rec["artifacts"] = on_disk(rec)
    missing = [a.get("path") for a in rec["artifacts"] if str(a.get("onDisk", "")).startswith("NO")]
    skills = [s for s in (rec.get("skills") or []) if isinstance(s, dict)]
    by = {s.get("skill"): s for s in skills}
    root = rec.get("projectRoot") or ""
    for s in skills:
        s["comparison"] = compare(s, root)
        s["expectedOnDisk"] = ("" if not s.get("expectedArtifact") else
                               "Yes" if _exists(root, s["expectedArtifact"]) else "NO - file not found")
    counts = {}
    for s in skills:
        if _truthy(s.get("proposed")) or _truthy(s.get("executed")):
            counts[s["comparison"]] = counts.get(s["comparison"], 0) + 1
    proposed = (rec.get("proposed") or {}).get("phases") or []
    handoffs = [f"{h.get('from')} -> {h.get('to')}: {h.get('artifact')} ({h.get('validation')})"
                for h in rec.get("handoffs") or [] if isinstance(h, dict)]

    def names(*results):
        return [n for n, s in by.items() if str(s.get("result", "")).lower() in results]

    summary = [
        ("Field", "Value"),
        ("Run ID", rec.get("runId")), ("Timestamp", rec.get("timestamp")),
        ("Project name", rec.get("projectName")), ("Project root", rec.get("projectRoot")),
        ("Project type", rec.get("projectType")), ("Execution mode", rec.get("executionMode")),
        ("Selected action", rec.get("action")), ("Selected skill", rec.get("selectedSkill")),
        ("Confirmed input sources", rec.get("confirmedSources")),
        ("Proposed phases (order)", [f"{p.get('order')}. {p.get('skill')}" for p in proposed if isinstance(p, dict)]),
        ("Proposed versus actual", counts or "No proposal recorded"),
        ("Artifact handoffs", handoffs or "None"),
        ("Requirements / source references", rec.get("sources")),
        ("Skills executed", names("completed", "failed")),
        ("Skills skipped", names("skipped")),
        ("Skills blocked", names("blocked")),
        ("Skills stopped", names("stopped")),
        ("Listed artifact paths not found on disk", missing or "None"),
        ("Overall actual outcome", rec.get("overallOutcome")),
        ("Report location", rec.get("reportLocation")),
    ]
    ex = [by.get(n, {"skill": n, "selected": False, "executed": False}) for n in SKILLS]
    ex += [s for n, s in by.items() if n not in SKILLS]
    return [
        ("Run Summary", [list(r) for r in summary], [34, 90]),
        ("Detected vs Changes", table(rec.get("changes"), [
            ("Requirement ID / artifact", "item"), ("Artifact path", "path"), ("Source / baseline", "source"),
            ("Detected", "detected"), ("Existing content or behavior", "existing"), ("Proposed change", "proposed"),
            ("Actual change performed", "actualChange"), ("Approved", "approved"), ("Result", "result"),
            ("Evidence / output reference", "evidence"),
            ("State (Detected/Proposed/Changed/Unchanged/Not applied)", "state")]),
         [28, 40, 28, 36, 36, 36, 36, 14, 18, 36, 22]),
        ("Skill Execution", table(ex, [
            ("Skill", "skill"), ("Selected", "selected"), ("Executed", "executed"), ("Inputs used", "inputsUsed"),
            ("Prerequisites checked", "prerequisitesChecked"), ("Actual execution result", "result"),
            ("Required output", "requiredOutput"), ("Report / artifact location", "artifactLocation"),
            ("Approval requirement", "approvalRequirement"), ("Approval outcome", "approvalOutcome"),
            ("Reason for skip, block, failure or stop", "reason"),
            ("Proposed", "proposed"), ("Proposed order", "proposedOrder"), ("User decision (Go Ahead/Skip/Stop)", "decision"),
            ("Expected artifact", "expectedArtifact"), ("Expected artifact on disk", "expectedOnDisk"),
            ("Artifact validation", "validation"), ("Handoff to next phase", "handoff"),
            ("Proposed versus actual", "comparison")]),
         [26, 10, 10, 34, 34, 18, 30, 40, 26, 26, 40, 10, 10, 18, 36, 20, 28, 30, 34]),
        ("Artifact Inventory", table(rec.get("artifacts"), [
            ("Artifact", "name"), ("Path", "path"), ("Type", "type"), ("Existing or generated", "existingOrGenerated"),
            ("Source skill", "sourceSkill"), ("Reused", "reused"), ("Changed", "changed"), ("Approved", "approved"),
            ("Preserved", "preserved"), ("Report / reference", "reference"), ("Exists on disk", "onDisk")]),
         [30, 50, 16, 18, 24, 10, 10, 12, 12, 34, 20]),
        ("Prerequisites and Approvals", table(rec.get("prerequisites"), [
            ("Required prerequisite", "required"), ("Skill requiring it", "skill"), ("Available", "available"),
            ("Validated", "validated"), ("Missing input details", "missingDetails"),
            ("User action requested", "userActionRequested"), ("Approval requirement", "approvalRequirement"),
            ("Approval outcome", "approvalOutcome")]),
         [34, 26, 12, 12, 40, 36, 30, 30]),
    ]


def _charts_of(sh):
    c = sh[3] if len(sh) > 3 else None
    return [c] if isinstance(c, dict) else [x for x in (c or []) if x]


def write(path, sheets):
    """sheets: (name, rows, widths) or (name, rows, widths, chart, opts); chart = one dict or a list of dicts {title, labels, values, first_row, last_row, colors?, anchor?, cat_col?, val_col?}:
    each draws a native pie chart."""
    charted = [i for i, sh in enumerate(sheets, 1) if _charts_of(sh)]
    total_charts = sum(len(_charts_of(sh)) for sh in sheets)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                    for i in range(1, len(sheets) + 1))
          + "".join(f'<Override PartName="/xl/drawings/drawing{k}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>' for k in range(1, len(charted) + 1))
          + "".join(f'<Override PartName="/xl/charts/chart{k}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>' for k in range(1, total_charts + 1))
          + '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          + "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, *_rest) in enumerate(sheets, 1))
          + '</sheets></workbook>')
    wbrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                        for i in range(1, len(sheets) + 1))
              + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
              '</Relationships>')
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as z:  # "x": fails rather than overwrite
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbrels)
        z.writestr("xl/styles.xml", STYLES)
        chart_no = 0
        for i, sh in enumerate(sheets, 1):
            name, rows, widths = sh[:3]
            charts = _charts_of(sh)
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(rows, widths, drawing=bool(charts), opts=sh[4] if len(sh) > 4 else None))
            if charts:
                k = charted.index(i) + 1
                z.writestr(f"xl/worksheets/_rels/sheet{i}.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                           '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                           f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing{k}.xml"/></Relationships>')
                z.writestr(f"xl/drawings/drawing{k}.xml", _drawing_xml(charts))
                drels = []
                for n, chart in enumerate(charts, 1):
                    chart_no += 1
                    drels.append(f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart{chart_no}.xml"/>')
                    z.writestr(f"xl/charts/chart{chart_no}.xml", _pie_chart_xml(name, chart))
                z.writestr(f"xl/drawings/_rels/drawing{k}.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                           '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(drels) + '</Relationships>')


def main(argv):
    if "--now" in argv:
        print(datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
        return 0
    if "--template" in argv:
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    if len(argv) < 2:
        print("usage: build_run_report.py <run-record.json> [--out <folder>]", file=sys.stderr)
        return 1
    src = argv[1]
    out_dir = os.path.dirname(os.path.abspath(src))
    if "--out" in argv:
        out_dir = os.path.abspath(argv[argv.index("--out") + 1])
    try:
        with open(src, encoding="utf-8-sig") as f:
            rec = json.load(f)
        if not isinstance(rec, dict):
            raise ValueError("run record must be a JSON object")
    except Exception as e:
        print(f"Cannot read run record: {e}", file=sys.stderr)
        return 1
    os.makedirs(out_dir, exist_ok=True)
    m = re.search(r"(\d{8})_(\d{6})", os.path.basename(src)) or re.search(r"(\d{8})_(\d{6})", str(rec.get("timestamp", "")))
    stamp = f"{m.group(1)}_{m.group(2)}" if m else datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(out_dir, f"QA_Plugin_Run_{stamp}")
    path, n = base + ".xlsx", 1
    while os.path.exists(path):
        n += 1
        path = f"{base}_{n:02d}.xlsx"
    write(path, build(rec))
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
