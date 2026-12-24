"""Where a run's files live: `<project root>/outputs/<Mon-YYYY>/<DD-Mon>/` (for example outputs/Dec-2026/16-Dec/), the day the RUN STARTED.

ONE source of truth for the folder layout. Every file of a run (its record run_<time>_<id>.json, the run report, the skill outputs, the traceability record,
pasted input) goes into the run's day folder; a run that passes midnight stays in the folder of its first day. There is no per-run folder: inside a day the
files are told apart by their own timestamped names, and every listing the plugin shows is ordered newest first by the time the file was written.

Month names are fixed English abbreviations (never the machine's locale), so the same run always maps to the same folder on every machine.
Runs written before this layout sit directly in outputs/ (the flat layout); they stay readable, and `qa_core.py migrate-outputs` moves them."""
import datetime
import glob
import os
import re

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MONTH_DIR = re.compile(r"^(%s)-(\d{4})$" % "|".join(MONTHS))
DAY_DIR = re.compile(r"^(\d{2})-(%s)$" % "|".join(MONTHS))
OUTPUTS = "outputs"
RUN_RECORD = re.compile(r"^run_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_[0-9a-f]+\.json$", re.I)


def folder_names(when):
    """('Dec-2026', '16-Dec') for a datetime or date."""
    return f"{MONTHS[when.month - 1]}-{when.year:04d}", f"{when.day:02d}-{MONTHS[when.month - 1]}"


def day_dir(outputs, when=None):
    """The day folder below an outputs folder for `when` (default: now). Not created."""
    month, day = folder_names(when or datetime.datetime.now())
    return os.path.join(outputs, month, day)


def is_day_dir(path):
    """True for <...>/outputs/<Mon-YYYY>/<DD-Mon> whose month and day names agree."""
    d = os.path.normpath(os.path.abspath(path))
    day, month, outs = os.path.basename(d), os.path.basename(os.path.dirname(d)), os.path.basename(os.path.dirname(os.path.dirname(d)))
    md, dd = MONTH_DIR.match(month), DAY_DIR.match(day)
    return bool(md and dd and md.group(1) == dd.group(2) and outs.lower() == OUTPUTS)


def outputs_of(path):
    """The outputs folder a run folder or file belongs to: itself (flat layout), or two levels up from a day folder. None for any other place."""
    d = os.path.normpath(os.path.abspath(path))
    if os.path.basename(d).lower() == OUTPUTS:
        return d
    if is_day_dir(d):
        return os.path.dirname(os.path.dirname(d))
    return None


def day_dirs(outputs):
    """Every day folder below an outputs folder (sorted by name; order is not chronological, callers sort by time)."""
    out = []
    for m in glob.glob(os.path.join(glob.escape(outputs), "*")):
        if os.path.isdir(m) and MONTH_DIR.match(os.path.basename(m)):
            out += [d for d in glob.glob(os.path.join(glob.escape(m), "*")) if os.path.isdir(d) and is_day_dir(d)]
    return sorted(out)


def run_folders(outputs):
    """The folders that can hold run records: the outputs folder itself (flat layout, before migration) and every day folder."""
    return [outputs] + day_dirs(outputs)


def find(outputs, pattern):
    """Files matching a glob pattern (a name pattern, no folder) in the outputs folder and every day folder, NEWEST FIRST by modification time."""
    rows = []
    for folder in run_folders(outputs):
        rows += glob.glob(os.path.join(glob.escape(folder), pattern))
    return sorted(set(rows), key=_mtime, reverse=True)


def run_records(outputs):
    """Every run record (run_<date>_<time>_<id>.json) of the outputs folder and its day folders, newest first. The archive (run-archive/) is not a run folder."""
    return [p for p in find(outputs, "run_*.json") if RUN_RECORD.match(os.path.basename(p))]


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0.0
