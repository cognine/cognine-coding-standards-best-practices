#!/usr/bin/env python3
"""PreToolUse hook (Write|Edit|MultiEdit): protect existing approved QA artifacts and run reports.

Reads the hook payload from stdin. It only ever restricts; it never approves anything.
- Existing QA_Plugin_Run_* report -> deny. Existing approved artifact -> deny, but only inside an
  `artifacts` folder or when the name starts with a QA artifact stem; unrelated user files named
  "approved" (for example approved-vendors.csv) are never touched.
- Existing file inside artifacts/<date>/ -> ask the user (revisions should be new timestamped files).
- Anything else, or a file that does not exist yet -> no decision (normal permission flow).
"""
import json
import os
import re
import sys

sys.dont_write_bytecode = True   # never leave __pycache__ / .pyc beside the plugin (python -I ignores PYTHONDONTWRITEBYTECODE)

APPROVED = re.compile(r"(^|[._-])approved([._-]|$)", re.I)
REPORT = re.compile(r"^(QA_Plugin_Run_|QA-Run-Report\.xlsx$|run\.json$)", re.I)
RUN_OUTPUT = re.compile(r"^(run_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_[0-9a-f]+\.json"          # the run record the backend writes
                        r"|QA-Run-Report_.*\.(xlsx|csv|md|docx)|run-package_.*\.zip)$", re.I)     # the run report and its package (protected inside an outputs/artifacts folder only)
STAMPED = re.compile(r"_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", re.I)                      # a deliverable written once: a revision is a new timestamped file
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STEM = re.compile(r"^(stories|spec|testcases|testdata|rtm|userstories|testrequirements|testscenariosandcases)[._-]", re.I)


def decide(kind, reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                              "permissionDecision": kind,
                                              "permissionDecisionReason": reason}}))


def main():
    try:
        payload = json.load(sys.stdin)
        path = (payload.get("tool_input") or {}).get("file_path") or ""
    except (ValueError, AttributeError):
        return 0
    if not path or not os.path.isfile(path):
        return 0
    name = os.path.basename(path)
    parts = os.path.normpath(path).split(os.sep)
    in_artifacts = any(x in ("artifacts", "outputs") for x in [p.lower() for p in parts[:-1]])
    if (REPORT.match(name) and (in_artifacts or not name.lower() == "run.json")) or (in_artifacts and RUN_OUTPUT.match(name)) or (APPROVED.search(name) and (in_artifacts or STEM.match(name))):
        decide("deny", f"'{name}' is an existing approved artifact or run report and is never overwritten. "
                       "Write a separate new timestamped file for the revision and follow the skill's own "
                       "approval step before it replaces anything downstream.")
        return 0
    if in_artifacts and STAMPED.search(name):
        decide("ask", f"'{name}' is a timestamped deliverable of a QA run. Revisions are written as new timestamped files; allow this edit only if you intend to change this exact file.")
        return 0
    if in_artifacts and any(DATED.match(p) for p in parts):
        decide("ask", f"'{name}' already exists in the artifacts folder. Revisions are normally written as new "
                      "timestamped files; allow this edit only if you intend to change this file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
