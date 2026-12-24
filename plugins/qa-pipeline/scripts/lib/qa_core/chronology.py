"""Generic evidence chronology checks: a timestamp that cannot be true is reported, never accepted silently.

Nothing here knows a project, a document or a tool. Timestamps are the naive local ISO strings the backend writes (seconds), or any ISO-8601 value.
Every function returns a list of plain-English problems (empty = consistent); none of them changes the evidence.
"""
import datetime

TOLERANCE_S = 30           # clock skew and a slow save: half a minute of slack before two times are called contradictory


def parse(value):
    """A datetime (naive, local) or None. Accepts ISO strings with or without a zone/'Z', and epoch seconds or milliseconds."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        v = float(value) / (1000.0 if value > 1e11 else 1.0)
        try:
            return datetime.datetime.fromtimestamp(v)
        except (OverflowError, OSError, ValueError):
            return None
    try:
        d = datetime.datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is not None:
        d = d.astimezone().replace(tzinfo=None)
    return d


def _later(a, b, slack=TOLERANCE_S):
    return a is not None and b is not None and (a - b).total_seconds() > slack


def check_evidence(opened_at, written_at=None, now=None, captured=()):
    """Browser/evidence file: the page cannot be opened after the file recording it was written, in the future, or after a capture that is part of it.
    written_at: when the evidence file was written (datetime, ISO string or epoch); captured: capture times found inside the evidence (e.g. screenshots)."""
    problems = []
    opened, written = parse(opened_at), parse(written_at)
    now = parse(now) or datetime.datetime.now()
    if opened_at not in (None, "") and opened is None:
        problems.append(f"openedAt {opened_at!r} is not a readable time")
        return problems
    if opened is None:
        return problems
    if _later(opened, now):
        problems.append(f"openedAt {opened.isoformat(timespec='seconds')} is in the future")
    if _later(opened, written):
        problems.append(f"openedAt {opened.isoformat(timespec='seconds')} is later than the evidence file's own write time {written.isoformat(timespec='seconds')}")
    for c in captured:
        cd = parse(c)
        if _later(opened, cd):
            problems.append(f"openedAt {opened.isoformat(timespec='seconds')} is later than a capture taken at {cd.isoformat(timespec='seconds')}")
            break
    return problems


def check_run(st):
    """Run record: events in order, nothing before the run existed, a phase's files and completion not before its start, one execution id per execution."""
    problems = []
    created = parse(st.get("createdAt"))
    last, last_seq = None, None
    for h in st.get("history") or []:
        at = parse(h.get("at"))
        if at is None:
            continue
        if created and _later(created, at, 0) and h.get("event") not in ("input",):
            problems.append(f"event #{h.get('seq')} ({h.get('event')}) at {at.isoformat(timespec='seconds')} is before the run was created")
        if last and _later(last, at, 0):
            problems.append(f"event #{h.get('seq')} ({h.get('event')}) at {at.isoformat(timespec='seconds')} is earlier than event #{last_seq}")
        last, last_seq = at, h.get("seq")
    for name, s in (st.get("skills") or {}).items():
        begin = next((parse(h.get("at")) for h in st.get("history") or [] if h.get("event") == "begin" and h.get("skill") == name), None)
        for p in s.get("produced") or []:
            if begin and _later(begin, parse(p.get("at")), 0):
                problems.append(f"{name}: produced file {p.get('path', '').rsplit(chr(92), 1)[-1]} is stamped before the phase began")
        ex = s.get("executionId")
        if ex:
            for h in st.get("history") or []:
                if h.get("event") == "activity" and h.get("skill") == name and h.get("executionId") not in (ex, None):
                    problems.append(f"{name}: activity {h.get('eventId')} carries execution id {h.get('executionId')!r}, not {ex!r}")
                    break
    for i in st.get("inputs") or []:
        ex_at = parse(i.get("extractedAt"))
        if ex_at and created and _later(created, ex_at, 3600):
            problems.append(f"input {i.get('name')} was extracted more than an hour before the run was created: it may be stale")
    return problems
