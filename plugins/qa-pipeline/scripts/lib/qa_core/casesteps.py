"""The steps of a test case, read the same way by every consumer (run report, readable copies, records, test data, Playwright).

A test case may carry its steps in any of the shapes the skills and supplied files use:
  * text with one step per line, numbered or not ("1. Open ...\\n2. Click ...");
  * a list of step texts (["Open ...", "Click ..."]);
  * a list of step objects ({"step"|"action"|"description": ..., "expected"|"expectedResult": ..., "data"|"testData": ...}).
The expected result may be ONE text for the whole case, or a list with one entry per step.

Nothing is invented: a step without its own expected result has an empty one, and a case-level expected result that is not split per step is shown once,
on the last step (the outcome the steps lead to). Numbering a source already wrote ("1. ", "Step 2:") is removed and the steps are renumbered in their order,
so a step is never numbered twice ("1. 1. Open ...").
"""
import re

_NUMBER = re.compile(r"^\s*(?:step\s*)?\d+\s*[.):\-]\s*", re.I)
_ACTION_KEYS = ("step", "action", "description", "text", "stepAction", "instruction")
_EXPECTED_KEYS = ("expected", "expectedResult", "expectedOutput", "expected_result", "result")
_DATA_KEYS = ("data", "testData", "input")


def _text(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "; ".join(t for t in (_text(x) for x in v) if t)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {_text(x)}" for k, x in v.items() if _text(x))
    return re.sub(r"[ \t]+", " ", str(v)).strip()


def _strip_number(s):
    prev = None
    while prev != s:                       # "1. 1. Open" -> "Open"
        prev, s = s, _NUMBER.sub("", s, count=1)
    return s.strip()


def _first(d, keys):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, "", [], {}):
            return d[k]
    return None


def _split_text(t):
    """A block of step text -> its steps. Lines are steps; a single line holding several numbered steps ("1. Open 2. Click") is split at the numbers."""
    lines = [x.strip() for x in str(t or "").splitlines() if x.strip()]
    if len(lines) == 1:
        parts = re.split(r"(?:(?<=\s)|^)(?=\d+\s*[.)]\s+\S)", lines[0])
        parts = [p.strip() for p in parts if p.strip()]
        if len(parts) > 1 and all(_NUMBER.match(p) for p in parts):
            lines = parts
    return lines


def step_rows(case):
    """-> [{"n": 1, "action": str, "expected": str, "data": str}] in the case's own order. Empty when the case states no step."""
    if not isinstance(case, dict):
        return []
    raw = case.get("steps")
    if raw in (None, "", []):
        raw = _first(case, ("testSteps", "procedure", "stepDetails"))
    rows = []
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, dict):
                action = _strip_number(_text(_first(item, _ACTION_KEYS)))
                rows.append({"action": action, "expected": _text(_first(item, _EXPECTED_KEYS)), "data": _text(_first(item, _DATA_KEYS))})
            else:
                for line in _split_text(_text(item)) or [""]:
                    rows.append({"action": _strip_number(line), "expected": "", "data": ""})
    elif raw not in (None, ""):
        rows = [{"action": _strip_number(x), "expected": "", "data": ""} for x in _split_text(raw)]
    rows = [r for r in rows if r["action"] or r["expected"]]
    exp = _first(case, _EXPECTED_KEYS)
    if isinstance(exp, (list, tuple)):
        per = [_strip_number(_text(x)) for x in exp]
        for i, e in enumerate(per):
            if i < len(rows):
                rows[i]["expected"] = rows[i]["expected"] or e
            elif e:
                rows.append({"action": "", "expected": e, "data": ""})
    elif exp not in (None, "") and not any(r["expected"] for r in rows):
        lines = [_strip_number(x) for x in _split_text(exp)]
        if rows and len(lines) == len(rows) > 1 and all(_NUMBER.match(x) for x in _split_text(exp)):
            for r, e in zip(rows, lines):                      # "1. ... 2. ..." expected results that match the steps one for one
                r["expected"] = e
        elif rows:
            rows[-1]["expected"] = _text(exp)
        else:
            rows.append({"action": "", "expected": _text(exp), "data": ""})
    for i, r in enumerate(rows, 1):
        r["n"] = i
    return rows


def steps_text(case_or_steps):
    """The steps as numbered lines ("1. Open ...\\n2. Click ..."): never a Python list literal."""
    case = case_or_steps if isinstance(case_or_steps, dict) and ("steps" in case_or_steps or "testSteps" in case_or_steps) else {"steps": case_or_steps}
    return "\n".join(f"{r['n']}. {r['action']}" for r in step_rows({"steps": case.get("steps", case.get("testSteps"))}) if r["action"])


def expected_text(case):
    """The case's expected result as text: per-step results numbered like their steps, else the one stated result."""
    rows = step_rows(case)
    per = [r for r in rows if r["expected"]]
    if len(per) > 1:
        return "\n".join(f"{r['n']}. {r['expected']}" for r in per)
    if per:
        return per[0]["expected"]
    return _text(_first(case, _EXPECTED_KEYS)) if isinstance(case, dict) else ""
