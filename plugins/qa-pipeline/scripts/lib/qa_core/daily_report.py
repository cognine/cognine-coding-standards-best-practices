"""One consolidated Markdown report per execution day (stdlib only).

Location   <the run's day folder>/YYYY-MM-DD_HH-MM_<E2E|Skill-Name>_Daily-Report.md, the day folder being <project root>/outputs/<Mon-YYYY>/<DD-Mon>/ (layout.py)
           (local time of the machine; HH-MM and the name come from the
           FIRST execution of the day, which creates the file; every later execution that day updates the SAME file).
Identity   the file starts with `<!-- qa-daily-report v1 date=... root=... -->`: the report of a day is found by that marker (date + project root), never by
           its file name. Inside, every workflow run owns ONE block between `<!-- qa-run:<run id>:begin -->` and `<!-- qa-run:<run id>:end -->`.
Source     a run's block is REBUILT from the run record (run.json: events, skill states, approvals, artifacts) on every backend transition. Nothing is appended
           blindly, so a refresh, a retry, a resumed skill or an answered question can only update the block, never duplicate it; a retry is the same skill
           section with one more row in its attempts table (its execution id changes), a new run is a new block. Other runs' blocks are carried over unchanged.
Safety     a lock file serialises writers (skills and runs update concurrently); the file is written to a temp name and swapped in with os.replace, so an
           interrupted update leaves the previous report intact.
Nothing is invented: every value comes from the run record or from a file the run registered; a missing value is shown as "not recorded".
"""
import datetime
import hashlib
import json
import os
import re
import time

from . import contract

SUFFIX = "_Daily-Report.md"
PAGEBREAK = '<div style="page-break-after: always;"></div>'
EMBED_LIMIT = 60_000                         # characters of one output file copied into the report; larger files are referenced with their hash instead
LOCK_WAIT_S, LOCK_STALE_S = 15.0, 60.0
_RUN = re.compile(r"<!-- qa-run:(?P<id>[^:>\s]+):begin -->\n(?P<body>.*?)<!-- qa-run:(?P=id):end -->\n?", re.S)
_META = re.compile(r"<!-- qa-run-meta: (\{.*?\}) -->")


# ------------------------------------------------------------------------------------------------------------ identity, lock, atomic write
def root_key(day_dir):
    return hashlib.sha256(os.path.abspath(os.path.dirname(os.path.abspath(day_dir))).lower().encode("utf-8")).hexdigest()[:10]


def marker(day_dir):
    return f"<!-- qa-daily-report v1 date={os.path.basename(os.path.abspath(day_dir))} root={root_key(day_dir)} -->"


class _Lock:
    def __init__(self, folder):
        self.path = os.path.join(folder, ".daily-report.lock")

    def __enter__(self):
        end = time.time() + LOCK_WAIT_S
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except (FileExistsError, PermissionError):          # PermissionError: Windows refuses a create while the other writer is deleting its lock
                try:
                    if time.time() - os.path.getmtime(self.path) > LOCK_STALE_S:       # a crashed writer: its lock is broken
                        os.remove(self.path)
                        continue
                except OSError:
                    continue
                if time.time() > end:
                    raise TimeoutError("the daily report is being updated by another execution")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            os.remove(self.path)
        except OSError:
            pass


def _atomic_write(path, text):
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as h:
            h.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read(path):
    with open(path, encoding="utf-8") as h:
        return h.read()


def locate(day_dir, label, when=None):
    """The day's report (found by its marker); created with its header if this is the first execution of the day. Returns its absolute path."""
    when = when or datetime.datetime.now()
    want = marker(day_dir)
    with _Lock(day_dir):
        for name in sorted(os.listdir(day_dir)):
            if name.endswith(SUFFIX):
                try:
                    if _read(os.path.join(day_dir, name)).split("\n", 1)[0].strip() == want:
                        return os.path.abspath(os.path.join(day_dir, name))
                except OSError:
                    continue
        base = f"{when.strftime('%Y-%m-%d_%H-%M')}_{label}"
        path, n = os.path.join(day_dir, base + SUFFIX), 2
        while os.path.exists(path):                      # a same-named file that is not this day's report: never touched
            path, n = os.path.join(day_dir, f"{base}_{n:02d}{SUFFIX}"), n + 1
        _atomic_write(path, _compose(day_dir, []))
        return os.path.abspath(path)


def label_for(mode, skills):
    if mode == "e2e" or len(skills) != 1:
        return "E2E"
    return "-".join(w.capitalize() for w in str(skills[0]).split("-"))


# ------------------------------------------------------------------------------------------------------------------------------ rendering
def _ts(v):
    return str(v).replace("T", " ") if v else "not recorded"


def _val(v):
    s = "not recorded" if v in (None, "") else str(v)
    return s.replace("|", "\\|").replace("\n", " ")


def _fence(text, lang=""):
    bar = "~~~~" if "```" in text else "```"
    return f"{bar}{lang}\n{text.rstrip()}\n{bar}"


def _shift(md):
    """Embed a Markdown file below the report's own headings (every heading moves down five levels; fenced code is left alone)."""
    out, fenced = [], False
    for line in md.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        out.append(("#####" + line) if (not fenced and line.startswith("#")) else line)
    return "\n".join(out)


def _events(st, skill=None, *names):
    return [h for h in st.get("history", []) if (skill is None or h.get("skill") == skill) and (not names or h.get("event") in names)]


def _status(st, skill):
    s = st["skills"][skill]
    state = s["state"]
    if state == "COMPLETED":
        return "Partially Completed" if not s.get("artifacts") else "Completed"
    return {"NOT_STARTED": "Not Started", "READY": "Ready", "STALE": "Stale", "IN_PROGRESS": "In Progress", "WAITING_FOR_USER": "Waiting for User", "SKIPPED": "Skipped", "FAILED": "Failed",
            "BLOCKED": "Blocked", "STOPPED": "Stopped", "CANCELLED": "Cancelled"}.get(state, state.replace("_", " ").title())


def _attempts(st, skill):
    rows = []
    for h in _events(st, skill, "begin", "complete", "fail", "block", "skip"):
        if h["event"] == "begin":
            rows.append({"n": h.get("execution", len(rows) + 1), "start": h.get("at"), "end": None, "result": "In Progress"})
        elif rows and rows[-1]["end"] is None:
            rows[-1]["end"] = h.get("at")
            rows[-1]["result"] = {"complete": "Completed", "fail": "Failed", "block": "Blocked", "skip": "Skipped"}[h["event"]]
    return rows


def _questions(st, skill):
    out = []
    goes = {h.get("prompt"): h for h in _events(st, skill, "go_ahead")}
    openp = st.get("prompt") if st.get("prompt") and not st["prompt"].get("answered") else None
    for h in _events(st, skill, "ask", "ask_reused"):
        if h["event"] == "ask_reused":
            out.append({"id": h.get("prompt"), "text": h.get("text", ""), "state": "Answered earlier in this run (answer reused)", "answer": h.get("answer"), "by": "", "at": h.get("at"),
                        "context": h.get("context", ""), "approval": False, "options": []})
            continue
        g = goes.get(h.get("prompt"))
        pending = g is None and openp is not None and openp["id"] == h.get("prompt")
        out.append({"id": h.get("prompt"), "text": h.get("text", ""), "state": "Answered" if g else ("Pending" if pending else "Unanswered"), "answer": (g or {}).get("answer"),
                    "by": (g or {}).get("approver") or "", "at": (g or {}).get("at"), "context": h.get("context", ""), "approval": bool(h.get("approval")),
                    "options": h.get("options") or [], "asked": h.get("at")})
    return out


def _approvals(st):
    rows = []
    for sk in st.get("order", []):
        for a in st["skills"].get(sk, {}).get("approvals", []):
            rows.append(dict(a, skill=sk))
    return rows


def _decisions(st):
    """Rejections, change requests and kept drafts the backend recorded. They are decisions, never approvals."""
    rows = []
    for sk in st.get("order", []):
        for d in st["skills"].get(sk, {}).get("decisions", []):
            rows.append(dict(d, skill=sk))
    return rows


def _approval_state(st):
    """Approval Pending when a prompt that asks for approval is open; Approved only from approvals the backend read back; otherwise not recorded/requested."""
    openp = st.get("prompt") if st.get("prompt") and not st["prompt"].get("answered") else None
    rows = _approvals(st)
    confirmed = [a for a in rows if a.get("confirmed")]
    if openp and openp.get("approval"):
        return "Approval Pending", confirmed
    if rows and len(confirmed) < len(rows):
        return "Approval Pending (recorded but not yet confirmed by the backend)", confirmed
    if confirmed:
        return "Approved", confirmed
    return "No approval requested or recorded", confirmed


def _outcome(st):
    status = st.get("status", "")
    pend, _ = _approval_state(st)
    if status in ("COMPLETED", "PARTIALLY_COMPLETED", "BLOCKED", "FAILED", "STOPPED", "CANCELLED"):
        label = status.replace("_", " ").title()
        ok_partial = [k for k in st.get("order", []) if _status(st, k) == "Partially Completed"]
        if status == "COMPLETED" and ok_partial:
            label = "Partially Completed"
        if status == "COMPLETED" and pend.startswith("Approval Pending"):
            label += " (execution finished, approval pending: not a final success)"
        return label
    return "In Progress" if status in ("IN_PROGRESS", "WAITING_FOR_USER") else "Not Started"


def _embed(path):
    """('md'|'json'|'text'|'ref', text, note) for one registered output."""
    ext = os.path.splitext(path)[1].lower()
    try:
        size = os.path.getsize(path)
    except OSError:
        return "ref", "", "file not found on disk"
    if ext in (".md", ".markdown", ".txt", ".json", ".csv") and size <= EMBED_LIMIT * 4:
        try:
            text = _read(path)
        except (OSError, UnicodeError):
            return "ref", "", "unreadable as text"
        if len(text) <= EMBED_LIMIT:
            if ext == ".json":
                try:
                    return "json", json.dumps(json.loads(text), indent=2, ensure_ascii=False), ""
                except ValueError:
                    return "text", text, ""
            return ("md" if ext in (".md", ".markdown") else "text"), text, ""
        if ext == ".json":
            try:
                d = json.loads(text)
                if isinstance(d, dict):
                    return "ref", "", "too large to copy; top-level content: " + ", ".join(f"{k} ({len(v)} items)" if isinstance(v, (list, dict)) else k for k, v in d.items())
            except ValueError:
                pass
        return "ref", "", f"too large to copy ({len(text)} characters)"
    return "ref", "", "binary or non-text file: referenced, not copied"


def _skill_section(st, skill, n):
    s, spec = st["skills"][skill], contract.BY_ID.get(skill, {})
    attempts = _attempts(st, skill)
    last = attempts[-1] if attempts else {}
    pre = [h for h in _events(st, skill, "prerequisite")][-1:] or [None]
    pre = pre[0]
    qs = _questions(st, skill)
    accepted = set(spec.get("acceptedTypes", []))
    inputs = [i for i in contract.live_inputs(st.get("inputs", [])) if not accepted or i.get("artifactType") in accepted or not i.get("artifactType")]
    errs = [s["error"]] if s.get("error") else []
    errs += [f"{_ts(h.get('at'))}: {h.get('error')}" for h in _events(st, skill, "fail") if h.get("error") and h.get("error") != s.get("error")]
    warns = [w for h in _events(st, skill, "ask") for w in (h.get("warnings") or [])]
    limits = [l for i in inputs for l in (i.get("limitations") or [])]
    L = [PAGEBREAK, "", f"#### Skill {n}: {spec.get('title') or spec.get('name') or skill}", "",
         f"1. **Skill / execution ID:** `{skill}` / `{s.get('executionId') or 'not recorded'}` (execution {s.get('executions', 0)})",
         f"2. **Execution status:** {_status(st, skill)}",
         f"3. **Started / completed:** {_ts(last.get('start'))} / {_ts(last.get('end')) if last.get('end') else 'not finished'}"]
    if len(attempts) > 1:
        L += ["   - Attempts (a retry is a new execution of this same skill, shown here, not a second section):"] + [f"     - execution {a['n']}: {_ts(a['start'])} to {_ts(a['end']) if a['end'] else 'open'}, {a['result']}" for a in attempts]
    L.append("4. **Input files and source references:**" + ("" if inputs else " none recorded"))
    L += [f"   - {i.get('id', '')} {_val(i.get('name'))} ({_val(i.get('artifactType'))}, {_val(i.get('retrieval') or i.get('status'))}); source: {_val(i.get('location') or i.get('sourceKey'))}" for i in inputs]
    L.append(f"5. **Prerequisites and validation status:** prerequisites {_val(pre.get('status') if pre else None)}" + (f" ({pre.get('detail')})" if pre and pre.get("detail") else "") + f"; output validation: {_val(s.get('validation'))}")
    mrec = (st.get("modes") or {}).get(skill)
    if isinstance(mrec, dict) and mrec.get("mode"):
        L.append(f"   - **Mode chosen by the user:** {contract.mode_label(skill, mrec['mode'])} (answer: {_val(mrec.get('answer'))}, {_ts(mrec.get('at'))})")
    L.append(f"6. **Objective and scope:** {_val(spec.get('description'))}; scope: {_val((st.get('project') or {}).get('scope'))}")
    done = _events(st, skill, "complete")
    summary = s.get("summary") or (done[-1].get("reason") if done else "") or ""
    L.append(f"7. **Summary of work performed:** {_val(summary) if summary else ('not recorded' if not done else 'completed; see the output below')}")
    L.append("8. **Detailed findings and results:**" + ("" if s.get("facts") or s.get("artifacts") else " not recorded"))
    L += [f"   - {k}: {v}" for k, v in (s.get("facts") or {}).items()]
    L.append("9. **Issues, gaps, risks and limitations:**" + ("" if (warns or limits or errs or s.get("reason") or (done and done[-1].get("reason")) or _status(st, skill) == "Partially Completed") else " none recorded"))
    L += [f"   - warning: {w}" for w in warns] + [f"   - input limitation: {l}" for l in limits]
    if s.get("reason"):
        L.append(f"   - reason: {s['reason']}")
    if done and done[-1].get("reason"):
        L.append(f"   - stated reason for completing with limitations: {done[-1]['reason']}")
    if _status(st, skill) == "Partially Completed":
        L.append("   - completed with limitations: no output file was recorded for this execution")
    L.append("10. **Questions asked by the skill:**" + ("" if qs else " none"))
    L += [f"   - {q['id']}: {q['text']}" + (f" (about: {q['context']})" if q["context"] else "") for q in qs]
    L.append("11. **Answers provided by the user:**" + ("" if any(q["answer"] is not None for q in qs) else " none"))
    L += [f"   - {q['id']}: {q['answer']} ({q['state']}" + (f", {_ts(q['at'])}" if q.get("at") else "") + ")" for q in qs if q["answer"] is not None]
    un = [q for q in qs if q["state"] in ("Pending", "Unanswered")]
    L.append("12. **Unanswered questions:**" + ("" if un else " none"))
    L += [f"   - {q['id']}: {q['text']} ({q['state']})" for q in un]
    ap = s.get("approvals", [])
    dec = s.get("decisions", [])
    L.append("13. **Decisions and approvals:**" + ("" if (ap or dec or any(q["approval"] for q in qs)) else " none recorded"))
    for d in dec:
        L.append(f"   - **{d.get('decision')}** (not an approval) for \"{d.get('what', '')}\" by **{d.get('decidedBy') or 'not recorded'}** on {_ts(d.get('decidedOn'))}"
                 + (f"; role: {d['role']}" if d.get("role") else "") + (f"; comment: {d['comment']}" if d.get("comment") else ""))
    for a in ap:
        L.append(f"   - approval of \"{a.get('what', '')}\" by **{a.get('approvedBy')}** on {_ts(a.get('approvedOn'))}: " + ("confirmed by the backend" if a.get("confirmed") else "recorded, NOT yet confirmed")
                 + (f"; role: {a['role']}" if a.get("role") else "") + (f"; comment: {a['comment']}" if a.get("comment") else ""))
    for q in qs:
        if q["approval"] and q["state"] in ("Pending", "Unanswered"):
            L.append(f"   - approval requested, **Approval Pending**: {q['text']}")
    arts = s.get("artifacts", [])
    L.append("14. **Final output:**" + ("" if arts else " no output file recorded"))
    seen = set()
    for a in arts:
        key = a.get("sha256") or a.get("path")
        if key in seen:                                                  # the same file registered twice is one output
            continue
        seen.add(key)
        kind, text, note = _embed(a["path"])
        L.append(f"   - **{a.get('label') or os.path.basename(a['path'])}** `{a['path']}` (sha256 {str(a.get('sha256', ''))[:16]}, {a.get('bytes', '?')} bytes, execution {a.get('executionId') or 'n/a'})" + (f": {note}" if note else ""))
        if kind == "md":
            L += ["", _shift(text), ""]
        elif kind in ("json", "text"):
            L += ["", _fence(text, "json" if kind == "json" else ""), ""]
    L.append(f"15. **Validation status and evidence:** {_val(s.get('validation'))}; evidence: " + (", ".join(f"sha256 {str(a.get('sha256', ''))[:16]}" for a in arts) or "no output recorded"))
    L.append("16. **Errors and warnings:**" + ("" if (errs or warns) else " none"))
    L += [f"   - error: {e}" for e in errs] + [f"   - warning: {w}" for w in warns]
    return "\n".join(L) + "\n"


def render_run(st):
    run_id, order = st.get("runId") or "run", st.get("order", [])
    skills = st["skills"]
    executed = [k for k in order if k in skills and (skills[k]["state"] not in ("NOT_STARTED", "SKIPPED") or _events(st, k, "begin"))]
    skipped = [k for k in order if k in skills and skills[k]["state"] == "SKIPPED"]
    qs = [q for k in order for q in _questions(st, k)]
    raised = [q for q in qs if q["state"] != "Answered earlier in this run (answer reused)"]
    answered, pending = [q for q in raised if q["state"] == "Answered"], [q for q in raised if q["state"] in ("Pending", "Unanswered")]
    reused = len(qs) - len(raised)
    appr_state, confirmed = _approval_state(st)
    last = confirmed[-1] if confirmed else None
    outcome = _outcome(st)
    facts_n = lambda keys: sum(int(v) for k in order for kk, v in (skills.get(k, {}).get("facts") or {}).items() if kk in keys and str(v).isdigit())   # noqa: E731
    mode = "E2E workflow" if st.get("mode", "e2e") == "e2e" else "Individual skill"
    inputs = contract.live_inputs(st.get("inputs", []))
    inputs_text = "; ".join(f"{i.get('id', '')} {i.get('name')} ({i.get('artifactType') or 'type not recorded'})" for i in inputs)   # built here: a reused quote inside an f-string is a SyntaxError before Python 3.12
    meta = {"id": run_id, "mode": st.get("mode", "e2e"), "created": st.get("createdAt", ""), "status": outcome, "approval": appr_state, "skills": [_status(st, k) + ": " + k for k in executed]}
    L = [f"<!-- qa-run:{run_id}:begin -->", f"<!-- qa-run-meta: {json.dumps(meta, ensure_ascii=False)} -->", "",
         f"## Run `{run_id}`: {mode}" + (f" ({contract.BY_ID.get(order[0], {}).get('name', order[0])})" if st.get("mode") == "individual" and order else ""), "",
         "### A. Execution summary", "",
         "| Item | Value |", "|---|---|",
         f"| Execution date and time | {_ts(st.get('createdAt'))} |", f"| Workflow / run ID | `{run_id}` (`{st.get('name', '')}`) |", f"| Project | {_val((st.get('project') or {}).get('name'))} |",
         f"| Input sources | {_val(inputs_text or None)} |",
         f"| Executed skills | {_val(', '.join(f'{k} ({_status(st, k)})' for k in executed) or None)} |",
         f"| Skipped skills and reasons | {_val('; '.join(f'{k}: ' + (next((h.get('reason') for h in _events(st, k, 'skip') if h.get('reason')), None) or 'no reason recorded') for k in skipped) or 'none')} |",
         f"| Overall execution status | {outcome} |",
         f"| Records processed (from recorded facts) | {facts_n({'statements', 'requirements', 'stories', 'scenarios', 'testCases', 'datasets', 'tests', 'records'}) or 'not recorded'} |",
         f"| Findings, gaps and issues (from recorded facts) | {facts_n({'openQuestions', 'gaps', 'findings', 'issues', 'defects'}) or 'not recorded'} |",
         f"| Questions raised / answered / pending | {len(raised)} / {len(answered)} / {len(pending)}" + (f" (+{reused} answered earlier and reused)" if reused else "") + " |",
         f"| Final approval status | {appr_state} |", f"| Approver's name | {_val(last['approvedBy']) if last else 'not recorded'} |", f"| Final outcome | {outcome} |", "",
         "### B. Approval details", ""]
    rows = _approvals(st)
    if rows:
        L += ["| Skill | Approver | Role | Decision | Timestamp | Comments |", "|---|---|---|---|---|---|"]
        L += [f"| {a['skill']} | {_val(a.get('approvedBy'))} | {_val(a.get('role'))} | " + ("Approved (confirmed)" if a.get("confirmed") else "Approval recorded, NOT confirmed") + f" | {_ts(a.get('approvedOn'))} | {_val(a.get('comment'))} |" for a in rows]
    else:
        L.append("No approval has been recorded.")
    drows = _decisions(st)
    if drows:
        L += ["", "Decisions that are NOT approvals:", "", "| Skill | Decided by | Role | Decision | Timestamp | Comments |", "|---|---|---|---|---|---|"]
        L += [f"| {d['skill']} | {_val(d.get('decidedBy'))} | {_val(d.get('role'))} | {d.get('decision')} (not an approval) | {_ts(d.get('decidedOn'))} | {_val(d.get('comment'))} |" for d in drows]
    for q in pending:
        if q["approval"]:
            L.append(f"\n**Approval Pending:** {q['text']}")
    decided = {d.get("prompt") for d in drows}
    others = [q for q in answered if q["id"] not in decided and q["approval"] is False and re.match(r"(?i)^(reject|needs changes|keep as draft|not approved)", str(q["answer"] or ""))]
    for q in others:
        L.append(f"\n**Not approved ({q['answer']}):** {q['text']} ({_ts(q['at'])})")
    L += ["", "### C. Individual skill sections", ""]
    L += [("_No skill has been executed in this run yet._\n" if not executed else "")]
    for n, k in enumerate(executed, 1):
        L.append(_skill_section(st, k, n))
    L += [PAGEBREAK, "", "### D. Final consolidated outcome", "", f"- **Overall workflow result:** {outcome}"]
    for label, f in (("Completed", lambda k: _status(st, k) == "Completed"), ("Partially completed", lambda k: _status(st, k) == "Partially Completed"), ("Failed", lambda k: skills[k]["state"] == "FAILED"),
                     ("Skipped", lambda k: skills[k]["state"] == "SKIPPED"), ("Blocked", lambda k: skills[k]["state"] == "BLOCKED")):
        L.append(f"- **{label}:** {', '.join(k for k in order if k in skills and f(k)) or 'none'}")
    L.append("- **Not finished:** " + (", ".join(k for k in order if k in skills and skills[k]["state"] in ("NOT_STARTED", "IN_PROGRESS", "WAITING_FOR_USER", "STOPPED", "CANCELLED")) or "none"))
    L.append("- **Consolidated findings:** " + ("; ".join(f"{k}: " + ", ".join(f"{a}={b}" for a, b in (skills[k].get("facts") or {}).items()) for k in executed if skills[k].get("facts")) or "not recorded"))
    L.append("- **Outstanding questions:** " + ("; ".join(f"{q['id']} {q['text']}" for q in pending) or "none"))
    L.append(f"- **Outstanding approvals:** {appr_state if appr_state.startswith('Approval Pending') else ('none' if confirmed else 'none requested')}")
    L.append(f"- **Final approver:** {_val(last['approvedBy']) if last else 'not recorded'}" + (f" ({_ts(last.get('approvedOn'))})" if last else ""))
    recs = [f"Resolve the pending question(s) {', '.join(q['id'] for q in pending)}." for q in pending[:1]] + (["Obtain and confirm the pending approval before relying on the outputs."] if appr_state.startswith("Approval Pending") else []) \
        + ([f"Review the partially completed skill(s): {', '.join(k for k in order if k in skills and _status(st, k) == 'Partially Completed')}."] if any(_status(st, k) == "Partially Completed" for k in order if k in skills) else []) \
        + ([f"Investigate the failed skill(s): {', '.join(k for k in order if k in skills and skills[k]['state'] == 'FAILED')}."] if any(skills[k]["state"] == "FAILED" for k in order if k in skills) else [])
    L.append("- **Final recommendations:** " + (" ".join(recs) or "none recorded; all outputs remain DRAFT / NOT APPROVED until approved by name."))
    refs = [f"`{a['path']}`" for k in order if k in skills for a in skills[k].get("artifacts", [])]
    L.append("- **Supporting artifacts:** " + (", ".join(dict.fromkeys(refs)) or "none") + (f"; run record `{st['_file']}`" if st.get("_file") else ""))
    L += ["", f"<!-- qa-run:{run_id}:end -->", ""]
    return "\n".join(L), meta


def _compose(day_dir, blocks):
    """The whole file: marker line, title, index of the day's runs, then every run block in creation order."""
    date = os.path.basename(os.path.abspath(day_dir))
    off = time.strftime("%z") or "+0000"
    head = [marker(day_dir), "", f"# Daily QA Report {date}", "",
            f"All times are local time of the machine that ran the workflow (UTC{off[:3]}:{off[3:]}). This is the one consolidated report of the day: every run of the day has its own section below, "
            "updated in place by every skill; earlier runs are never overwritten. Everything is DRAFT / NOT APPROVED unless an approval is shown by name.", "", "### Runs today", ""]
    if blocks:
        head += ["| Run | Mode | Started | Skills | Status | Approval |", "|---|---|---|---|---|---|"]
        for run_id, body in blocks:
            m = _META.search(body)
            meta = json.loads(m.group(1)) if m else {}
            head.append(f"| `{run_id}` | {meta.get('mode', '')} | {_ts(meta.get('created'))} | {'; '.join(meta.get('skills', [])) or 'none yet'} | {_val(meta.get('status'))} | {_val(meta.get('approval'))} |")
    else:
        head.append("No workflow has run yet today.")
    head += ["", "---", ""]
    return "\n".join(head) + "".join(f"<!-- qa-run:{i}:begin -->\n{b}<!-- qa-run:{i}:end -->\n\n" for i, b in blocks)


def update(path, st):
    """Rebuild this run's block from its record and swap it into the day's report. Idempotent: the same record gives the same file."""
    day_dir = os.path.dirname(os.path.abspath(path))
    block, _ = render_run(st)
    body = _RUN.match(block).group("body")
    run_id = st.get("runId") or "run"
    with _Lock(day_dir):
        if not os.path.exists(path):                      # renamed or moved: the day's report is still found by its marker, never recreated beside it
            for name in sorted(os.listdir(day_dir)):
                if name.endswith(SUFFIX) and _read(os.path.join(day_dir, name)).split("\n", 1)[0].strip() == marker(day_dir):
                    path = os.path.join(day_dir, name)
                    break
        text = _read(path) if os.path.exists(path) else _compose(day_dir, [])
        blocks = [(m.group("id"), m.group("body")) for m in _RUN.finditer(text)]
        if run_id in [b[0] for b in blocks]:
            blocks = [(i, body if i == run_id else b) for i, b in blocks]            # this run's section is replaced, in its place
        else:
            blocks.append((run_id, body))
        blocks.sort(key=lambda x: (json.loads(_META.search(x[1]).group(1)).get("created", "") if _META.search(x[1]) else "", x[0]))
        new = _compose(day_dir, blocks)
        if new != text:
            _atomic_write(path, new)
    return path
