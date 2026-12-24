"""The duplicate check that every skill runs on what it produced (and, in "Duplicate check only" mode, on what the user supplied).

Asking a question is not the check. This module IS the check, and it runs by itself when a skill completes (`state.Workflow.complete`), in the same place for all ten skills, and on request through
`qa_core.py dupcheck`. It never changes a file and never fails a skill: a duplicate is a finding to review (Retain / Merge / Edit / Investigate), not an error.

One method per kind of output, because "duplicate" means something different in each:
  records            requirements, specifications, stories, scenarios, test cases, test data, UI elements: every record against every other (the Deduplication Validation engine,
                     `dedup.analyze`): exact duplicates, near duplicates, overlapping coverage, conflicting content
  discovery          the inventory of one run: the engine's own within-document relationships (`requirementRelations`) and the cross-document duplicates it found
  playwright suite   test titles and the steps of every spec in the zip
  traceability       the same source-target pair mapped twice, and the same id used for two items
  failures           the same test or the same error reported more than once
  dedup report       the report itself: the same pair listed twice
Result shape (always the same): {skill, method, checked, summary{exact, near, overlap, conflict, other}, findings[{category, left, right, similarity, severity, recommendation, why}], status, reading}."""
import json
import os
import re
import tempfile
import zipfile

MAX_FINDINGS = 25
MAX_RECORDS = 600
CATEGORY_KEY = {"exact-duplicate": "exact", "near-duplicate": "near", "overlapping-coverage": "overlap", "conflicting-content": "conflict"}
_SEVERITY = {"conflict": "high", "exact": "medium", "near": "medium", "overlap": "low", "other": "low"}


def _empty(skill, method, checked=0, note=""):
    return {"skill": skill, "method": method, "checked": checked, "summary": {"exact": 0, "near": 0, "overlap": 0, "conflict": 0, "other": 0}, "findings": [], "status": "no duplicates found",
            "reading": note or "Review only: nothing was changed. A finding is a candidate for Retain, Merge, Edit or Investigate."}


def _finish(res):
    total = sum(res["summary"].values())
    res["status"] = "no duplicates found" if not total else f"{total} finding(s) to review"
    res["findings"] = res["findings"][:MAX_FINDINGS]
    return res


def _json(path):
    try:
        with open(path, encoding="utf-8-sig") as h:
            data = json.load(h)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _records(path):
    from . import resolver
    from .records import records
    return records(resolver.resolve_file(path))


def _from_dedup(skill, method, recs, note=""):
    from . import dedup
    total = len(recs)
    capped = total > MAX_RECORDS
    if capped:
        note = f"Only the first {MAX_RECORDS} of {total} records were compared (the check is pairwise); the rest were not checked."
        recs = recs[:MAX_RECORDS]
    res = _empty(skill, method, len(recs), note)
    if capped:
        res["capped"] = {"compared": MAX_RECORDS, "total": total}
    rep = dedup.analyze(recs)
    for f in rep["findings"]:
        key = CATEGORY_KEY.get(f["category"], "other")
        res["summary"][key] += 1
        res["findings"].append({"category": f["category"], "left": f["left"], "right": f["right"], "similarity": f.get("similarity"), "severity": _SEVERITY[key],
                                "recommendation": f.get("recommendation"), "why": f.get("rationale")})
    res["quality"] = len(rep.get("quality") or [])
    return _finish(res)


def _discovery(skill, path):
    d = _json(path)
    rels = [r for r in d.get("requirementRelations") or [] if isinstance(r, dict)]
    res = _empty(skill, "the discovery run's own relationships within each document, and its cross-document duplicates", len(d.get("requirements") or []))
    for r in rels:
        t = r.get("type")
        key = {"exact-duplicate": "exact", "repeated-evidence": "near", "semantic-overlap": "overlap"}.get(t)
        if key:
            res["summary"][key] += 1
            res["findings"].append({"category": t, "left": {"id": r["requirementIds"][0]}, "right": {"id": r["requirementIds"][1]}, "similarity": None, "severity": _SEVERITY[key],
                                    "recommendation": "Investigate" if r.get("reviewStatus") == "needs review" else "Retain", "why": r.get("rationale")})
    for x in (d.get("clarification") or {}).get("duplicates") or []:
        key = CATEGORY_KEY.get(x.get("category"), "other")
        res["summary"][key] += 1
        res["findings"].append({"category": x.get("category"), "left": (x.get("left") or {}), "right": (x.get("right") or {}), "similarity": x.get("similarity"), "severity": _SEVERITY[key],
                                "recommendation": "Investigate", "why": "the same statement appears in two documents"})
    return _finish(res)


def _playwright(skill, path):
    recs = []
    try:
        with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(prefix="qa-dup-") as tmp:
            for n in z.namelist():
                if re.search(r"\.(?:spec|test)\.[jt]s$", n):
                    target = os.path.join(tmp, re.sub(r"[^A-Za-z0-9._-]", "_", n))
                    with open(target, "wb") as h:
                        h.write(z.read(n))
                    try:
                        recs += _records(target)
                    except Exception:                                    # noqa: BLE001
                        continue
    except (OSError, zipfile.BadZipFile) as e:
        r = _empty(skill, "the tests of the Playwright suite", 0, f"The suite could not be opened ({type(e).__name__}); no duplicate check was possible.")
        r["status"] = "not checked"
        return r
    res = _from_dedup(skill, "the tests of the Playwright suite (titles and steps): exact and near duplicates, and conflicting content", recs)
    res["findings"] = [f for f in res["findings"] if f["category"] != "overlapping-coverage"]      # tests of one app share vocabulary: overlap is not evidence of a duplicate test
    res["summary"]["overlap"] = 0
    return _finish(res)


def _testdata(skill, path):
    """A duplicate dataset is the same value, for the same field and kind of case, of the same test case, listed twice. The same value used by DIFFERENT test cases is reuse, not a duplicate, and
    similar-looking values of different fields (two boundary values) are not near duplicates: text similarity means nothing for data."""
    d = _json(path)
    rows = [r for r in d.get("datasets") or [] if isinstance(r, dict)]
    res = _empty(skill, "the same value for the same field and kind of case, of one test case, listed twice", len(rows))
    seen = {}
    for r in rows:
        key = (str(r.get("testCase") or r.get("tc") or ""), str(r.get("field") or ""), str(r.get("category") or ""), json.dumps(r.get("value"), sort_keys=True, default=str))
        seen.setdefault(key, []).append(r)
    for (tc, field, cat, val), rs in seen.items():
        if len(rs) > 1:
            res["summary"]["exact"] += 1
            res["findings"].append({"category": "exact-duplicate", "left": {"id": rs[0].get("id")}, "right": {"id": rs[1].get("id")}, "similarity": 1.0, "severity": "medium", "recommendation": "Merge",
                                    "why": f'{len(rs)} datasets give {cat or "the same kind of"} value {val[:40]} for {field or "the field"} of {tc or "the same test case"}'})
    return _finish(res)


def _pairs(skill, rows, a_key, b_key, method):
    res = _empty(skill, method, len(rows))
    seen = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        pair = (str(r.get(a_key)), str(r.get(b_key)))
        if pair[0] != "None" and pair[1] != "None":
            seen.setdefault(pair, []).append(r)
    for (a, b), rs in seen.items():
        if len(rs) > 1:
            res["summary"]["exact"] += 1
            res["findings"].append({"category": "exact-duplicate", "left": {"id": a}, "right": {"id": b}, "similarity": 1.0, "severity": "medium", "recommendation": "Merge",
                                    "why": f"the same pair is listed {len(rs)} times"})
    return _finish(res)


def _traceability(skill, path):
    d = _json(path)
    rows = d.get("mapped") if isinstance(d.get("mapped"), list) else []
    if rows and isinstance(rows[0], dict):
        a = "source" if "source" in rows[0] else ("requirement" if "requirement" in rows[0] else "sourceId")
        b = "target" if "target" in rows[0] else ("testCase" if "testCase" in rows[0] else "targetId")
        return _pairs(skill, rows, a, b, "the same source-target pair mapped more than once")
    return _empty(skill, "the same source-target pair mapped more than once", 0, "The traceability output holds no mapped rows to compare.")


def _failures(skill, path):
    d = _json(path)
    rows = [r for r in (d.get("results") or d.get("failures") or []) if isinstance(r, dict)]
    res = _empty(skill, "the same test or the same error reported more than once", len(rows))
    seen, sig = {}, {}
    for r in rows:
        name = str(r.get("test") or r.get("name") or r.get("title") or r.get("id") or "")
        err = re.sub(r"\s+", " ", str(r.get("error") or r.get("message") or "")).strip()[:160]
        if name:
            seen.setdefault(name, []).append(r)
        if err:
            sig.setdefault(err, []).append(r)
    for name, rs in seen.items():
        if len(rs) > 1:
            res["summary"]["exact"] += 1
            res["findings"].append({"category": "exact-duplicate", "left": {"id": name}, "right": {"id": name}, "similarity": 1.0, "severity": "medium", "recommendation": "Merge",
                                    "why": f"the test is reported {len(rs)} times"})
    for err, rs in sig.items():
        if len({str(x.get("test") or x.get("name") or x.get("title")) for x in rs}) > 1:
            res["summary"]["overlap"] += 1
            res["findings"].append({"category": "overlapping-coverage", "left": {"id": str(rs[0].get("test") or rs[0].get("name"))}, "right": {"id": str(rs[1].get("test") or rs[1].get("name"))},
                                    "similarity": None, "severity": "low", "recommendation": "Investigate", "why": f'{len(rs)} tests fail with the same error ("{err[:60]}"): likely one cause'})
    return _finish(res)


def _dedup_report(skill, path):
    d = _json(path)
    rows = [f for f in d.get("findings") or [] if isinstance(f, dict)]
    res = _empty(skill, "the pairs in the deduplication report itself", len(rows))
    seen = {}
    for f in rows:
        key = tuple(sorted([str((f.get("left") or {}).get("id")), str((f.get("right") or {}).get("id"))]))
        seen.setdefault(key, []).append(f)
    for key, fs in seen.items():
        if len(fs) > 1 and key[0] != "None":
            res["summary"]["exact"] += 1
            res["findings"].append({"category": "exact-duplicate", "left": {"id": key[0]}, "right": {"id": key[1]}, "similarity": 1.0, "severity": "low", "recommendation": "Merge", "why": "the same pair is reported twice"})
    res["reading"] = "Deduplication Validation is itself the duplicate check: its findings are the result. This only checks that its own report does not list a pair twice."
    return _finish(res)


_RECORD_SKILLS = {"requirements-analysis": "the requirements and specification items", "user-story-finalization": "the stories", "test-scenario-design": "the scenarios",
                  "test-case-generation": "the test cases and scenarios", "test-data-generation": "the datasets"}


def check_file(skill, path):
    """The duplicate check of ONE output file of `skill`. Never raises: a failure is reported as `not checked`, never as a pass."""
    try:
        low = path.lower()
        if skill == "playwright-generation" or low.endswith(".zip"):
            return _playwright(skill, path)
        if not low.endswith(".json"):
            r = _empty(skill, "none", 0, "Only JSON outputs and the Playwright zip are checked.")
            r["status"] = "not checked"
            return r
        if skill == "requirements-discovery":
            return _discovery(skill, path)
        if skill == "requirements-traceability":
            return _traceability(skill, path)
        if skill == "test-data-generation" and _json(path).get("datasets") is not None:
            return _testdata(skill, path)
        if skill == "test-failure-analysis":
            return _failures(skill, path)
        if skill == "deduplication-validation":
            return _dedup_report(skill, path)
        recs = [r for r in _records(path) if r.get("type") not in ("metadata",)]
        res = _from_dedup(skill, f"every record of {_RECORD_SKILLS.get(skill, 'the output')} against every other", recs)
        return res
    except Exception as e:                                    # noqa: BLE001
        r = _empty(skill, "none", 0, f"The duplicate check could not run ({type(e).__name__}: {e}); the output is not claimed to be free of duplicates.")
        r["status"] = "not checked"
        return r


def run(skill, paths):
    """The duplicate check of every file a skill produced: [result, ...] (files that are neither JSON nor a suite are skipped)."""
    out = []
    for p in paths:
        if os.path.isfile(p) and p.lower().endswith((".json", ".zip")) and not os.path.basename(p).lower().startswith(("review_", "dup")):
            r = check_file(skill, p)
            r["file"] = os.path.basename(p)
            out.append(r)
    return out


def sentence(results):
    """One line for the run report's validation column."""
    bits = []
    for r in results:
        s = r["summary"]
        if r["status"] == "not checked":
            bits.append(f'{r["file"]}: duplicate check not run')
        else:
            cap = r.get("capped")
            bits.append(f'{r["file"]}: {r["checked"]}' + (f' of {cap["total"]}' if cap else "") + f' checked; exact {s["exact"]}, near {s["near"]}, overlapping {s["overlap"]}, conflicting {s["conflict"]} (review only)'
                        + (f'; NOT checked: the {cap["total"] - cap["compared"]} records beyond the first {cap["compared"]}' if cap else ""))
    return "duplicate check: " + "; ".join(bits) if bits else ""


def review_from_supplied(skill, recs, checked_against):
    """The `review` output (scripts/MODES.md) of "Duplicate check only": the Deduplication Validation engine run on what the user supplied, as findings."""
    res = _from_dedup(skill, "every supplied record against every other", recs)
    findings = []
    for n, f in enumerate(res["findings"], 1):
        left, right = f["left"] or {}, f["right"] or {}
        findings.append({"id": f"F-{n:03d}", "severity": f["severity"], "item": f'{left.get("id")} / {right.get("id")}', "issue": f'{f["category"]}' + (f' (similarity {f["similarity"]})' if f.get("similarity") else "") + f': {f.get("why") or ""}'.rstrip(": "),
                         "source": (f'{left.get("source") or ""} {left.get("ref") or ""}; {right.get("source") or ""} {right.get("ref") or ""}'.strip(" ;") or "the supplied material"),
                         "recommendation": f.get("recommendation") or "Investigate"})
    verdict = "FAIL" if any(f["severity"] == "high" for f in findings) else ("PASS WITH FINDINGS" if findings else "PASS")
    return {"mode": "review", "skill": skill, "review": {"verdict": verdict, "summary": f'{res["checked"]} record(s) checked for duplicates: {res["status"]}. Review only: nothing was changed.',
                                                           "checkedAgainst": checked_against, "counts": {"checked": res["checked"], "passed": max(0, res["checked"] - len(findings)), "withFindings": len(findings)},
                                                           "findings": findings}, "duplicateCheck": res, "openQuestions": []}
