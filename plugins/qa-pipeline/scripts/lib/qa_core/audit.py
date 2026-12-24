"""The run report workbook: Summary first, Conversation, Open Questions, then ONE worksheet for each skill that produced output (the Requirements Traceability sheet also carries the coverage pie chart); built ONLY from the workflow's persisted state and the skills' own JSON outputs.

It reuses the existing report generator (build_run_report.write / table: stdlib-only OOXML), so no new dependency is needed. Every cell comes from a
recorded fact: a question, answer, approval, artifact, change or timestamp that is not in the state is left empty, never invented.
The workbook is run-owned: `write_workbook` builds it beside the final path and replaces it atomically; it never touches another run's file.
"""
import os
import re
import sys

from . import contract
from .model import repair_text

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import build_run_report as brr  # noqa: E402
from . import report_sheets  # noqa: E402
from . import skill_views  # noqa: E402

CONVO_SHEET = "Conversation History"
SHEETS = ["Summary"]   # plus one sheet per skill that produced output


def _name(path):
    return os.path.basename(str(path).replace("\\", "/"))


def _exists(path):
    return "Yes" if os.path.exists(path) else "NO - file not found"


def _events(st, *names):
    return [h for h in st.get("history", []) if h.get("event") in names]


def _tbl(headers, rows):
    return [list(headers)] + [list(r) for r in rows]


TRACE_SKILL = "requirements-traceability"
TRACE_SHEET = "Traceability Summary"
TRACE_COLORS = ["2A7F62", "D69E2E", "C0392B"]          # covered, partially covered, not covered


def _trace_pie(st, t):
    """The small table behind the pie of the Requirements Traceability sheet. When the run has a traceability record it is the ONE source of coverage (the same Covered / Partially / Not covered figures the
    Summary shows, from the record's own definition); the pairwise engine's figures are used only when there is no record, and then without a 'Partially covered' slice (that engine never produces one)."""
    from . import lineage
    tr = st.get("traceability") or {}
    rec = lineage.load(tr["file"]) if tr.get("file") else None
    s = ((rec or {}).get("coverage") or {}).get("summary") or {}
    if s.get("sourceRequirements") and s.get("downstreamTypesPresent"):
        return [["Coverage status", "Requirements"], ["Covered", s["Covered"]], ["Partially covered", s["Partially covered"]], ["Not covered", s["Not covered"]]]
    return [["Coverage status", "Source records"], ["Covered", t["covered"]], [("Not covered" + (f" (incl. {t['suggested']} suggested link, not confirmed)" if t.get("suggested") else "")), t["uncovered"]]]


def _trace_chart(side):
    """The pie of the Requirements Traceability sheet, from the rows of `_trace_pie` (a slice per row: no empty 'Partially covered' slice when the figures have none)."""
    pairs = side[1:]
    total = sum(p[1] for p in pairs)
    N = brr.Num
    colors = TRACE_COLORS if len(pairs) == 3 else TRACE_COLORS[:1] + TRACE_COLORS[2:]
    return {"title": f"Requirements Traceability: {pairs[0][1]} of {total} covered", "labels": [r[0] for r in pairs], "values": [N(r[1]) for r in pairs],
            "first_row": 2, "last_row": 1 + len(pairs), "colors": colors, "anchor": (12, 5, 20, 24), "cat_col": "K", "val_col": "L"}


def trace_summary(st):
    """What the Requirements Traceability skill reported in THIS run, read from the traceability_*.json it wrote (the numbers are the engine's own,
    never recomputed or invented). None when the skill produced no readable result in this run."""
    import json
    files = [a for a in st.get("artifacts", []) if a.get("skill") == TRACE_SKILL
             and _name(a.get("path", "")).startswith("traceability_") and a.get("path", "").lower().endswith(".json")]
    for rec in reversed(files):                                   # the latest result wins; an unreadable one falls back to the one before
        try:
            with open(rec["path"], encoding="utf-8") as h:
                res = json.load(h)
            cov = res["coverage"]
        except (OSError, ValueError, KeyError):
            continue
        total = cov.get("sourceRecords") or 0
        covered, partial = cov.get("covered", cov.get("sourceCovered", 0)), cov.get("partial", 0)
        return {"file": rec["path"], "at": rec.get("at"), "runs": len(files), "source": res.get("sourceLabel"), "target": res.get("targetLabel"),
                "inputs": res.get("sources") or [], "sourceName": (res.get("sources") or [""])[0], "targetName": (res.get("sources") or ["", ""])[-1] if len(res.get("sources") or []) > 1 else "", "total": total, "covered": covered, "partial": partial, "uncovered": cov.get("uncovered", total - covered - partial),
                "percent": cov.get("coveragePercent"), "suggested": cov.get("suggested", 0), "coverageStatus": cov.get("coverageStatus", ""), "validated": cov.get("validatedMappings", 0), "weak": len(res.get("weak", [])),
                "invalid": len(res.get("invalid", [])), "unmappedSource": [r.get("id") for r in res.get("unmappedSource", [])],
                "unmappedTarget": len(res.get("unmappedTarget", [])), "targetRecords": cov.get("targetRecords"), "byPriority": cov.get("byPriority") or {},
                "matrix": next((a["path"] for a in st.get("artifacts", []) if a.get("skill") == TRACE_SKILL and a.get("path", "").lower().endswith(".csv")), "")}
    return None


def _load(path):
    import json
    if not path.lower().endswith(".json") or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8-sig") as h:
            data = json.load(h)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _questions_of(data):
    qs = data.get("openQuestions")
    if not isinstance(qs, list):
        qs = (data.get("clarification") or {}).get("openQuestions") if isinstance(data.get("clarification"), dict) else None
    return qs if isinstance(qs, list) else []


def _qtype(kind):
    return (str(kind or "").replace("-", " ").replace("_", " ").strip().capitalize()) or "Question"


def _plain_question(q, texts):
    """One clear sentence the person can answer. The recorded question stays the evidence; this only rewrites its wording around the statement it is about."""
    kind, detail = q.get("kind", ""), str(q.get("question") or q.get("detail") or q.get("text") or "").strip()
    about = q.get("about") if isinstance(q.get("about"), dict) else {}
    stmt = " ".join(str(texts.get(about.get("id"), "") or "").split())
    src = about.get("source") or q.get("source") or ""
    where = f" (from {src})" if src else ""
    if stmt and kind == "unclear-business-rule" and detail.startswith("no obligation stated"):
        return f'Is "{stmt}"{where} a requirement the system must meet, or only background text? If it is a requirement, please state what is required (shall / must / should).'
    if stmt and kind == "unsupported-statement":
        return f'"{stmt}"{where} makes an absolute claim (always / never / all). What is the source, and are there exceptions?'
    if stmt and kind == "missing-information" and detail.startswith("a limit is mentioned"):
        return f'"{stmt}"{where} mentions a limit without a value. What is the exact limit?'
    if stmt:
        return f'About "{stmt}"{where}: {detail}'
    return detail


def _count(items, key):
    out = {}
    for i in items:
        k = str(i.get(key, "")) if isinstance(i, dict) else str(i)
        out[k] = out.get(k, 0) + 1
    return ", ".join(f"{k or 'unspecified'}: {v}" for k, v in sorted(out.items(), key=lambda kv: -kv[1]))


def _skill_detail(data):
    """What a skill's own JSON says, as (section, item, detail) rows. Every figure is read from the file; nothing is computed from outside it."""
    rows = []
    status = data.get("status") or (data.get("specification") or {}).get("status")
    oq = _questions_of(data)
    oq_text = f"{len(oq)} ({_count(oq, 'kind')})" if oq else "none"
    if isinstance(data.get("inventory"), list):                                   # requirements discovery
        inv = data["inventory"]
        cl = data.get("clarification") if isinstance(data.get("clarification"), dict) else {}
        rows.append(("What was analysed", "Sources read", _count(inv, "source")))
        rows.append(("What was analysed", "Statements extracted", f"{len(inv)} ({_count(inv, 'type')})"))
        rows.append(("What was analysed", "Review state", _count(inv, "status")))
        rows.append(("Questions", "Open questions", oq_text))
        for k, label in (("assumptions", "Assumptions"), ("contradictions", "Contradictions"), ("duplicates", "Duplicates")):
            v = cl.get(k)
            if isinstance(v, list):
                rows.append(("What is left", label, f"{len(v)} found" if v else "none found"))
        rows.append(("What is left", "Still unreviewed", f"{sum(1 for i in inv if i.get('status') == 'unreviewed')} of {len(inv)} statements need review by the business"))
    if isinstance(data.get("specification"), dict):                               # Specification Analysis
        spec, an = data["specification"], data.get("analysis") or {}
        sm = an.get("summary") or {}
        reqs = spec.get("requirements") or []
        rows.append(("What was analysed", "Requirements analysed", f"{sm.get('requirements', len(reqs))} (functional {sm.get('functional', 0)}, non-functional {sm.get('nonFunctional', 0)}, business rules {sm.get('businessRules', 0)})"))
        rows.append(("Result", "With acceptance criteria", str(sm.get("withAcceptanceCriteria", 0))))
        rows.append(("Result", "Testable", f"{sm.get('testable', 0)} of {len(reqs) - sm.get('contextStatements', 0)} requirement statements"))
        tech = an.get("technical") or {}
        rows.append(("Result", "Dependencies / errors and retries / phases", f"{len(tech.get('dependencies') or [])} / {len(tech.get('errorsAndRetries') or [])} / {len(tech.get('implementationPhases') or [])}"))
        rows.append(("Result", "Conflicts", str(sm.get("conflicts", 0))))
        issues = an.get("issues") or []
        rows.append(("What is left", "Issues found", f"{len(issues)} ({_count(issues, 'kind')})" if issues else "none"))
        gaps = {}
        for r in reqs:
            for g in r.get("testabilityGaps") or []:
                gaps[g] = gaps.get(g, 0) + 1
        for g, n in sorted(gaps.items(), key=lambda kv: -kv[1])[:5]:
            rows.append(("What is left", "Testability gap", f"{g}: {n} requirement(s)"))
        rows.append(("Questions", "Open questions", oq_text))
    if isinstance(data.get("testCases"), list):                                   # scenarios / test cases
        if isinstance(data.get("scenarios"), list):
            rows.append(("What was produced", "Scenarios", f"{len(data['scenarios'])} ({_count(data['scenarios'], 'type')})"))
        tcs = data["testCases"]
        rows.append(("What was produced", "Test cases", f"{len(tcs)} (by priority {_count(tcs, 'priority')})"))
        if isinstance(data.get("coverage"), list):
            rows.append(("What is left", "Coverage checklist", _count(data["coverage"], "status")))
        rows.append(("Questions", "Open questions", oq_text))
    if not rows:                                                                  # any other skill: what the file holds, by top-level section
        for k, v in data.items():
            if k in ("openQuestions", "status", "note"):
                continue
            if isinstance(v, (list, dict)):
                rows.append(("What the output holds", k, f"{len(v)} item(s)"))
            elif v not in (None, ""):
                rows.append(("What the output holds", k, str(v)[:200]))
        rows.append(("Questions", "Open questions", oq_text))
    if status:
        rows.append(("Result", "Status", str(status)))
    if data.get("note"):
        rows.append(("Result", "Note", str(data["note"])))
    return rows


CELL_MAX = 30000
FURTHER = {
    "requirements-discovery": "Answer or keep open the open questions; confirm which background statements are really requirements; resolve contradictions; then run Specification Analysis.",
    "requirements-analysis": "Add acceptance criteria to requirements that have none; clear the testability gaps; resolve conflicts; then run User Story Finalization.",
    "user-story-finalization": "Fill every [MISSING] item (role, business benefit, acceptance criteria) with the Product Owner; approve; then run Test Scenario Design.",
    "test-scenario-design": "Review the scenarios and answer the open questions; then run Test Case Generation.",
    "test-case-generation": "Review and approve the test cases; answer open questions; then run Test Data Generation.",
    "test-data-generation": "Review the datasets and the fields reported as unsupported; add missing constraints; then run Deduplication Validation.",
    "deduplication-validation": "Review each finding and decide Retain / Merge / Edit / Investigate; nothing is changed without a named approval; then run Playwright Generation.",
    "playwright-generation": "Run the suite (run-tests.bat), verify the locators, implement the test.fixme cases; then run Test Failure Analysis on the real results.",
    "test-failure-analysis": "Fix automation defects, raise application defects, correct environment issues; re-run the suite; then run Requirements Traceability.",
    "requirements-traceability": "Review weak and unmapped records; add the missing links; confirm the matrix.",
}


def _t(v, n=None):
    """One line of text, never shortened (the report shows every word; `n` is kept for older callers and ignored)."""
    return " ".join(str(v if v is not None else "").split())


def _lines(items, cap=CELL_MAX):
    """One readable line per item, joined into a single cell (Excel limits a cell to 32,767 characters)."""
    out, size = [], 0
    for i, line in enumerate(items):
        if size + len(line) + 1 > cap:
            out.append(f"… and {len(items) - i} more (see the skill's JSON output)")
            break
        out.append(line)
        size += len(line) + 1
    return "\n".join(out)


def _ref(r):
    r = r if isinstance(r, dict) else {}
    return ", ".join(f"{k} {v}" for k, v in r.items() if v not in (None, ""))


def _skill_report(skill, data):
    """Rows (section, item, summary, list) that let the person read the skill's whole result in the workbook: what it analysed, what counted as a requirement and
    what did not (with the reason), how it classified, the issues, and what to do next. Every figure and line is read from the skill's own JSON."""
    rows = []
    oq = _questions_of(data)
    rv = data.get("review")
    if isinstance(rv, dict):                                                      # any skill run in review mode (scripts/MODES.md)
        fs = [f for f in (rv.get("findings") or []) if isinstance(f, dict)]
        rows.append(("R. Review", "Verdict", f"{rv.get('verdict')}", _t(rv.get("summary") or "", 600)))
        rows.append(("R. Review", "Checked against", ", ".join(str(x) for x in (rv.get("checkedAgainst") or [])) or "the supplied material only", ""))
        rows.append(("R. Review", "Findings by severity", f"{len(fs)} ({_count(fs, 'severity')})" if fs else "none",
                     _lines([f"{f.get('id')} | {f.get('severity')} | {f.get('item')} | {_t(f.get('issue'), 220)} | {f.get('source', '')} | fix: {_t(f.get('recommendation'), 220)}" for f in fs])))
    if isinstance(data.get("inventory"), list):                                   # requirements discovery
        inv, cl, ex = data["inventory"], (data.get("clarification") if isinstance(data.get("clarification"), dict) else {}), (data.get("excluded") or {})
        srcs = {}
        for i in inv:
            srcs[i.get("source", "")] = srcs.get(i.get("source", ""), 0) + 1
        rows.append(("1. What it analysed", "Sources read", f"{len(srcs)} source(s), {len(inv)} statements extracted", _lines([f"{k}: {v} statements" for k, v in srcs.items()])))
        rows.append(("1. What it analysed", "Statements found (original wording)", f"{len(inv)}",
                     _lines([f"{i.get('id')} | {i.get('type')} | {_t(i.get('originalText'))} | {i.get('source')} {_ref(i.get('ref'))}" for i in inv])))
        req = [i for i in inv if i.get("type") in ("requirement", "user-story", "acceptance-criterion", "specification")]
        bg = [i for i in inv if i not in req]
        rows.append(("2. Requirements", "Counted as requirements", f"{len(req)}", _lines([f"{i.get('id')} | {_t(i.get('originalText'))}" for i in req])))
        rows.append(("2. Requirements", "Kept as statements, not confirmed as requirements", f"{len(bg)}",
                     "These have no requirement ID and no must/shall wording (background, context or goals). Each is raised as an open question so the business can confirm.\n"
                     + _lines([f"{i.get('id')} | {_t(i.get('originalText'))}" for i in bg])))
        items = ex.get("items") or []
        why = [f"{i.get('id')} | {_t(i.get('text'))} | Why excluded: {i.get('reason')} | {i.get('source')} {_ref(i.get('ref'))}" for i in items]
        if ex.get("uiObservations"):
            why.append(f"{ex['uiObservations']} UI element(s) | Why excluded: {ex.get('uiNote')}")
        rows.append(("2. Requirements", "Excluded, not requirements", f"{len(items)} document rows" + (f" + {ex['uiObservations']} UI observations" if ex.get("uiObservations") else ""),
                     _lines(why) if why else "Nothing was excluded." if "excluded" in data else "This output was produced before exclusions were recorded; run the skill again to see them."))
        rows.append(("3. How it classified", "Statement types", _count(inv, "type"), ""))
        rows.append(("3. How it classified", "Open question kinds", _count(oq, "kind") if oq else "none", ""))
        rows.append(("4. Issues reported", "Open questions", f"{len(oq)}", _lines([f"{q.get('id')} | {_qtype(q.get('kind'))} | {(q.get('about') or {}).get('id', '')} | {_t(q.get('detail') or q.get('question'))}" for q in oq if isinstance(q, dict)])))
        for k, label in (("contradictions", "Contradictions"), ("duplicates", "Duplicates"), ("assumptions", "Assumptions")):
            v = cl.get(k)
            if isinstance(v, list):
                rows.append(("4. Issues reported", label, f"{len(v)}", _lines([f"{_t((x.get('left') or {}).get('id', ''))} vs {_t((x.get('right') or {}).get('id', ''))} | {_t(x.get('detail') or x.get('differingValues') or '')}" if 'left' in x else _t(x.get('detail')) for x in v if isinstance(x, dict)])))
    elif isinstance(data.get("specification"), dict):                             # Specification Analysis
        spec, an, ex = data["specification"], data.get("analysis") or {}, (data.get("excluded") or {})
        sm, reqs, issues = an.get("summary") or {}, spec.get("requirements") or [], an.get("issues") or []
        rows.append(("1. What it analysed", "Statements analysed", f"{len(reqs)}", _lines([f"{r.get('id')} | {r.get('class')} | {'testable' if r.get('testable') else 'not testable'} | {_t(r.get('text'))}" for r in reqs])))
        items = ex.get("items") or []
        is_req = [r for r in reqs if r.get("type") in ("requirement", "user-story", "acceptance-criterion", "specification")]
        bgd = [r for r in reqs if r not in is_req]
        rows.append(("2. Requirements", "Counted as requirements", f"{len(is_req)} (same definition as Requirements Discovery)", _lines([f"{r.get('id')} | {_t(r.get('text'))}" for r in is_req])))
        rows.append(("2. Requirements", "Background statements also analysed", f"{len(bgd)}", "Analysed for testability, but not confirmed as requirements by the business.\n" + _lines([f"{r.get('id')} | {_t(r.get('text'))}" for r in bgd])))
        rows.append(("2. Requirements", "Excluded, not requirements", f"{len(items)} document rows" + (f" + {ex['uiObservations']} UI observations" if ex.get("uiObservations") else ""),
                     _lines([f"{i.get('id')} | {_t(i.get('text'))} | Why excluded: {i.get('reason')}" for i in items]) or ("Nothing was excluded." if "excluded" in data else "This output was produced before exclusions were recorded; run the skill again to see them.")))
        for key, label in (("functional", "Functional"), ("non-functional", "Non-functional")):
            sel = [r for r in reqs if r.get("class") == key]
            rows.append(("3. How it classified", label, f"{len(sel)}", _lines([f"{r.get('id')} | {_t(r.get('text'))}" for r in sel])))
        br = [r for r in reqs if r.get("businessRule")]
        rows.append(("3. How it classified", "Business rules", f"{len(br)}", _lines([f"{r.get('id')} | {_t(r.get('text'))}" for r in br])))
        ac = [r for r in reqs if r.get("acceptanceCriteria")]
        rows.append(("3. How it classified", "With acceptance criteria", f"{len(ac)}", _lines([f"{r.get('id')} | {_t(r.get('acceptanceCriteria'))}" for r in ac])))
        tn = [r for r in reqs if r.get("testable")]
        nt = [r for r in reqs if r.get("testable") is False]
        rows.append(("3. How it classified", "Testable", f"{len(tn)} of {len(tn) + len(nt)} requirement statements", _lines([f"{r.get('id')} | {_t(r.get('text'))}" for r in tn])))
        rows.append(("3. How it classified", "Not testable, and why", f"{len(nt)}", _lines([f"{r.get('id')} | {'; '.join(r.get('testabilityGaps') or [])} | {_t(r.get('text'), 160)}" for r in nt])))
        rows.append(("4. Issues reported", "Issues by kind", f"{len(issues)} ({_count(issues, 'kind')})" if issues else "none",
                     _lines([f"{i.get('id')} | {i.get('kind')} | {_t(i.get('detail'), 200)} | {i.get('source', '')} {_ref(i.get('ref'))}" for i in issues])))
        cf = an.get("conflicts") or []
        rows.append(("4. Issues reported", "Conflicts", f"{len(cf)}", _lines([f"{c.get('left')} vs {c.get('right')} | {_t(c.get('why'), 240)}" for c in cf]) or "none found"))
    elif isinstance(data.get("stories"), list):                                   # user stories
        st_, sm = data["stories"], data.get("summary") or {}
        old = [x for x in st_ if x.get("origin") == "existing"]
        new = [x for x in st_ if x.get("origin") != "existing"]
        rows.append(("1. What it analysed", "Stories in the sources", f"{len(old)} existing story(ies) preserved as written", _lines([f"{x.get('id')} | {_t(x.get('story'))}" for x in old]) or "The sources contain no user stories."))
        rows.append(("1. What it analysed", "New stories drafted", f"{len(new)} (one per requirement that no story covers)", _lines([f"{x.get('id')} | for {x.get('forRequirement', '')} | {_t(x.get('story'))}" for x in new])))
        rows.append(("2. Requirements", "Counted / excluded", "Only requirements that state a behaviour and that no existing story cites get a new story",
                     "Metadata, background text and acceptance criteria never become stories."))
        miss = {}
        for x in st_:
            for m in x.get("missing") or []:
                miss[m] = miss.get(m, 0) + 1
        rows.append(("3. How it classified", "Status", _count(st_, "status"), data.get("status", "")))
        rows.append(("4. Issues reported", "Missing information", f"{sum(miss.values())} item(s) in {sum(1 for x in st_ if x.get('missing'))} story(ies): " + ", ".join(f"{k} {v}" for k, v in miss.items()),
                     _lines([f"{x.get('id')} | missing: {', '.join(x.get('missing') or [])}" for x in st_ if x.get("missing")])))
    elif isinstance(data.get("testCases"), list):                                 # scenarios / test cases
        sc, tcs = data.get("scenarios") if isinstance(data.get("scenarios"), list) else [], data["testCases"]
        if sc:
            rows.append(("1. What it analysed", "Scenarios designed", f"{len(sc)} ({_count(sc, 'type')})", _lines([f"{x.get('id')} | {x.get('type')} | {x.get('acId')} | {_t(x.get('title'))}" for x in sc])))
        rows.append(("1. What it analysed", "Test cases", f"{len(tcs)} (priority {_count(tcs, 'priority')})", _lines([f"{x.get('id')} | {x.get('acId', '')} | {_t(x.get('title'))} | expected: {_t(x.get('expected'), 160)}" for x in tcs])))
        cs = data.get("coverageSummary") or {}
        if cs.get("naTechniques"):
            rows.append(("2. Requirements", "Techniques marked N/A, and why", f"{len(cs['naTechniques'])}", _lines([f"{k} | {v}" for k, v in cs["naTechniques"].items()])))
        rows.append(("3. How it classified", "By technique", _count(tcs, "technique"), ""))
        rows.append(("4. Issues reported", "Open questions", f"{len(oq)}", _lines([f"{q.get('id')} | {_qtype(q.get('kind'))} | {_t(q.get('question') or q.get('detail'))} | {q.get('source', '')}" for q in oq if isinstance(q, dict)])))
    elif isinstance(data.get("datasets"), list):                                  # test data
        ds, un, val = data["datasets"], data.get("unsupported") or [], data.get("validation") or {}
        rows.append(("1. What it analysed", "Datasets generated", f"{len(ds)} ({_count(ds, 'category')})", _lines([f"{d.get('id')} | {d.get('testCase')} | {d.get('field')} | {d.get('category')} | {_t(d.get('value'), 60)} | {d.get('note')}" for d in ds])))
        rows.append(("3. How it classified", "By category", _count(ds, "category"), ""))
        rows.append(("4. Issues reported", "Unsupported fields", f"{len(un)}", _lines([f"{u.get('testCase')} | {u.get('field', '')} | {u.get('reason')}" for u in un])))
        rows.append(("4. Issues reported", "Validation", "complete" if val.get("complete") else "not complete", _lines([f"{x.get('testCase')} | {x.get('problem')}" for x in (val.get("limited") or []) + (val.get("casesWithoutData") or [])])))
    elif isinstance(data.get("findings"), list):                                  # deduplication
        fd, sm = data["findings"], data.get("summary") or {}
        rows.append(("1. What it analysed", "Records compared", f"{sm.get('sourceRecords', '')}" + (f" against {sm.get('targetRecords')}" if sm.get("targetRecords") is not None else ""), ""))
        rows.append(("3. How it classified", "Findings by category", f"{len(fd)} ({_count(fd, 'category')})", _lines([f"{f.get('id')} | {f.get('category')} | {(f.get('left') or {}).get('id')} vs {(f.get('right') or {}).get('id')} | {f.get('recommendation')} | {_t(f.get('rationale'), 160)}" for f in fd])))
        q = data.get("quality") or []
        rows.append(("4. Issues reported", "Quality issues", f"{len(q)}", _lines([f"{x.get('id')} | {x.get('issue')} | {x.get('source', '')}" for x in q])))
    elif isinstance(data.get("mapped"), list):                                    # traceability
        cv = data.get("coverage") or {}
        rows.append(("1. What it analysed", "Records", f"{cv.get('sourceRecords', '')} source, {cv.get('targetRecords', '')} target", ""))
        rows.append(("3. How it classified", "Mappings", f"{len(data['mapped'])} validated", _lines([f"{(m.get('source') or {}).get('id')} -> {(m.get('target') or {}).get('id')} | {m.get('basis')}" for m in data["mapped"]])))
        rows.append(("3. How it classified", "Coverage", f"{cv.get('coveragePercent', '')}% ({cv.get('covered', '')} covered, {cv.get('partial', '')} partial, {cv.get('uncovered', '')} uncovered)", ""))
        rows.append(("4. Issues reported", "Unmapped source records", f"{len(data.get('unmappedSource') or [])}", _lines([f"{x.get('id')} | {_t(x.get('title'))}" for x in data.get("unmappedSource") or []])))
        rows.append(("4. Issues reported", "Invalid or weak mappings", f"{len(data.get('invalid') or [])} invalid, {len(data.get('weak') or [])} weak", _lines([f"{x.get('cited', '')} | {x.get('problem', '')}" for x in data.get("invalid") or []])))
    elif isinstance(rv, dict):                                                    # a review file: the review rows above are the whole result
        rows.append(("4. Issues reported", "Open questions", f"{len(oq)}", _lines([f"{q.get('id')} | {_t(q.get('detail') or q.get('question'))}" for q in oq if isinstance(q, dict)])))
        rows.append(("5. Further actions", "What to do next", "Fix the findings (run this skill again and choose Refine), or generate new material.", ""))
        return rows
    else:
        return [(a, b, c, "") for a, b, c in _skill_detail(data)] + [("5. Further actions", "What to do next", FURTHER.get(skill, ""), "")]
    done = len([q for q in oq if isinstance(q, dict) and q.get("status") not in (None, "open")])
    act = FURTHER.get(skill, "")
    if oq:
        act = f"{len(oq) - done} open question(s) still need an answer. " + act
    rows.append(("5. Further actions", "What to do next", act, ""))
    if data.get("status"):
        rows.append(("6. Status", "Result status", str(data["status"]), str(data.get("note") or "")))
    return rows


def _latest_per_output(arts):
    """A skill that ran twice leaves two files of the same kind (for example two discovery outputs). The report reads only the NEWEST of each kind per skill, so a
    superseded file can never double-count issues or questions."""
    import re
    best = {}
    for a in arts:
        stem = re.sub(r"_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(_\d{2})?(_v\d+)?(?=\.[^.]+$)", "", os.path.basename(a.get("path", "")))
        key = (a.get("skill"), stem)
        mine = os.path.basename(a.get("path", ""))[len(stem.rsplit(".", 1)[0]):]      # the file's own timestamp: the newest FILE wins, not the newest registration
        theirs = os.path.basename(best[key].get("path", ""))[len(stem.rsplit(".", 1)[0]):] if key in best else ""
        if key not in best or mine >= theirs:
            best[key] = a
    keep = {id(v) for v in best.values()}
    return [a for a in arts if id(a) in keep]


def _unresolved_contradictions(disc):
    """How many unresolved contradictions a discovery output records (the same rule openq.collect applies): they are Open Questions rows although the file's own `openQuestions` leaves them out."""
    clar = (disc.get("clarification") if isinstance(disc, dict) else None) or {}
    out = 0
    for c in (clar.get("contradictions") or []) if isinstance(clar, dict) else []:
        if isinstance(c, dict) and str(c.get("status", "unresolved")) == "unresolved" and (c.get("left") or {}).get("text") and (c.get("right") or {}).get("text"):
            out += 1
    return out


def _is_approved(sk):
    return any(a.get("confirmed") and a.get("decision") == "Approved" for a in sk.get("approvals", []) if isinstance(a, dict))


def _overall(st, order, skills):
    """One plain sentence on how the workflow ended, from the recorded phase states."""
    n = len(order)
    by = lambda state: [contract.NAMES[x] for x in order if skills[x]["state"] == state]
    done, skipped, cancelled = by("COMPLETED"), by("SKIPPED"), by("CANCELLED")
    other = [contract.NAMES[x] for x in order if skills[x]["state"] in ("FAILED", "BLOCKED", "STOPPED")]
    notrun = [contract.NAMES[x] for x in order if skills[x]["state"] == "NOT_STARTED"]
    ready = [contract.NAMES[x] for x in order if skills[x]["state"] == "READY"]
    running = [contract.NAMES[x] for x in order if skills[x]["state"] == "IN_PROGRESS"]
    waiting = [contract.NAMES[x] for x in order if skills[x]["state"] == "WAITING_FOR_USER"]
    drafts = [contract.NAMES[x] for x in order if skills[x]["state"] == "COMPLETED" and not _is_approved(skills[x])]
    if len(done) == n:
        if drafts:                                                  # finished is not approved: a run of drafts never reads as "Completed"
            return f"All {n} phases finished; {len(drafts)} of {n} are DRAFT, not approved: {', '.join(drafts)}."
        return f"Completed: all {n} phases, all approved."
    parts = [f"{len(done)} of {n} phases completed"]
    if st.get("status") in ("CANCELLED", "COMPLETED", "PARTIALLY_COMPLETED", "FAILED", "STOPPED", "BLOCKED"):   # the run is closed: nothing is still running or waiting
        cancelled, running, waiting = cancelled + running + waiting, [], []
    for label, v in (("running", running), ("waiting for the user", waiting), ("skipped", skipped), ("not finished", cancelled), ("failed/blocked/stopped", other), ("ready", ready), ("not started", notrun)):
        if v:
            parts.append(f"{label}: {', '.join(v)}")
    lead = {"CANCELLED": "Cancelled. ", "PARTIALLY_COMPLETED": "Partially completed. ", "COMPLETED": "Partially completed. "}.get(st.get("status"), "In progress. ")
    return lead + "; ".join(parts) + "."


def _mode_rec(st, skill):
    rec = (st.get("modes") or {}).get(skill)
    return rec if isinstance(rec, dict) and rec.get("mode") else None


def _mode_text(st, skill):
    """"Review and give feedback (answer: ...)" for a skill whose Mode question was answered; empty when it was never asked."""
    rec = _mode_rec(st, skill)
    if not rec:
        return ""
    label = contract.mode_label(skill, rec["mode"])
    return label if not rec.get("answer") or rec["answer"] == label else f"{label} (answer: {rec['answer']})"


def _mode_outcome(st, skill, sk, arts):
    """What the chosen mode produced, read from the recorded output: review findings for Review, otherwise the generated or refined file."""
    rec = _mode_rec(st, skill)
    mine = [a for a in arts if a.get("skill") == skill]
    if not mine:
        return {"validate": "No review was recorded", "review": "Duplicate check chosen, but no review file was recorded"}.get(rec["mode"], "No output was recorded")
    data = next((d for d in (_load(a.get("path", "")) for a in mine) if isinstance(d, dict) and isinstance(d.get("review"), dict)), None)
    if rec["mode"] in ("validate", "review") and data:
        rv = data["review"]
        what = "Checked the supplied material for duplicates" if rec["mode"] == "review" else "Reviewed the supplied material"
        return f"{what}: verdict {rv.get('verdict')}, {len(rv.get('findings') or [])} finding(s); nothing was regenerated"
    verb = {"refine": "Refined the supplied material", "generate": "Generated new material", "validate": "Review chosen, but the output has no review block"}.get(rec["mode"], rec["mode"])
    return f"{verb}: {', '.join(_name(a.get('path', '')) for a in mine)}"


SHEET_NAMES = {
    "requirements-discovery": "Requirements Discovery", "requirements-analysis": "Specification Analysis", "user-story-finalization": "User Story Generation",
    "test-scenario-design": "Test Scenario Design", "test-case-generation": "Test Case Generation", "test-data-generation": "Test Data Generation",
    "deduplication-validation": "Deduplication Validation", "playwright-generation": "Playwright Generation", "test-failure-analysis": "Test Failure Analysis",
    "requirements-traceability": "Requirements Traceability",
}
SKILL_HEAD = ["Section", "ID", "Description", "Type", "Status", "Priority", "Details", "Source", "Reference"]
SKILL_WIDTHS = [28, 20, 70, 18, 18, 10, 70, 30, 26]
UNPRESENTED = ("This output's structure is not one the run report can present as a readable table, so its content is not shown here. Nothing was lost or converted: "
               "the complete result is in {name}, the skill's authoritative JSON.")


def _zip_rows(path):
    import zipfile
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if not i.is_dir():
                    out.append(["Files in the package", "", i.filename, os.path.splitext(i.filename)[1].lstrip(".").upper(), "", "", f"{i.file_size} bytes", _name(path), ""])
    except (OSError, ValueError):
        pass
    return out


def _skill_status(st, n):
    """EXECUTION status: what the skill did. Completed, Completed with limitations, Failed, Blocked, Skipped, Cancelled, Not Started, In progress. Never a business decision."""
    state = st.get("skills", {}).get(n, {}).get("state")
    return {"COMPLETED": "Completed", "PARTIALLY_COMPLETED": "Completed with limitations", "FAILED": "Failed", "BLOCKED": "Blocked", "SKIPPED": "Skipped",
            "CANCELLED": "Cancelled", "STOPPED": "Cancelled", "NOT_STARTED": "Not Started", "READY": "Ready", "STALE": "Stale", "IN_PROGRESS": "In progress", "WAITING_FOR_USER": "Waiting for user"}.get(state, str(state or "Not Started"))


COMPLETED_STATES = "COMPLETED"


def _output_status(st, n):
    """OUTPUT / APPROVAL status: Generated, Validated, Draft, Approved, Changes requested, Rejected, Awaiting approval. Empty when the skill produced nothing. The skill
    finishing is not an approval: only a confirmed, named approval is 'Approved', and an approval prompt nobody answered is 'Awaiting approval', not a failure."""
    sk = st.get("skills", {}).get(n, {})
    state = sk.get("state")
    answered = {g.get("prompt") for g in _events(st, "go_ahead")}
    pending = [h for h in _events(st, "ask") if h.get("skill") == n and h.get("approval") and h.get("prompt") not in answered]
    if state in ("IN_PROGRESS", "WAITING_FOR_USER"):
        return "Awaiting approval" if pending else ""
    if state in ("FAILED", "CANCELLED", "STOPPED", "BLOCKED") and sk.get("produced"):
        return "Partial (skill did not complete)"                  # a file exists from this run, but the skill never finished: never 'Generated' or 'Completed'
    if state not in ("COMPLETED", "PARTIALLY_COMPLETED"):
        return ""
    if any(a.get("confirmed") for a in sk.get("approvals", [])):
        return "Approved"
    dec = [str(h.get("decision") or "") for h in _events(st, "go_ahead") if h.get("skill") == n and h.get("decision")]
    if dec and dec[-1].lower().startswith("change"):
        return "Changes requested"
    if dec and dec[-1].lower().startswith("reject"):
        return "Rejected"
    if dec:
        return "Draft"
    done = [h for h in _events(st, "complete") if h.get("skill") == n]
    return "Validated (not approved)" if _validated(sk, done) else "Generated"


def _validated(sk, done):
    """'Validated' needs a recorded check that held, not just a non-empty validation string (the duplicate-check and reference-check sentences are appended to it for every JSON output).
    It holds when the skill stated its own validation at completion, or when the reference check ran over real references and every one resolved; it never holds while a reference is unresolved."""
    refs = [r for r in (sk.get("referenceCheck") or []) if isinstance(r, dict)]
    if any((r.get("unresolvedCount") or 0) > 0 for r in refs):
        return False
    stated = str(done[-1].get("validation") or "") if done else str(sk.get("validation") or "")      # the skill's own words at completion, before the engine appended its check sentences
    return bool(stated.strip()) or any((r.get("checked") or 0) > 0 and r.get("status") != "not checked" for r in refs)


def _generic_skill_sheet(st, n, arts):
    """ONE worksheet for one skill whose output no report builder recognises (RPT-08): the skill's own overview (counts, what counted, next actions) and ONE row that names the
    unsupported output and points to its JSON. The raw JSON is never laid out field by field, so the sheet never reads as a finished readable report. A ZIP lists its files.
    None when the skill has no readable output (a skipped, cancelled or not-started skill gets no sheet)."""
    mine = [a for a in arts if a.get("skill") == n and os.path.exists(a.get("path", ""))]
    rows, many = [], len(mine) > 1
    for a in mine:
        path = a.get("path", "")
        stem = os.path.splitext(_name(path))[0]
        before = len(rows)
        if path.lower().endswith(".json"):
            data = _load(path)
            if data is None:
                continue
            for sec, item, summ, lst in _skill_report(n, data):                                  # the overview this report always gave (counts, what counted, next actions)
                rows.append([("Overview: " + sec) if not many else f"Overview ({stem}): {sec}", "", item, "", "", "", "; ".join(x for x in (str(summ or ""), str(lst or "")) if x), _name(path), ""])
            rows.append(["Presentation limitation", "", UNPRESENTED.format(name=_name(path)), "JSON", "Not presented", "", "", _name(path), ""])
        elif path.lower().endswith(".zip"):
            rows += _zip_rows(path)
        else:
            rows.append(["Output file", "", _name(path), os.path.splitext(path)[1].lstrip(".").upper(), "", "", "", _name(path), ""])
        if many:
            for r in rows[before:]:
                r[0] = f"{stem}: {r[0]}" if not r[0].startswith("Overview") else r[0]
    if not rows:
        return None
    rows = [list(SKILL_HEAD)] + rows
    opts = {"filter": True, "cf": [{"col": "E", "kind": "status"}, {"col": "F", "kind": "priority"}]}
    chart = None
    if n == TRACE_SKILL:
        t = trace_summary(st)
        if t and t["total"]:
            N = brr.Num
            N = brr.Num
            pie = _trace_pie(st, t)
            side = [[r[0], N(r[1]) if isinstance(r[1], int) else r[1]] for r in pie]
            for i, pair in enumerate(side):                                                       # a small side table (columns K:L) feeds the native pie chart
                while len(rows) <= i:
                    rows.append([""] * len(SKILL_HEAD))
                rows[i] = rows[i] + [""] * (10 - len(rows[i])) + pair
            chart = _trace_chart(pie)
    widths = SKILL_WIDTHS + ([4, 18, 14] if chart else [])
    return (SHEET_NAMES.get(n, contract.NAMES.get(n, n)), rows, widths, chart, opts)


def _skill_sheet(st, n, arts):
    """ONE worksheet for one skill, with the skill's own readable columns (report_sheets). A skill whose output has no shape the builders know falls back to the
    generic table; a skipped, cancelled or not-started skill has no sheet."""
    mine = [a for a in arts if a.get("skill") == n and os.path.exists(a.get("path", ""))]
    lookup, _ = report_sheets.lookups([a.get("path", "") for a in st.get("artifacts", []) if os.path.exists(a.get("path", ""))])
    parts = [r for r in (report_sheets.build(n, a.get("path", ""), lookup) for a in mine) if r]
    if not parts:
        return _generic_skill_sheet(st, n, arts)
    headers, rows, widths, opts = parts[-1][0], [], parts[-1][2], dict(parts[-1][3])      # the latest output of the skill
    rows = list(parts[-1][1])
    table = [list(headers)] + [list(r) for r in rows]
    chart = None
    if n == TRACE_SKILL:
        t = trace_summary(st)
        if t and t["total"]:
            N = brr.Num
            N = brr.Num
            pie = _trace_pie(st, t)
            side = [[r[0], N(r[1]) if isinstance(r[1], int) else r[1]] for r in pie]
            for i, pair in enumerate(side):
                while len(table) <= i:
                    table.append([""] * len(headers))
                table[i] = table[i] + [""] * (10 - len(table[i])) + pair
            chart = _trace_chart(pie)
            widths = list(widths) + [4] * (9 - len(widths)) + [4, 18, 14]
            opts["filter_cols"] = len(headers)
    return (SHEET_NAMES.get(n, contract.NAMES.get(n, n)), table, widths, chart, opts)


def sheets_from_state(st):
    """The run report: Summary first, then Conversation and Open Questions, then ONE worksheet for each skill that produced output (never blank sheets for skipped,
    cancelled or not-started skills, never two skills on one sheet). Every cell comes from a recorded fact or from the skill's own JSON, none is invented."""
    skills = st.get("skills", {})
    order = [n for n in st.get("order", []) if n in skills]
    project = st.get("project") or {}
    st.get("history", [])
    st.get("outcome") or {}
    registered = {os.path.abspath(a.get("path", "")) for a in st.get("artifacts", [])}
    # A file the skill's engine wrote in THIS run but that is not registered yet. It belongs to the report only while the skill is (or was) really running: a SKIPPED, not started or
    # ready skill contributes no worksheet, no Summary figures and no questions, even when an engine had written a file before it was skipped.
    provisional = [{"skill": n, "path": p["path"], "at": p.get("at"), "label": os.path.basename(p["path"]), "provisional": True}
                   for n, s in skills.items() if s.get("state") not in ("SKIPPED", "NOT_STARTED", "READY")
                   for p in s.get("produced", []) if p.get("path") and os.path.abspath(p["path"]) not in registered and os.path.isfile(p["path"])]
    arts = _latest_per_output(st.get("artifacts", []) + provisional)       # the report shows a skill's output as soon as it exists, even while questions are open
    fmts = (project.get("outputFormats") or "").strip(", ")

    skill_sheets = {}
    for n in order:
        sh = _skill_sheet(st, n, arts)
        if sh is not None:
            skill_sheets[n] = sh

    # Summary: the run in one screen (details table), then every skill of the run with its status, its sheet, its file, who approved it and what it reported
    answers_ = {g.get("prompt"): g for g in _events(st, "go_ahead") if g.get("prompt")}
    asks_ = _events(st, "ask")

    def _answer_for(skill, qid):                                     # what a person really answered for this question (empty when nobody did)
        g = next((answers_[h["prompt"]] for h in asks_ if h.get("skill") == skill and qid and qid in str(h.get("context") or "") and h.get("prompt") in answers_), None)
        return "" if g is None else str(g.get("answer") or g.get("decision") or "")
    from . import openq, scopeqs
    def _history_for(skill, qid):                                    # every answer recorded for this question, oldest first: (answer, when, by)
        out_ = []
        for h in asks_:
            if h.get("skill") == skill and qid and qid in str(h.get("context") or "") and h.get("prompt") in answers_:
                g = answers_[h["prompt"]]
                out_.append({"answer": str(g.get("answer") or g.get("decision") or ""), "at": g.get("at") or "", "by": g.get("by") or ""})
        return out_
    _disc = next((x for x in reversed(arts) if x.get("skill") == "requirements-discovery" and os.path.exists(x.get("path", ""))), None)
    _dd = (_load(_disc["path"]) or {}) if _disc else {}
    scope_items_ = scopeqs.out_of_scope([e for e in (_dd.get("inventory") or []) if isinstance(e, dict) and e.get("originalText")]) if isinstance(_dd, dict) else []      # computed here from the inventory: the Discovery output carries no out-of-scope list
    diffs_ = [d for d in ((_dd.get("sourceDifferences") or []) if isinstance(_dd, dict) else []) if isinstance(d, dict)]       # where the supplied UI sources differ or conflict (first section of the Open Questions sheet)
    oq_sheet, oq = openq.build(order, arts, {n: SHEET_NAMES.get(n, contract.NAMES.get(n, n)) for n in order}, _load, _answer_for, skill_sheets, _history_for, scope_items_, diffs_,
                               individual=st.get("mode") == "individual")
    from . import discovery_sheet
    for n, sh in skill_sheets.items():                              # the discovery sheet names a question by the number it has on the Open Questions sheet
        if (sh[4] or {}).get("kind") == "requirements-discovery":
            discovery_sheet.renumber(sh[1], sh[4], (oq.get("numbers") or {}).get(n, {}))
    figures = {"outOfScope": len(scope_items_) if oq_sheet else None}
    for n_, sh_ in skill_sheets.items():
        figures.update((sh_[4] or {}).get("figures") or {})
    by_state = {}
    for n in order:
        by_state.setdefault(skills[n].get("state"), []).append(n)
    lambda *states: sum(len(by_state.get(s_, [])) for s_ in states)
    findings = 0
    for a in [x for x in arts if x.get("skill") == "requirements-analysis" and os.path.exists(x.get("path", ""))][-1:]:
        from . import report_sheets as _rs
        d_ = _load(a["path"])
        findings = len(_rs.analysis_findings(d_)) if isinstance(d_, dict) else 0
    story_rows = []
    for a in [x for x in arts if x.get("skill") == "user-story-finalization" and os.path.exists(x.get("path", ""))][-1:]:
        d_ = _load(a["path"])
        sm = (d_.get("summary") or {}) if isinstance(d_, dict) else {}
        if "incompleteStories" in sm:
            n_st = sm.get("stories") or 0
            approved = sm.get("approved") or 0
            state_ = "all draft, none approved" if (sm.get("draft") == n_st and not approved) else f"{sm.get('draft')} draft, {approved} approved"
            story_rows = [["Stories", f"{n_st}: {sm.get('developmentReady', n_st - (sm.get('incompleteStories') or 0))} development-ready, {sm.get('incompleteStories')} with missing information "
                                      f"({sm.get('missingFields')} item(s)); {state_}"]]
    oq_rows = []
    if (oq.get("differences") or {}).get("count"):
        dsum = oq["differences"]
        oq_rows.append(["Differences between sources", f"{dsum['count']} ({dsum['conflicts']} conflict(s), {dsum['differences']} difference(s)); see the Consolidated Open Questions sheet"])
    if oq["count"]:
        oq_text = f"{oq['open']} open of {oq['count']} (see the Consolidated Open Questions sheet)"
        n_contra = _unresolved_contradictions(_dd)
        if n_contra:                                                # the discovery file's own question count excludes these; say so, so the two figures agree on reading
            oq_text += f". Includes {n_contra} contradiction(s) between statements, which Requirements Discovery lists apart from its questions"      # no second figure: the register's count is the one count
        oq_rows = [["Open questions", oq_text]]
        if oq["problems"]:
            oq_rows.append(["Open-questions check", "FAILED: " + "; ".join(oq["problems"][:3])])
    tr_ = st.get("traceability") or {}
    outcome = [["Analysis findings", findings]] if findings else []
    outcome += story_rows
    if tr_.get("status") in ("FAILED", "BLOCKED"):                       # a failed reconciliation is never silent
        outcome.append(["Traceability", f"{tr_['status']}: {tr_.get('error') or '; '.join(tr_.get('detail') or [])}"])
    # RPT-09: the Summary says what the project is and how the QA work turned out. Execution and audit facts (inputs, formats, the skill-by-skill lists, evidence checks) are on
    # Run Metadata; the questions themselves are on the Consolidated Open Questions sheet. Each fact is shown once and referred to elsewhere.
    from . import chronology, lineage, run_summary
    _rec = lineage.load(tr_["file"]) if tr_.get("file") else None
    _disc_data = _dd if isinstance(_dd, dict) else {}
    _, decide_rows = run_summary.project_rows(_disc_data)
    count_row = run_summary.requirement_count(_disc_data, ((_rec or {}).get("coverage") or {}).get("summary") or {}, figures.get("requirements"))
    # The Summary holds only the Purpose and the Feature-wise Details, then the traceability charts (decided 16 Dec 2026). Every other run fact the Summary used
    # to show (overall result, requirement count, coverage, decisions, open questions) is kept on the Run Metadata sheet, once.
    from . import report_summary
    moved = ([["Overall result", _overall(st, order, skills)]] + ([count_row] if count_row else []) + _coverage_rows(st, order, skills, arts, figures)
             + _executive_rows(st, order, skills, arts, oq, findings) + ([["Project classification", project["classification"]]] if project.get("classification") not in (None, "", "Unknown") else [])
             + outcome + decide_rows + oq_rows)
    outputs_, produced = [], {}
    for n in order:
        a_ = next((x for x in reversed(arts) if x.get("skill") == n and str(x.get("path", "")).lower().endswith(".json") and os.path.exists(x.get("path", ""))), None)
        d_ = _load(a_["path"]) if a_ else None
        if isinstance(d_, dict):
            outputs_.append((n, d_))
        done_ = [h for h in _events(st, "complete") if h.get("skill") == n]
        if a_ and skills[n].get("state") in ("COMPLETED", "PARTIALLY_COMPLETED") and _validated(skills[n], done_):      # only an output that exists and passed its check is named as produced
            produced[n] = report_summary.record_count(n, d_) if isinstance(d_, dict) else None
    # An individual-skill run's Summary is Purpose, then Status, then the traceability charts; it has no Feature-wise Details (decided 16 Dec 2026). An end-to-end run is unchanged.
    individual = st.get("mode") == "individual" and len(order) == 1
    feat_rows = [] if individual else report_summary.feature_rows(outputs_, _disc_data)
    s1 = [["Purpose"]] + [[s] for s in report_summary.purpose(st, order, produced, list(dict.fromkeys(r[0] for r in feat_rows)), _overall(st, order, skills))]
    heads = []
    if individual:
        one = order[0]
        has_output = any(x.get("skill") == one and os.path.exists(x.get("path", "")) for x in arts)
        s1 += [[], ["Status"], [report_summary.status_line(st, one, _is_approved(skills[one]), has_output)]]
        heads += [len(s1) - 1]                                            # the "Status" title row (1-based), styled like "Purpose"
    if feat_rows:
        s1 += [[], ["Feature-wise Details"], ["Feature", "Area / Type", "Details"]]
        heads += [len(s1) - 1, len(s1)]
        s1 += feat_rows

    charts = _summary_charts(st, s1)
    sheets = [("Summary", s1, [], charts, {"headers": heads})]
    chrono = chronology.check_run(st)
    audit_rows = ([list(r)[:2] for r in moved] + [["Scope", project.get("scope")], ["Output formats", "JSON and run report (Excel)" + (f", plus {fmts}" if fmts else "")]]
                  + _skill_lists(order, skills, st))
    modes = [f"{SHEET_NAMES.get(n, contract.NAMES.get(n, n))}: {_mode_text(st, n)}. {_mode_outcome(st, n, skills[n], arts)}" for n in order if _mode_rec(st, n)]
    if modes:                                                            # the mode a person chose for a skill (scripts/MODES.md) and what it produced: an execution fact
        audit_rows.append(["Skill modes chosen", "\n".join(modes)])
    if chrono:
        audit_rows.append(["Evidence checks", "; ".join(chrono[:5]) + (f" (+{len(chrono) - 5} more)" if len(chrono) > 5 else "")])
    from . import run_metadata
    sheets.append(run_metadata.build(st, order, skills, arts, {n: SHEET_NAMES.get(n, contract.NAMES.get(n, n)) for n in order}, _load, oq.get("numbers"), audit_rows))      # the audit trail is the SECOND sheet; every later sheet is a skill's output
    if oq_sheet:                                                   # the consolidated register is the SECOND worksheet; it exists only when at least one question exists
        sheets.append(oq_sheet)
    _us = next((x for x in reversed(arts) if x.get("skill") == "user-story-finalization" and os.path.exists(x.get("path", ""))), None)
    _ctx_fn = getattr(report_sheets, "context_sheet", None)
    if _us and _ctx_fn and "user-story-finalization" in skill_sheets:      # roles, epics and the criterion tag legend, before the skill sheets that use them
        _usd = _load(_us["path"])
        _ctx_disc = _dd if isinstance(_dd, dict) and _dd else None
        if _ctx_disc is None and isinstance(_usd, dict):              # an individual run: the Discovery file the stories were built from (supplied as input) gives the roles (issue 18)
            _up = (_usd.get("upstreamUsed") or {}).get("requirementsDiscovery") if isinstance(_usd.get("upstreamUsed"), dict) else None
            _ctx_disc = _load(_up) if _up and os.path.exists(str(_up)) else None
            _ctx_disc = _ctx_disc if isinstance(_ctx_disc, dict) and _ctx_disc else None
        ctx = _ctx_fn(_ctx_disc, _usd)
        if ctx:
            sheets.append(ctx)
    for n in order:                                                # one sheet per skill that has output, in the skills' own order
        if n in skill_sheets:
            sheets.append(skill_sheets[n])
    rec_sheet = _record_sheet(st)
    if rec_sheet:
        sheets.append(rec_sheet)
    mx = _matrix_sheet(st)
    if mx:
        if TRACE_SKILL not in skill_sheets:                        # no skill sheet of that name: the record-built matrix IS the run's Requirements Traceability sheet
            mx = (SHEET_NAMES[TRACE_SKILL],) + tuple(mx[1:])
        sheets.append(mx)
    return sheets


def _coverage_line(label, applicable, linked, missing_names=()):
    """"3 of 4 linked (75%); missing: a, b" - numerator and denominator stated; N/A when nothing is applicable."""
    if not applicable:
        return [label, "N/A: no applicable records"]
    pct = round(100 * linked / applicable)
    text = f"{linked} of {applicable} linked ({pct}%), {applicable - linked} missing"
    if missing_names and applicable - linked:
        text += ": " + ", ".join(str(x) for x in missing_names[:6]) + (" ..." if len(missing_names) > 6 else "")
    return [label, text]


def _own_coverage(arts, sid):
    """(mapped, in scope, draft) from the latest registered file of `sid` whose summary states its requirement coverage (requirementsMapped of requirementsInScope); None otherwise."""
    for a in [x for x in arts if x.get("skill") == sid and os.path.exists(x.get("path", ""))][-1:]:
        sm = ((_load(a["path"]) or {}).get("summary") or {}) if isinstance(_load(a["path"]), dict) else {}
        if isinstance(sm.get("requirementsInScope"), int) and sm["requirementsInScope"] > 0 and isinstance(sm.get("requirementsMapped"), int):
            return sm["requirementsMapped"], sm["requirementsInScope"], True
    return None


def _coverage_rows(st, order, skills, arts, figures=None):
    """Traceability coverage for the Summary: linked applicable records over applicable records, per stage. A stage whose skill did not run is "Not executed" (never a failed link); a stage
    with nothing to measure is N/A. Source-to-feature and feature-to-requirement come from the Discovery model; the downstream stages come from the traceability record's own levels."""
    rows = []
    disc = next((x for x in reversed(arts) if x.get("skill") == "requirements-discovery" and os.path.exists(x.get("path", ""))), None)
    d = (_load(disc["path"]) or {}) if disc else {}
    if isinstance(d, dict) and d.get("features") is not None and d.get("sources") is not None:
        fig = figures or {}                                                  # the same counts the Requirements Discovery and Open Questions sheets show
        if fig.get("outOfScope") is not None:                                # the feature and requirement counts are parts 4 and 9 of the Summary, stated once
            rows.append(["Out-of-scope items", fig["outOfScope"]])
    from . import lineage
    tr = st.get("traceability") or {}
    rec = lineage.load(tr["file"]) if tr.get("file") else None
    levels = ((rec or {}).get("coverage") or {}).get("summary", {}).get("levels") or []
    ran = lambda sid: skills.get(sid, {}).get("state") == "COMPLETED"
    for lv in levels:
        if lv.get("measurable"):
            rows.append(_coverage_line("Coverage: requirements to " + str(lv["label"]).lower(), lv["denominator"], lv["numerator"]))
        elif lv.get("level") == "execution":                                 # say plainly that it cannot be measured, and why: never an estimate
            rows.append(["Coverage: requirements to " + str(lv["label"]).lower(), "Not measurable: " + str(lv.get("why") or lineage.NO_EXEC_WHY)])
        else:
            rows.append(["Coverage: requirements to " + str(lv["label"]).lower(), "Not executed: no skill has produced this stage yet"])
    if not levels:
        for sid, label in (("user-story-finalization", "user stories"), ("test-scenario-design", "test scenarios"), ("test-case-generation", "test cases")):
            if sid not in skills:
                continue
            own = _own_coverage(arts, sid)
            if own:                                                          # the skill's file states which requirements its items cite: shown with both numbers and where it comes from
                mapped, total, draft = own
                rows.append(["Coverage: requirements to " + label, f"{mapped} of {total} requirements ({round(100 * mapped / total)}%) are cited by the {label}"
                             + ("" if ran(sid) else " (from the draft file; the skill did not complete)") + "; not yet checked by Requirements Traceability"])
            else:
                rows.append(["Coverage: requirements to " + label, "Not executed" if not ran(sid) else "Not measured: no traceability record"])
    return rows


def _skill_lists(order, skills, st=None):
    """Which skills ran, with their names and a count: executed, completed, failed, skipped, pending. A list with nothing in it says None."""
    names = lambda *states: [contract.NAMES[x] for x in order if skills[x]["state"] in states]
    def line(label, items):
        return [label, f"{len(items)}: " + ", ".join(items) if items else "None"]
    began = {h.get("skill") for h in (st or {}).get("history", []) if h.get("event") == "begin"}     # "executed" = a begin was recorded: a skill that only had a prerequisite check, a mode or a gate never ran
    executed = [contract.NAMES[x] for x in order if skills[x]["state"] in ("COMPLETED", "FAILED", "STOPPED", "WAITING_FOR_USER", "IN_PROGRESS", "CANCELLED") and (st is None or x in began or skills[x].get("executions"))]
    closed = (st or {}).get("status") in ("CANCELLED", "COMPLETED", "PARTIALLY_COMPLETED", "FAILED", "STOPPED", "BLOCKED")
    waiting = names("WAITING_FOR_USER", "IN_PROGRESS")
    return [line("Skills executed", executed), line("Skills completed", names("COMPLETED")),
            line("Skills failed", names("FAILED", "BLOCKED")), line("Skills skipped", names("SKIPPED")),
            line("Skills not finished", names("CANCELLED", "STOPPED") + (waiting if closed else [])), *([line("Skills waiting for the user", waiting)] if waiting and not closed else []),
            line("Skills pending", names("NOT_STARTED", "READY"))]


def _executive_rows(st, order, skills, arts, oq, findings):
    """The management view at the top of the Summary: what was found, how many requirements, how much QA coverage, the risks, the unresolved questions and the execution status.
    Every figure comes from a recorded state, a skill's own JSON summary or the traceability record; a line with nothing behind it is left out, never filled in."""
    rows = []
    if findings:
        rows.append(["Key findings", f"{findings} analysis finding(s) (see the Specification Analysis sheet)"])
    from . import lineage
    tr = st.get("traceability") or {}
    rec = lineage.load(tr["file"]) if tr.get("file") else None
    if rec:
        rows.append(["QA coverage (traceability, not test results)", lineage.summary_text(rec)])
        rows.append(["Test execution results", lineage.execution_text(rec)])      # passed / failed / skipped / not implemented per test, or the plain statement that execution coverage is not measurable
    drafts = [n for n in order if skills[n].get("state") == "COMPLETED" and not any(a.get("confirmed") and a.get("decision") == "Approved" for a in skills[n].get("approvals", []))]
    risks = []
    if drafts:
        risks.append(f"{len(drafts)} completed skill(s) not approved (draft): " + ", ".join(SHEET_NAMES.get(n, contract.NAMES.get(n, n)) for n in drafts))
    if risks:                                                              # open questions have their own line above: not repeated here
        rows.append(["Risks", "; ".join(risks)])
    states = {}
    for n in order:
        states[skills[n].get("state")] = states.get(skills[n].get("state"), 0) + 1
    return rows                                                             # the execution status is the Overall result line: not repeated


def _summary_charts(st, rows):
    """The requirements-traceability pie charts of the Summary: coverage of the requirements overall (covered / partially / not covered) and, for each downstream level that exists in the run
    (user stories, test scenarios, test cases ...), requirements reached / not reached. Their figures are appended to `rows` as small tables (so the charts read real cells) and come
    only from the traceability record; nothing is recomputed. [] when the run has no record."""
    from . import lineage
    tr = st.get("traceability") or {}
    rec = lineage.load(tr["file"]) if tr.get("file") else None
    summ = ((rec or {}).get("coverage") or {}).get("summary") or {}
    total = summ.get("sourceRequirements") or 0
    if not total:
        return []
    N = brr.Num
    blocks = []
    if summ.get("downstreamTypesPresent"):
        blocks.append(("Requirements covered at every level present", [("Covered", summ["Covered"]), ("Partially covered", summ["Partially covered"]), ("Not covered", summ["Not covered"])], TRACE_COLORS))
    for lv in summ.get("levels", []):
        if lv.get("measurable") and lv.get("denominator"):
            blocks.append((f"Requirements reached by {lv['label'].lower()}", [("Reached", lv["numerator"]), ("Not reached", lv["denominator"] - lv["numerator"])], TRACE_COLORS[:1] + TRACE_COLORS[2:]))
    charts = []
    rows.append([])
    rows.append(["Requirements traceability (traceability, not test results)"])
    for title, pairs, colors in blocks:
        rows.append([])
        top = len(rows)                                              # 0-based index of this block's header row; its data rows follow
        rows.append([title, "Requirements"])
        for lab, n in pairs:
            rows.append([lab, N(n)])
        charts.append({"title": f"{title}: {pairs[0][1]} of {total}", "labels": [x[0] for x in pairs], "values": [N(x[1]) for x in pairs], "first_row": top + 2, "last_row": top + 1 + len(pairs),
                       "colors": colors, "anchor": (2, top, 5, top + 15), "cat_col": "A", "val_col": "B"})
        while len(rows) < top + 16:                                  # the chart sits beside its table: the next block starts below it
            rows.append([])
    return charts


def _record_sheet(st):
    """The run's traceability record as a sheet: the mapping itself (source requirement, consolidated id, downstream artifact, type, producing skill, relationship, status,
    evidence), not a picture of it. Only when the record exists (two or more producer outputs have been folded in)."""
    from . import lineage
    tr = st.get("traceability") or {}
    rec = lineage.load(tr["file"]) if tr.get("file") else None
    if not rec:
        if tr.get("status") in ("FAILED", "BLOCKED"):             # no record could be built: the report still says so, with the reason (never silence)
            rows = [["Traceability Record", "Traceability reconciliation did not produce a record."], ["Reconciliation status", tr["status"]], ["Reason", tr.get("error") or "; ".join(tr.get("detail") or [])],
                    ["What to do", "Retry with `workflow traceability`; the outputs of the completed skills are unchanged."]]
            return ("Traceability Record", rows, [30, 90], None, {"headers": [1]})
        return None
    s = (rec.get("coverage") or {}).get("summary") or {}
    rows = [["Traceability Record", "Traceability, not test results: a requirement that a user story cites is traced to that story; it is not tested."], ["Record revision", rec.get("revision")],
            ["Reconciliation status", (tr.get("status") or "") + ((": " + "; ".join(tr.get("detail") or [])) if tr.get("detail") else "")],
            ["Summary", lineage.summary_text(rec)], [], ["Coverage level", "Requirements reached", "Out of requirements", "Percent", "Status", "What it means"]]
    for lv in s.get("levels", []):
        rows.append([lv["label"], lv["numerator"] if lv["measurable"] else "", lv["denominator"], f"{lv['percent']}%" if lv["measurable"] else "",
                     "Measured" if lv["measurable"] else f"Not measurable yet: {lv.get('why', '')}", lv["meaning"]])
    rows += [[], ["Artifact in the record", "Producing skill", "Execution", "Role"]]
    rows += [[v["artifact"], v["skill"], v.get("executionId") or "", v.get("role", "")] for v in rec.get("artifacts", {}).values()]
    rows += [[]]
    head = len(rows) + 1
    disp = report_sheets.lookups([a_.get("path", "") for a_ in st.get("artifacts", []) if os.path.exists(a_.get("path", ""))])[0].get("__disp__") or {}
    shown = lambda v: ", ".join(disp.get(x.strip(), x.strip()) for x in str(v or "").split(",") if x.strip())          # the reader's R# for a requirement; the coverage figures come from the record itself
    # several source records can share one R# (observed controls consolidated into one screen requirement): the record's own id stays beside it so no row looks like another
    one = lambda v: (f"{disp[str(v)]} ({v})" if str(v) in disp and disp[str(v)] != str(v) else str(v or ""))
    rows += [lineage.MAP_HEADERS] + [[one(r[0]), shown(r[1])] + list(r[2:]) for r in lineage.mapping_rows(rec)]
    return ("Traceability Record", rows, [30, 26, 30, 22, 36, 60, 22, 80], None, {"headers": [1, 5, head], "filter_row": head, "cf": [{"col": "G", "kind": "status", "from": head + 1}]})


def _matrix_sheet(st):
    """The traceability matrix the way a reviewer reads it: one row per requirement, one column per downstream level present in the run, each cell the ids that reach it. Built from the
    traceability record only (valid direct and derived mappings); a text-similarity guess never appears. None when the record has no downstream artifact yet."""
    from . import lineage
    tr = st.get("traceability") or {}
    rec = lineage.load(tr["file"]) if tr.get("file") else None
    cov = (rec or {}).get("coverage") or {}
    present = (cov.get("summary") or {}).get("downstreamTypesPresent") or []
    per = cov.get("perRequirement") or []
    if not present or not per:
        return None
    heads = ["Requirement", "Coverage"] + [(lineage.LEVEL_OF.get(t) or {}).get("label", t) for t in present]
    def cell(r, t):
        if t == lineage.EXEC_TYPE:                                        # the result of the tests that reach the requirement, not their internal ids
            ex = r.get("execution") or {}
            return (ex.get("status", "") + (": " + ", ".join(f"{n} {k}" for k, n in (ex.get("results") or {}).items()) if ex.get("results") else "")) if ex else ""
        return ", ".join(disp.get(x, x) for x in (r.get("coveredBy") or {}).get(t, []))
    disp = report_sheets.lookups([a_.get("path", "") for a_ in st.get("artifacts", []) if os.path.exists(a_.get("path", ""))])[0].get("__disp__") or {}        # the canonical id of the Discovery register
    shown = lambda r: disp.get(str(r.get("requirement"))) or disp.get(str(r.get("display"))) or r.get("display") or r.get("requirement")
    rows = [heads] + [[shown(r), r.get("status")] + [cell(r, t) for t in present] for r in per]
    return ("Traceability Matrix", rows, [22, 20] + [40] * len(present), None, {"filter": True, "cf": [{"col": "B", "kind": "status", "from": 2}]})


_ENDED = ("COMPLETED", "PARTIALLY_COMPLETED", "FAILED", "BLOCKED", "CANCELLED", "STOPPED")


def _clean_cell(v):
    return " ".join(str(v or "").split())


# --- optional readable representations of each skill's output (CSV, Markdown, Word) ---------------------------------------------------------------------------
# The skill's JSON is the canonical artifact (approved, handed on, checked). When the user chose other formats, ONE file per chosen format is written for the skill's
# canonical output (skills_contract.json `representations`) as soon as the skill completes, built by skill_views from that JSON (never from the run workbook), and
# recorded on the JSON's artifact record by the workflow (state.Workflow.derive_representations). A copy carries its identity inside the file: Markdown line 1 is
# an HTML comment, CSV row 1 a marker row, so a copy supplied again later is recognised by the readers without relying on its name.
FORMAT_EXT = {"csv": ".csv", "markdown": ".md", "docx": ".docx"}
MD_MARK = "<!-- qa-pipeline-representation "
CSV_MARK = "#qa-pipeline-representation"


def wanted_formats(formats):
    """The chosen formats this plugin writes, in the order given, without duplicates ("csv,markdown,docx" -> ['csv', 'markdown', 'docx']); others are ignored."""
    return list(dict.fromkeys(f.strip().lower() for f in str(formats or "").split(",") if f.strip().lower() in FORMAT_EXT))


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _artifact_type(skill, name, data):
    """The input type a copy declares: what the readers detect for the canonical JSON itself; else the single type the contract says the skill produces; else 'document'."""
    try:
        from .records import detect_artifact_type
        t = detect_artifact_type({"name": name, "units": [], "tables": [], "meta": {"json": data}, "format": "json"})
    except Exception:                                                 # noqa: BLE001 - a detection problem only loses the hint, never the copy
        t = None
    if t and t not in ("unknown", "document"):
        return t
    made = sorted(contract.PRODUCES.get(skill) or [])
    return made[0] if len(made) == 1 else "document"


def _note(meta):
    return (f"Readable copy of {meta['source']['name']} ({meta['skillName']}). The JSON file is the authoritative output: it is the file that is approved and handed on, "
            f"and this copy is never approved on its own. Decision on the JSON when this copy was written: {meta.get('approval') or 'not recorded'}.")


def _about(meta):
    return [["Field", "Value"], ["Skill", meta["skillName"]], ["Derived from", meta["source"]["name"]], ["Source checksum (SHA-256)", meta["source"]["sha256"]],
            ["Artifact type", meta["artifactType"]], ["Run", meta.get("runId") or ""], ["Execution", meta.get("executionId") or ""],
            ["Decision on the JSON", meta.get("approval") or "not recorded"], ["Written", meta["generatedAt"]]]


def render_view_markdown(view, meta):
    cell = lambda c: str(c).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")      # noqa: E731
    lines = [MD_MARK + skill_views.meta_line(meta) + " -->", "# " + view["title"], "", "> " + _note(meta), ""]

    def table(rows):
        out = ["| " + " | ".join(cell(c) for c in rows[0]) + " |", "|" + "---|" * len(rows[0])]
        return out + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows[1:]] + [""]
    if view["summary"]:
        lines += ["## Summary", ""] + table([["Field", "Value"]] + view["summary"])
    for sec in view["sections"]:
        lines += ["## " + sec["heading"], ""]
        for p in sec.get("paragraphs") or []:
            lines += [p, ""]
        if sec.get("table"):
            lines += table(sec["table"])
    lines += ["## About this file", ""] + table(_about(meta))
    return "\n".join(lines)


def render_view_csv(view, meta):
    """ONE table: the skill's primary records with their ids and relationships, after one marker row that carries the copy's identity."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([CSV_MARK, skill_views.meta_line(meta)])
    w.writerows(view["records"]["table"])
    return buf.getvalue()


def render_view_docx(view, meta, path, blocks=None):
    """A readable Word document: what it is, then the skill's own blocks (Requirements Discovery: its report) or the view's summary and sections as headings, text and tables."""
    head = [("h1", "About this document"), ("p", _note(meta)), ("table", _about(meta))]
    if blocks is None:
        blocks = ([("h1", "Summary"), ("table", [["Field", "Value"]] + view["summary"])] if view["summary"] else [])
        for sec in view["sections"]:
            blocks.append(("h1", sec["heading"]))
            blocks += [("p", p) for p in sec.get("paragraphs") or []]
            if sec.get("table"):
                blocks.append(("table", sec["table"]))
    render_docx_report(head + list(blocks), path, view["title"])


def _free_path(stem, ext):
    """stem+ext, or stem_02+ext, stem_03+ext ... when a file that is not this artifact's copy already has that name (an existing file is never overwritten)."""
    path, n = stem + ext, 2
    while os.path.exists(path):
        path, n = f"{stem}_{n:02d}{ext}", n + 1
    return path


def write_representations(st, skill, rec, formats):
    """Write the chosen readable representations of ONE canonical artifact record and return their records
    [{format, path, sha256, bytes, at, artifactType, executionId, derivedFrom: {path, sha256}}]. A copy already recorded for this exact JSON content (same SHA-256)
    is kept, not rewritten; a stale copy (other content) is never reused. Raises ValueError when the JSON cannot be converted (unreadable, or changed since it was
    registered): the caller records the failure; the JSON and the skill's completion are never touched."""
    import datetime
    wanted = wanted_formats(formats)
    src = os.path.abspath(str(rec.get("path", "")))
    if not wanted:
        return []
    if not src.lower().endswith(".json"):
        raise ValueError(f"{_name(src)} is not a JSON output, so it is not converted")
    if not os.path.isfile(src):
        raise ValueError(f"{_name(src)} is missing, so no copy was written")
    sha = _sha256(src)
    if rec.get("sha256") and rec["sha256"] != sha:
        raise ValueError(f"{_name(src)} changed after it was registered, so no copy was written from it")
    data = _load(src)
    if data is None:
        raise ValueError(f"{_name(src)} is not readable JSON, so no copy was written")
    have = {r.get("format"): r for r in rec.get("representations") or []
            if (r.get("derivedFrom") or {}).get("sha256") == sha and os.path.isfile(str(r.get("path", "")))}
    skill_name = SHEET_NAMES.get(skill, contract.NAMES.get(skill, skill))
    atype = _artifact_type(skill, _name(src), data)
    view, out = None, []
    for f in wanted:
        if f in have:
            out.append(have[f])
            continue
        view = view or skill_views.build(skill, data, skill_name)
        path = _free_path(os.path.splitext(src)[0], FORMAT_EXT[f])
        at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        meta = {"schema": 1, "format": f, "skill": skill, "skillName": skill_name, "artifactType": atype, "runId": st.get("runId"), "executionId": rec.get("executionId"),
                "approval": rec.get("approval"), "source": {"name": _name(src), "sha256": sha}, "generatedAt": at}
        tmp = path + ".tmp"
        try:
            if f == "docx":
                blocks = None
                if skill == "requirements-discovery" and report_sheets.report_model_ok(data):   # the ONE Discovery Word file is its readable report (a partial model: the per-skill view)
                    from . import scopeqs
                    blocks = report_sheets.discovery_blocks(data, contract.live_inputs(st.get("inputs", [])),
                                                            scopeqs.out_of_scope([e for e in data.get("inventory") or [] if isinstance(e, dict) and e.get("originalText")]))
                render_view_docx(view, meta, tmp, blocks)
            else:
                with open(tmp, "w", encoding="utf-8-sig" if f == "csv" else "utf-8", newline="") as h:
                    h.write(render_view_csv(view, meta) if f == "csv" else render_view_markdown(view, meta))
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        out.append({"format": f, "path": os.path.abspath(path), "sha256": _sha256(path), "bytes": os.path.getsize(path), "at": at, "artifactType": atype,
                    "executionId": rec.get("executionId"), "derivedFrom": {"path": src, "sha256": sha}})
    return out


_XML_INVALID = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")     # characters XML 1.0 cannot hold (tab, newline and carriage return are kept)


def render_docx_report(blocks, path, title="Report"):
    """A readable Word document from blocks ("h1"|"h2"|"p"|"bullets"|"table", content): styled headings, bordered tables with a repeating header row, and page numbers (stdlib only)."""
    import zipfile
    from xml.sax.saxutils import escape

    def x(text):                                                        # XML 1.0 forbids most control characters: one in a test message would make Word refuse to open the file
        return escape(_XML_INVALID.sub("", repair_text(str(text))))
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'

    def para(text, style=None, left=None, size=None, bold=False):
        ppr = (f'<w:pStyle w:val="{style}"/>' if style else "") + (f'<w:ind w:left="{left}" w:hanging="240"/>' if left else "")
        rpr = ("<w:b/>" if bold else "") + (f'<w:sz w:val="{size}"/>' if size else "")
        runs = '</w:t><w:br/><w:t xml:space="preserve">'.join(x(part) for part in str(text).split("\n"))     # a line break inside a cell (numbered steps) stays a line break
        return "<w:p>" + (f"<w:pPr>{ppr}</w:pPr>" if ppr else "") + "<w:r>" + (f"<w:rPr>{rpr}</w:rPr>" if rpr else "") + f'<w:t xml:space="preserve">{runs}</w:t></w:r></w:p>'

    def table(rows):
        borders = "".join(f'<w:{e} w:val="single" w:sz="4" w:space="0" w:color="A6A6A6"/>' for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
        out = [f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{borders}</w:tblBorders><w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr>']
        for i, row in enumerate(rows):
            head = i == 0
            out.append("<w:tr>" + ("<w:trPr><w:tblHeader/></w:trPr>" if head else ""))
            for c in row:
                shade = '<w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="D9E2F3"/></w:tcPr>' if head else ""
                out.append(f"<w:tc>{shade}{para(c, size=18, bold=head)}</w:tc>")
            out.append("</w:tr>")
        return "".join(out) + "</w:tbl>" + para("")

    body = [para(title, "Title")]
    for kind, content in blocks:
        if kind in ("h1", "h2"):
            body.append(para(content, "Heading1" if kind == "h1" else "Heading2"))
        elif kind == "p":
            body.append(para(content))
        elif kind == "bullets":
            body += [para("\u2022  " + str(t), left=360) for t in content]
        elif kind == "table" and content:
            body.append(table(content))
    sect = ('<w:sectPr><w:footerReference w:type="default" r:id="rId2"/><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
            '<w:pgMar w:top="1000" w:right="1000" w:bottom="1000" w:left="1000" w:header="500" w:footer="500"/></w:sectPr>')
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}><w:body>' + "".join(body) + sect + "</w:body></w:document>"
    style = lambda sid, name, size, bold, color, before, after: (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>'
                                                                 f'<w:pPr><w:keepNext/><w:spacing w:before="{before}" w:after="{after}"/></w:pPr><w:rPr>{"<w:b/>" if bold else ""}<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr></w:style>')
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {ns}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="21"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="80"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
              + style("Title", "Title", 40, True, "1F3864", 0, 200) + style("Heading1", "heading 1", 30, True, "1F3864", 320, 120) + style("Heading2", "heading 2", 24, True, "2F5496", 200, 80) + "</w:styles>")
    footer = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {ns}><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:t xml:space="preserve">Page </w:t></w:r>'
              '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')
    wml = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{wml}document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{wml}styles+xml"/>'
          f'<Override PartName="/word/footer1.xml" ContentType="{wml}footer+xml"/></Types>')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}officeDocument" Target="word/document.xml"/></Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rel}styles" Target="styles.xml"/><Relationship Id="rId2" Type="{rel}footer" Target="footer1.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/footer1.xml", footer)
        z.writestr("word/_rels/document.xml.rels", doc_rels)


def write_workbook(st, path):
    """Atomic: write beside the target, then replace. Only the run-owned file is replaced, never an earlier run's workbook."""
    tmp = path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    st = dict(st)
    brr.write(tmp, sheets_from_state(st))
    os.replace(tmp, path)
    return path
