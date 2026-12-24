"""AI usage of a QA run, from the PROVIDER-REPORTED usage Claude Code writes into the session transcript (one shared implementation: `qa_core.py usage` and tools/usage_report.py use it).

ACTUAL: every assistant message in the transcript carries the usage the API returned for that call (input, cache write, cache read, output tokens, model). DERIVED: which run and skill a call
belongs to, by TIMESTAMP against the run record's own events; work the session did in the same minutes is counted too, and the report says so. UNAVAILABLE: money (no price is applied),
retries (one request per call is logged, not the attempts behind it), calls made outside Claude Code, and any run whose transcript is gone. Nothing is estimated or invented."""
import datetime
import glob
import json
import os


def _local(ts):
    return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


def load_calls(path):
    """Unique API calls: the LAST record per message id (a message is streamed in several lines; the last carries the final usage)."""
    by_id = {}
    with open(path, encoding="utf-8") as h:
        for line in h:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") != "assistant":
                continue
            m = d.get("message") or {}
            u = m.get("usage")
            if not u or not m.get("id"):
                continue
            by_id[m["id"]] = {"id": m["id"], "at": _local(d["timestamp"]), "model": m.get("model"), "in": u.get("input_tokens", 0) or 0, "cache_write": u.get("cache_creation_input_tokens", 0) or 0,
                              "cache_read": u.get("cache_read_input_tokens", 0) or 0, "out": u.get("output_tokens", 0) or 0,
                              "thinking": ((u.get("output_tokens_details") or {}).get("thinking_tokens", 0) or 0)}
    return sorted(by_id.values(), key=lambda c: c["at"])


def _t(s):
    return datetime.datetime.fromisoformat(s)


def windows(run):
    """[(label, start, end)] for each skill execution plus the whole run, from the run record's own events."""
    hist = run.get("history", [])
    if not hist:
        return None, []
    start, end = _t(hist[0]["at"]), _t(hist[-1]["at"])
    out, open_ = [], {}
    for h in hist:
        sk = h.get("skill")
        if h["event"] == "begin" and sk:
            if sk in open_:                                  # a skill that begins again before it completed: the earlier execution ends where the new one starts (it is never overwritten)
                out.append((sk + " (restarted)", open_[sk], _t(h["at"])))
            open_[sk] = _t(h["at"])
        elif h["event"] in ("complete", "fail", "block", "skip", "cancel") and sk and sk in open_:
            out.append((sk, open_.pop(sk), _t(h["at"])))
    for sk, s in open_.items():                       # still running / waiting when the record was last written
        out.append((sk + " (not finished)", s, end))
    return (start, end), out


def total(calls):
    t = {"calls": len(calls), "in": 0, "cache_write": 0, "cache_read": 0, "out": 0, "thinking": 0}
    for c in calls:
        for k in ("in", "cache_write", "cache_read", "out", "thinking"):
            t[k] += c[k]
    ctx = t["in"] + t["cache_write"] + t["cache_read"]
    t["context_tokens_processed"] = ctx
    t["new_tokens"] = t["in"] + t["cache_write"] + t["out"]            # what this work ADDED (new input + cache written + output); cache reads are the existing context re-read
    t["avg_context_per_call"] = int(ctx / len(calls)) if calls else 0
    t["cache_hit_ratio"] = round(t["cache_read"] / ctx, 3) if ctx else None
    t["models"] = sorted({c["model"] for c in calls if c["model"]})
    return t


def report(calls, runs_dir, only=None):
    res = []
    for f in sorted(glob.glob(os.path.join(runs_dir, "run_*.json"))):
        try:
            run = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rid = os.path.basename(f).split("_")[-1][:-5]
        if only and rid != only:
            continue
        span, wins = windows(run)
        if not span:
            continue
        in_run = [c for c in calls if span[0] <= c["at"] <= span[1] + datetime.timedelta(seconds=20)]
        grace = datetime.timedelta(seconds=20)
        owner = {}                                           # each call belongs to EXACTLY one window: the latest-starting window that contains it, else the latest-ending window it just follows
        for c in in_run:
            inside = [i for i, (_, s, e) in enumerate(wins) if s <= c["at"] <= e]
            after = [i for i, (_, s, e) in enumerate(wins) if e < c["at"] <= e + grace]
            if inside:
                owner[c["id"]] = max(inside, key=lambda i: wins[i][1])
            elif after:
                owner[c["id"]] = max(after, key=lambda i: wins[i][2])
        skills = []
        for i, (sk, s, e) in enumerate(wins):
            cs = [c for c in in_run if owner.get(c["id"]) == i]
            skills.append({"skill": sk, "from": s.isoformat(), "to": e.isoformat(), "wallSeconds": int((e - s).total_seconds()), **total(cs)})
        other = [c for c in in_run if c["id"] not in owner]
        res.append({"run": rid, "mode": run.get("mode"), "status": run.get("status"), "from": span[0].isoformat(), "to": span[1].isoformat(), "wallSeconds": int((span[1] - span[0]).total_seconds()),
                    "total": total(in_run), "skills": skills, "outsideSkillWindows": total(other),
                    "caveat": "attributed by timestamp; includes any other work the session did in the same window" if in_run else "no model calls found in this window (transcript missing, or the run was driven by a script)"})
    return res


def fmt(res, calls):
    span = (f"{len(calls)} unique API calls, {calls[0]['at']:%Y-%m-%d %H:%M} to {calls[-1]['at']:%Y-%m-%d %H:%M}, models: {', '.join(sorted({c['model'] for c in calls if c['model']}))}"
            if calls else "0 API calls: usage is UNAVAILABLE for this period (no provider-reported calls were found), not zero")
    lines = ["# AI usage baseline (provider-reported tokens, timestamp-attributed)", "",
             f"Transcript calls loaded: {span}", "",
             "Columns: calls = API calls; new tokens = uncached input + prompt-cache written + output (what the work added); avg context = tokens the model read per call (mostly cached earlier conversation, so it reflects session length, not the plugin); output includes thinking. No money is computed.", ""]
    for r in res:
        t = r["total"]
        lines += [f"## Run {r['run']} ({r['mode']}, {r['status']}) {r['from'][:19]} to {r['to'][:19]}, wall {r['wallSeconds']} s", "",
                  "| Scope | Calls | New tokens (in+cache write+out) | Output | Avg context per call | Cache hit | Wall s |", "|---|---:|---:|---:|---:|---:|---:|",
                  f"| **Whole run window** | {t['calls']} | {t['new_tokens']} | {t['out']} | {t['avg_context_per_call']} | {t['cache_hit_ratio']} | {r['wallSeconds']} |"]
        for s in r["skills"]:
            lines.append(f"| {s['skill']} | {s['calls']} | {s['new_tokens']} | {s['out']} | {s['avg_context_per_call']} | {s['cache_hit_ratio']} | {s['wallSeconds']} |")
        o = r["outsideSkillWindows"]
        lines += [f"| outside skill windows (create, questions, finish, report) | {o['calls']} | {o['new_tokens']} | {o['out']} | {o['avg_context_per_call']} | {o['cache_hit_ratio']} | |", "", f"_{r['caveat']}_", ""]
    return "\n".join(lines)


def project_dir(root):
    """Where Claude Code keeps the transcripts of a project folder: ~/.claude/projects/<the folder path with every non-alphanumeric character replaced by '-'>."""
    import re
    return os.path.join(os.path.expanduser("~"), ".claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(root)))


def collect(transcript=None, root=None):
    """All unique calls from one transcript or from every transcript of the project folder, oldest first."""
    files = [transcript] if transcript else sorted(glob.glob(os.path.join(project_dir(root or os.getcwd()), "*.jsonl")))
    calls = {}
    for f in files:
        try:
            for c in load_calls(f):
                calls[c["id"]] = c
        except OSError:
            continue
    return sorted(calls.values(), key=lambda c: c["at"])
