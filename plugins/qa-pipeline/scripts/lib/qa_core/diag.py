"""One-line structured diagnostics for the engine (R-21).

The command line prints JSON on stdout for the model and the pane to read, so diagnostics go to STDERR as one JSON object per line:
    {"ts": "...", "level": "warn", "component": "state", "event": "report_refresh_failed", "error": "..."}
  * warn(...)   always written: something failed that matters and was not fatal (a report that could not be rebuilt, a backup that could not be kept).
  * debug(...)  written only when QA_LOG_LEVEL=debug: best-effort housekeeping that failed quietly on purpose (a file open in Excel could not be archived, a lock file already gone).
  * QA_LOG_FILE=<path> also appends every written line to that file, so a support session can attach it.
Nothing here ever raises: a diagnostic must not turn into a second failure. Standard library only."""
import datetime
import json
import os
import sys


def _emit(level, component, event, fields):
    rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "level": level, "component": component, "event": event}
    rec.update({k: v for k, v in fields.items() if v is not None})
    line = json.dumps(rec, ensure_ascii=False, default=str)
    try:
        print(line, file=sys.stderr)
    except (OSError, ValueError):                   # stderr is closed or detached (a hook with no console): there is nowhere left to report to
        pass
    path = os.environ.get("QA_LOG_FILE", "").strip()
    if path:
        try:
            with open(path, "a", encoding="utf-8") as h:
                h.write(line + "\n")
        except OSError:                             # the log file itself cannot be written: the stderr line above already carries the message
            pass


def warn(component, event, **fields):
    _emit("warn", component, event, fields)


def debug(component, event, **fields):
    if os.environ.get("QA_LOG_LEVEL", "").strip().lower() == "debug":
        _emit("debug", component, event, fields)
