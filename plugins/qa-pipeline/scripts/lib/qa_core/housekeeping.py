"""Run housekeeping: find the runs that ended without completing (cancelled, failed) and the files only they own, and move them to outputs/run-archive/.

Safe by design:
  * plan() is read-only; apply() only MOVES (nothing is deleted, the archive keeps every file recoverable).
  * a completed, partially completed, running or waiting run is never touched;
  * a file that any kept run registers as its artifact is never moved, whoever else owns it;
  * a run that is still open but silent for more than STALE_HOURS is only REPORTED (close it with `workflow cancel`; this module never edits a run record)."""
import glob
import json
import os
import re
import shutil
import time

ARCHIVE_DIR = "run-archive"
ENDED_BAD = ("CANCELLED", "FAILED")
OPEN = ("IN_PROGRESS", "WAITING_FOR_USER", "NOT_STARTED")
STALE_HOURS = 24


def _load(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            d = json.load(h)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _norm(p):
    return os.path.normcase(os.path.abspath(p)) if p else ""


def _stamp_id(run_file):
    m = re.match(r"^run_(.+)\.json$", os.path.basename(run_file))
    return m.group(1) if m else ""


def _age_hours(d):
    t = str(d.get("updatedAt") or d.get("createdAt") or "")
    try:
        return (time.time() - time.mktime(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S"))) / 3600
    except ValueError:
        return 0.0


def plan(out):
    """{candidates: [...], stale: [...], kept: n}; each candidate = run id, status, and the files that would move (record, run reports, artifacts only that run owns)."""
    from . import layout
    runs = {}
    for f in sorted(layout.run_records(out)):                    # flat outputs/ and every day folder (outputs/<Mon-YYYY>/<DD-Mon>/)
        d = _load(f)
        if d is not None:
            runs[f] = d
    status = {f: str(d.get("status") or (d.get("view") or {}).get("status") or "") for f, d in runs.items()}
    bad = {f for f in runs if status[f] in ENDED_BAD}
    kept_artifacts = {_norm(a.get("path")) for f, d in runs.items() if f not in bad for a in d.get("artifacts", []) if isinstance(a, dict)}
    candidates, stale = [], []
    for f in sorted(bad):
        d = runs[f]
        rid = _stamp_id(f)
        files = [f]
        stem = "_".join(rid.split("_")[:3])                      # <date>_<time>_<id>: the run reports carry the same stamp
        here = os.path.dirname(f)                               # a run's files live in the folder of its record
        files += sorted(glob.glob(os.path.join(glob.escape(here), "QA-Run-Report_" + stem + "*")))
        rp = (d.get("report") or {}).get("path")
        if rp and os.path.exists(rp) and rp not in files:
            files.append(rp)
        owned = [a["path"] for a in d.get("artifacts", []) if isinstance(a, dict) and a.get("path") and os.path.exists(a["path"]) and _norm(a["path"]) not in kept_artifacts]
        files += [p for p in owned if p not in files]
        files = [p for p in dict.fromkeys(files) if os.path.exists(p) and _norm(os.path.dirname(p)) == _norm(here)]
        candidates.append({"run": rid, "status": status[f], "createdAt": d.get("createdAt", ""), "files": [os.path.basename(p) for p in files], "_paths": files})
    for f, d in runs.items():
        if status[f] in OPEN and _age_hours(d) > STALE_HOURS:
            stale.append({"run": _stamp_id(f), "status": status[f], "silentHours": int(_age_hours(d)), "action": "close it with: workflow cancel --file <run file>"})
    return {"candidates": candidates, "stale": stale, "kept": len(runs) - len(candidates)}


def apply(out, only=None):
    """Move the candidates (or only the named run ids) to outputs/run-archive/. Returns what moved; a file that cannot be moved (open in Excel) is reported, never forced."""
    pl = plan(out)
    dest = os.path.join(out, ARCHIVE_DIR)
    moved, failed = [], []
    for c in pl["candidates"]:
        if only and c["run"] not in only:
            continue
        for p in c["_paths"]:
            try:
                os.makedirs(dest, exist_ok=True)
                target = os.path.join(dest, os.path.basename(p))
                if os.path.exists(target):
                    base, ext = os.path.splitext(target)
                    target = "%s_%d%s" % (base, int(time.time()), ext)
                shutil.move(p, target)
                moved.append(os.path.basename(p))
            except OSError as err:
                failed.append("%s (%s)" % (os.path.basename(p), err.__class__.__name__))
    for c in pl["candidates"]:
        c.pop("_paths", None)
    pl["moved"], pl["failed"], pl["archive"] = moved, failed, dest
    return pl


def public(pl):
    for c in pl["candidates"]:
        c.pop("_paths", None)
    return pl
