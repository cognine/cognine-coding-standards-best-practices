"""Move a project's flat outputs/ (every file directly in <root>/outputs/, the layout before 0.12.8) into the day-folder layout of layout.py:
<root>/outputs/<Mon-YYYY>/<DD-Mon>/, one folder per day, the day a run STARTED.

`plan()` is read-only. `apply()`:
  * refuses while a run in the flat folder is still open AND active (written to within IDLE_SECONDS: finish or cancel it first), and when a target already
    exists (nothing is ever overwritten). An open run idle for longer (abandoned) is moved with its state unchanged, reported under `openIdle`, and stays resumable;
  * first copies every run record (and its .prev), every traceability record and the active-run pointer into outputs/backup-before-layout-migration_<time>/;
  * MOVES each file (os.replace on the same volume keeps its modification time, so "newest first" ordering is unchanged): a run's files go to the day its run
    started; a file several runs registered goes with the EARLIEST of them; a file no run registered goes to the date in its own name, else its file time;
  * updates the paths in the backend's own records only (run records and their .prev copy, traceability records, the active-run pointer), keeps their file
    times, and appends a `relocated` event to each run's history. Skill outputs and approved artifacts are NEVER edited: their checksums stay valid;
  * checks afterwards that every registered artifact still exists with the checksum the run recorded, and writes the old->new map into the backup folder.
A file that cannot be moved (open in Excel) stays where it is and is reported; running the migration again moves it then (idempotent: nothing flat, nothing done).
Folders are moved only when a run registered something inside them or their name ends in a full timestamp (`..._YYYY-MM-DD_HH-MM-SS`); any other folder
(backups, archives, evidence, release notes, run-archive/) stays in outputs/ untouched."""
import datetime
import glob
import hashlib
import json
import os
import re
import shutil

from . import layout

ENDED = ("COMPLETED", "PARTIALLY_COMPLETED", "BLOCKED", "STOPPED", "CANCELLED", "FAILED")
POINTER = ".active-run.json"
STAMPED_DIR = re.compile(r"_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")
NAME_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
TRACE_RECORD = re.compile(r"^traceability-record_[0-9a-f]+\.json$", re.I)
BACKUP_PREFIX = "backup-before-layout-migration_"
IDLE_SECONDS = 1800          # the same limit after which the pointer releases a run and a run shows as STALE (active.RELEASE_AFTER_SECONDS)


class MigrationError(Exception):
    pass


def _norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def _load(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            d = json.load(h)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def _top_entry(s, outs_n):
    """The name of the entry directly in outputs/ that an absolute path string points into, else None."""
    if not isinstance(s, str) or len(s) < 4 or not os.path.isabs(s):
        return None
    n = _norm(s)
    if not n.startswith(outs_n + os.sep):
        return None
    return os.path.relpath(n, outs_n).split(os.sep)[0]


def _created_day(rec, path):
    for key in ("createdAt", "updatedAt"):
        try:
            return datetime.datetime.fromisoformat(str(rec.get(key))[:19])
        except (TypeError, ValueError):
            continue
    return datetime.datetime.fromtimestamp(os.path.getmtime(path))


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def plan(outputs):
    """Read-only: what would move where, and what blocks the migration. Paths are absolute."""
    outs = os.path.abspath(outputs)
    if not os.path.isdir(outs):
        raise MigrationError(f"there is no outputs folder: {outs}")
    outs_n = _norm(outs)
    names = sorted(os.listdir(outs))
    runs, unreadable = [], []
    for n in names:
        p = os.path.join(outs, n)
        if layout.RUN_RECORD.match(n) and os.path.isfile(p):
            rec = _load(p)
            if rec is None or not rec.get("runId"):
                unreadable.append(n)
                continue
            runs.append((_created_day(rec, p), n, p, rec))
    runs.sort(key=lambda r: (r[0], r[1]))                                   # earliest run first: it owns a file several runs registered
    owner = {}
    for when, n, p, rec in runs:
        stem = n[len("run_"):-len(".json")]
        mine = {n, n + ".prev"} | {x for x in names if x.startswith(f"QA-Run-Report_{stem}")}
        mine |= {e for e in (_top_entry(s, outs_n) for s in _strings(rec)) if e}
        for e in mine:
            if e in names:
                owner.setdefault(e, (rec.get("runId"), when))
    moves, left, conflicts = [], [], []
    for n in names:
        p = os.path.join(outs, n)
        if n == POINTER or n.startswith("~$") or n.endswith(".tmp") or n.startswith(BACKUP_PREFIX):
            left.append({"name": n, "reason": "kept in outputs/ (pointer, temporary file or migration backup)"})
            continue
        is_dir = os.path.isdir(p)
        if is_dir and (layout.MONTH_DIR.match(n) or n == "run-archive" or (n not in owner and not STAMPED_DIR.search(n))):
            left.append({"name": n, "reason": "folder kept in outputs/ (layout folder, archive, or not a run output)"})
            continue
        if n in owner:
            run_id, day, basis = owner[n][0], owner[n][1], "run start"
        else:
            m = NAME_DATE.search(n)
            try:
                run_id, day, basis = None, datetime.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))), "date in the name"
            except (AttributeError, ValueError):
                run_id, day, basis = None, datetime.datetime.fromtimestamp(os.path.getmtime(p)), "file time"
        target = os.path.join(layout.day_dir(outs, day), n)
        row = {"name": n, "kind": "folder" if is_dir else "file", "from": p, "to": target, "run": run_id, "basis": basis}
        (conflicts if os.path.exists(target) else moves).append(row)
    open_runs, open_idle = [], []
    for _, n, p, rec in runs:
        if rec.get("status") in ENDED:
            continue
        idle = _idle_seconds(rec, p)
        (open_idle if idle >= IDLE_SECONDS else open_runs).append({"run": rec.get("runId"), "file": n, "status": rec.get("status"), "idleHours": round(idle / 3600, 1)})
    return {"outputs": outs, "moves": moves, "conflicts": conflicts, "openRuns": open_runs, "openIdle": open_idle, "unreadableRecords": unreadable, "left": left,
            "runs": len(runs), "byDay": _by_day(moves)}


def _idle_seconds(rec, path):
    try:
        last = datetime.datetime.fromisoformat(str(rec.get("updatedAt") or rec.get("createdAt"))[:19]).timestamp()
    except (TypeError, ValueError):
        last = os.path.getmtime(path)
    return max(0.0, datetime.datetime.now().timestamp() - max(last, os.path.getmtime(path)))


def _by_day(moves):
    out = {}
    for m in moves:
        key = os.path.relpath(os.path.dirname(m["to"]), os.path.dirname(os.path.dirname(os.path.dirname(m["to"]))))
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))


def _earlier_moves(outs):
    """(old path, new path) of every move an earlier pass recorded in its backup's migration-map.json, where the file is now at the new path and gone from the
    old one. A record an earlier pass could not update (the file was locked then, moved later) is corrected from this evidence, never from a name match."""
    pairs = []
    for mp in glob.glob(os.path.join(glob.escape(outs), BACKUP_PREFIX + "*", "migration-map.json")):
        for m in (_load(mp) or {}).get("moved") or []:
            src, dst = (m or {}).get("from"), (m or {}).get("to")
            if isinstance(src, str) and isinstance(dst, str) and os.path.exists(dst) and not os.path.exists(src):
                pairs.append((_norm(src), os.path.normpath(dst)))
    return pairs


def _is_record(name):
    """A run record, the copy `workflow restore` brings back, or a traceability record: the files whose path strings the migration rewrites."""
    return bool(layout.RUN_RECORD.match(name) or (name.endswith(".json.prev") and layout.RUN_RECORD.match(name[:-len(".prev")])) or TRACE_RECORD.match(name))


def _rewrite(obj, mapping):
    """A copy of obj with every absolute path string inside a moved entry rewritten; returns (copy, count)."""
    count = 0

    def walk(x):
        nonlocal count
        if isinstance(x, str):
            if len(x) >= 4 and os.path.isabs(x):
                n = _norm(x)
                for old_n, new in mapping:
                    if n == old_n or n.startswith(old_n + os.sep):
                        count += 1
                        return new + os.path.normpath(os.path.abspath(x))[len(old_n):]
            return x
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return x
    return walk(obj), count


def _write_keep_time(path, data):
    st = os.stat(path)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(data, h, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
    os.utime(path, (st.st_atime, st.st_mtime))                      # the record keeps its place in "newest first"


def apply(outputs, now=None):
    pl = plan(outputs)
    if pl["openRuns"]:
        raise MigrationError("these runs are open and active; finish or cancel them first (workflow cancel --file <run file>): "
                             + ", ".join(f"{r['run']} ({r['status']})" for r in pl["openRuns"]))
    if pl["conflicts"]:
        raise MigrationError("these targets already exist and are never overwritten: " + ", ".join(c["to"] for c in pl["conflicts"]))
    outs = pl["outputs"]
    moving = {_norm(m["from"]) for m in pl["moves"]}
    settled = [p for d in layout.day_dirs(outs) for p in glob.glob(os.path.join(glob.escape(d), "*"))         # records an earlier pass already moved: a file they
               if os.path.isfile(p) and _norm(p) not in moving and _is_record(os.path.basename(p))]          # reference may move now (it was locked then)
    earlier = _earlier_moves(outs)
    if not pl["moves"] and not any(_rewrite(_load(p), earlier)[1] for p in settled if _load(p) is not None):
        return {**pl, "moved": [], "failed": [], "recordsUpdated": 0, "backup": None, "verification": {"checked": 0, "problems": []}}
    now = now or datetime.datetime.now()
    backup = os.path.join(outs, BACKUP_PREFIX + now.strftime("%Y-%m-%d_%H-%M-%S"))
    os.makedirs(backup)                                                     # a fresh folder: fails rather than mix two backups
    records = [m for m in pl["moves"] if m["kind"] == "file" and (layout.RUN_RECORD.match(m["name"]) or m["name"].endswith(".json.prev") or TRACE_RECORD.match(m["name"]))]
    for m in records:
        shutil.copy2(m["from"], os.path.join(backup, m["name"]))
    if os.path.isfile(os.path.join(outs, POINTER)):
        shutil.copy2(os.path.join(outs, POINTER), os.path.join(backup, POINTER))
    moved, failed = [], []
    for m in pl["moves"]:
        try:
            os.makedirs(os.path.dirname(m["to"]), exist_ok=True)
            if os.path.exists(m["to"]):
                raise FileExistsError(m["to"])
            os.replace(m["from"], m["to"])                              # same volume: a rename, modification time kept
            moved.append(m)
        except OSError as e:
            failed.append({**m, "error": f"{type(e).__name__}: {e}"})
    mapping = sorted([(_norm(m["from"]), os.path.normpath(m["to"])) for m in moved] + earlier, key=lambda x: -len(x[0]))
    updated, verify = 0, []
    for m in moved:
        if m not in records:
            continue
        data = _load(m["to"])
        if data is None:
            continue
        new, n = _rewrite(data, mapping)
        is_run = bool(layout.RUN_RECORD.match(m["name"]))
        is_prev = m["name"].endswith(".prev") and bool(layout.RUN_RECORD.match(m["name"][:-len(".prev")]))     # the copy `workflow restore` brings back
        if (is_run or is_prev) and _norm(new.get("outputDir") or "") == _norm(outs):
            new["outputDir"] = os.path.dirname(m["to"])
            n += 1
        if is_run:
            day = os.path.dirname(m["to"])
            new["rev"] = int(new.get("rev") or 0) + 1
            new.setdefault("history", []).append({"seq": len(new.get("history") or []) + 1, "at": now.isoformat(timespec="seconds"), "event": "relocated",
                                                  "from": outs, "to": day, "pathsUpdated": n})
            verify.append(m["to"])
        if n or is_run:
            _write_keep_time(m["to"], new)
            updated += 1
    for p in settled:                                                       # only a record that names a moved file changes; any other is left exactly as it was
        data = _load(p)
        if data is None:
            continue
        new, n = _rewrite(data, mapping)
        if not n:
            continue
        dest = os.path.join(backup, os.path.basename(os.path.dirname(os.path.dirname(p))) + "_" + os.path.basename(os.path.dirname(p)))
        os.makedirs(dest, exist_ok=True)
        shutil.copy2(p, os.path.join(dest, os.path.basename(p)))            # the record as it was, before this pass changes it
        if layout.RUN_RECORD.match(os.path.basename(p)):
            new["rev"] = int(new.get("rev") or 0) + 1
            new.setdefault("history", []).append({"seq": len(new.get("history") or []) + 1, "at": now.isoformat(timespec="seconds"), "event": "relocated",
                                                  "from": outs, "to": os.path.dirname(p), "pathsUpdated": n})
            verify.append(p)
        _write_keep_time(p, new)
        updated += 1
    pointer = os.path.join(outs, POINTER)
    ptr = _load(pointer)
    if ptr and isinstance(ptr.get("file"), str):
        new, n = _rewrite(ptr, mapping)
        if n:
            _write_keep_time(pointer, new)
    problems, checked = [], 0
    for rf in verify:
        rec = _load(rf) or {}
        arts = list(rec.get("artifacts") or []) + [a for s in (rec.get("skills") or {}).values() if isinstance(s, dict) for a in s.get("artifacts") or []]
        seen = set()
        for a in arts:
            p, sha = (a or {}).get("path"), (a or {}).get("sha256")
            if not p or not sha or _norm(p) in seen:
                continue
            seen.add(_norm(p))
            checked += 1
            if not os.path.isfile(p):
                problems.append(f"{rec.get('runId')}: missing {p}")
            elif _sha(p) != sha:
                problems.append(f"{rec.get('runId')}: checksum differs {p}")
    result = {**pl, "moved": [m["name"] for m in moved], "failed": failed, "recordsUpdated": updated, "backup": backup,
              "verification": {"checked": checked, "problems": problems}}
    with open(os.path.join(backup, "migration-map.json"), "w", encoding="utf-8") as h:
        json.dump({"at": now.isoformat(timespec="seconds"), "outputs": outs, "moved": [{"from": m["from"], "to": m["to"], "run": m["run"], "basis": m["basis"]} for m in moved],
                   "failed": failed, "verification": result["verification"]}, h, indent=2, ensure_ascii=False)
    return result
