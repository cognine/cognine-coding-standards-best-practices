"""Workflow state: the single source of truth that the wizard only DISPLAYS.

States (skills and workflow): NOT_STARTED, READY, IN_PROGRESS, WAITING_FOR_USER, COMPLETED, FAILED, BLOCKED, SKIPPED, CANCELLED, STOPPED, STALE.
READY = the prerequisites passed and the skill waits to be started; STALE = a run nobody has touched for the inactivity limit (derived when it is read, see `run_status`,
never a stored guess: the person decides to `resume` or `abandon` it).
A workflow ends as COMPLETED, PARTIALLY_COMPLETED, BLOCKED, FAILED, STOPPED or CANCELLED. Finish never reports COMPLETED while a mandatory phase
is not completed (see `outcome_of`); mandatory phases come from skills_contract.json; any phase may be skipped, and a skipped mandatory phase leaves the workflow partially completed.

Rules enforced here (not in the UI):
  * showing a prompt is WAITING_FOR_USER, never COMPLETED; COMPLETED needs verified artifacts (or a stated reason);
  * an approval exists only after the backend wrote it AND read it back (`confirmed`); Go Ahead alone never approves;
  * Go Ahead / Skip / Stop / Finish / Cancel / Refresh are distinct transitions (see each method);
  * duplicate requests (double click, retried press, same prompt answered twice) are refused, not re-executed;
  * a stale prompt id is rejected; answers and approvals survive Refresh and restarts (JSON on disk, atomic replace, lock file);
  * history is append-only; artifacts are never overwritten (artifact_path always returns a fresh timestamped name).
"""
import datetime
import hashlib
import json
import os
import glob
import re
import shutil
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit

from . import contract, diag

TRACE_SKILL = "requirements-traceability"          # the skill that consumes the traceability record: it never triggers it
NOT_STARTED, READY, IN_PROGRESS, WAITING, COMPLETED = "NOT_STARTED", "READY", "IN_PROGRESS", "WAITING_FOR_USER", "COMPLETED"
SKIPPED, CANCELLED, STOPPED, FAILED, STALE = "SKIPPED", "CANCELLED", "STOPPED", "FAILED", "STALE"
STATES = [NOT_STARTED, READY, IN_PROGRESS, WAITING, COMPLETED, SKIPPED, CANCELLED, STOPPED, FAILED]       # stored skill states (BLOCKED and STALE: see below)
TERMINAL = {COMPLETED, SKIPPED, CANCELLED, STOPPED, FAILED}
PRESTART = (NOT_STARTED, READY)                                   # a skill in either has not begun: it can ask, be skipped or be started
BLOCKED = "BLOCKED"
# The ONLY legal moves of a skill's state. Every write is checked against it (see Workflow._mutate), so an invalid move (a completed skill started again, a skill
# completed before it ran, a skipped skill resumed) is refused and nothing is written. Same-state is always allowed. FAILED and STOPPED can be retried (READY / IN_PROGRESS);
# COMPLETED, SKIPPED and CANCELLED are final. STALE is a RUN status (see below), never a skill state.
TRANSITIONS = {
    NOT_STARTED: {READY, IN_PROGRESS, WAITING, SKIPPED, BLOCKED, CANCELLED, STOPPED, FAILED},
    READY: {NOT_STARTED, IN_PROGRESS, WAITING, SKIPPED, BLOCKED, CANCELLED, STOPPED, FAILED},
    IN_PROGRESS: {WAITING, COMPLETED, FAILED, BLOCKED, STOPPED, CANCELLED, SKIPPED},
    WAITING: {IN_PROGRESS, NOT_STARTED, READY, FAILED, SKIPPED, CANCELLED, STOPPED, BLOCKED},   # NOT_STARTED/READY: a question answered before `begin` does not invoke the skill
    BLOCKED: {NOT_STARTED, READY, IN_PROGRESS, SKIPPED, CANCELLED},
    FAILED: {READY, IN_PROGRESS},
    STOPPED: {READY, IN_PROGRESS},
    COMPLETED: set(), SKIPPED: set(), CANCELLED: set(),
}
CONTROL_WORD = re.compile(r"(?i)^\s*(go ahead|skip|finish|cancel|stop)\s*$")          # a control, never an answer
STORY_HOLD = re.compile(r"^(skip(?:ped)?|hold|on hold|put on hold)\b", re.I)       # an answer that sets the stories a question is about aside: Skipped / On hold
INTERACTION_KINDS = ("choice", "approval", "gate", "auth")                              # what a pending question is: an ordinary choice, an approval, a Go Ahead/Skip gate, or an authentication wait

PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
from .approval_rules import (PLACEHOLDER_NAME_WORDS, APPROVE_RX, DECISION_RX, approver_identity, approver_name_problem, approval_decision, prompt_options, resolve_approver)  # noqa: E402,F401 - kept importable from state


WF_TERMINAL = {COMPLETED, PARTIALLY_COMPLETED, BLOCKED, STOPPED, CANCELLED, FAILED}   # a workflow in one of these cannot be changed any more
SKILLS = contract.ORDER   # the canonical order: skills_contract.json is the only definition


DAILY_REPORT = False   # the consolidated daily Markdown report is no longer generated unless a caller switches this on


class StateError(Exception):
    """A refused transition. The message says why; nothing was changed."""


try:                                                              # one configurable stale-run timeout; a skill may override it (`staleAfterSeconds` in skills_contract.json)
    STALE_AFTER_SECONDS = max(1, int(os.environ.get("QA_STALE_SECONDS", "600")))
except ValueError:
    STALE_AFTER_SECONDS = 600
try:                                                              # a question nobody answered for this long PAUSES the run (shown as PAUSED, resumable with the person's choice)
    PAUSE_AFTER_SECONDS = max(1, int(os.environ.get("QA_PAUSE_SECONDS", "180")))
except ValueError:
    PAUSE_AFTER_SECONDS = 180
try:                                                              # a WHOLE run nobody has touched for this long is abandoned-looking: it is shown as STALE and its next step is the person's choice
    RUN_STALE_AFTER_SECONDS = max(1, int(os.environ.get("QA_RUN_STALE_SECONDS", "1800")))
except ValueError:
    RUN_STALE_AFTER_SECONDS = 1800
SCHEMA_VERSION = 2          # run files without `schemaVersion` are schema 1 and load unchanged; a newer schema is refused with a clear message



def _session_user():
    """Who ran the session that recorded an answer: the operating-system user. It is evidence of the session, not proof of who the person is (the same limit as an approval's identity)."""
    import getpass
    try:
        return getpass.getuser()
    except Exception:                                              # noqa: BLE001 - the environment may not know a user
        return ""

def session_id():
    """The Claude Code session making this call ('' when the caller is not a session, for example the pane's own process or a test)."""
    return os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
HOUSEKEEPING = ("run.json", "run.json.prev", "run.json.tmp", "run.json.lock", "QA-Run-Report.xlsx", "QA-Run-Report.xlsx.tmp", "QA-Run-Report.xlsx.error.txt")

RUN_FILE = "run.json"                                       # the legacy per-run folder layout (still readable)
REPORT_FILE = "QA-Run-Report.xlsx"


def is_housekeeping(name):
    """The run's own bookkeeping files (record, workbook, temp/lock files), never a skill deliverable."""
    return name in HOUSEKEEPING or name.startswith(".active-run") or bool(re.match(r"^(run_.+\.json|QA-Run-Report_.+\.(xlsx|csv|md|docx))(\.tmp|\.lock|\.error\.txt|\.prev|\.prev\.tmp)?$", name)) or name.endswith((".tmp", ".lock"))


try:                                                              # how many finished runs keep their record and run report; 0 disables the cleanup
    KEEP_RUNS = max(0, int(os.environ.get("QA_KEEP_RUNS", "5")))
except ValueError:
    KEEP_RUNS = 5
_TERMINAL = ("COMPLETED", "PARTIALLY_COMPLETED", "CANCELLED", "FAILED", "BLOCKED")
RETENTION = os.environ.get("QA_RETENTION", "archive").strip().lower()      # "archive" (default): old finished runs MOVE to outputs/run-archive/ and stay recoverable; "delete": removed (explicit choice only)
ARCHIVE_DIR = "run-archive"


def cleanup_outputs(out, keep=None):
    """Best-effort housekeeping, run when a new run starts. `out` is the outputs folder; its day folders (layout.py) are cleaned with it. Removes leftover
    temp/error/Excel-lock files older than an hour, and the record plus run reports (xlsx/csv/md/docx) of finished runs beyond the newest `keep` are MOVED to
    outputs/run-archive/ (nothing is deleted unless QA_RETENTION=delete is set on purpose).
    Unfinished runs and skill deliverables (JSON responses, Playwright zips) are never touched.
    Any file that cannot be removed (for example one open in Excel) is skipped silently."""
    from . import layout
    keep = KEEP_RUNS if keep is None else keep
    removed = []
    try:
        cutoff = time.time() - 3600
        for folder in layout.run_folders(out):
            for name in os.listdir(folder):
                if name.startswith("~$") or re.search(r"\.(tmp|error\.txt)$", name) and (name.startswith("QA-Run-Report_") or name.startswith("run_")):
                    p = os.path.join(folder, name)
                    try:
                        if name.startswith("~$") or os.path.getmtime(p) < cutoff:
                            os.remove(p); removed.append(name)
                    except OSError as e:
                        diag.debug("state", "cleanup_file_not_removed", file=name, error=str(e))
        if keep <= 0:
            return removed
        runs = []
        for p in layout.run_records(out):
            try:
                with open(p, encoding="utf-8-sig") as f:
                    rec = json.load(f)
                status = rec.get("status") if isinstance(rec, dict) and rec.get("runId") else None     # only a file that is a run record (it carries its runId) can be a finished run: any other JSON is left alone
            except (OSError, ValueError) as e:
                diag.debug("state", "cleanup_skipped_unreadable_record", file=os.path.basename(p), error=str(e))
                continue
            if status in _TERMINAL:
                runs.append((os.path.getmtime(p), p))
        for _, p in sorted(runs, reverse=True)[keep:]:
            stem = os.path.basename(p)[len("run_"):-len(".json")]
            for victim in [p] + [x for x in (p + ".prev",) if os.path.exists(x)] + glob.glob(os.path.join(glob.escape(os.path.dirname(p)), f"QA-Run-Report_{stem}.*")):
                try:
                    if RETENTION == "delete":
                        os.remove(victim)
                    else:
                        dest_dir = os.path.join(out, ARCHIVE_DIR)
                        os.makedirs(dest_dir, exist_ok=True)
                        dest = os.path.join(dest_dir, os.path.basename(victim))
                        base, ext = os.path.splitext(dest)
                        n = 0
                        while os.path.exists(dest):                               # never overwrite an earlier archive entry, even within the same second
                            n += 1
                            dest = f"{base}_{time.time_ns()}{'' if n == 1 else '_' + str(n)}{ext}"
                        os.replace(victim, dest)
                    removed.append(os.path.basename(victim))
                except OSError as e:
                    diag.debug("state", "cleanup_not_archived", file=os.path.basename(victim), error=str(e))
    except OSError as e:
        diag.debug("state", "cleanup_failed", folder=out, error=str(e))
    return removed


def new_run_dir(root, mode, when=None):
    """The run's folder: <root>/outputs/<Mon-YYYY>/<DD-Mon>/ for the day the run starts (layout.py), created if needed. There is no per-run folder: every file
    of the run (skill JSON responses, run_<time>_<id>.json, QA-Run-Report_<time>_<id>.xlsx, the Playwright zip) goes into that day folder with its own timestamped
    name, and stays there even when the run passes midnight. Returns (the day folder, a run id that no run record in outputs/ or any day folder uses)."""
    from . import layout
    out = os.path.join(root, "outputs")
    os.makedirs(out, exist_ok=True)
    cleanup_outputs(out)
    day = layout.day_dir(out, when)
    os.makedirs(day, exist_ok=True)
    taken = {os.path.basename(p)[:-len(".json")].rsplit("_", 1)[-1] for p in layout.run_records(out)}
    while True:
        run_id = uuid.uuid4().hex[:6]
        if run_id not in taken:
            return day, run_id


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _file_info(path):
    """Basic integrity data recorded with a registered or produced file."""
    return {"sha256": sha256_file(path), "bytes": os.path.getsize(path)}


def stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


class Workflow:
    def __init__(self, path):
        self.path = path

    # ---- persistence -------------------------------------------------------------------------------------------
    LOCK_STALE_SECONDS = 30

    def _lock(self):
        """Take the run's lock file (O_EXCL). The lock holds its owner's token. A lock older than LOCK_STALE_SECONDS belongs to a crashed process and is taken over by an
        atomic RENAME (only one waiter can win it); if what was renamed turns out to be fresh (the owner released and another process locked in between) it is put back."""
        lock = self.path + ".lock"
        token = f"{os.getpid()}-{uuid.uuid4().hex}"
        for _ in range(100):
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, token.encode("ascii"))
                finally:
                    os.close(fd)
                self._lock_token = token
                return lock
            except (FileExistsError, PermissionError):           # Windows raises PermissionError, not FileExistsError, while the previous holder's lock file is being deleted: it is locked, try again
                try:
                    if time.time() - os.path.getmtime(lock) > self.LOCK_STALE_SECONDS:   # stale lock from a crashed process
                        grave = f"{lock}.{uuid.uuid4().hex[:8]}.stale"
                        os.rename(lock, grave)                                   # atomic: one waiter wins, the others get FileNotFoundError
                        try:
                            fresh = time.time() - os.path.getmtime(grave) <= self.LOCK_STALE_SECONDS
                            if fresh and not os.path.exists(lock):               # took a live lock by mistake: give it back
                                os.rename(grave, lock)
                            else:
                                os.remove(grave)
                        except OSError as e:
                            diag.debug("state", "stale_lock_grave_not_removed", lock=os.path.basename(lock), error=str(e))
                except OSError as e:
                    diag.debug("state", "lock_probe_failed", lock=os.path.basename(lock), error=str(e))     # the lock vanished between the check and the read: simply try again
                time.sleep(0.05)
        raise StateError("state file is locked by another process")

    LOCK_BEAT_SECONDS = 10             # a live holder refreshes the lock this often, so only the lock of a CRASHED holder ever looks stale (complete() can run dupcheck and lineage for longer than LOCK_STALE_SECONDS)

    def _heartbeat(self, lock):
        """Keep the lock's modification time fresh while this process holds it. Returns the Event that stops the beat (set it before releasing the lock)."""
        stop = threading.Event()

        def beat():
            while not stop.wait(self.LOCK_BEAT_SECONDS):
                try:
                    os.utime(lock, None)
                except OSError:                                   # the lock is gone (released or taken over): nothing left to keep alive
                    return
        threading.Thread(target=beat, name="qa-lock-heartbeat", daemon=True).start()
        return stop

    def _unlock(self, lock):
        """Release the lock only if it is still ours (a lock taken over after it went stale is not removed)."""
        try:
            with open(lock, encoding="ascii", errors="replace") as h:
                mine = h.read() == getattr(self, "_lock_token", None)
            if mine:
                os.remove(lock)
        except OSError as e:
            diag.debug("state", "unlock_failed", lock=os.path.basename(lock), error=str(e))

    def load(self):
        # run.json is read back from disk, so check its shape before trusting it (practical check, not a security boundary)
        if os.path.getsize(self.path) > 20 * 1024 * 1024:
            raise StateError("run file is too large to be a QA run record")
        try:
            with open(self.path, encoding="utf-8-sig") as h:     # utf-8-sig: an editor-added BOM is harmless
                st = json.load(h)
        except (ValueError, UnicodeDecodeError):                 # broken JSON: refuse cleanly, never show a traceback
            raise StateError("run file is not a valid QA run record")
        if not isinstance(st, dict) or not isinstance(st.get("skills"), dict) or not isinstance(st.get("history"), list)                 or not isinstance(st.get("rev", 0), int):
            raise StateError("run file is not a valid QA run record")
        newer = st.get("schemaVersion", 1)
        if not isinstance(newer, int) or newer > SCHEMA_VERSION:
            raise StateError(f"this run file uses a newer schema ({newer}) than this plugin supports ({SCHEMA_VERSION}): update the plugin to open it. Nothing was changed.")
        return self._migrate(st)

    @staticmethod
    def _migrate(st):
        """A run recorded under a skill's earlier ID (see legacyAliases in skills_contract.json) is read under its current ID, so renamed skills never break old runs."""
        alias = contract.ALIASES
        if not any(k in alias for k in st["skills"]) and not any(h.get("skill") in alias for h in st["history"] if isinstance(h, dict)):
            return st
        cur = lambda v: alias.get(v, v) if isinstance(v, str) else v
        st["skills"] = {cur(k): v for k, v in st["skills"].items()}
        for s in st["skills"].values():
            for a in s.get("artifacts", []):
                if isinstance(a, dict):
                    a["skill"] = cur(a.get("skill"))
        for key in ("order", "required"):
            if isinstance(st.get(key), list):
                st[key] = [cur(x) for x in st[key]]
        st["current"] = cur(st.get("current"))
        for coll in ("history", "artifacts", "recommended", "changes"):
            for rec in st.get(coll) or []:
                if isinstance(rec, dict) and "skill" in rec:
                    rec["skill"] = cur(rec["skill"])
        return st

    _repoint = False             # set by `resume`: the person chose this run, so the active-run pointer follows it even if a newer run exists

    def _write(self, st):
        st["rev"] = st.get("rev", 0) + 1
        st["updatedAt"] = now()
        st["view"] = self._view_from(st)      # the wizard displays exactly this; it never recomputes state
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as h:
            json.dump(st, h, indent=2, ensure_ascii=False)
        self._keep_previous()                               # the last good record, so `workflow restore` can really recover a damaged run.json
        os.replace(tmp, self.path)                          # atomic
        # read back: a change is "saved" only if the backend can read it again
        if self.load().get("rev") != st["rev"]:
            raise StateError("state write could not be verified")
        from . import active                                    # viewers follow the run through this pointer (never a copy of its state)
        active.write(self.path, st, force=self._repoint)

    def _keep_previous(self):
        """Copy the current record (when it is still a readable run record) to `<run file>.prev` before it is replaced. The copy is written to a temp name and renamed, so `.prev` is itself
        never half-written. A failure to keep it is reported on stderr and never blocks the write: the new state matters more than its backup."""
        if not os.path.isfile(self.path):
            return
        try:
            self.load()                                       # never overwrite a good backup with a damaged record
            tmp = self.path + ".prev.tmp"
            shutil.copyfile(self.path, tmp)
            os.replace(tmp, self.path + ".prev")
        except (OSError, StateError) as e:
            diag.warn("state", "previous_record_not_kept", file=os.path.basename(self.path) + ".prev", error=str(e))

    @staticmethod
    def _run_idle(st):
        """Seconds since the run record last changed (every transition, heartbeat and answer rewrites it)."""
        try:
            return max(0.0, (datetime.datetime.now() - datetime.datetime.fromisoformat(st.get("updatedAt") or st.get("createdAt"))).total_seconds())
        except (TypeError, ValueError):
            return 0.0

    def _guard_session(self, st):
        """Two sessions must not drive one run at once. A run belongs to the session that created (or resumed) it; another session may change it only after the
        run has been idle for the stale limit, or by taking it over explicitly with `workflow resume`. A caller that is not a session (the pane, a test) is not checked."""
        owner, caller = str(st.get("sessionId") or ""), session_id()
        if owner and caller and owner != caller and st.get("status") not in WF_TERMINAL and self._run_idle(st) < RUN_STALE_AFTER_SECONDS:
            raise StateError(f"this run is being driven by another Claude Code session ({owner[:8]}), active {int(self._run_idle(st))} s ago. "
                             "Take it over with `workflow resume`, or start a new run. Nothing was changed.")

    if_rev = None            # set by the CLI (--if-rev): a change is refused when the run was changed after the caller read it (a stale writer)

    @staticmethod
    def _check_transitions(before_skills, before_status, st):
        """Refuse an invalid lifecycle move BEFORE anything is written: a skill may only move along TRANSITIONS, and a finished run never changes status."""
        for name, s in st["skills"].items():
            old, new = before_skills.get(name), s["state"]
            if old is not None and old != new and new not in TRANSITIONS.get(old, set()):
                raise StateError(f"invalid lifecycle move for {name}: {old} -> {new}. Nothing was changed.")
        if before_status in WF_TERMINAL and st["status"] != before_status:
            raise StateError(f"the run is {before_status} and cannot change to {st['status']}. Nothing was changed.")

    def _mutate(self, fn, takeover=False, allow_stale=False):
        lock = self._lock()
        beat = self._heartbeat(lock)
        try:
            st = self.load()
            if self.if_rev is not None and st.get("rev", 0) != self.if_rev:
                raise StateError(f"the run changed since you read it (it is at revision {st.get('rev', 0)}, you had {self.if_rev}): read it again and retry. Nothing was changed.")
            if st.get("status") == STALE and not (takeover or allow_stale):
                raise StateError(f"this run is STALE (untouched for {int(self._run_idle(st))} s, still open). Resume it with `workflow resume`, or start fresh with `workflow abandon`. Nothing was changed.")
            if not takeover:
                self._guard_session(st)
            before_skills, before_status = {n: s["state"] for n, s in st["skills"].items()}, st.get("status")
            result = fn(st)
            self._check_transitions(before_skills, before_status, st)
            if session_id():
                st["lastSessionId"] = session_id()
            self._write(st)
        finally:
            self._repoint = False
            beat.set()
            self._unlock(lock)
        # The workbook is rebuilt AFTER the lock is released (it can take seconds): other writers are never held up by it. It is built from the latest record on disk.
        try:
            latest = self.load()
        except (OSError, StateError):
            latest = st
        self._refresh_report(latest)
        self._write_summary(latest)
        return result

    def _write_summary(self, st):
        """No separate summary file: everything it used to restate (outcome, phases, outputs, the Requirements Traceability coverage and its pie chart) is in
        the run workbook (Summary and the Requirements Traceability sheet), so no duplicate report is written."""
        return None

    def _refresh_report(self, st):
        """Rebuild the run-owned workbook from the persisted state (events are the source of truth). Never raises: a failure is noted beside the
        workbook and never blocks a workflow transition."""
        rp = (st.get("report") or {}).get("path")
        if rp:
            err = rp + ".error.txt"
            try:
                from . import audit
                audit.write_workbook(dict(st, _file=self.path), rp)       # the CSV / Markdown / Word copies of each skill's output are written when the skill completes (derive_representations)
                if os.path.exists(err):
                    os.remove(err)
            except Exception as e:                                       # noqa: BLE001
                try:
                    with open(err, "w", encoding="utf-8") as h:
                        h.write(f"The workbook could not be refreshed at {now()}: {e}")
                except OSError as e2:
                    diag.warn("state", "report_refresh_failed_and_not_recorded", report=os.path.basename(rp), error=str(e), note_error=str(e2))
                else:
                    diag.warn("state", "report_refresh_failed", report=os.path.basename(rp), error=str(e))
        dp = (st.get("dailyReport") or {}).get("path")
        if dp:                                                           # the ONE consolidated daily report: this run's section is rebuilt from the record
            derr = dp + ".error.txt"
            try:
                from . import daily_report
                daily_report.update(dp, dict(st, _file=self.path))
                if os.path.exists(derr):
                    os.remove(derr)
            except Exception as e:                                       # noqa: BLE001
                try:
                    with open(derr, "w", encoding="utf-8") as h:
                        h.write(f"The daily report could not be updated at {now()}: {e}")
                except OSError as e2:
                    diag.warn("state", "daily_report_failed_and_not_recorded", error=str(e), note_error=str(e2))
                else:
                    diag.warn("state", "daily_report_failed", error=str(e))

    @staticmethod
    def _log(st, event, **data):
        st["history"].append({"seq": len(st["history"]) + 1, "at": now(), "event": event, **data})

    # ---- creation ----------------------------------------------------------------------------------------------
    @classmethod
    def create(cls, folder, skills, inputs=(), required=None, name="qa-workflow", mode="e2e", project=None, report=True, root=None, parent=None):
        """New workflow file `workflow_<timestamp>.json`; never overwrites an existing one.
        inputs: strings or short summary dicts {name, artifactType, status, urlStatus?} (from resolver.summarize): never content."""
        run_dir = run_id = None
        if root:                                                    # the centralized layout; `folder` is only for historical artifacts/ runs
            run_dir, run_id = new_run_dir(root, mode)
            folder = run_dir
        os.makedirs(folder, exist_ok=True)
        skills = [contract.canonical(s) for s in skills]           # legacy IDs are accepted and recorded under their current ID
        unknown = [s for s in skills if s not in SKILLS]
        if unknown:
            raise StateError(f"unknown skill(s): {unknown}")
        if mode not in ("e2e", "individual"):
            raise StateError("mode must be e2e or individual")
        if mode == "individual" and len(skills) != 1:
            raise StateError("an individual run has exactly one skill; it never creates other phase records")
        skills = sorted(set(skills), key=SKILLS.index)              # the canonical order, whatever order was asked for
        if required is None:                                        # contract default: mandatory phases of an E2E run; the one skill of an individual run
            required = skills if mode == "individual" else [s for s in skills if s in contract.MANDATORY]
        required = [contract.canonical(r) for r in required]
        if run_dir:
            suffix = f"{stamp()}_{run_id}"
            path = os.path.join(run_dir, f"run_{suffix}.json")
        else:
            path = os.path.join(folder, f"workflow_{stamp()}.json")
            n = 2
            while os.path.exists(path):
                path = os.path.join(folder, f"workflow_{stamp()}_{n:02d}.json")
                n += 1
            suffix = os.path.basename(path)[len("workflow_"):-len(".json")]
            run_id = f"RUN_{suffix}"
        st = {"version": 1, "schemaVersion": SCHEMA_VERSION, "name": name, "status": NOT_STARTED, "rev": 0, "createdAt": now(), "inputs": _number_inputs([_short_input(i) for i in inputs]), "current": None,
              "skills": {s: {"state": NOT_STARTED, "required": s in required, "executions": 0, "artifacts": [], "answers": {}, "approvals": []} for s in skills},
              "order": list(skills), "prompt": None, "history": [], "artifacts": [],
              "mode": mode, "runId": run_id, "project": dict(project or {}), "inventory": [], "changes": [], "recommended": [], "outcome": None}
        if session_id():
            st["sessionId"] = st["lastSessionId"] = session_id()       # the run's owner: another session cannot drive it while it is active
        if parent:                                                  # a child run (one skill run again from an E2E run): linked, never changing the parent's record
            st["parent"] = dict(parent)
        if report and run_dir:                                      # one consolidated workbook per execution, in its own folder
            st["report"] = {"path": os.path.join(run_dir, f"QA-Run-Report_{suffix}.xlsx")}
            st["outputDir"] = run_dir
        elif report:                                                # historical layout: a fresh name, never an earlier run's file
            rp = os.path.join(folder, f"QA_Plugin_Run_{suffix}.xlsx")
            k = 2
            while os.path.exists(rp):
                rp = os.path.join(folder, f"QA_Plugin_Run_{suffix}_{k:02d}.xlsx")
                k += 1
            st["report"] = {"path": rp}
        path = os.path.abspath(path)
        if st.get("report"):
            st["report"]["path"] = os.path.abspath(st["report"]["path"])
        if st.get("summary"):
            st["summary"]["path"] = os.path.abspath(st["summary"]["path"])
        if run_dir and DAILY_REPORT:                                # off by default: the run report (and, when chosen, its CSV/Markdown/Word copy) is the only report
            try:
                from . import daily_report
                st["dailyReport"] = {"path": daily_report.locate(run_dir, daily_report.label_for(mode, skills))}
            except Exception as e:                                  # noqa: BLE001 - the report never blocks a run, but the reason is recorded
                diag.warn("state", "daily_report_not_located", error=f"{type(e).__name__}: {e}")
        wf = cls(path)
        wf._log(st, "created", skills=list(skills), mode=mode, required=list(required), **({"parent": parent.get("runId")} if parent else {}))
        wf._write(st)
        wf._refresh_report(st)                                      # the workbook exists from run initialization
        return wf

    def link_child(self, child_file, child_run_id, skill):
        """Record, in THIS (parent) run, that one of its skills was run again as a separate individual run. Nothing else changes: no state, outcome or
        artifact of the parent is touched, and a finished parent stays finished."""
        def fn(st):
            rec = {"file": os.path.abspath(child_file), "runId": child_run_id, "skill": contract.canonical(skill), "at": now()}
            st.setdefault("children", []).append(rec)
            self._log(st, "child_run", skill=rec["skill"], child=child_run_id)
            return {"linked": rec}
        return self._mutate(fn)

    def open_child(self, skill):
        """The not-yet-ended child run of `skill`, if any: a double click or a refresh of Run this skill must find it, never create a second one."""
        sk = contract.canonical(skill)
        for rec in reversed(self.load().get("children", [])):
            if rec.get("skill") != sk:
                continue
            try:
                if Workflow(rec["file"]).load().get("status") not in WF_TERMINAL:
                    return rec
            except (OSError, ValueError, StateError) as e:
                diag.debug("state", "active_run_candidate_unreadable", file=str(rec.get("file")), error=str(e))
                continue
        return None

    # ---- transitions -------------------------------------------------------------------------------------------
    def _active(self, st):
        if st["status"] in WF_TERMINAL:
            raise StateError(f"workflow is {st['status']}: start a new workflow (earlier artifacts and history are kept)")

    def begin(self, skill):
        """Start a skill. A skill that is already IN_PROGRESS is a duplicate request and is refused."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] == IN_PROGRESS and not any(h.get("event") == "begin" and h.get("skill") == skill for h in st["history"]):
                # Running because an answered question resumed it (ask -> go_ahead) while `begin` was never recorded: this IS the invocation, so record it
                # (otherwise "skill invoked" would stay empty in the audit trail for a skill that ran). Not a duplicate: no earlier begin exists.
                s["executions"] = max(1, s["executions"])
                s.setdefault("executionId", f"{st.get('runId')}-{skill}-{s['executions']}")
                s["heartbeatAt"] = now()
                st["current"], st["prompt"] = skill, None
                self._log(st, "begin", skill=skill, execution=s["executions"], afterAnswer=True)
                return {"duplicate": False, "execution": s["executions"]}
            if s["state"] == IN_PROGRESS:                           # duplicate phase execution is refused; a stalled one says how to recover
                res = {"duplicate": True, "message": f"{skill} is already running; not started twice"}
                if self._idle(st, skill) >= self._stale_after(skill):
                    res.update(stale=True, message=f"{skill} is marked running but has shown no sign of life for {int(self._idle(st, skill))} s. Run `workflow recover` to inspect its output and stop it, then begin again.")
                return res
            if s["state"] in (COMPLETED, SKIPPED):
                raise StateError(f"{skill} is {s['state']}; re-running needs an explicit new workflow")
            if s["state"] == FAILED and not (s.get("failure") or {}).get("temporary"):      # the same policy as `retry`: a permanent failure is a result, not something begin quietly restarts
                raise StateError(f"{skill} failed for good (not a temporary failure): it is not restarted. Start a new run to try again. Nothing was changed.")
            if st.get("cancelRequested"):
                raise StateError("the workflow is being cancelled: no new phase can start")
            op = st["prompt"] if st["prompt"] and not st["prompt"]["answered"] else None
            if op and (op["skill"] != skill or op.get("kind", "choice") in ("approval", "auth", "choice", "checkpoint")):
                # starting a skill replaces the open prompt: a question that was never answered would be dropped silently, so it is refused until it is answered, skipped or cancelled
                raise StateError(f"a question for {op['skill']} is still open ({op['id']}): answer it, skip or cancel that skill, before starting {skill}. Nothing was changed.")
            unconfirmed = [a for n2, x in st["skills"].items() for a in x["approvals"] if not a.get("confirmed")]
            if unconfirmed:
                raise StateError("an approval is not confirmed yet; nothing downstream may start until the backend has read it back")
            mode = self._mode(st, skill)
            # Two decisions the person must have made before any skill runs (E2E and individual alike): the project is classified, and a skill that has
            # modes (review / refine / generate) has been told which one. Never assumed here; the guide asks both questions, this makes them binding.
            # Project classification is no longer a precondition (it is recorded when known, never asked as a mandatory question). The capability is chosen
            # for THIS skill execution only: a previous skill's choice or a project-wide setting is never carried over.
            run_in = contract.run_inputs(skill, st["inputs"], st["skills"])
            if contract.MODES.get(skill) and not mode:
                if contract.already_produced(skill, run_in):           # the person's input is already this skill's own output: only they can say review, refine or generate
                    raise StateError(f"{skill} cannot start: ask the Mode question first (Review and give feedback / Generate new) and record the answer with `workflow mode --skill {skill} --skill-mode <mode> --answer '<label>'`.")
                if "generate" not in contract.MODES[contract.canonical(skill)]:
                    raise StateError(f"{skill} cannot start: its input is source material only and it has no Generate mode. Ask the Mode question first.")
                # Source material only (MODES.md: never asked): Generate is the only mode that applies. Recorded with its basis, never presented as the person's answer (issue 23).
                name_ = contract.canonical(skill)
                st.setdefault("modes", {})[name_] = {"mode": "generate", "answer": None, "basis": "source material only: the Mode question does not apply", "at": now(), "inputs": self._input_key(st)}
                self._log(st, "mode", skill=name_, mode="generate", answer=None, status="NOT_ASKED", basis="source material only")
                mode = "generate"
            status, detail = contract.prerequisite_status(skill, run_in, mode)   # the same rule for individual and E2E runs
            if status == "BLOCKED":
                raise StateError(f"{skill} is BLOCKED: {detail} Record it with `workflow block`, or provide the missing input.")
            if status in ("NEEDS CLARIFICATION", "NEEDS INPUT") and (mode or contract.already_produced(skill, run_in)):
                raise StateError(f"{skill} cannot start yet ({status}): {detail} Ask the user, then record the answer with `workflow mode`.")
            warnings = self._upstream_check(st, skill)               # refuses an upstream output nobody approved or kept as a draft; warns about drafts and skipped earlier phases
            s["state"], s["executions"] = IN_PROGRESS, s["executions"] + 1
            s["executionId"], s["heartbeatAt"] = f"{st.get('runId')}-{skill}-{s['executions']}", now()   # the execution id: also the key that ties produced files to this execution
            st["current"], st["status"], st["prompt"] = skill, IN_PROGRESS, None
            self._log(st, "begin", skill=skill, execution=s["executions"], **({"warnings": warnings} if warnings else {}))
            return {"duplicate": False, "execution": s["executions"], **({"warnings": warnings} if warnings else {})}
        return self._mutate(fn)

    @staticmethod
    def approval_status(s):
        """What the person decided about a skill's output: 'APPROVED', 'DRAFT' (explicitly kept as a draft: the documented Go ahead as draft path) or None (no decision on record).
        Stored when the skill completes; derived from the decisions for a run recorded before it was stored."""
        if s.get("approvalStatus"):
            return s["approvalStatus"]
        if any(a.get("confirmed") for a in s.get("approvals", [])):
            return "APPROVED"
        if any(d.get("decision") == "Draft" for d in s.get("decisions", [])):
            return "DRAFT"
        return None

    def _upstream_check(self, st, skill):
        """Order and hand-off rules of `begin`. An earlier skill of this run that COMPLETED with an output must have that output approved or explicitly kept as a draft (Go ahead as
        draft), otherwise it is refused; a draft upstream is allowed but WARNED and recorded; an earlier required phase that has not completed is warned about (the pipeline is flexible:
        any skill may start from supplied inputs). Returns the warnings."""
        warnings = []
        mine = st["order"].index(skill) if skill in st["order"] else len(st["order"])
        for n in st["order"][:mine]:
            u = st["skills"][n]
            if u["state"] == COMPLETED and any(a.get("path") for a in u["artifacts"]):
                for a in u["artifacts"]:                              # the hand-off is only as good as the file on disk: it must exist and still be the file that was registered
                    p = a.get("path")
                    if not p:
                        continue
                    if not os.path.isfile(p):
                        raise StateError(f"{skill} cannot start: the output of {n} is missing ({p}). Restore the file, or run {n} again. Nothing was changed.")
                    if a.get("sha256") and sha256_file(p) != a["sha256"]:
                        raise StateError(f"{skill} cannot start: the output of {n} ({p}) changed after it was registered (its SHA-256 no longer matches), so the recorded approval does not cover this content. "
                                         f"Run {n} again, or approve the edited file. Nothing was changed.")
                status = self.approval_status(u)
                if status is None:
                    raise StateError(f"{skill} cannot start: the output of {n} has no recorded approval or draft decision. Put it to the user first (workflow ask --approval ... --artifact <file>). Nothing was changed.")
                if status == "DRAFT":
                    warnings.append(f"the output of {n} is an unapproved DRAFT (the person chose Go ahead as draft); {skill} builds on it")
            elif u["required"] and u["state"] in (NOT_STARTED, READY, FAILED, STOPPED, BLOCKED):
                warnings.append(f"earlier required phase {n} is {u['state']}: {skill} starts without it")
        return warnings

    @staticmethod
    def question_identity(st, skill, text, context=None):
        """A stable identity for a question, so the same question is not asked twice in one run. It is built from WHAT it is about, not how it is worded:
        the phase, the project, the source identity/version of every live input (source key + content hash / remote version / modified time: a changed
        source is a new identity) and the context given (the requirement and its source/sheet/row reference). Only when no context is given does the
        normalized wording stand in for it."""
        sources = sorted([str(i.get("sourceKey") or i.get("name") or ""), str(i.get("sha256") or i.get("remoteVersion") or i.get("modifiedAt") or "")] for i in contract.live_inputs(st["inputs"]))
        what = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (context or text or "").lower())).strip()
        blob = json.dumps({"skill": skill, "project": (st.get("project") or {}).get("name", ""), "sources": sources, "about": what}, sort_keys=True)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]

    @staticmethod
    def _kind_of(kind, options, approval):
        """What a question IS, fixed when it is asked: an approval; a Go Ahead/Skip gate (every option is a control); an authentication wait; otherwise an ordinary choice."""
        if kind in INTERACTION_KINDS:
            return kind
        if approval:
            return "approval"
        return "gate" if options and all(CONTROL_WORD.match(str(o)) for o in options) else "choice"

    def ask(self, skill, text, options=(), approval=None, warnings=(), artifact=None, context=None, kind=None, about=()):
        """Show a prompt to the user: the skill is WAITING_FOR_USER (NOT completed). approval: description of what is approved.
        Within ONE run, a question whose identity (see question_identity) was already answered returns that answer (`reused`) and raises no prompt; one that is
        still open is returned as it is (`open`), not raised again. An approval is never reused: every approval is asked and recorded afresh."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] in TERMINAL:
                raise StateError(f"{skill} is {s['state']}; it cannot ask")
            ident = self.question_identity(st, skill, text, context)
            if not approval:
                earlier = [h for h in st["history"] if h.get("event") == "ask" and h.get("identity") == ident and not h.get("approval")]
                if earlier:
                    prev = earlier[-1]["prompt"]
                    open_p = st["prompt"]
                    if open_p and open_p["id"] == prev and not open_p["answered"]:
                        return {"promptId": prev, "open": True, "reused": False}               # still unanswered: it stays visible, it is not raised again
                    given = next((h for h in st["history"] if h.get("event") == "go_ahead" and h.get("prompt") == prev), None)
                    ans = None if given is None else given.get("answer")
                    # A control, a pause or a "keep it open" is not a decision on the question: when the person resumes, the question is asked again (17 Dec 2026: a resumed
                    # "Open items" question returned the earlier "Pause the flow" instead of asking).
                    if ans is not None and not re.match(r"(?i)^(go ahead|skip|finish|cancel|stop|pause|keep (?:it |all |them )?open)\b", str(ans).strip()):
                        self._log(st, "ask_reused", skill=skill, prompt=prev, identity=ident, context=context or "", answer=ans, text=text)
                        return {"promptId": prev, "reused": True, "answer": ans}
            pid = f"P{len(st['history']) + 1}"
            bound = None
            if approval and artifact:                               # the approval is about THIS version of THIS file
                if not os.path.isfile(artifact):
                    raise StateError(f"the artifact to approve does not exist: {os.path.basename(artifact)}")
                bound = {"path": os.path.abspath(artifact), "sha256": sha256_file(artifact), "version": datetime.datetime.fromtimestamp(os.path.getmtime(artifact)).isoformat(timespec="seconds")}
            all_warnings = list(warnings)
            if approval and bound:                                  # say BEFORE the person tries: a file with unresolved gaps can be kept as a draft or sent back, but not approved
                from . import artifact_check as _ac0
                blockers = _ac0.approval_blockers(bound["path"], resolved=self._story_resolutions(st))
                if blockers:
                    all_warnings.append("Approve is not available for this file yet: " + "; ".join(blockers) + ". You can keep it as a draft or ask for changes.")
                all_warnings += _ac0.approval_warnings(bound["path"])
                all_warnings += self._source_warnings(st, skill, bound["path"])
            # A question's own id: the run, the skill's execution and the prompt number. An answer is bound to it, so one given to an older or another run's question is refused.
            qid = f"{st.get('runId')}:{s.get('executionId') or skill}:{pid}"
            ikind = self._kind_of(kind, options, approval)
            if ikind == "auth":
                raise StateError("an authentication wait is raised with `workflow auth-required`, not asked as a question")
            replaced = st["prompt"]
            if replaced and not replaced.get("answered") and replaced.get("id") != pid:     # only one question is open at a time: say which one this replaces, so a late answer is explained
                self._log(st, "ask_superseded", prompt=replaced.get("id"), questionId=replaced.get("questionId"), skill=replaced.get("skill"), by=pid)
            st["prompt"] = {"id": pid, "questionId": qid, "kind": ikind, "sessionId": session_id(), "askedAt": now(), "skill": skill, "text": text, "options": list(options), "approval": approval,
                            "warnings": all_warnings, "answered": False, "artifact": bound}
            if about:
                st["prompt"]["about"] = [str(x) for x in about if str(x).strip()]
            if s["state"] in PRESTART:
                s["beforeAsk"] = {"skill": s["state"], "run": st["status"]}       # a skill that has not begun goes back to this when the question is answered
            s["state"], st["current"], st["status"] = WAITING, skill, WAITING
            self._log(st, "ask", skill=skill, prompt=pid, questionId=qid, kind=ikind, approval=bool(approval), text=text, options=list(options), approvalFor=approval, warnings=all_warnings, identity=ident, context=context or "", **({"artifact": bound} if bound else {}))
            return {"promptId": pid, "questionId": qid}
        return self._mutate(fn)

    @staticmethod
    def _after_answer(st, s):
        """The person answered. A skill that was already running resumes; one that had NOT begun (its question came before `begin`) goes back to where it was:
        answering a question never invokes a skill, so it is not shown as running and its inputs stay changeable until `begin`."""
        back = s.pop("beforeAsk", None)
        skill = next((n for n, x in st["skills"].items() if x is s), None)
        begun = any(h.get("event") == "begin" and h.get("skill") == skill for h in st["history"])
        if back and not begun and s["state"] == WAITING:
            s["state"], st["status"] = back["skill"], back["run"] if back["run"] not in (WAITING,) else NOT_STARTED
        else:
            s["state"], st["status"] = IN_PROGRESS, IN_PROGRESS

    def go_ahead(self, prompt_id, answer=None, approver=None, role=None, comment=None, decision=None, question_id=None, via=None):
        """Continue the current action. If the prompt is an approval, an explicit Approve is required (no name is asked for: the session user is recorded) and the approval is
        written, read back and only then reported `confirmed`. Opening a prompt is not approval; neither is silence.
        question_id (optional): the question's own id; an answer meant for another question, run or execution is refused.
        via (optional): the channel the answer came through, 'pane' (the Approve button), 'prompt' (the person's own answer to the question dialog, recorded by the plugin's PostToolUse hook, never by a shell command) or 'cli'; recorded with the approval. The backend cannot authenticate it (see ORCHESTRATION-REFERENCE.md:
        a command line is a command line), so it is evidence for the audit trail, never proof. An Approve that does not declare via='pane' is REFUSED by default; QA_ALLOW_NON_PANE_APPROVAL=1 turns that off
        A rejection, change request or draft decision is accepted from any channel (it approves nothing).
        """
        channel = (via or "cli").strip().lower()
        if channel not in ("pane", "cli", "prompt"):
            raise StateError("via must be 'pane', 'prompt' or 'cli'")
        def fn(st):
            self._active(st)
            p = st["prompt"]
            if not p or p["id"] != prompt_id:
                gone = next((h for h in st["history"] if h.get("event") == "ask_superseded" and h.get("prompt") == prompt_id), None)
                if gone:
                    raise StateError(f"stale or unknown prompt: {prompt_id} was replaced by {gone.get('by')} (only one question is open at a time). Answer {gone.get('by')} instead. Nothing was submitted.")
                raise StateError("stale or unknown prompt: nothing was submitted")
            if question_id and p.get("questionId") and p["questionId"] != question_id:
                raise StateError(f"this answer belongs to a different question ({question_id}); the open one is {p['questionId']}. Nothing was submitted.")
            if p["answered"]:
                for x in st["skills"][p["skill"]]["approvals"]:         # a repeated go repairs an approval that was written but never confirmed (crash window): the record exists, so it is read back and confirmed
                    if x.get("prompt") == prompt_id and not x.get("confirmed"):
                        x["confirmed"] = True
                        self._log(st, "approval_confirmed", prompt=prompt_id, sha256=(x.get("artifact") or {}).get("sha256"), repaired=True)
                return {"duplicate": True, "message": "this prompt was already answered; not applied twice"}
            # The response must match what was asked. Another session's question is refused (a taken-over run re-binds its pending question); an authentication wait is never
            # answered, it is verified (`auth-resume`); and a control word is never an answer to a question that did not offer it.
            if p.get("sessionId") and session_id() and p["sessionId"] != session_id():
                raise StateError("this question belongs to another Claude Code session: take the run over with `workflow resume` first. Nothing was submitted.")
            if p.get("kind") == "auth":
                raise StateError("an authentication wait is not answered: sign in in the browser tab, then `workflow auth-resume` verifies access. Nothing was submitted.")
            if p.get("kind") == "checkpoint":
                choice = str(answer or "").strip().lower()
                if choice not in ("resume", "skip"):
                    raise StateError("the Chrome checkpoint is answered Resume or Skip (Stop is the Cancel control). Nothing was submitted.")
                cp = st["chromeCheckpoint"]
                cp.update(state="USER_CONFIRMED" if choice == "resume" else "SKIPPED", decidedAt=now(), decidedBy=_session_user(), verified=False)
                p["answered"] = True
                s = st["skills"][p["skill"]]
                s["answers"][prompt_id] = choice
                self._after_answer(st, s)
                self._log(st, "go_ahead", skill=p["skill"], prompt=prompt_id, approval=False, answer=choice, checkpoint=cp["state"], by=_session_user())
                return {"duplicate": False, "approval": None, "checkpoint": cp["state"], "verified": False}
            if answer is not None and CONTROL_WORD.match(str(answer)) and str(answer).strip().lower() not in [str(o).strip().lower() for o in p["options"]]:
                raise StateError(f"'{str(answer).strip()}' is a control, not an answer to this question (its options are: {', '.join(map(str, p['options'])) or 'none'}). Skip, Finish and Cancel act on the workflow. Nothing was submitted.")
            s = st["skills"][p["skill"]]
            record = None
            if p["approval"]:
                given = (approver or "").strip()
                logged = approval_decision(answer, decision, given)
                name = resolve_approver(given)                      # nobody types a name: the session user is recorded unless one was given on purpose
                override = ""                                       # set only when the person turned pane-only approval off on purpose; recorded with the approval and in the history
                if logged == "Approved" and channel not in ("pane", "prompt"):
                    if os.environ.get("QA_ALLOW_NON_PANE_APPROVAL", "").strip().lower() in ("1", "true", "yes"):
                        override = "QA_ALLOW_NON_PANE_APPROVAL"
                    else:
                        raise StateError("an approval is accepted only from the Approve button of the QA pane or from the person's own choice in the AskUserQuestion dialog (the default). A shell command or a typed answer cannot approve. Nothing was approved; the question is still open. "
                                         f"Ask the person with AskUserQuestion using exactly this question and options (text: {p.get('text')!r}; options: {prompt_options(p)!r}), then run `workflow next`. "
                                         "To allow another channel on purpose (a headless or test run) set QA_ALLOW_NON_PANE_APPROVAL=1: the override is recorded with the approval.")
                if logged == "Approved" and p.get("artifact"):     # an approval may never contradict the file: a file with unresolved gaps can be kept as draft or sent back, not approved
                    from . import artifact_check
                    blockers = artifact_check.approval_blockers(p["artifact"]["path"], resolved=self._story_resolutions(st))
                    from . import fidelity                          # an output may not state what its inputs do not (every skill)
                    blockers += fidelity.blockers(fidelity.run(p["skill"], [p["artifact"]["path"]], self._fidelity_sources(st, p["skill"], p["artifact"]["path"])))
                    if blockers:
                        raise StateError("this output cannot be approved yet: " + "; ".join(blockers) + (". Correct it in a new file" if artifact_check.stem_of(p["artifact"]["path"]) != "user-stories" else
                                         ". Answer the open story questions (Answer now, Skip or Hold: a skipped or held story no longer blocks the approval) or correct it in a new file") + ", "
                                         "or answer Changes requested or Keep as draft. Nothing was approved.")
                if logged != "Approved":                            # a rejection, a change request or a draft is NEVER an approval: it goes to `decisions`, not `approvals`
                    drec = {"prompt": prompt_id, "what": p["approval"], "decision": logged, "decidedBy": name, "decidedOn": now(), "seq": len(st["history"]) + 1, "channel": channel}
                    drec["approver"] = approver_identity(given)
                    if role:
                        drec["role"] = str(role)[:120]
                    if comment:
                        drec["comment"] = str(comment)[:1000]
                    if p.get("artifact"):
                        drec["artifact"] = p["artifact"]
                    s.setdefault("decisions", []).append(drec)
                    s["answers"][prompt_id] = answer if answer is not None else logged
                    p["answered"] = True
                    self._after_answer(st, s)
                    s["heartbeatAt"] = now()
                    self._log(st, "go_ahead", skill=p["skill"], prompt=prompt_id, approval=False, decision=logged, approver=name or None, answer=answer, by=_session_user())
                    return {"duplicate": False, "approval": None, "decision": drec}
                # ONE write: the record is created already `confirmed`, and `_mutate` reads the file back (rev check) before it returns; a failed read-back raises, so a confirmed approval always
                # exists on disk. There is no second write that a crash could leave undone.
                record = {"prompt": prompt_id, "what": p["approval"], "approvedBy": name, "approvedOn": now(), "seq": len(st["history"]) + 1, "channel": channel, "confirmed": True, "decision": "Approved", "approver": approver_identity(given)}
                if override:
                    record["channelOverride"] = override             # audit trail: this approval did not come from the pane because pane-only approval was switched off on purpose
                if role:
                    record["role"] = str(role)[:120]                 # only what the approver stated: never inferred
                if comment:
                    record["comment"] = str(comment)[:1000]
                if p.get("artifact"):                               # recheck immediately before persisting: a changed file is never approved
                    art = p["artifact"]
                    if not os.path.isfile(art["path"]) or sha256_file(art["path"]) != art["sha256"]:
                        raise StateError("the artifact changed after the approval was requested; review it and approve again. Nothing was approved.")
                    record["artifact"] = art
                    held = artifact_check.story_statuses(art["path"], self._story_resolutions(st))
                    if held:
                        record["storyStatuses"] = held                # approved WITH these stories skipped or on hold: the person's own answers, kept with the approval
                    unc = artifact_check.unconfirmed_roles(art["path"])
                    ub = artifact_check.unconfirmed_benefits(art["path"])
                    if unc or ub:                                     # the warning was shown with the Approve prompt; pressing Approve accepts these as assumptions and never confirms them
                        record["acceptedAssumptions"] = {**({"unconfirmedRoles": unc} if unc else {}), **({"unconfirmedBenefits": ub} if ub else {}),
                                                         "note": "approved with these roles and benefits unconfirmed; the approval did not confirm them"}
                s["approvals"].append(record)
            if answer is not None:
                s["answers"][prompt_id] = answer
                held = STORY_HOLD.match(str(answer).strip()) if not p["approval"] else None
                if held:
                    ids = self._question_stories(st, p)
                    status = "Skipped" if held.group(1).lower().startswith("skip") else "On hold"
                    for sid in ids:
                        st.setdefault("storyResolutions", {})[sid] = {"status": status, "prompt": prompt_id, "skill": p["skill"], "at": now(), "by": _session_user()}
                    if ids:
                        self._log(st, "story_status", skill=p["skill"], prompt=prompt_id, status=status, stories=ids)
            p["answered"] = True
            self._after_answer(st, s)
            s["heartbeatAt"] = now()                                 # the person answered: the skill resumes, its stale clock restarts
            self._log(st, "go_ahead", skill=p["skill"], prompt=prompt_id, approval=bool(record), approver=(record or {}).get("approvedBy"), answer=answer, by=_session_user(), **({"channel": channel} if record else {}), **({"channelOverride": record["channelOverride"]} if record and record.get("channelOverride") else {}))
            if record:
                self._log(st, "approval_confirmed", prompt=prompt_id, sha256=(record.get("artifact") or {}).get("sha256"))
            return {"duplicate": False, "approval": record}
        return self._mutate(fn)

    def skip(self, skill=None):
        """Skip the current skill. Completed work and artifacts stay; the skill is SKIPPED, never COMPLETED. Skipping a REQUIRED phase is the person's explicit choice and is allowed, but it
        is recorded as such (`required` on the event and in the answer) and the workflow can then only end PARTIALLY_COMPLETED (see `outcome_of`)."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            name = skill or st["current"] or self._next_pending(st)
            s = self._skill(st, name)
            if s["state"] in TERMINAL:
                raise StateError(f"{name} is already {s['state']}")
            s["state"], st["prompt"], st["status"] = SKIPPED, None, IN_PROGRESS
            st["current"] = None
            req = bool(s.get("required"))
            self._log(st, "skip", skill=name, required=req)
            return {"skipped": name, "required": req, **({"outcomeWillBe": PARTIALLY_COMPLETED, "note": f"{name} is a required phase: the workflow can now only end partially completed"} if req else {})}
        return self._mutate(fn)

    def cancel(self, stopped=False):
        """Cancel the ACTIVE workflow in two honest steps. 1) Request: no new phase can start (`begin` is refused) and the request is recorded. 2) Confirmation:
        when no skill is executing (or the caller says the running operation really was interrupted: `stopped=True`) the workflow ends as CANCELLED. A skill that is
        executing cannot be interrupted from here, so while it runs the state stays as it is and says cancellation was requested; when that skill records its result
        the workflow is cancelled. Completed work, artifacts, answers and the whole history are kept."""
        def fn(st):
            self._active(st)
            running = [n for n, x in st["skills"].items() if x["state"] == IN_PROGRESS]
            already = bool(st.get("cancelRequested"))
            if not already:
                st["cancelRequested"] = {"at": now()}
                self._log(st, "cancel_requested", running=running)
            # A skill that has recorded nothing for STALE_AFTER_SECONDS (its session ended or stalled before it called complete/fail) is not executing:
            # a repeated cancel confirms instead of staying "requested" forever.
            halted = stopped
            if running and not halted and already and all(self._idle(st, n) >= self._stale_after(n) for n in running):
                halted = True
                self._log(st, "stale_run", running=running, idleSeconds=int(min(self._idle(st, n) for n in running)))
            if running and not halted:
                return {"requested": True, "confirmed": False, "status": st["status"], "running": running}
            if (st.get("chromeCheckpoint") or {}).get("state") == "WAITING":
                st["chromeCheckpoint"].update(state="CANCELLED", decidedAt=now())
            self._finalize_cancel(st)
            return {"requested": True, "confirmed": True, "status": CANCELLED, "preserved": len(st["artifacts"]), "outcome": st["outcome"]}
        res = self._mutate(fn)
        if res.get("confirmed"):
            res = self._derive_after(res)                            # completed skills keep their copies; a missing one is tried again (idempotent)
        return res

    # ---- stale-run detection -----------------------------------------------------------------------------------
    @staticmethod
    def _stale_after(name):
        """The stale timeout of one skill: its own `staleAfterSeconds` in skills_contract.json, otherwise the single configurable default."""
        v = (contract.BY_ID.get(name) or {}).get("staleAfterSeconds")
        return int(v) if v else STALE_AFTER_SECONDS

    @staticmethod
    def _idle(st, name):
        """Seconds since the skill's last sign of life: its heartbeat (set by begin, activity, heartbeat and a person's answer); for a run file written before
        heartbeats existed, the last event recorded for it. Never negative."""
        at = (st["skills"].get(name) or {}).get("heartbeatAt")
        if not at:
            events = [h for h in st["history"] if h.get("event") != "cancel_requested" and h.get("at") and h.get("skill") in (name, None)]
            at = events[-1]["at"] if events else st.get("createdAt")
        try:
            return max(0.0, (datetime.datetime.now() - datetime.datetime.fromisoformat(at)).total_seconds())
        except (TypeError, ValueError):
            return 0.0

    def _health(self, st):
        """{skill: ACTIVE | STALE | WAITING} for skills that are running or waiting. Derived on demand: reading health never changes the run."""
        out = {}
        for n, s in st["skills"].items():
            if s["state"] == WAITING:
                out[n] = "WAITING"                                   # waiting for a person is not a stall
            elif s["state"] == IN_PROGRESS:
                out[n] = "STALE" if self._idle(st, n) >= self._stale_after(n) else "ACTIVE"
        return out

    def heartbeat(self, skill):
        """A sign of life from a running skill (activity events and engine calls do this too)."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] != IN_PROGRESS:
                raise StateError(f"{skill} is {s['state']}, not IN_PROGRESS: nothing to keep alive")
            s["heartbeatAt"] = now()
            return {"heartbeatAt": s["heartbeatAt"], "staleAfterSeconds": self._stale_after(skill)}
        return self._mutate(fn)

    # ---- run identity, staleness, resume and abandon -----------------------------------------------------------
    def _status_of(self, st):
        """What a run is right now, from its record. STALE is a real, stored RUN status (written by `reconcile`), so every reader sees the same state; a run that has not been
        reconciled yet but has passed the limit is reported stale too. `staleReason` tells an abandoned run (`no_activity`) from one that is simply waiting for a person
        (`waiting_for_user`): neither is ended or answered on its own."""
        active = st["status"] not in WF_TERMINAL
        idle = int(self._run_idle(st))
        p = st["prompt"] if st["prompt"] and not st["prompt"]["answered"] else None
        stored = st["status"] == STALE
        stale = active and (stored or idle >= RUN_STALE_AFTER_SECONDS)
        owner, caller = str(st.get("sessionId") or ""), session_id()
        asked = None
        if p and p.get("askedAt"):
            try:
                asked = int((datetime.datetime.now() - datetime.datetime.fromisoformat(p["askedAt"])).total_seconds())
            except (TypeError, ValueError):
                asked = None
        last_stale = next((h for h in reversed(st["history"]) if h.get("event") == "stale"), None)
        waited = asked
        if p and p.get("resumedAt"):                                   # a Resume restarts the wait: the question is not paused again at once
            try:
                waited = int((datetime.datetime.now() - datetime.datetime.fromisoformat(p["resumedAt"])).total_seconds())
            except (TypeError, ValueError):
                pass
        paused = bool(active and not stale and p and waited is not None and waited >= PAUSE_AFTER_SECONDS)
        return {"paused": paused, "pauseAfterSeconds": PAUSE_AFTER_SECONDS,
                "pausedPrompt": ({"id": p["id"], "questionId": p.get("questionId"), "text": p.get("text"), "options": list(p.get("options") or []), "approval": bool(p.get("approval")), "skill": p.get("skill"), "waitedSeconds": waited} if paused else None),
                "runId": st.get("runId"), "file": self.path, "status": st["status"], "lifecycle": STALE if stale else st["status"], "active": active, "stale": stale,
                "staleReason": (((last_stale or {}).get("reason") if stored else None) or ("waiting_for_user" if p else "no_activity")) if stale else None,
                "idleSeconds": idle, "staleAfterSeconds": RUN_STALE_AFTER_SECONDS, "ownerSession": owner[:8], "ownedByAnotherSession": bool(owner and caller and owner != caller),
                "currentSkill": st.get("current") or self._next_pending(st),
                "pendingQuestion": ({"id": p["id"], "questionId": p.get("questionId"), "kind": p.get("kind", "choice"), "askedAt": p.get("askedAt"), "pendingSeconds": asked} if p else None),
                "rev": st.get("rev", 0), "createdAt": st.get("createdAt"), "updatedAt": st.get("updatedAt")}

    def run_status(self):
        """Read-only: the run's status as of now (nothing is written)."""
        return self._status_of(self.load())

    def reconcile(self):
        """Record STALE for a run that is still open but untouched past the inactivity limit (the same call the wizard makes at start-up). It changes ONLY the run's status: its
        skills, its pending question and every answer stay exactly as they were (a question that has waited is not answered, discarded or ended), and `resume` puts the run back.
        Idempotent: reconciling a run that is already STALE, finished, or recent changes nothing."""
        def fn(st):
            if st["status"] in WF_TERMINAL or st["status"] == STALE:
                return self._status_of(st)
            idle = int(self._run_idle(st))
            if idle >= RUN_STALE_AFTER_SECONDS:
                waiting = bool(st["prompt"] and not st["prompt"]["answered"])
                st["staleFrom"], st["staleSince"] = st["status"], now()
                st["status"] = STALE
                self._log(st, "stale", idleSeconds=idle, reason="waiting_for_user" if waiting else "no_activity", staleFrom=st["staleFrom"])
            return self._status_of(st)
        return self._mutate(fn, takeover=True)

    def resume(self):
        """Take an open (or stale) run over: the person chose Resume Previous Run. The run goes back to the status it had, becomes this session's run, and a pending question
        stays pending and is re-bound to this session; nothing else changes."""
        def fn(st):
            self._active(st)
            before, idle = str(st.get("sessionId") or ""), int(self._run_idle(st))
            was_stale = st["status"] == STALE
            if was_stale:
                p = st["prompt"] if st["prompt"] and not st["prompt"]["answered"] else None
                back = st.pop("staleFrom", None)
                st["status"] = back if back and back not in (STALE,) and back not in WF_TERMINAL else (WAITING if p else IN_PROGRESS)
                st.pop("staleSince", None)
            if session_id():
                st["sessionId"] = session_id()
            p = st["prompt"] if st["prompt"] and not st["prompt"]["answered"] else None
            if p and session_id():
                p["sessionId"] = session_id()                          # the same question, now this session's: an answer is accepted from the new owner only
            self._repoint = True
            self._log(st, "resume", previousSession=before[:8], idleSeconds=idle, currentSkill=st.get("current"), wasStale=was_stale)
            return {"resumed": True, "runId": st.get("runId"), "status": st["status"], "currentSkill": st.get("current"), "idleSeconds": idle, "wasStale": was_stale,
                    "pendingPrompt": (p["id"] if p else None), "pendingQuestionId": (p.get("questionId") if p else None)}
        return self._mutate(fn, takeover=True)

    def abandon(self, reason=None):
        """End an open run the person no longer wants (Start Fresh). It is cancelled with its whole history, answers, approvals and artifacts kept: nothing is deleted."""
        def fn(st):
            self._active(st)
            self._log(st, "abandon", reason=str(reason or "abandoned by the user")[:300], idleSeconds=int(self._run_idle(st)))
            st["cancelRequested"] = st.get("cancelRequested") or {"at": now()}
            self._finalize_cancel(st)
            return {"abandoned": True, "runId": st.get("runId"), "status": CANCELLED, "preserved": len(st["artifacts"])}
        return self._mutate(fn, takeover=True)

    # ---- authentication wait ------------------------------------------------------------------------------------
    AUTH_TEXT = ("Authentication is required to access this application. Please sign in using the open Claude in Chrome browser tab. "
                 "Once signed in, select Resume so I can verify access and continue.")

    def auth_required(self, skill, url, reason=None):
        """A login page, an expired session or an authentication wall stopped a skill that needs the application. The skill's execution is WAITING_FOR_USER with its run and
        execution identities kept; the person signs in in the browser tab (never in chat); nothing is read from the protected page until `auth_resume` has verified access.
        Idempotent: asking again for the same skill and application returns the same open wait."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] in TERMINAL:
                raise StateError(f"{skill} is {s['state']}; it cannot wait for a sign-in")
            host = urlsplit(str(url or "")).netloc.lower()
            if not host:
                raise StateError("a link (with its host) is needed to wait for a sign-in")
            p = st["prompt"]
            if p and not p["answered"] and p.get("kind") == "auth" and p["skill"] == skill and (p.get("auth") or {}).get("host") == host:
                return {"promptId": p["id"], "questionId": p.get("questionId"), "open": True}
            pid = f"P{len(st['history']) + 1}"
            qid = f"{st.get('runId')}:{s.get('executionId') or skill}:{pid}"
            st["prompt"] = {"id": pid, "questionId": qid, "kind": "auth", "sessionId": session_id(), "askedAt": now(), "skill": skill, "text": self.AUTH_TEXT, "options": ["Resume"],
                            "approval": None, "warnings": [], "answered": False, "artifact": None, "auth": {"url": str(url), "host": host, "reason": str(reason or "")[:200]}}
            s["state"], st["current"], st["status"] = WAITING, skill, WAITING
            self._log(st, "auth_required", skill=skill, prompt=pid, questionId=qid, kind="auth", host=host, text=self.AUTH_TEXT, options=["Resume"], approval=False, reason=str(reason or "")[:200])
            return {"promptId": pid, "questionId": qid, "open": False}
        return self._mutate(fn)

    CHROME_TEXT = ("Open Chrome with Claude in Chrome connected, or connect it now. Once you have completed the connection, select Resume. "
                   "You may also Skip this step or Stop the run.")

    @staticmethod
    def browser_reasons(inputs):
        """Why the run needs the browser: one line per input that can only be read in the person's Chrome tab (a link that was not downloaded, a page behind a sign-in).
        Empty when every input is a file or a page that was already read: then no Chrome checkpoint is raised."""
        out = []
        for i in inputs or []:
            if not isinstance(i, dict) or i.get("removed"):
                continue
            status, fmt = str(i.get("status") or ""), str(i.get("format") or "")
            if status in ("BROWSER_REQUIRED", "AUTH_REQUIRED") or (fmt == "url" and i.get("retrieval") != "COMPLETE"):
                kind = str(i.get("urlType") or i.get("sourceType") or "link")
                signin = status == "AUTH_REQUIRED" or any("sign-in" in str(x) for x in i.get("limitations") or [])
                out.append(f"{i.get('name') or i.get('location')}: a {kind} page that is read in your Chrome tab" + (" (it probably needs you to be signed in)" if signin else ""))
        return out

    def chrome_checkpoint(self):
        """The Chrome checkpoint of a full E2E run, part of input retrieval: raised once, before any skill starts, and ONLY when an input can only be read in the browser
        (`browser_reasons`); otherwise it is recorded as NOT_NEEDED and nothing is asked. The run is WAITING_FOR_USER until the person decides:
        Resume (they say they connected or opened Claude in Chrome: recorded as their confirmation, never as a verified connection), Skip (document-only processing continues; a later task that
        really needs the browser asks at that point) or Stop (the Cancel control: the run is CANCELLED and no skill starts). Idempotent: asking again returns the same checkpoint, a decided one is not reopened."""
        def fn(st):
            self._active(st)
            if st.get("mode") != "e2e":
                raise StateError("the Chrome checkpoint belongs to a full E2E run; an individual skill run does not have one")
            cp = st.get("chromeCheckpoint")
            if cp:
                return {"state": cp["state"], "promptId": cp.get("prompt"), "existing": True}
            reasons = self.browser_reasons(st.get("inputs"))
            if not reasons:
                st["chromeCheckpoint"] = {"state": "NOT_NEEDED", "reasons": [], "verified": False, "decidedAt": now()}
                self._log(st, "chrome_checkpoint_not_needed", reason="no input needs the browser")
                return {"state": "NOT_NEEDED", "promptId": None, "existing": False}
            first = next((n for n in st["order"] if st["skills"][n]["state"] in PRESTART), None)
            if first is None:
                raise StateError("every phase has started: the Chrome checkpoint comes before the first one")
            if any(h.get("event") == "begin" for h in st["history"]):
                raise StateError("a phase has already started: the Chrome checkpoint comes before the first one")
            s = st["skills"][first]
            pid = f"P{len(st['history']) + 1}"
            qid = f"{st.get('runId')}:{s.get('executionId') or first}:{pid}"
            replaced = st["prompt"]
            if replaced and not replaced.get("answered"):
                raise StateError(f"a question is still open ({replaced.get('id')}): answer it before the Chrome checkpoint. Nothing was changed.")
            st["prompt"] = {"id": pid, "questionId": qid, "kind": "checkpoint", "stage": "inputs", "details": reasons, "sessionId": session_id(), "askedAt": now(), "skill": first,
                            "text": self.CHROME_TEXT, "options": ["Resume", "Skip"], "approval": None, "warnings": [], "answered": False, "artifact": None}
            s["beforeAsk"] = {"skill": s["state"], "run": st["status"]}
            s["state"], st["current"], st["status"] = WAITING, first, WAITING
            st["chromeCheckpoint"] = {"state": "WAITING", "prompt": pid, "askedAt": now(), "verified": False, "reasons": reasons}
            self._log(st, "chrome_checkpoint", skill=first, prompt=pid, questionId=qid, kind="checkpoint", text=self.CHROME_TEXT, options=["Resume", "Skip"], approval=False, reasons=reasons)
            return {"state": "WAITING", "promptId": pid, "questionId": qid, "existing": False}
        return self._mutate(fn)

    @staticmethod
    def _access_problem(prompt, evidence_path):
        """Why the evidence does NOT prove access to the protected page ('' when it does). The evidence is the browser evidence of a REVISIT of the original page: real (not mock),
        opened after the wait began, on the same application, not itself an authentication wall, and holding actual page content."""
        from . import browser, chronology
        if not evidence_path or not os.path.isfile(evidence_path):
            return "no browser evidence of the revisited page was given"
        try:
            with open(evidence_path, encoding="utf-8-sig") as h:
                ev = json.load(h)
        except (OSError, ValueError):
            return "the browser evidence could not be read"
        if not isinstance(ev, dict):
            return "the browser evidence is not a record"
        status, real, problems = browser.achieved_status(ev)
        if not real:
            return "the evidence is not from the real browser session"
        if ev.get("authRequired") or status == browser.AUTH_REQUIRED:
            return "the page still asks for a sign-in"
        if status not in ("PAGE_INSPECTED", "UI_EXTRACTED"):
            return "the revisited page showed no accessible content" + (f" ({problems[0]})" if problems else "")
        host = urlsplit(str(ev.get("finalUrl") or ev.get("url") or "")).netloc.lower()
        if host != (prompt.get("auth") or {}).get("host"):
            return f"the evidence is for {host or 'another page'}, not the application that needed the sign-in"
        opened, asked = chronology.parse(ev.get("openedAt")), chronology.parse(prompt.get("askedAt"))
        if opened is None or asked is None or opened < asked:
            return "the page was not revisited after the sign-in was requested"
        return ""

    def auth_resume(self, prompt_id, evidence=None):
        """Resume a skill that waited for a sign-in, but ONLY when the revisited page's evidence proves the protected content is accessible. If it does not, the skill keeps
        waiting and the reason is recorded (`auth_check_failed`); nothing is assumed from the person pressing Resume."""
        def fn(st):
            self._active(st)
            p = st["prompt"]
            if not p or p["id"] != prompt_id:
                raise StateError("stale or unknown prompt: nothing was submitted")
            if p.get("kind") != "auth":
                raise StateError("this question is not an authentication wait: answer it with `workflow go`")
            if p["answered"]:
                return {"duplicate": True, "verified": True, "message": "access was already verified; not applied twice"}
            why = self._access_problem(p, evidence)
            s = st["skills"][p["skill"]]
            if why:
                self._log(st, "auth_check_failed", skill=p["skill"], prompt=prompt_id, why=why)
                return {"verified": False, "why": why, "stillWaiting": True, "skill": p["skill"]}
            p["answered"] = True
            s["state"], st["status"] = IN_PROGRESS, IN_PROGRESS
            s["heartbeatAt"] = now()
            self._log(st, "auth_verified", skill=p["skill"], prompt=prompt_id, evidence=os.path.basename(str(evidence)), sha256=sha256_file(evidence))
            return {"verified": True, "skill": p["skill"], "executionId": s.get("executionId")}
        return self._mutate(fn)

    def retry(self, skill):
        """Run a skill again after a TEMPORARY failure (a tool or network problem). A terminal failure is not retried: it is a result, with its reason."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] != FAILED:
                raise StateError(f"{skill} is {s['state']}: only a failed skill can be retried")
            if not (s.get("failure") or {}).get("temporary"):
                raise StateError(f"{skill} failed for good (not a temporary failure): it is not retried. Start a new run to try again.")
            s["state"] = READY
            s["attempt"] = s.get("attempt", 1) + 1
            s.pop("error", None)
            self._log(st, "retry", skill=skill, attempt=s["attempt"])
            return {"retry": skill, "attempt": s["attempt"]}
        return self._mutate(fn)

    # ---- input validation --------------------------------------------------------------------------------------
    def validate_inputs(self):
        """The step after the inputs are selected: check that every live input can really be used, and say which skills can run on them. Per input: is it readable, does it
        hold usable content, is it a duplicate, has it changed since it was registered, does it need a sign-in. Nothing is opened or logged into here: a link that needs the
        browser is reported `needsBrowser`, one that needs a sign-in or permission `needsLogin` (the coordinator then asks the person to sign in)."""
        def fn(st):
            self._active(st)
            live = contract.live_inputs(st["inputs"])
            results, seen = [], {}
            for i in live:
                problems, notes, login, browser = [], [], False, False
                status, retr = str(i.get("status") or ""), str(i.get("retrieval") or "")
                if status in ("AUTH_REQUIRED", "PERMISSION_DENIED") or retr in ("AUTH_REQUIRED", "PERMISSION_DENIED"):
                    login = True
                    problems.append("a sign-in or permission is needed before it can be read")
                elif status == "BROWSER_REQUIRED":
                    browser = True
                    problems.append("a link that has not been opened yet: it must be read in the browser first")
                elif status in ("ERROR", "UNSUPPORTED", "INACCESSIBLE", "METADATA_ONLY") or retr in ("METADATA_ONLY", "INACCESSIBLE", "UNSUPPORTED"):
                    problems.append("it could not be read" + (f" ({'; '.join(i.get('limitations') or [])})" if i.get("limitations") else ""))
                elif i.get("sourceType") == "file" and i.get("bytes") == 0:
                    problems.append("the file is empty")
                elif not i.get("artifactType"):
                    problems.append("its kind could not be recognised")
                if retr == "PARTIAL":
                    notes.append("only part of it was read" + (f": {'; '.join(i.get('limitations') or [])}" if i.get("limitations") else ""))
                sha = i.get("sha256")
                if sha and sha in seen:
                    problems.append(f"it is the same content as {seen[sha]}")
                elif sha:
                    seen[sha] = i.get("id") or i.get("name")
                loc = i.get("location")
                if i.get("sourceType") == "file" and loc and os.path.isfile(loc) and sha:
                    try:
                        if sha256_file(loc) != sha:
                            notes.append("the file changed after it was registered: its content may differ from what the run read")
                    except OSError:
                        problems.append("the file can no longer be opened")
                elif i.get("sourceType") == "file" and loc and not os.path.isfile(loc):
                    problems.append("the file no longer exists at its recorded location")
                results.append({"id": i.get("id"), "name": i.get("name"), "kind": i.get("artifactType"), "ok": not problems, "problems": problems, "notes": notes,
                                "needsLogin": login, "needsBrowser": browser})
            eligible = {}
            for n in st["order"]:
                try:
                    eligible[n] = contract.prerequisite_status(n, contract.run_inputs(n, st["inputs"], st["skills"]), self._mode(st, n))[0]
                except Exception:                                  # noqa: BLE001 - a skill that cannot be judged is simply not listed as ready
                    eligible[n] = "UNKNOWN"
            ok = bool(results) and all(r["ok"] for r in results)
            ready = [n for n, v in eligible.items() if v == "READY"]
            self._log(st, "inputs_validated", ok=ok, inputs=len(results), needsLogin=[r["id"] for r in results if r["needsLogin"]],
                      needsBrowser=[r["id"] for r in results if r["needsBrowser"]], problems=sum(len(r["problems"]) for r in results), results=results, eligible=eligible, ready=ready)
            return {"ok": ok, "results": results, "needsLogin": [r["name"] for r in results if r["needsLogin"]], "needsBrowser": [r["name"] for r in results if r["needsBrowser"]],
                    "eligible": eligible, "recommended": ready[:1], "readySkills": ready}
        return self._mutate(fn)

    def _finalize_cancel(self, st):
        for n, x in st["skills"].items():
            if x["state"] in (IN_PROGRESS, WAITING):
                x["state"] = CANCELLED
        st["status"], st["prompt"], st["current"] = CANCELLED, None, None
        st["outcome"] = outcome_of(st)
        st["outcome"]["status"] = CANCELLED
        self._log(st, "cancel", preserved=len(st["artifacts"]))

    def activity(self, skill, description, status="running", ref=None, error=None, elapsed_ms=None, milestone=None):
        """One structured activity event (what a skill is actually doing), kept in run.json beside every other event: event id, execution id, skill id,
        description, status, timestamp and an optional reference or error. It never changes a skill's state."""
        def fn(st):
            self._active(st)
            sk = contract.canonical(skill)
            self._skill(st, sk)
            if status not in ("running", "completed", "failed"):
                raise StateError("activity status must be running, completed or failed")
            if milestone and milestone not in {m["key"] for m in contract.milestones(sk)}:
                raise StateError(f"unknown milestone '{milestone}' for {sk}; declared: {', '.join(m['key'] for m in contract.milestones(sk))}")
            n = len([h for h in st["history"] if h.get("event") == "activity"]) + 1
            if st["skills"][sk]["state"] == IN_PROGRESS:
                st["skills"][sk]["heartbeatAt"] = now()              # any real activity is a sign of life
            self._log(st, "activity", skill=sk, eventId=f"{st.get('runId')}-A{n:03d}", executionId=st["skills"][sk].get("executionId") or st.get("runId"), description=str(description)[:200],
                      status=status, ref=ref, error=(str(error)[:300] if error else None), **({"milestone": milestone} if milestone else {}),
                      **({"elapsedMs": int(elapsed_ms)} if elapsed_ms is not None else {}))
            return {"eventId": f"{st.get('runId')}-A{n:03d}"}
        return self._mutate(fn)

    def question_timeout(self, prompt_id):
        """Record that the wait limit passed for a question. The question is NOT answered, discarded or closed: it stays open for the person; the report can then say it timed out."""
        def fn(st):
            p = st.get("prompt")
            if not p or p.get("id") != prompt_id:
                raise StateError(f"{prompt_id} is not the open question")
            if any(h.get("event") == "ask_timeout" and h.get("prompt") == prompt_id for h in st["history"]):
                return {"duplicate": True}
            self._log(st, "ask_timeout", prompt=prompt_id, skill=p.get("skill"), questionId=p.get("questionId"))
            return {"duplicate": False}
        return self._mutate(fn)

    def pause(self):
        """Record, once per question, that the run is PAUSED because its open question got no answer within PAUSE_AFTER_SECONDS. Nothing is answered, skipped or discarded:
        the question stays open and `resume-prompt` (or the answer itself) continues the run. Idempotent; a run whose question was answered or is not yet due changes nothing."""
        def fn(st):
            stt = self._status_of(st)
            p = st.get("prompt")
            if not stt["paused"] or not p:
                return {"paused": False, "pauseAfterSeconds": PAUSE_AFTER_SECONDS}
            if any(h.get("event") == "run_paused" and h.get("prompt") == p["id"] and h.get("resumedAt") == p.get("resumedAt") for h in st["history"]):
                return {"paused": True, "duplicate": True, "prompt": p["id"]}
            self._log(st, "run_paused", prompt=p["id"], skill=p.get("skill"), questionId=p.get("questionId"), waitedSeconds=stt["pausedPrompt"]["waitedSeconds"], resumedAt=p.get("resumedAt"))
            return {"paused": True, "duplicate": False, "prompt": p["id"]}
        return self._mutate(fn)

    def resume_prompt(self, prompt_id=None):
        """The person came back to a paused run (Resume, Resume & Approve, Resume & Keep open ...). The open question stays exactly as it is; its wait starts again."""
        def fn(st):
            self._active(st)
            p = st.get("prompt")
            if not p or p.get("answered") or (prompt_id and p.get("id") != prompt_id):
                return {"resumed": False, "reason": "no open question to resume"}
            p["resumedAt"] = now()
            self._log(st, "prompt_resumed", prompt=p["id"], skill=p.get("skill"), questionId=p.get("questionId"))
            return {"resumed": True, "prompt": p["id"], "questionId": p.get("questionId")}
        return self._mutate(fn)

    def finish(self):
        """End the workflow with an ACCURATE outcome (never COMPLETED while a mandatory phase is not completed). Refused while a skill is running.
        Unfinished skills are NOT marked completed."""
        def fn(st):
            self._active(st)
            running = [n for n, s in st["skills"].items() if s["state"] == IN_PROGRESS]
            if running:
                raise StateError(f"cannot finish while {running[0]} is running: wait for it, or use Stop/Cancel")
            self._auto_trace(st, None, "finish")                     # final reconciliation, before the outcome is decided
            out = outcome_of(st)
            if out["status"] == COMPLETED and (st.get("traceability") or {}).get("status") == "FAILED":
                raise StateError(f"the workflow cannot be completed: the final traceability reconciliation failed ({st['traceability'].get('error')}). The outputs of the completed skills are kept; "
                                 "retry with `workflow traceability`, then finish again. Nothing was changed.")
            warn = self._verify_state(st)
            approved_paths = {os.path.abspath((a.get("artifact") or {}).get("path", "")) for sk_ in st["skills"].values() for a in sk_["approvals"] if (a.get("artifact") or {}).get("path")}
            warnings = [f"registered file changed after registration: {os.path.basename(x)}" + (" (it was APPROVED: that approval no longer applies to the file as it is now)" if os.path.abspath(x) in approved_paths else "") for x in warn["modified"]] \
                + [f"registered file is missing: {os.path.basename(x)}" for x in warn["missing"]]
            chans = [a.get("channel") for sk_ in st["skills"].values() for a in sk_["approvals"]]
            if "pane" in chans and any(c != "pane" for c in chans):
                warnings.append("an approval was recorded through the command line, not the pane's Approve button (the backend cannot verify who pressed it)")
            if (st.get("traceability") or {}).get("status") == "FAILED":
                warnings.append(f"traceability reconciliation failed: {st['traceability'].get('error')} (retry with `workflow traceability`)")
            closed = []
            for n_, s_ in st["skills"].items():                      # a closed run never also waits: a skill left waiting for the person ends as CANCELLED (as Cancel does), its outputs kept
                if s_["state"] == WAITING:
                    s_["state"], s_["reason"] = CANCELLED, "the run was finished while this skill waited for the person; its outputs are kept as they are"
                    closed.append(n_)
            st["status"], st["prompt"], st["current"], st["outcome"] = out["status"], None, None, out
            self._log(st, "finish", outcome=out["status"], unfinished=out["unfinished"], **({"closedWaiting": closed} if closed else {}), **({"warnings": warnings} if warnings else {}))
            return {"status": out["status"], "outcome": out, "unfinished": out["unfinished"], "results": self._results(st), "warnings": warnings}
        res = self._mutate(fn)
        return self._derive_after(res)                               # a copy that could not be written at completion is tried again (idempotent)

    def _derive_after(self, res):
        """Run-end retry of the missing copies after a committed change: a failure is returned with the result (and logged), never raised as if the change had failed."""
        try:
            self.derive_representations()
        except (OSError, StateError) as e:
            diag.warn("state", "representations_not_recorded", error=str(e))
            return dict(res, representationsError=f"{type(e).__name__}: {e}"[:400])
        return res

    def block(self, skill, reason):
        """Record that a phase cannot run (prerequisite BLOCKED). It stays BLOCKED (never completed or skipped) until the user supplies input."""
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] in (COMPLETED, SKIPPED):
                raise StateError(f"{skill} is {s['state']}; it cannot be blocked")
            if s["state"] == IN_PROGRESS and s["artifacts"]:       # a started phase may be blocked only if it found its prerequisite missing before producing anything
                raise StateError(f"{skill} already recorded output; it cannot be blocked (complete or fail it)")
            s["state"], s["reason"] = BLOCKED, str(reason or "prerequisite missing")
            if st["current"] == contract.canonical(skill):
                st["current"], st["prompt"] = None, None
            self._log(st, "block", skill=contract.canonical(skill), reason=s["reason"])
            if st.get("cancelRequested") and not any(x["state"] == IN_PROGRESS for x in st["skills"].values()):
                self._finalize_cancel(st)
            return {"blocked": contract.canonical(skill)}
        return self._mutate(fn)

    def prerequisite(self, skill):
        """Record the READY / NEEDS INPUT / BLOCKED check of one skill against the inputs the workflow holds (read-only for the skill's state)."""
        def fn(st):
            self._skill(st, skill)
            mode = self._mode(st, skill)
            run_in = contract.run_inputs(skill, st["inputs"], st["skills"])
            status, detail = contract.prerequisite_status(skill, run_in, mode)
            spec = contract.BY_ID[contract.canonical(skill)]
            self._log(st, "prerequisite", skill=spec["id"], status=status, detail=detail, required=spec["requires"], inputs=len(contract.live_inputs(st["inputs"])), mode=mode)
            sk = st["skills"][spec["id"]]
            if status == "READY" and sk["state"] == NOT_STARTED:
                sk["state"] = READY                                   # prerequisites passed: waiting for the person to start it
            elif status != "READY" and sk["state"] == READY:
                sk["state"] = NOT_STARTED                             # no longer satisfied (an input was removed or changed)
            res = {"skill": spec["id"], "status": status, "detail": detail, "mode": mode}
            if status == "NEEDS CLARIFICATION":
                res["ask"] = {"header": "Mode", "question": f"{spec['name']} was given material it would normally produce ({', '.join(sorted(contract.PRODUCES[spec['id']]))}). Do you want a review with feedback on what you supplied, or should it generate?", "options": contract.mode_options(skill)}
            return res
        return self._mutate(fn)

    @staticmethod
    def _mode(st, skill):
        """The mode the user chose for a skill, only while the inputs are the ones it was chosen for (a changed input asks again)."""
        rec = (st.get("modes") or {}).get(contract.canonical(skill))
        return rec["mode"] if rec and rec.get("inputs") == Workflow._input_key(st) else None

    @staticmethod
    def _input_key(st):
        return sorted(str(i.get("sourceKey") or i.get("name") or "") + "|" + str(i.get("sha256") or i.get("modifiedAt") or "") for i in contract.live_inputs(st["inputs"]))

    def set_mode(self, skill, mode, answer=None):
        """Record the user's Mode answer (refine | review | validate | generate) for a skill. Never assumed: only an explicit answer is recorded."""
        def fn(st):
            self._active(st)
            self._skill(st, skill)
            name = contract.canonical(skill)
            allowed = contract.MODES.get(name, [])
            if not allowed and mode == "generate":                 # the guide records `generate` silently when prereq is READY: for a skill with no modes that is simply its only behaviour
                self._log(st, "mode", skill=name, mode=None, answer=answer, status="NO_MODES")
                return {"skill": name, "mode": None, "status": "READY", "detail": f"{name} has no modes: it always generates; nothing to record", "next": "begin the skill"}
            if mode not in allowed:
                raise StateError(f"{name} has no mode '{mode}'" + (f"; choose one of: {', '.join(allowed)}" if allowed else " (it has no modes)"))
            st.setdefault("modes", {})[name] = {"mode": mode, "answer": answer, "at": now(), "inputs": self._input_key(st)}
            status, detail = contract.prerequisite_status(name, contract.run_inputs(name, st["inputs"], st["skills"]), mode)
            self._log(st, "mode", skill=name, mode=mode, answer=answer, status=status)
            return {"skill": name, "mode": mode, "status": status, "detail": detail,
                    "next": ("begin the skill, then run `qa_core.py dupcheck-review` on the supplied material (the duplicate check runs here; no regeneration)" if mode == "review" else "ask for the input to validate against" if status == "NEEDS INPUT" else "begin the skill in this mode")}
        return self._mutate(fn)

    def set_project(self, name=None, root=None, classification=None, scope=None, inventory=None, authoritative=(), recommended=None, evidence=None, confidence=None, detected=None,
                    ui_source=None, work_mode=None):
        """Project governance: name, root, Existing/New, scope, the read-only discovery inventory and the authoritative-version choice."""
        def fn(st):
            self._active(st)
            if classification is not None and classification.lower() not in ("new", "existing", "unknown"):
                raise StateError("classification must be New, Existing or Unknown")
            p = st.setdefault("project", {})
            for k, v in (("name", name), ("root", root), ("scope", scope)):
                if v:
                    p[k] = v
            if classification:
                p["classification"] = classification.capitalize()
            # Asked ONCE per run, at the first skill that starts, and reused by every later skill: whether UI sources are requirements to build or evidence of what exists,
            # and whether the work is to review what is supplied or to apply (run) each skill's own capability.
            if ui_source is not None:
                if ui_source not in ("requirement", "evidence"):
                    raise StateError("ui source must be 'requirement' or 'evidence'")
                p["uiSource"] = ui_source
            if work_mode is not None:
                if work_mode not in ("review", "apply"):
                    raise StateError("work mode must be 'review' or 'apply'")
                p["workMode"] = work_mode
            if evidence is not None:                                 # internal audit data: the wizard never shows it
                p["evidence"] = evidence
            if confidence:
                p["confidence"] = confidence
            if detected is not None:                                 # what automatic discovery concluded, kept beside a classification the user stated
                p["detected"] = detected
            if inventory is not None:
                auth = {os.path.normcase(os.path.abspath(a)) for a in authoritative}
                st["inventory"] = [dict(r, authoritative=os.path.normcase(os.path.abspath(r.get("path", ""))) in auth) for r in inventory if isinstance(r, dict)]
            if recommended is not None:
                st["recommended"] = [dict(r) for r in recommended if isinstance(r, dict)]
            p["confirmedAt"] = now()
            self._log(st, "project", classification=p.get("classification"), name=p.get("name"), inventory=len(st["inventory"]))
            return {"project": p, "inventory": len(st["inventory"])}
        return self._mutate(fn)

    def record_change(self, kind, item, text="", approver=None, paths=(), skill=None):
        """Change tracking. kind: detected | proposed | approved | applied. An approval records the session user (no name is asked for); nothing here edits any file."""
        def fn(st):
            if kind not in ("detected", "proposed", "approved", "applied"):
                raise StateError("change kind must be detected, proposed, approved or applied")
            rec = {"id": f"C{len(st['changes']) + 1}", "kind": kind, "item": item, "text": text, "approver": resolve_approver(approver) if kind == "approved" else approver, "paths": [os.path.abspath(x) for x in paths],
                   "skill": contract.canonical(skill) if skill else None, "at": now()}
            st["changes"].append(rec)
            self._log(st, "change", change=rec["id"], kind=kind, item=item)
            return {"change": rec}
        return self._mutate(fn)

    def refresh(self):
        """Read-only: current stage information. Does not restart, re-execute or alter anything (not even the revision)."""
        return self.view()

    # ---- results -----------------------------------------------------------------------------------------------
    def complete(self, skill, artifacts=(), reason=None, facts=None, validation=None, summary=None):
        """COMPLETED requires every artifact path to exist (or an explicit reason why none is produced) and no open prompt."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] == COMPLETED:                             # a repeated or retried complete for the SAME output is a no-op: no second record, no duplicate artifact
                have = {os.path.abspath(a.get("path", "")) for a in s["artifacts"]}
                asked = {os.path.abspath((a.split("|", 1)[1] if "|" in a else a)) for a in artifacts}
                if asked <= have:
                    return {"completed": skill, "duplicate": True}
                raise StateError(f"{skill} is already COMPLETED with other output: re-running needs a new workflow")
            if s["state"] == WAITING or (st["prompt"] and st["prompt"]["skill"] == skill and not st["prompt"]["answered"]):
                raise StateError(f"{skill} is waiting for the user: a displayed prompt is not completion")
            if s["state"] != IN_PROGRESS:
                raise StateError(f"{skill} is {s['state']}, not IN_PROGRESS")
            items = [(a.split("|", 1) if "|" in a else ["", a]) for a in artifacts]   # "Label|path" or just a path
            mine = self._produced_now(st, skill)                    # files an engine wrote in THIS execution that no one registered yet
            gone = [p["path"] for p in mine if self._is_expected(skill, p["path"]) and not os.path.isfile(p["path"])]
            if gone:
                raise StateError(f"an expected output of {skill} is missing: {os.path.basename(gone[0])}. Re-run the engine, or record the phase as failed.")
            named = {os.path.abspath(p) for _, p in items}
            if not items and not reason:                            # nothing named: register what the engine produced
                items = [[os.path.basename(p["path"]), p["path"]] for p in mine if os.path.isfile(p["path"])]
            else:                                                   # expected output the engine wrote is registered even if the caller forgot it
                items += [[os.path.basename(p["path"]), p["path"]] for p in mine if self._is_expected(skill, p["path"]) and os.path.abspath(p["path"]) not in named and os.path.isfile(p["path"])]
            if not items and not reason:                            # nothing named and no engine output: the file this skill wrote itself (the model writes some outputs)
                items = [[os.path.basename(x), x] for x in self._written_now(st, skill)]
            artifacts_ = [path for _, path in items]
            missing = [a for a in artifacts_ if not os.path.isfile(a)]
            if missing:
                raise StateError(f"artifact not found on disk: {missing[0]}")
            if not artifacts_ and not reason:
                raise StateError("completion needs at least one existing artifact or an explicit reason")
            approval_status = self._gate_outputs(s, skill, artifacts_) if artifacts_ else None    # structure + phase + a decision on every deliverable (the same gate `recover --adopt` uses)
            from . import artifact_check as _ac
            for k, v in (facts or {}).items():                  # a stated figure must equal the figure in the file
                for a in artifacts_:
                    c = _ac.counts(a) if a.lower().endswith(".json") else {}
                    if k in c and str(c[k]) != str(v):
                        same = [n for n, x in c.items() if n != k and str(x) == str(v)]      # name the figure the caller probably meant (openItems given as openQuestions)
                        raise StateError(f"fact {k}={v} does not match the output file ({os.path.basename(a)} has {c[k]})."
                                         + (f" {v} is the file's {', '.join(same)}: record it under that name." if same else "") + " Correct the figure.")
            have = {x.get("sha256") for x in s["artifacts"] if x.get("executionId") == s.get("executionId")}      # the same file twice is one output
            for label, a in items:
                rec = {"skill": skill, "path": os.path.abspath(a), "at": now(), "label": label, "executionId": s.get("executionId"), **({"approval": approval_status} if approval_status else {}), **_file_info(a)}
                if rec["sha256"] in have:
                    continue
                have.add(rec["sha256"])
                s["artifacts"].append(rec)
                st["artifacts"].append(rec)
            s["state"] = COMPLETED
            if approval_status:
                s["approvalStatus"] = approval_status                # APPROVED, or DRAFT (the person chose Go ahead as draft): downstream phases and the report read it
            later = st["prompt"] if st["prompt"] and not st["prompt"]["answered"] and st["prompt"].get("skill") != skill else None
            if later is None:                                     # a question already asked for the NEXT skill is not this skill's to clear: keep it open and keep the run waiting
                st["current"], st["prompt"] = None, None
                st["status"] = IN_PROGRESS
            if facts:
                s["facts"] = dict(facts)
            if validation:
                s["validation"] = str(validation)
            if summary:
                s["summary"] = str(summary)[:4000]                  # the skill's own words on what it did: shown in its section of the daily report
            try:                                                     # the duplicate check runs for EVERY skill at completion: review only, never a reason to fail (see dupcheck)
                from . import dupcheck
                dc = dupcheck.run(skill, artifacts_)
                if dc:
                    s["duplicateCheck"] = dc
                    line = dupcheck.sentence(dc)
                    s["validation"] = (str(s.get("validation") or "") + ("; " if s.get("validation") else "") + line) if line and line not in str(s.get("validation") or "") else s.get("validation")
                    self._log(st, "duplicate-check", skill=skill, results=[{"file": r["file"], "status": r["status"], "summary": r["summary"], "checked": r["checked"]} for r in dc])
            except Exception as _e:                                  # noqa: BLE001
                self._log(st, "duplicate-check", skill=skill, error=f"{type(_e).__name__}: {_e}")
            try:                                                     # the output may not state what its inputs do not: quotes, cited ids and stated values are looked up in the inputs
                from . import fidelity
                fc = fidelity.run(skill, artifacts_, self._fidelity_sources(st, skill))
                if fc:
                    s["fidelityCheck"] = fc
                    line = fidelity.sentence(fc)
                    s["validation"] = (str(s.get("validation") or "") + ("; " if s.get("validation") else "") + line) if line and line not in str(s.get("validation") or "") else s.get("validation")
                    self._log(st, "fidelity-check", skill=skill, results=[{"file": r_["file"], "status": r_["status"], "checked": r_["checked"], "blocking": r_["blocking"], "warnings": r_["warnings"]} for r_ in fc])
            except Exception as _e:                                  # noqa: BLE001
                self._log(st, "fidelity-check", skill=skill, error=f"{type(_e).__name__}: {_e}")
            try:                                                     # every reference of the output must resolve to a real record (the canonical register of the run's Discovery output)
                from . import refcheck
                disc_path = next((a_["path"] for a_ in reversed(st["skills"].get("requirements-discovery", {}).get("artifacts") or []) if str(a_.get("path", "")).lower().endswith(".json")), None)
                rc = refcheck.run(skill, artifacts_, disc_path)
                if rc:
                    s["referenceCheck"] = rc
                    line = refcheck.sentence(rc)
                    s["validation"] = (str(s.get("validation") or "") + ("; " if s.get("validation") else "") + line) if line and line not in str(s.get("validation") or "") else s.get("validation")
                    self._log(st, "reference-check", skill=skill, results=[{"file": r_["file"], "status": r_["status"], "checked": r_["checked"], "unresolved": r_["unresolvedCount"]} for r_ in rc])
            except Exception as _e:                                  # noqa: BLE001
                self._log(st, "reference-check", skill=skill, error=f"{type(_e).__name__}: {_e}")
            self._log(st, "complete", skill=skill, artifacts=[os.path.basename(a) for a in artifacts_], reason=reason, validation=validation, facts=dict(facts or {}), summary=(str(summary)[:4000] if summary else None),
                      **({"approval": approval_status} if approval_status else {}))
            self._auto_trace(st, skill, "complete")                  # the second completed producer starts the traceability record; later ones update it
            if st.get("cancelRequested") and not any(x["state"] == IN_PROGRESS for x in st["skills"].values()):
                self._finalize_cancel(st)
            return {"completed": skill}
        res = self._mutate(fn)
        try:
            rep = self.derive_representations([skill])              # the chosen CSV / Markdown / Word copies, written now so the NEXT skill's handoff lists them
        except (OSError, StateError) as e:                          # the completion above is committed: report the copies' failure with it, never as a failed completion
            diag.warn("state", "representations_not_recorded", skill=skill, error=str(e))
            return dict(res, representationsError=f"{type(e).__name__}: {e}"[:400])
        if rep:
            res = dict(res, representations=rep)
        return res

    # ---- optional readable representations (CSV / Markdown / Word) of a completed skill's canonical JSON ------------------------------------------
    def derive_representations(self, skills=None):
        """Write the output formats the user chose for each completed skill's canonical output (skills_contract.json `representations`) that are not written yet for
        its current content, and record them on that artifact record (`representations`), never as artifacts of their own: they are not approved, checked or traced
        separately and the approval stays bound to the JSON. Rendering happens outside the run lock; recording is one short change. Idempotent. A failure is recorded
        on the skill (`representationErrors` and a `representations_failed` event) and never changes the skill's completion or its JSON. Returns
        {skill: {"written": [paths], "error": text|None}} for the skills it looked at, or {} when no format was chosen."""
        from . import audit
        st = self.load()
        formats = (st.get("project") or {}).get("outputFormats", "")
        if not audit.wanted_formats(formats):
            return {}
        names = [contract.canonical(n) for n in (skills or list(st["skills"]))]
        plan = {}
        for n in names:
            s = st["skills"].get(n)
            if not s or s["state"] != COMPLETED:
                continue
            rec = contract.canonical_output(n, s.get("artifacts") or [])
            if rec is None:
                continue
            try:
                made, err = audit.write_representations(st, n, rec, formats), None
            except Exception as e:                                   # noqa: BLE001 - recorded and shown; the JSON and the completion stay as they are
                made, err = [], f"{type(e).__name__}: {e}"[:400]
            if made == (rec.get("representations") or []) and not err and not s.get("representationErrors"):
                continue                                             # nothing new: no write at all (idempotent)
            plan[n] = (rec, made, err)
        if not plan:
            return {}

        def fn(st2):
            for n, (rec, made, err) in plan.items():
                s2 = st2["skills"][n]
                key = (os.path.abspath(rec.get("path", "")), rec.get("sha256"))
                for coll in (s2["artifacts"], st2["artifacts"]):
                    for a in coll:
                        if (os.path.abspath(a.get("path", "")), a.get("sha256")) == key and a.get("skill") == n:
                            if made:
                                a["representations"] = made
                if err:
                    s2["representationErrors"] = [{"at": now(), "error": err, "source": os.path.basename(key[0])}]
                    self._log(st2, "representations_failed", skill=n, source=os.path.basename(key[0]), error=err)
                else:
                    s2.pop("representationErrors", None)
                    self._log(st2, "representations", skill=n, source=os.path.basename(key[0]), files=[{"format": r["format"], "file": os.path.basename(r["path"])} for r in made])
            return None
        held, self.if_rev = self.if_rev, None                        # a follow-up of the caller's own change: its --if-rev already matched the change before it
        try:
            self._mutate(fn, allow_stale=True)
        finally:
            self.if_rev = held
        return {n: {"written": [r["path"] for r in made], "error": err} for n, (rec, made, err) in plan.items()}

    # ---- automatic requirement traceability ----------------------------------------------------------------------
    def _auto_trace(self, st, skill, trigger):
        """Reconcile the run's ONE traceability record from the producer skills that have really completed with an output (the skill contract says which skills produce). Runs
        when at least two have; never for a failed, skipped, cancelled or merely started skill; never when the traceability skill itself completes (no recursion); idempotent:
        an output already folded in (same execution, same checksum) is not processed again. A failure is recorded and visible, the completed skills' outputs are untouched."""
        from . import lineage
        if skill is not None and (skill == TRACE_SKILL or skill not in contract.TRACE_PRODUCERS):
            return None
        arts = []
        for n in contract.TRACE_PRODUCERS:
            s = st["skills"].get(n)
            if not s or s["state"] != COMPLETED:
                continue
            mine = [a for a in s["artifacts"] if a.get("path", "").lower().endswith((".json", ".zip"))]      # a registered output whose file has vanished is REPORTED by the reconciliation, not dropped here
            from . import artifact_check as _ac
            primary = [a for a in mine if _ac.stem_of(a.get("path", "")) not in _ac.PHASE_EXTRA.get(n, ())]   # the skill's deliverable, never one of its declared companions (Test Failure
            if primary or mine:                                                                         # Analysis: the parsed results with every test result, not its report or proposals)
                arts.append((primary or mine)[-1])
        if len(arts) < contract.TRACE_MIN_PRODUCERS:
            return None
        tr = st.setdefault("traceability", {})
        try:
            path = tr.get("file") or os.path.join(st.get("outputDir") or os.path.dirname(os.path.abspath(self.path)), f"traceability-record_{st.get('runId')}.json")
            rec = lineage.load(path) or lineage.new_record(st.get("runId"))
            rec, rep = lineage.reconcile(rec, [{"skill": a["skill"], "executionId": a.get("executionId"), "path": a["path"], "sha256": a.get("sha256")} for a in arts])
            if rep["processed"] or not os.path.isfile(path):
                lineage.save(path, rec)
            problems = []
            if rep["missing"]:
                problems.append("output file(s) not found: " + ", ".join(rep["missing"]))
            if rec["unresolved"]:
                problems.append(f"{len(rec['unresolved'])} reference(s) that no artifact contains")
            if rec["ambiguous"]:
                problems.append(f"{len(rec['ambiguous'])} ambiguous reference(s)")
            readable = len(rec["artifacts"])
            status = "BLOCKED" if (rep["missing"] and readable == 0) else "PARTIAL" if problems else "OK"       # BLOCKED: nothing could be read; PARTIAL: reconciled with gaps
            tr.update(file=path, status=status, error=None, detail=problems, summary=lineage.summary_text(rec), revision=rec["revision"], producers=[a["skill"] for a in arts],
                      artifacts=readable, runId=st.get("runId"))
            if rep["processed"]:
                self._log(st, "traceability", trigger=trigger, processed=rep["processed"], replaced=rep["replaced"], unchanged=rep["unchanged"], revision=rec["revision"], summary=tr["summary"])
        except Exception as e:                                       # noqa: BLE001 - recorded, never raised: the outputs of the completed skills must survive a traceability failure
            tr.update(status="FAILED", error=f"{type(e).__name__}: {e}"[:300])
            self._log(st, "traceability_failed", trigger=trigger, error=tr["error"])
        return tr

    def package(self):
        """Pack the run for export: the run record, the run report, every registered output, the traceability record and the screenshot evidence the outputs refer to, as ONE zip beside
        the run record. Screenshots are taken from their kept location (<outputs>/evidence); one that no longer exists is listed as missing, never faked."""
        import zipfile

        def fn(st):
            base = os.path.dirname(os.path.abspath(self.path))
            files, missing = {}, []

            def add(p, arc=None):
                if p and os.path.isfile(p):
                    files.setdefault(os.path.abspath(p), arc or os.path.basename(p))
                elif p:
                    missing.append(p)
            add(self.path)
            import glob
            for r in glob.glob(os.path.join(base, f"QA-Run-Report_*{st.get('runId')}*")):
                add(r)
            for a in st.get("artifacts", []):
                add(a.get("path"))
            add((st.get("traceability") or {}).get("file"))
            for i in st.get("inputs", []):
                loc = i.get("location")
                if loc and str(loc).lower().endswith(".json") and os.path.basename(str(loc)).startswith("ui-evidence"):
                    add(loc)
                    try:
                        with open(loc, encoding="utf-8-sig") as h:
                            doc = json.load(h)
                    except (OSError, ValueError):
                        doc = {}
                    for u in doc.get("units", []):
                        if u.get("kind") == "screenshot":
                            p = (u.get("data") or {}).get("path")
                            if p and os.path.isfile(p):
                                add(p, f"evidence/{os.path.basename(p)}")
                            elif p:
                                missing.append(p)
            dest = os.path.join(base, f"run-package_{st.get('runId')}.zip")
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
                for p, arc in files.items():
                    z.write(p, arc)
            self._log(st, "package", file=os.path.basename(dest), files=len(files), missing=[os.path.basename(m) for m in missing])
            return {"package": dest, "files": len(files), "missing": missing}
        return self._mutate(fn)

    @staticmethod
    def _fidelity_sources(st, skill=None, artifact=None):
        """What an output may draw on: the run's inputs (the original file, else its extracted copy) and the outputs of the OTHER skills of the run."""
        out = []
        for x in st.get("inputs") or []:
            for k in ("location", "extractedPath"):
                v = x.get(k) if isinstance(x, dict) else None
                if v and os.path.isfile(str(v)):
                    out.append(str(v))
                    break
        mine = os.path.abspath(artifact) if artifact else None
        for a in st.get("artifacts") or []:
            p_ = str(a.get("path") or "")
            if p_ and os.path.isfile(p_) and (a.get("skill") != skill or not skill) and os.path.abspath(p_) != mine:
                out.append(p_)
        return list(dict.fromkeys(out))

    @staticmethod
    def _story_resolutions(st):
        """{story id: "Skipped" | "On hold"}: the stories the person chose to skip or hold in this run (answers to the story questions)."""
        return {k: v.get("status") for k, v in (st.get("storyResolutions") or {}).items() if isinstance(v, dict)}

    @staticmethod
    def _question_stories(st, p):
        """The story ids a question is about: the ids given with `workflow ask --about`, else the stories its open question names in the skill's stories file, else story ids
        quoted in the question text. Never a guess beyond those."""
        if p.get("about"):
            return list(dict.fromkeys(p["about"]))
        s = st["skills"].get(p.get("skill")) or {}
        paths = [x.get("path") for x in list(s.get("produced") or []) + list(s.get("artifacts") or []) if str(x.get("path") or "").lower().endswith(".json")]
        known, found = set(), []
        for path in reversed(paths):
            try:
                with open(path, encoding="utf-8-sig") as h:
                    d = json.load(h)
            except (OSError, ValueError):
                continue
            if not isinstance(d, dict) or not isinstance(d.get("stories"), list):
                continue
            known |= {str(x.get("id")) for x in d["stories"] if isinstance(x, dict) and x.get("id")}
            text = re.sub(r"\s+", " ", str(p.get("text") or "")).strip().lower()
            for q in d.get("openQuestions") or []:
                if not isinstance(q, dict):
                    continue
                qt = re.sub(r"\s+", " ", str(q.get("question") or "")).strip().lower()
                if (q.get("id") and str(q["id"]) in str(p.get("text") or "")) or (qt and (qt in text or text in qt)):
                    ids = q.get("aboutIds") or ([q["about"].get("id")] if isinstance(q.get("about"), dict) else [q.get("about")])
                    found += [str(i) for i in ids if i]
            break
        if not found and known:
            found = [i for i in sorted(known) if re.search(r"(?<![\w-])" + re.escape(i) + r"(?![\w-])", str(p.get("text") or ""))]
        return list(dict.fromkeys(found))

    @staticmethod
    def _source_warnings(st, skill, path):
        """A scenarios file compared with the run's latest stories, analysis or discovery output (the first that exists). A warning, not a blocker: the scenarios may have been written from another source."""
        from . import artifact_check, guardrails
        if artifact_check.stem_of(path) != "testscenarios":
            return []
        for up in ("user-story-finalization", "requirements-analysis", "requirements-discovery"):
            src = next((a["path"] for a in reversed(st["artifacts"]) if a.get("skill") == up and str(a.get("path", "")).lower().endswith(".json") and os.path.isfile(a["path"])
                        and not os.path.basename(a["path"]).startswith("review")), None)
            if src:
                try:
                    with open(path, encoding="utf-8-sig") as h:
                        found = guardrails.source_failures(json.load(h), src)
                except Exception as e:                                  # noqa: BLE001 - a check that cannot run is said, and never stops the question
                    return [f"the scenarios could not be compared with {os.path.basename(src)} ({type(e).__name__})"]
                return [f"Compared with {os.path.basename(src)}: " + "; ".join(x[:300] for x in found[:3]) + (f"; and {len(found) - 3} more" if len(found) > 3 else "")] if found else []
        return []

    @staticmethod
    def approval_check(artifact, resolved=None, sources=None, skill=None):
        """Read-only: can this exact file be APPROVED as it stands? {approvable, blockers}. Asked BEFORE an approval question is shown, so a file with open items is never offered an Approve
        that the backend would refuse: the person is asked whether to go ahead with the open items (kept as a draft) or to pause the flow."""
        from . import artifact_check
        if not artifact or not os.path.isfile(artifact):
            raise StateError("the file to check does not exist")
        resolved = resolved or {}
        blockers = artifact_check.approval_blockers(artifact, resolved=resolved)
        fid = None
        if sources is not None:                                     # the same input-fidelity rule the Approve step applies
            from . import fidelity
            fid = fidelity.run(skill or "", [artifact], sources)
            blockers = blockers + fidelity.blockers(fid)
        out = {"approvable": not blockers, "blockers": blockers, "file": os.path.basename(artifact)}
        if fid:
            out["fidelity"] = fid
        held = artifact_check.story_statuses(artifact, resolved)
        if held:
            out["storyStatuses"] = held
        return out

    def handoff(self, skill=None, source=None):
        """Read-only structured hand-off: the registered output of the skills that came BEFORE `skill` in this run (or of `source` alone), straight from the run record, so a skill reads the previous
        skill's artifact (path, checksum, approval, whether the file still matches) instead of extracting its sources again. Only completed skills with an output are listed."""
        st = self.load()
        if source:
            names = [contract.canonical(source)]
        elif skill:
            sk = contract.canonical(skill)
            if sk not in st["order"]:
                raise StateError(f"{sk} is not part of this workflow")
            names = st["order"][:st["order"].index(sk)]
        else:
            names = list(st["order"])
        out = []
        for n in names:
            s = st["skills"].get(n)
            if not s or s["state"] != COMPLETED:
                continue
            arts = []
            for a in s["artifacts"]:
                p = a.get("path", "")
                exists = os.path.isfile(p)
                reps = []
                for r in a.get("representations") or []:                # readable copies of THIS file (chosen formats), linked to it; never approved on their own
                    rp = r.get("path", "")
                    r_exists = os.path.isfile(rp)
                    reps.append({"format": r.get("format"), "path": rp, "artifactType": r.get("artifactType"), "sha256": r.get("sha256"), "derivedFrom": r.get("derivedFrom"),
                                 "exists": r_exists, "unchanged": bool(r_exists and r.get("sha256") and sha256_file(rp) == r["sha256"]),
                                 "current": bool(exists and (r.get("derivedFrom") or {}).get("sha256") == a.get("sha256"))})
                arts.append({"path": p, "label": a.get("label"), "sha256": a.get("sha256"), "bytes": a.get("bytes"), "approval": a.get("approval") or self.approval_status(s),
                             "exists": exists, "unchanged": bool(exists and a.get("sha256") and sha256_file(p) == a["sha256"]), **({"representations": reps} if reps else {})})
            if arts:
                out.append({"skill": n, "type": sorted(contract.PRODUCES.get(n) or []), "approvalStatus": self.approval_status(s), "artifacts": arts, "facts": s.get("facts") or {}})
        res = {"for": contract.canonical(skill) if skill else None, "upstream": out}
        from . import answers as _answers                           # the person's recorded answers, by question id: never ask again what is answered here
        recorded = _answers.recorded(st, set(names))
        if recorded:
            res["answers"] = recorded
        if st.get("storyResolutions"):                              # stories the person skipped or held: downstream skills leave them out (and say so) instead of designing tests for them
            res["storyStatuses"] = self._story_resolutions(st)
        return res

    def diagnose(self):
        """Read-only health report of this run for a support session: is the record readable (and restorable), the lock, the backup, the registered files, an open question's age, report errors,
        the QA_* settings in force, and a plain-language `problems` list. Never changes anything and never raises for a damaged run."""
        out = {"file": self.path, "python": sys.version.split()[0], "problems": []}
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".claude-plugin", "plugin.json"), encoding="utf-8") as h:
                out["pluginVersion"] = json.load(h).get("version")
        except (OSError, ValueError):
            out["pluginVersion"] = None
        prev = self.path + ".prev"
        out["backup"] = {"exists": os.path.isfile(prev)}
        try:
            out["backup"]["readable"] = bool(Workflow(prev).load()) if os.path.isfile(prev) else None
        except (OSError, StateError):
            out["backup"]["readable"] = False
        lock = self.path + ".lock"
        if os.path.exists(lock):
            age = time.time() - os.path.getmtime(lock)
            out["lock"] = {"held": True, "ageSeconds": int(age), "stale": age > self.LOCK_STALE_SECONDS}
            if age > self.LOCK_STALE_SECONDS:
                out["problems"].append(f"a lock file {int(age)} s old is present: its holder crashed; the next write takes it over")
        else:
            out["lock"] = {"held": False}
        try:
            st = self.load()
        except (OSError, StateError) as e:
            out["record"] = {"readable": False, "error": str(e), "restorable": bool(out["backup"].get("readable"))}
            out["problems"].append(f"the run record cannot be read ({e})" + ("; `workflow restore` can put the last good copy back" if out["backup"].get("readable") else ""))
            return out
        out["record"] = {"readable": True, "rev": st.get("rev"), "schemaVersion": st.get("schemaVersion", 1), "status": st.get("status"), "mode": st.get("mode")}
        out["status"] = self.run_status()
        ver = self._verify_state(st)
        out["artifacts"] = {k: ver.get(k) for k in ("checked", "unchecked", "modified", "missing")}
        if ver.get("modified"):
            out["problems"].append(f"{len(ver['modified'])} registered file(s) changed after registration: {', '.join(map(str, ver['modified'][:3]))}")
        if ver.get("missing"):
            out["problems"].append(f"{len(ver['missing'])} registered file(s) are missing: {', '.join(map(str, ver['missing'][:3]))}")
        p = st.get("prompt")
        if p and not p.get("answered"):
            out["openQuestion"] = {"skill": p.get("skill"), "id": p.get("id"), "approval": bool(p.get("approval")), "askedAt": p.get("askedAt")}
        rp = (st.get("report") or {}).get("path")
        if rp and os.path.exists(rp + ".error.txt"):
            out["problems"].append("the run workbook could not be refreshed: see " + os.path.basename(rp) + ".error.txt")
        out["settings"] = {k: os.environ.get(k) for k in ("QA_ALLOW_NON_PANE_APPROVAL", "QA_KEEP_RUNS", "QA_RETENTION", "QA_STALE_SECONDS", "QA_RUN_STALE_SECONDS", "QA_LOG_LEVEL", "QA_LOG_FILE") if os.environ.get(k)}
        if out["settings"].get("QA_ALLOW_NON_PANE_APPROVAL") in ("1", "true", "yes"):
            out["problems"].append("pane-only approval is switched off (QA_ALLOW_NON_PANE_APPROVAL): approvals from other channels are accepted and recorded as an override")
        out["recent"] = [{"seq": h.get("seq"), "event": h.get("event"), "skill": h.get("skill")} for h in st.get("history", []) if any(w in str(h.get("event")) for w in ("fail", "refus", "error", "stale", "supersed"))][-5:]
        return out

    def next_action(self):
        """Read-only and deterministic: the ONE next step of this run, derived from the run record and the contract (never from prompt text), so routing is code and not a reading of the guide.
        Returns {action, skill?, reason, command?}. action is one of: none (the run is over), resume (the run is STALE), wait_for_person (a question is open: only the person answers it),
        wait_for_cancel, continue (a skill is running), retry (a temporary failure), ask_mode, begin, provide_input, blocked, finish. A skill that is not required and cannot run yet is passed over."""
        st = self.load()
        run = f'--file "{self.path}"'
        cli = lambda op, extra="": f'python "${{CLAUDE_PLUGIN_ROOT}}/scripts/qa_core.py" workflow {op} {run}{extra}'     # noqa: E731
        if st.get("status") in WF_TERMINAL:
            return {"action": "none", "reason": f"the run is {st['status']}"}
        if st.get("status") == STALE:
            return {"action": "resume", "reason": "the run has been untouched past the inactivity limit", "command": cli("resume")}
        p = st.get("prompt")
        if p and not p.get("answered"):
            return {"action": "wait_for_person", "skill": p.get("skill"), "promptId": p.get("id"), "questionId": p.get("questionId"), "approval": bool(p.get("approval")),
                    "text": p.get("text"), "options": prompt_options(p),
                    "reason": "a question is open; only the person answers it (the pane, or the AskUserQuestion dialog: ask it with exactly this `text` and these `options`; the plugin's hook records the choice, "
                              + ("and an approval is never recorded from the shell: if it is still open after the dialog, ask it again)" if p.get("approval") else "otherwise record it with `workflow go --answer`)")}
        if st.get("cancelRequested"):
            return {"action": "wait_for_cancel", "reason": "cancellation was requested: no new phase starts"}
        running = [n for n in st["order"] if st["skills"][n]["state"] == IN_PROGRESS]
        if running:
            return {"action": "continue", "skill": running[0], "reason": f"{running[0]} is running: finish it with `workflow complete` (or `fail`)"}
        passed_over = []
        for n in st["order"]:
            s = st["skills"][n]
            if s["state"] in (COMPLETED, SKIPPED, CANCELLED):
                continue
            if s["state"] == FAILED:
                if (s.get("failure") or {}).get("temporary"):
                    return {"action": "retry", "skill": n, "reason": f"{n} failed temporarily", "command": cli("retry", f" --skill {n}")}
                passed_over.append(n)
                continue
            mode = self._mode(st, n)
            if contract.MODES.get(n) and not mode and contract.already_produced(n, contract.run_inputs(n, st["inputs"], st["skills"])):   # the same rule as prereq and begin (issues 21, 23)
                return {"action": "ask_mode", "skill": n, "reason": f"{n} has modes: ask the person which one, then record it",
                        "command": cli("mode", f" --skill {n} --skill-mode <mode> --answer '<label>'")}
            try:
                verdict, detail = contract.prerequisite_status(n, contract.run_inputs(n, st["inputs"], st["skills"]), mode)
            except Exception as e:                           # noqa: BLE001 - reported, never hidden: a skill whose prerequisites cannot be judged is not started
                verdict, detail = "BLOCKED", f"its prerequisites could not be judged ({type(e).__name__}: {e})"
            if verdict == "READY":
                return {"action": "begin", "skill": n, "reason": f"{n} is next in the run order and its inputs are available", "command": cli("begin", f" --skill {n}")}
            if s.get("required"):
                return {"action": "provide_input" if verdict in ("NEEDS INPUT", "NEEDS CLARIFICATION") else "blocked", "skill": n, "verdict": verdict, "reason": detail}
            passed_over.append(n)
        return {"action": "finish", "reason": "no skill is left to run" + (f"; not run: {', '.join(passed_over)}" if passed_over else ""), "command": cli("finish")}

    def traceability(self):
        """Run (or retry) the traceability reconciliation now and return the record's location and summary. Safe to repeat: nothing is processed twice."""
        def fn(st):                                                  # allowed in any run status: it only rebuilds the record from outputs that already exist
            tr = self._auto_trace(st, None, "manual")
            if tr is None:
                return {"ran": False, "why": f"fewer than {contract.TRACE_MIN_PRODUCERS} eligible producer skills have completed with an output", "producers": [n for n in contract.TRACE_PRODUCERS if (st["skills"].get(n) or {}).get("state") == COMPLETED]}
            return {"ran": True, **tr}
        return self._mutate(fn)

    @staticmethod
    def _latest_decision(s, path):
        """The most recent recorded decision about THIS file at its CURRENT content ('Approved' | 'Draft' | 'Rejected' | 'Changes requested'), or None. A decision about another file, or about
        an earlier version of this one (another SHA-256), does not count."""
        ap = os.path.abspath(path)
        if not os.path.isfile(ap):
            return None
        sha = sha256_file(ap)
        best = None
        approvals = s.get("approvals", [])
        for n, rec in enumerate(list(approvals) + list(s.get("decisions", []))):
            art = rec.get("artifact") or {}
            if not art.get("path") or os.path.abspath(art["path"]) != ap or art.get("sha256") != sha:
                continue
            if n < len(approvals) and not rec.get("confirmed"):
                continue                                          # an approval counts only once it is confirmed
            key = (rec.get("seq") or 0, str(rec.get("approvedOn") or rec.get("decidedOn") or ""), n)
            if best is None or key >= best[0]:
                best = (key, rec.get("decision") or "Approved")
        return best[1] if best else None

    def _gate_outputs(self, s, skill, artifacts_):
        """The ONE gate for registering a skill's outputs as COMPLETED (used by `complete` and by `recover --adopt`): the files pass the structural check for THIS phase (a Playwright suite zip
        and a failure analysis included), and every deliverable carries a recorded decision for its exact content. Approved -> 'APPROVED'. Draft (the documented Go ahead as draft) -> 'DRAFT': the
        skill completes but stays marked as an unapproved draft for the reports and for the next phase. Rejected / Changes requested never complete a skill. Returns 'APPROVED' or 'DRAFT'."""
        from . import artifact_check                              # the backend itself refuses an invalid artifact: the structural check never depends on the model remembering to run it
        bad = artifact_check.output_problems(artifacts_, skill)
        if bad:
            raise StateError(f"artifact failed validation, so {skill} cannot be completed: {'; '.join(bad)}. Fix the file or record the phase as failed.")
        decisions = {a: self._latest_decision(s, a) for a in artifact_check.needs_decision(artifacts_)}
        undecided = [os.path.basename(a) for a, d in decisions.items() if d is None]
        if undecided:
            raise StateError(f"the output of {skill} was not put to the user for approval ({', '.join(undecided)}). Ask first (workflow ask --skill {skill} --approval '<item>' --artifact <file>), record the answer "
                             "(Approve, Changes requested, or Keep as draft), then complete. Every skill's output is reviewed before the next skill is offered.")
        refused = [f"{os.path.basename(a)} ({d})" for a, d in decisions.items() if d in ("Rejected", "Changes requested")]
        if refused:
            raise StateError(f"{skill} cannot be completed: the person's latest decision is {', '.join(refused)}. Revise the output (a new timestamped file), put it to the user again, then complete.")
        return "APPROVED" if all(d == "Approved" for d in decisions.values()) else "DRAFT"

    # ---- produced files, recovery, verification ----------------------------------------------------------------
    @staticmethod
    def _is_expected(skill, path):
        """True when the file name matches one of the skill's `expectedArtifacts` patterns in skills_contract.json (outputs its engine always writes)."""
        import fnmatch
        base = os.path.basename(str(path)).lower()
        return any(fnmatch.fnmatch(base, pat.lower()) for pat in (contract.BY_ID.get(skill) or {}).get("expectedArtifacts", []))

    def _written_now(self, st, skill):
        """The output a skill wrote WITHOUT an engine in its current execution, when the coordinator forgot `--artifacts`: the file the person was asked to approve
        for this execution, else the newest unregistered file in the run's output folder that matches the skill's `expectedArtifacts` and was written after the skill began.
        Never an older file, never another skill's file, never a file already registered."""
        import fnmatch
        registered = {os.path.abspath(a.get("path", "")) for a in st["artifacts"]}
        begun = [h for h in st["history"] if h.get("event") == "begin" and h.get("skill") == skill]
        if not begun:
            return []
        since = begun[-1].get("at") or ""
        asked = [h for h in st["history"] if h.get("event") == "ask" and h.get("skill") == skill and str(h.get("at") or "") >= since and h.get("artifact")]
        for h in reversed(asked):
            path = h["artifact"].get("path") if isinstance(h["artifact"], dict) else h["artifact"]
            if path and os.path.isfile(path) and os.path.abspath(path) not in registered:
                return [path]
        out = st.get("outputDir") or os.path.dirname(os.path.abspath(self.path))
        pats = [x.lower() for x in (contract.BY_ID.get(skill) or {}).get("expectedArtifacts", [])]
        if not out or not os.path.isdir(out) or not pats:
            return []
        try:
            t0 = datetime.datetime.fromisoformat(since).timestamp() - 1
        except (TypeError, ValueError):
            return []
        fresh = []
        for name in os.listdir(out):
            path = os.path.join(out, name)
            if os.path.isfile(path) and any(fnmatch.fnmatch(name.lower(), pat) for pat in pats) and os.path.abspath(path) not in registered and os.path.getmtime(path) >= t0:
                fresh.append(path)
        return [max(fresh, key=os.path.getmtime)] if fresh else []

    @staticmethod
    def _produced_now(st, skill):
        s = st["skills"][skill]
        import fnmatch
        registered = {os.path.abspath(a.get("path", "")) for a in st["artifacts"]}
        mine = [p for p in s.get("produced", []) if p.get("executionId") == s.get("executionId") and os.path.abspath(p["path"]) not in registered]
        pats = [x.lower() for x in (contract.BY_ID.get(skill) or {}).get("expectedArtifacts", [])]
        keep = []
        for pat in pats:                                         # an engine run again in the same execution supersedes its earlier output: only the newest file per expected pattern is current
            same = [p for p in mine if fnmatch.fnmatch(os.path.basename(p["path"]).lower(), pat)]
            if same:
                keep.append(same[-1])
        return [p for p in mine if p in keep or not any(fnmatch.fnmatch(os.path.basename(p["path"]).lower(), pat) for pat in pats)]

    def produce(self, skill, paths):
        """Record files an engine wrote for the running skill (checksum included). They are NOT registered artifacts until `complete` (or `recover --adopt`)."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            s = self._skill(st, skill)
            if s["state"] not in (IN_PROGRESS, WAITING):
                return {"recorded": 0}
            seen = {(p["path"], p["sha256"]) for p in s.setdefault("produced", [])}
            new = []
            for p in paths:
                ap = os.path.abspath(p)
                if os.path.isfile(ap):
                    info = _file_info(ap)
                    if (ap, info["sha256"]) not in seen:
                        rec = {"path": ap, "at": now(), "executionId": s.get("executionId"), **info}
                        s["produced"].append(rec)
                        new.append(rec)
            if new:
                self._log(st, "produced", skill=skill, executionId=s.get("executionId"), files=[os.path.basename(r["path"]) for r in new])
            return {"recorded": len(new)}
        return self._mutate(fn)

    def _inspect(self, st, skill):
        """Read-only look at the run folder for one skill: files written since its latest execution began that no artifact record covers.
        `expected` match the skill's patterns (or were recorded as produced by the engine); everything else is `unexpected` and only a warning."""
        s = st["skills"][skill]
        out = st.get("outputDir")
        began = next((h["at"] for h in reversed(st["history"]) if h.get("event") == "begin" and h.get("skill") == skill), st.get("createdAt"))
        try:
            since = datetime.datetime.fromisoformat(began).timestamp() - 2
        except (TypeError, ValueError):
            since = 0
        registered = {os.path.abspath(a.get("path", "")) for a in st["artifacts"]} | {os.path.abspath(r.get("path", "")) for a in st["artifacts"] for r in a.get("representations") or []}
        produced = {os.path.abspath(p["path"]) for p in s.get("produced", []) if p.get("executionId") == s.get("executionId")}
        expected, unexpected = [], []
        if out and os.path.isdir(out):
            for root, dirs, files in os.walk(out):
                for f in files:
                    full = os.path.abspath(os.path.join(root, f))
                    if is_housekeeping(f) or full in registered or os.path.getmtime(full) < since:
                        continue
                    if self._is_expected(skill, full) or full in produced:
                        expected.append(full)
                    else:
                        unexpected.append(full)
        report = []
        for full in sorted(expected):
            size, ok, why = os.path.getsize(full), True, ""
            if size == 0:
                ok, why = False, "file is empty"
            elif full.lower().endswith(".json"):
                try:
                    with open(full, encoding="utf-8-sig") as h:
                        json.load(h)
                except (OSError, ValueError):
                    ok, why = False, "not valid JSON"
            report.append({"path": full, "bytes": size, "valid": ok, "problem": why})
        return report, sorted(unexpected)

    def recover(self, skill=None, adopt=False, force=False):
        """Manual recovery of a skill that is marked running but has shown no sign of life. It never retries and never deletes anything.
        It inspects the run folder first. Without `adopt` the skill is STOPPED (begin can start it again) and the files found are reported. With `adopt`,
        valid expected output that nobody registered is registered (checksum recorded) and the skill is COMPLETED; unexpected files stay warnings.
        Repeating it on a skill that is no longer running changes nothing."""
        skill = contract.canonical(skill) if skill else skill
        def fn(st):
            self._active(st)
            name = skill or next((n for n, x in st["skills"].items() if x["state"] == IN_PROGRESS), None)
            if not name:
                raise StateError("no running skill to recover")
            s = self._skill(st, name)
            if s["state"] != IN_PROGRESS:
                return {"recovered": False, "skill": name, "state": s["state"], "message": f"{name} is {s['state']}: nothing to recover"}
            idle, limit = self._idle(st, name), self._stale_after(name)
            if idle < limit and not force:
                raise StateError(f"{name} is still running (last sign of life {int(idle)} s ago; it counts as stalled after {limit} s). Use --force only if you know it has stopped.")
            expected, unexpected = self._inspect(st, name)
            good, bad = [e for e in expected if e["valid"]], [e for e in expected if not e["valid"]]
            warnings = [f"unexpected file left in the run folder: {os.path.basename(u)}" for u in unexpected] + [f"expected output not usable: {os.path.basename(e['path'])} ({e['problem']})" for e in bad]
            adopt_problem = ""
            if adopt and good and not bad:
                try:                                                 # adoption is a completion: the same structural check and the same decision gate as `complete` (it never approves)
                    approval_status = self._gate_outputs(s, name, [e["path"] for e in good])
                except StateError as err:
                    approval_status, adopt_problem = None, str(err)
            if adopt and good and not bad and not adopt_problem:
                for e in good:
                    rec = {"skill": name, "path": e["path"], "at": now(), "label": os.path.basename(e["path"]), "executionId": s.get("executionId"), "approval": approval_status, "sha256": _file_info(e["path"])["sha256"], "bytes": e["bytes"]}
                    s["artifacts"].append(rec)
                    st["artifacts"].append(rec)
                s["approvalStatus"] = approval_status
                s["state"], st["status"] = COMPLETED, IN_PROGRESS
                action, note = "adopted", "recovered: output adopted after interruption"
            else:
                s["state"], s["reason"], st["status"] = STOPPED, "interrupted: no result was recorded", IN_PROGRESS
                action = "stopped"
                if adopt:
                    note = "nothing was adopted: " + (adopt_problem or ("a required file is not usable" if bad else "no expected output was found"))
                else:
                    note = "stopped: run recover again with --adopt only if you want the output found registered, or begin the phase again"
            if st["current"] == name:
                st["current"], st["prompt"] = None, None
            self._log(st, "recover", skill=name, executionId=s.get("executionId"), action=action, idleSeconds=int(idle), forced=bool(force and idle < limit),
                      expected=[os.path.basename(e["path"]) for e in expected], unexpected=[os.path.basename(u) for u in unexpected], reason=note, warnings=warnings)
            if action == "adopted":
                self._log(st, "complete", skill=name, artifacts=[os.path.basename(e["path"]) for e in good], reason=note, validation="adopted by recover --adopt after the files were found valid", facts={})
            if st.get("cancelRequested") and not any(x["state"] == IN_PROGRESS for x in st["skills"].values()):
                self._finalize_cancel(st)
            return {"recovered": True, "skill": name, "action": action, "idleSeconds": int(idle), "message": note, "expected": expected, "unexpected": unexpected, "warnings": warnings}
        return self._mutate(fn)

    @staticmethod
    def _verify_state(st):
        modified, missing, checked, unchecked = [], [], 0, 0
        for a in st.get("artifacts", []):
            if not a.get("sha256"):
                unchecked += 1                                       # recorded before checksums existed
                continue
            checked += 1
            if not os.path.isfile(a["path"]):
                missing.append(a["path"])
            elif sha256_file(a["path"]) != a["sha256"]:
                modified.append(a["path"])
        return {"checked": checked, "unchecked": unchecked, "modified": modified, "missing": missing, "ok": not (modified or missing)}

    def verify(self):
        """Read-only: re-hash every registered artifact that has a checksum and report files that changed or vanished."""
        return self._verify_state(self.load())

    def restore(self):
        """Manual: put back run.json.prev (the last good copy) over a damaged run.json. Refused if the backup is not a valid run record either."""
        prev = self.path + ".prev"
        if not os.path.isfile(prev):
            raise StateError("there is no run.json.prev to restore from")
        Workflow(prev).load()                                        # refuses an invalid or unsupported backup
        tmp = self.path + ".restore.tmp"
        with open(prev, "rb") as src, open(tmp, "wb") as dst:
            dst.write(src.read())
        os.replace(tmp, self.path)
        def fn(st):
            self._log(st, "restored_from_backup", rev=st.get("rev"))
            return {"restored": True, "rev": st.get("rev")}
        return self._mutate(fn)

    def fail(self, skill, error, temporary=False):
        """Record a failure. temporary=True is a problem that can go away (a tool, the network, a locked file): the skill can be retried (`retry`). Otherwise it is final."""
        skill = contract.canonical(skill)
        def fn(st):
            self._active(st)                                          # a finished run cannot be changed (the same guard as block, skip and begin)
            s = self._skill(st, skill)
            if s["state"] == FAILED:                                  # the same failure reported twice is one failure
                return {"failed": skill, "duplicate": True}
            s["state"], st["current"], st["prompt"] = FAILED, None, None
            s["error"] = str(error)
            s["failure"] = {"temporary": bool(temporary), "at": now(), "attempt": s.get("attempt", 1)}
            self._log(st, "fail", skill=skill, error=str(error), temporary=bool(temporary))
            if st.get("cancelRequested") and not any(x["state"] == IN_PROGRESS for x in st["skills"].values()):
                self._finalize_cancel(st)
            return {"failed": skill}
        return self._mutate(fn)

    # ---- views -------------------------------------------------------------------------------------------------
    def view(self):
        """The concise wizard model: current skill, selected inputs, short prompt, warnings, approval request, controls."""
        return self._view_from(self.load())

    def _view_from(self, st):
        cur = st["current"]
        p = st["prompt"] if st["prompt"] and not st["prompt"]["answered"] else None
        active = st["status"] not in WF_TERMINAL
        running = any(s["state"] == IN_PROGRESS for s in st["skills"].values())
        rs = next((n for n, s in st["skills"].items() if s["state"] == IN_PROGRESS), None)
        cs = st["skills"].get(cur) if cur else None
        nxt = cur or self._next_pending(st)
        ns = st["skills"].get(nxt) if nxt else None
        controls = [
            _ctl("go_ahead", "Go Ahead", "▶", "primary", active and bool(p or (ns and ns["state"] in PRESTART)) and not (running and not p),
                 "Continue the current action", "nothing is waiting for a decision" if not (p or ns) else ""),
            _ctl("skip", "Skip", "⏭", "secondary", active and bool(ns) and ns["state"] in (*PRESTART, WAITING),
                 "Skip this skill; completed work is kept and this skill is not marked completed (a skipped required skill leaves the workflow partially completed)", "nothing to skip" if not ns else ""),
            _ctl("finish", "Finish", "✔", "primary-complete", active and not running, "Finish the workflow and show final results; unfinished skills stay unfinished", "a skill is still running" if running else ""),
            _ctl("cancel", "Cancel", "✖", "secondary-visible", active, "Cancel the workflow; everything completed so far is kept", ""),
            _ctl("refresh", "Refresh", "⟳", "secondary", True, "Re-read the current stage; never restarts or re-runs anything", ""),
        ]
        return {"workflow": st["name"], "status": st["status"], "rev": st.get("rev", 0), "currentSkill": cur or nxt,
                "skillState": (cs or ns or {}).get("state"), "inputs": contract.live_inputs(st["inputs"]), "prompt": ({"id": p["id"], "questionId": p.get("questionId"), "kind": p.get("kind", "choice"), "askedAt": p.get("askedAt"), "text": p["text"], "options": p["options"],
                            **({"stage": p["stage"], "details": p.get("details") or []} if p.get("stage") else {})} if p else None),
                "warnings": (p["warnings"] if p else []) + self._input_warnings(st) + self._report_warnings(st), "approvalRequest": p["approval"] if p else None,
                "progress": {n: s["state"] for n, s in st["skills"].items()}, "milestones": {n: contract.milestones(n) for n in st["skills"]}, "controls": controls,
                "health": self._health(st), "heartbeatAt": (st["skills"][rs].get("heartbeatAt") if rs else None), "staleAfterSeconds": (self._stale_after(rs) if rs else None),
                "cancelRequested": bool(st.get("cancelRequested")), "mode": st.get("mode", "e2e"), "runId": st.get("runId"), "project": st.get("project", {}), "outcome": st.get("outcome"),
                "retryable": [n for n, s in st["skills"].items() if s["state"] == FAILED and (s.get("failure") or {}).get("temporary")],
                "traceability": ({k: (st.get("traceability") or {}).get(k) for k in ("status", "summary", "revision", "error", "file", "detail", "artifacts", "runId")} if st.get("traceability") else None),
                "capabilities": self._capabilities(st), "inputValidation": self._validation_summary(st), "chromeCheckpoint": st.get("chromeCheckpoint")}

    @staticmethod
    def _capabilities(st):
        """Per skill: the capability options its contract supports (empty for a skill with none) and the one chosen for this execution. The pane shows exactly these."""
        out = {}
        for n in st["order"]:
            opts = contract.mode_options(n)
            if opts:
                out[n] = {"options": opts, "chosen": Workflow._mode(st, n)}
        return out

    @staticmethod
    def _validation_summary(st):
        """The latest input validation as the pane presents it: per input its source, retrieval status, problems and limitations; plus the verdict. None before it ran."""
        ev = next((h for h in reversed(st.get("history", [])) if h.get("event") == "inputs_validated"), None)
        if not ev:
            return None
        by_id = {i.get("id"): i for i in contract.live_inputs(st["inputs"])}
        rows = []
        for r in ev.get("results", []):
            i = by_id.get(r.get("id"), {})
            state = "login required" if r.get("needsLogin") else "browser needed" if r.get("needsBrowser") else "ok" if r.get("ok") else "invalid"
            rows.append({"id": r.get("id"), "name": r.get("name"), "kind": r.get("kind"), "source": i.get("sourceType") or "", "retrieval": i.get("retrieval") or i.get("status") or "",
                         "state": state, "problems": r.get("problems", []), "limitations": list(i.get("limitations") or []) + list(r.get("notes", []))})
        return {"ok": bool(ev.get("ok")), "inputs": rows, "ready": ev.get("ready", []), "eligible": ev.get("eligible", {})}

    @staticmethod
    def _input_warnings(st):
        """Inputs changed after a phase finished: that phase's output may not reflect them. Nothing is re-run and no state changes."""
        changed = st.get("inputsChangedAt")
        if not changed:
            return []
        out = []
        for name, sk in st["skills"].items():
            if sk["state"] != COMPLETED:
                continue
            done = [h.get("at", "") for h in st["history"] if h.get("event") == "complete" and h.get("skill") == name]
            if done and max(done) < changed:
                out.append(f"Inputs changed after {name} completed: its output may not reflect them.")
        return out

    @staticmethod
    def _report_warnings(st):
        """The run report could not be replaced because another program (usually Excel) has it open: say so once and plainly. It updates itself at the next step after it is closed."""
        rp = (st.get("report") or {}).get("path")
        err = (rp + ".error.txt") if rp else ""
        try:
            with open(err, encoding="utf-8") as h:
                text = h.read()
        except (OSError, TypeError):
            return []
        if re.search(r"Access is denied|used by another process|Permission denied|WinError (5|32)", text, re.I):
            return ["The run report is open in another program (Excel), so it could not be updated. Close it: it refreshes automatically at the next step."]
        return []

    def edit_input(self, action, spec=None, input_id=None):
        """Add, remove or replace one input, or mark/clear the authoritative one. Minimal on purpose: it edits the `inputs` list only. A removed input is
        kept (flagged `removed`) so history stays truthful; phases that already finished are not re-run, they only get a warning (see _input_warnings)."""
        def fn(st):
            self._active(st)
            if action not in ("add", "remove", "replace", "authority", "clear-authority"):
                raise StateError("input action must be add, remove, replace, authority or clear-authority")
            if action in ("add", "remove", "replace") and any(s["state"] == IN_PROGRESS for s in st["skills"].values()):
                raise StateError("inputs cannot be changed while a skill is running: wait for it to finish or cancel it")
            ins = st["inputs"]

            def find(i):
                x = next((v for v in ins if v.get("id") == i), None)
                if x is None:
                    raise StateError(f"no input {i} in this workflow")
                if x.get("removed"):
                    raise StateError(f"input {i} was already removed")
                return x

            def retire(x):
                x["removed"], x["removedAt"] = True, now()
                x.pop("authoritative", None)
                for d in ins:                                   # a duplicate of the removed input becomes the live one
                    if d.get("duplicateOf") == x["id"] and not d.get("removed"):
                        d.pop("duplicateOf")
                        break
            if action == "add":
                if not isinstance(spec, dict):
                    raise StateError("add needs an input")
                new = _number_inputs([_short_input(spec)], ins)[0]
                ins.append(new)
                target = new["id"]
            elif action == "remove":
                x = find(input_id)
                retire(x)
                target = x["id"]
            elif action == "replace":
                if not isinstance(spec, dict):
                    raise StateError("replace needs the new input")
                old = find(input_id)
                retire(old)
                new = _number_inputs([_short_input(spec)], ins)[0]
                new["replaces"], old["replacedBy"] = old["id"], new["id"]
                ins.append(new)
                target = new["id"]
            else:
                x = find(input_id)
                if action == "authority":
                    x["authoritative"] = True
                else:
                    x.pop("authoritative", None)
                target = x["id"]
            if action in ("add", "remove", "replace"):
                st["inputsChangedAt"] = now()
            self._log(st, "input", action=action, input=target)
            return {"action": action, "input": target, "inputs": contract.live_inputs(ins)}
        return self._mutate(fn)

    def attach_extraction(self, input_id, path, sha256):
        """Record where the ONE extraction of an input was kept (the extracted-input artifact of this run) and its SHA-256. Content is never stored in the run record."""
        def fn(st):
            x = next((v for v in st["inputs"] if v.get("id") == input_id), None)
            if x is None:
                raise StateError(f"no input {input_id} in this workflow")
            x["extractedPath"], x["extractedSha256"] = os.path.abspath(path), sha256
            self._log(st, "input_extracted", input=input_id)
            return {"input": input_id, "extractedPath": x["extractedPath"]}
        return self._mutate(fn)

    def _results(self, st):
        return {"workflow": st["name"], "states": {n: s["state"] for n, s in st["skills"].items()},
                "artifacts": st["artifacts"], "approvals": [{"skill": n, **a} for n, s in st["skills"].items() for a in s["approvals"]],
                "historyEvents": len(st["history"]), "outcome": st.get("outcome")}

    @staticmethod
    def _skill(st, name):
        name = contract.canonical(name)
        if name not in st["skills"]:
            raise StateError(f"{name} is not part of this workflow")
        return st["skills"][name]

    @staticmethod
    def _next_pending(st):
        for n in st["order"]:
            if st["skills"][n]["state"] in (*PRESTART, WAITING):
                return n
        return None


# What a run records about each input: identity, freshness and retrieval outcome. Never content, never a credential, never a query string.
# All optional and additive: run files without them (every earlier run) load and behave exactly as before.
INPUT_KEEP = ("name", "artifactType", "status", "urlStatus", "format", "sourceType", "sourceKey", "location", "sha256", "remoteVersion", "bytes", "modifiedAt",
              "extractedAt", "parserVersion", "cacheStatus", "cacheKey", "freshness", "retrieval", "duplicateOf", "authoritative", "removed", "removedAt",
              "replaces", "replacedBy", "extractedPath", "extractedSha256")


def _short_input(i):
    if isinstance(i, str):
        return {"name": i}
    out = {k: i[k] for k in INPUT_KEEP if k in i}
    lim = i.get("limitations")
    if lim:
        try:
            from .fetchers import redact
        except ImportError:                                  # pragma: no cover
            redact = str
        out["limitations"] = [redact(str(x))[:200] for x in list(lim)[:5]]
    return out


def _number_inputs(items, existing=()):
    """Give each new input a stable run-local id (IN-001...) and flag one that repeats a live input's source (`duplicateOf`)."""
    nums = [int(x["id"][3:]) for x in existing if str(x.get("id", "")).startswith("IN-") and str(x["id"])[3:].isdigit()]
    n = max(nums + [0])
    seen = {x["sourceKey"]: x["id"] for x in existing if x.get("sourceKey") and not x.get("removed") and not x.get("duplicateOf")}
    out = []
    for item in items:
        n += 1
        item = dict(item, id=f"IN-{n:03d}")
        key = item.get("sourceKey")
        if key and key in seen:
            item["duplicateOf"] = seen[key]
        elif key:
            seen[key] = item["id"]
        out.append(item)
    return out


def _ctl(cid, label, icon, style, enabled, tooltip, why_disabled):
    return {"id": cid, "label": f"{icon} {label}", "style": style, "enabled": bool(enabled), "tooltip": tooltip,
            "disabledReason": "" if enabled else why_disabled}


def outcome_of(st):
    """The accurate end state of a workflow, from the backend's own phase states and the contract's mandatory phases."""
    sk = st["skills"]
    ids = [n for n in st["order"] if n in sk]
    pick = lambda *states: [n for n in ids if sk[n]["state"] in states]
    completed, failed, skipped, blocked = pick(COMPLETED), pick(FAILED), pick(SKIPPED), pick(BLOCKED)
    stopped, unfinished = pick(STOPPED, CANCELLED), pick(NOT_STARTED, READY, WAITING, IN_PROGRESS)
    mandatory = [n for n in ids if sk[n]["required"]]
    mand_open = [n for n in mandatory if sk[n]["state"] != COMPLETED]
    if any(n in failed for n in mandatory):
        status = FAILED
    elif not completed:
        status = BLOCKED if blocked else (FAILED if failed else CANCELLED)   # nothing was completed
    elif mand_open:
        status = BLOCKED if any(n in blocked for n in mand_open) and not [n for n in mand_open if n not in blocked] else PARTIALLY_COMPLETED
    elif failed or unfinished or stopped:
        status = PARTIALLY_COMPLETED
    else:
        status = COMPLETED
    drafts = [n for n in completed if Workflow.approval_status(sk[n]) == "DRAFT"]          # completed on an explicit Go ahead as draft: finished, but NOT approved
    skipped_required = [n for n in skipped if sk[n]["required"]]
    return {"status": status, "completed": completed, "failed": failed, "skipped": skipped, "blocked": blocked, "stopped": stopped,
            "unfinished": unfinished, "mandatoryIncomplete": mand_open, "mode": st.get("mode", "e2e"),
            "draftCompleted": drafts, "skippedRequired": skipped_required,
            "approval": ("DRAFT" if drafts else "APPROVED" if any(Workflow.approval_status(sk[n]) == "APPROVED" for n in completed) else "NONE")}


def artifact_path(folder, base, ext):
    """Fresh timestamped output path `<base>_YYYY-MM-DD_HH-MM-SS[_NN].<ext>`: never an existing file."""
    os.makedirs(folder, exist_ok=True)
    ext = ext.lstrip(".")
    p = os.path.join(folder, f"{base}_{stamp()}.{ext}")
    n = 2
    while os.path.exists(p):
        p = os.path.join(folder, f"{base}_{stamp()}_{n:02d}.{ext}")
        n += 1
    return p
