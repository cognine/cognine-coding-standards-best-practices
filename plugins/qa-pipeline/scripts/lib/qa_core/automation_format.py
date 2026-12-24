"""The automation-ready test case format: the ONE definition shared by the Playwright skill, its CLI gate and the template the person fills in.

Why: generated or supplied test cases do not say which cases the business approved for automation. Playwright generation must never guess that, so before a suite is
generated the supplied cases are checked against this format; when they do not fit, a pre-filled Excel template is written for the person to complete, and the skill asks
them to return it. Nothing is decided on the person's behalf: the decision columns stay empty in the template unless the source already states them.

The format follows the reference workbook the business uses (one test case per row; steps and expected results numbered in one cell):
  Test Case ID | Test Case Title | Module | Scenario ID | Preconditions | Test Steps | Expected Result | Automation Priority | Playwright Feasibility | Automation Type |
  Automation Notes | Status | Automation Candidate | Source Rows

A case is automation-ready when it states an id, a title, its steps, its expected result, a Status and an Automation Candidate (Y/N). Only Status = Approved with
Automation Candidate = Y is automated; any other complete row is a manual test, listed with its reason. Columns are matched by meaning (case, spaces and punctuation are
ignored, and a JSON export's own keys such as `automationCandidate` count), so a file in another tool's layout that states the same facts is accepted.
"""
import os
import re

from .playwright_gen import _APPROVED, _YES, _field

COLUMNS = ["Test Case ID", "Test Case Title", "Module", "Scenario ID", "Preconditions", "Test Steps", "Expected Result", "Automation Priority", "Playwright Feasibility",
           "Automation Type", "Automation Notes", "Status", "Automation Candidate", "Source Rows"]
REQUIRED = ("Test Case ID", "Test Case Title", "Test Steps", "Expected Result", "Status", "Automation Candidate")
RECOMMENDED = ("Module", "Scenario ID", "Preconditions", "Automation Priority", "Playwright Feasibility", "Automation Type", "Automation Notes")

# Dropdown values. Priority, feasibility and type are the values the reference workbook uses; "No" (feasibility), "Draft"/"Rejected" (status) and "N" (candidate) are
# added because a row must be able to say "not automated" and "not approved". Extend here, in one place, when the business adds a value.
ALLOWED = {"Automation Priority": ["High", "Medium", "Conditional"],
           "Playwright Feasibility": ["Yes", "Partial", "No"],
           "Automation Type": ["Playwright UI", "API-assisted / hybrid", "UI + controlled auth/API setup", "UI + API/DB test setup", "UI + mailbox/API integration",
                               "Playwright + accessibility tooling"],
           "Status": ["Approved", "Draft", "Rejected"],
           "Automation Candidate": ["Y", "N"]}
_NO = ("n", "no", "false", "0")

# Where each column's value is found on a loaded record: the record's own normalised attribute first, then the source column / JSON key names it may carry.
_ALIASES = {"Test Case ID": ("testcaseid", "tcid", "id"), "Test Case Title": ("testcasetitle", "title", "name"), "Module": ("module", "feature", "featurename", "epic"),
            "Scenario ID": ("scenarioid", "scenario"), "Preconditions": ("preconditions", "precondition", "prerequisite", "prerequisites", "pre"),
            "Test Steps": ("teststeps", "steps"), "Expected Result": ("expectedresult", "expectedresults", "expected", "expectedoutput"),
            "Automation Priority": ("automationpriority",), "Playwright Feasibility": ("playwrightfeasibility", "feasibility"),
            "Automation Type": ("automationtype",), "Automation Notes": ("automationnotes",), "Status": ("status", "approvalstatus"),
            "Automation Candidate": ("automationcandidate", "uiautomationcandidate", "automatable"), "Source Rows": ("sourcerows", "sourcerow")}
_ATTR = {"Test Case ID": "id", "Test Case Title": "title", "Test Steps": "steps", "Expected Result": "expected", "Preconditions": "pre"}

HOW_TO_FILL = [
    ("Test Case ID", "Yes", "The case's own id, unique in the file (keep the id the test case skill gave it).", ""),
    ("Test Case Title", "Yes", "One line starting with \"Verify ...\".", ""),
    ("Module", "Recommended", "The module or feature the case belongs to; tests are grouped by it.", ""),
    ("Scenario ID", "Recommended", "The scenario the case comes from, when there is one.", ""),
    ("Preconditions", "Recommended", "The state the system must be in before step 1 (data, role). No environment set-up.", ""),
    ("Test Steps", "Yes", "Numbered steps in ONE cell: \"1. ...\" then \"2. ...\" on new lines (Alt+Enter).", ""),
    ("Expected Result", "Yes", "Numbered to match the steps: result 1 is what step 1 shows.", ""),
    ("Automation Priority", "Recommended", "How soon to automate it.", ", ".join(ALLOWED["Automation Priority"])),
    ("Playwright Feasibility", "Recommended", "Can Playwright check it through the UI? Partial = part of it needs an API, database or mailbox.", ", ".join(ALLOWED["Playwright Feasibility"])),
    ("Automation Type", "Recommended (when Candidate is Y)", "How it will be automated.", ", ".join(ALLOWED["Automation Type"])),
    ("Automation Notes", "Optional", "Anything the automation engineer must know (test accounts, data set-up, what stays manual).", ""),
    ("Status", "Yes", "Only Approved cases are automated.", ", ".join(ALLOWED["Status"])),
    ("Automation Candidate", "Yes", "Y = automate it; N = keep it manual.", ", ".join(ALLOWED["Automation Candidate"])),
    ("Source Rows", "Optional", "Where the case came from (sheet and rows), for traceability.", ""),
]


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _text(v):
    """A cell value: lists (steps, expected results) become numbered lines in one cell."""
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        items = [_text(x) for x in v if _text(x)]
        return "\n".join(x if re.match(r"^\d+[.)]\s", x) else f"{i}. {x}" for i, x in enumerate(items, 1))
    if isinstance(v, dict):
        return str(v.get("text") or v.get("action") or v.get("step") or v.get("expected") or "")
    return str(v).strip()


def value(c, column):
    """The value a record states for one template column ('' when it states none)."""
    attr = _ATTR.get(column)
    if attr and _text(c.get(attr)):
        return _text(c.get(attr))
    got = _field(c, *_ALIASES[column])
    return _text(got) if got is not None else ""


def _candidate(v):
    low = str(v or "").strip().lower()
    return "Y" if low in _YES else ("N" if low in _NO else None)


HELPER_SHEETS = ("how to fill", "what to fix")          # the template's own guidance sheets: never test cases


def test_cases(records):
    """The records that are test cases, whatever the file is called: a record typed test-case, or a row whose own columns hold test steps AND an expected result
    (a filled template saved under any name). The template's guidance sheets are left out. Returns copies typed 'test-case'; the input is not changed."""
    out = []
    for c in records or ():
        sheet = str((c.get("ref") or {}).get("sheet") or "").strip().lower()
        if sheet in HELPER_SHEETS:
            continue
        keys = {_norm(k) for k in (c.get("fields") or {})}
        by_columns = bool(keys & set(_ALIASES["Test Steps"])) and bool(keys & set(_ALIASES["Expected Result"]))
        if c.get("type", "test-case") == "test-case" or by_columns:
            out.append({**c, "type": "test-case"})
    return out


def check(cases):
    """-> {ready, cases, automate, manual, problems, missingColumns, recommendedMissing, rows}. `ready` is True only when every test case states the required columns
    with usable values. Never decides a missing Status or Candidate."""
    tcs = test_cases(cases)
    rows, automate, manual, problems = [], [], [], []
    stated = {col: False for col in COLUMNS}
    for c in tcs:
        row = {col: value(c, col) for col in COLUMNS}
        for col in COLUMNS:
            stated[col] = stated[col] or bool(row[col])
        cid = row["Test Case ID"] or "(no id)"
        own = [f"{col} is empty" for col in REQUIRED if not row[col] and col not in ("Status", "Automation Candidate")]
        if not row["Status"]:
            own.append("Status is not stated (Approved, Draft or Rejected)")
        cand = _candidate(row["Automation Candidate"])
        if not row["Automation Candidate"]:
            own.append("Automation Candidate is not stated (Y or N)")
        elif cand is None:
            own.append(f"Automation Candidate is '{row['Automation Candidate']}', not Y or N")
        if own:
            problems.append({"id": cid, "problems": own})
        elif row["Status"].lower() in _APPROVED and cand == "Y":
            automate.append(cid)
        else:
            manual.append({"id": cid, "reason": f"Status {row['Status']}, Automation Candidate {cand}: manual test"})
        rows.append(row)
    missing = [col for col in REQUIRED if not stated[col]] if tcs else list(REQUIRED)
    return {"ready": bool(tcs) and not problems, "cases": len(tcs), "automate": automate, "manual": manual, "problems": problems,
            "missingColumns": missing, "recommendedMissing": [col for col in RECOMMENDED if tcs and not stated[col]], "rows": rows,
            "note": "" if tcs else "no test case could be read from the supplied input"}


def _writer():
    """The plugin's own stdlib OOXML writer (scripts/build_run_report.py), loaded by file path: putting the scripts folder on sys.path would let the
    qa_core.py script shadow this qa_core package."""
    import importlib.util
    import sys
    if "build_run_report" in sys.modules:
        return sys.modules["build_run_report"]
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "build_run_report.py")
    spec = importlib.util.spec_from_file_location("build_run_report", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules["build_run_report"] = mod
    return mod


def write_template(result, out_dir, stamp, source_name=""):
    """Writes ONE workbook `automation-ready-testcases_<stamp>.xlsx` into `out_dir`: sheet 'Test Cases' pre-filled with what the source states (the decision
    columns only where the source already states a valid value), sheet 'How to fill', and sheet 'What to fix' listing every case's problems. Returns its path.
    Never overwrites: a second call in the same second gets a suffix."""
    brr = _writer()
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"automation-ready-testcases_{stamp}.xlsx")
    n = 2
    while os.path.exists(path):
        path = os.path.join(out_dir, f"automation-ready-testcases_{stamp}_{n}.xlsx")
        n += 1
    body = []
    for r in result["rows"]:
        row = dict(r)
        for col, allowed in ALLOWED.items():                          # a decision value is kept only when it is one of the allowed values; otherwise the person chooses
            v = row[col] if col != "Automation Candidate" else (_candidate(row[col]) or "")
            row[col] = next((a for a in allowed if a.lower() == str(v).lower()), "")
        body.append([row[col] for col in COLUMNS])
    last = max(len(body) + 1, 2) + 500                                # room for cases the person adds
    letter = {col: brr.col(i) for i, col in enumerate(COLUMNS)}
    validations = [{"sqref": f"{letter[col]}2:{letter[col]}{last}", "list": vals} for col, vals in ALLOWED.items()]
    cases_sheet = ("Test Cases", [COLUMNS] + body, None, None, {"filter": True, "validations": validations})
    how = [["Column", "Required", "What to write", "Allowed values"]] + [list(x) for x in HOW_TO_FILL] + [
        ["", "", "", ""],
        ["Rules", "", "One test case per row. Do not rename, reorder or delete the headers. Only rows with Status = Approved AND Automation Candidate = Y are automated; "
                       "every other complete row is listed as a manual test. A row with a required column empty is listed back to you and nothing is generated until it is fixed.", ""],
        ["When done", "", "Save the file (keep it .xlsx) and tell the workflow it is ready; it is checked again before the suite is generated.", ""]]
    fix = [["Test Case ID", "What to fix"]] + [[p["id"], "; ".join(p["problems"])] for p in result["problems"]]
    if len(fix) == 1:
        fix.append(["", "Nothing: every case states the required columns."])
    if result.get("missingColumns"):
        fix.append(["(whole file)", "Columns not found in " + (source_name or "the supplied file") + ": " + ", ".join(result["missingColumns"])])
    brr.write(path, [cases_sheet, ("How to fill", how, None, None, {}), ("What to fix", fix, None, None, {"filter": True})])
    return path
