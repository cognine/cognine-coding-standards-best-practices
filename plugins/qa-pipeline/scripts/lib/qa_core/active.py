"""The ACTIVE-RUN POINTER `<project root>/outputs/.active-run.json`: written after every saved change of a run so that any viewer (the Editor-area view of the
companion VS Code extension, the terminal wizard) can follow the run that is really executing from the same file, without parsing shell commands.
It holds only where the run is, never a copy of its state: run.json stays the one record. An older run never takes the pointer back from a newer OPEN one
(for example a parent E2E run that records a linked child run); a newer run that ended or was abandoned releases it, and `resume` always repoints. Every write is atomic and never raises into a workflow transition."""
import json
import os

POINTER = ".active-run.json"


def root_of(output_dir):
    """The project root of a run's folder: `<root>/outputs` (flat layout), a day folder `<root>/outputs/<Mon-YYYY>/<DD-Mon>` (layout.py) or the legacy run folder
    `<root>/outputs/<day>/<run>`; None for other layouts. The pointer always stays at `<root>/outputs/.active-run.json`."""
    if not output_dir:
        return None
    d = os.path.abspath(output_dir)
    if os.path.basename(d) == "outputs":
        return os.path.dirname(d)
    outs = os.path.dirname(os.path.dirname(d))
    return os.path.dirname(outs) if os.path.basename(outs) == "outputs" else None


def read(root):
    try:
        with open(os.path.join(root, "outputs", POINTER), encoding="utf-8-sig") as h:
            d = json.load(h)
        return d if isinstance(d, dict) and isinstance(d.get("file"), str) else None
    except (OSError, ValueError):
        return None


ENDED = ("COMPLETED", "PARTIALLY_COMPLETED", "BLOCKED", "STOPPED", "CANCELLED", "FAILED")
RELEASE_AFTER_SECONDS = 1800       # a pointer whose run has not been written to for this long no longer holds the pointer (it is the same limit after which a run shows as STALE)


def _released(cur):
    """True when the run the pointer names no longer holds it: it ended (completed, cancelled or abandoned), its file is gone, or nobody has written to it for a long time."""
    import datetime
    if not cur.get("active") or not os.path.isfile(cur["file"]):
        return True
    try:
        idle = (datetime.datetime.now() - datetime.datetime.fromisoformat(cur.get("updatedAt") or cur.get("createdAt"))).total_seconds()
    except (TypeError, ValueError):
        return False
    return idle >= RELEASE_AFTER_SECONDS


def write(run_file, st, force=False):
    """Point the viewers at this run. A run that is still open and newer keeps the pointer against an OLDER run's writes (a parent recording its child), unless that holder has released it
    (ended, abandoned, gone, or idle for a long time), or `force` (the person resumed this run)."""
    root = root_of(st.get("outputDir"))
    if not root:
        return None
    try:
        cur = read(root)
        if cur and not force and os.path.normcase(cur["file"]) != os.path.normcase(os.path.abspath(run_file)) and str(cur.get("createdAt") or "") > str(st.get("createdAt") or "") and not _released(cur):
            return None
        path = os.path.join(root, "outputs", POINTER)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as h:
            json.dump({"file": os.path.abspath(run_file), "runId": st.get("runId"), "mode": st.get("mode", "e2e"), "status": st.get("status"), "rev": st.get("rev", 0),
                       "active": st.get("status") not in ENDED,   # the pointer says whether the run is live; ended runs stay on disk as history
                       "createdAt": st.get("createdAt"), "updatedAt": st.get("updatedAt"), "skills": list(st.get("order") or [])}, h, indent=2)
        os.replace(tmp, path)
        return path
    except OSError:
        return None
