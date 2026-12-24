"""Reads execution results (JUnit XML, Allure `*-result.json`, Playwright JSON) and lists every failure, every flaky test and every skipped test in ONE shape, with a SUGGESTED classification
from ONE rule set (the PowerShell entry point skills/test-failure-analysis/scripts/parse_results.ps1 calls this file). The suggestion is a hint for the test-failure-analysis skill, never a
verdict: classes stay provisional until confirmed against the running app, and no root cause is stated beyond what the failure text itself shows.

Usage: python parse_junit.py [<junit.xml|folder> ...] [--allure DIR] [--pwjson FILE] [--map automation-traceability.csv|testcases.json] [--out FILE]
Exit codes: 0 results read (see `outcome`: failures | flaky | all-passed | nothing-ran)   1 no result files found   2 usage   3 --out exists (never overwritten)
            4 at least one result file is unreadable (the readable ones are still reported, `complete` is false)   5 files read but they contain zero tests
Playwright's JUnit reporter reports a test that failed and then passed on retry as plain passed: only the JSON and Allure formats (or surefire-style `<flakyFailure>`) can reveal flakiness.

Classes: application-defect-or-spec-mismatch | automation-defect | environment-issue | test-data-problem | unclassified   (a flaky test also carries `flaky: true`).
"""
import csv
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

# Ids in titles, classnames, tags and labels: lookarounds (not \b) so that TC_001 and `my_TC_001` are found and `ATC-1` is not.
ID_RX = re.compile(r"(?<![A-Za-z0-9])(?:TC|AC|FR|NFR|BR|US|REQ)[-_]?\d+(?:[-_.]\d+)*(?![A-Za-z0-9])", re.I)
REQ_PREFIXES = ("FR", "NFR", "BR", "US", "REQ")

# --- Classification. The ORDER and the SCOPE of each rule are the design (see suggest_detail). -------------------------------------------------------------------------------
# Infrastructure evidence only. It is matched on the failure text WITHOUT stack frames, code frames and the asserted Expected/Received values: a number that was asserted
# ("Expected: 200 Received: 503") or a line number ("a.spec.ts:503:21") is data, never proof that a server was down.
ENV_STRONG = re.compile(r"ECONNREFUSED|ECONNRESET|ENOTFOUND|ETIMEDOUT|net::ERR|browser has been closed|executable doesn't exist|EADDRINUSE"
                        r"|\bHTTP[ /]*(?:status )?50[234]\b|\b50[234] (?:Bad Gateway|Service Unavailable|Gateway Time-?out)\b|\bstatus(?: code)?[:= ]+50[234]\b", re.I)
# Weak signals: a bare "DNS" word or a navigation timeout can also be a slow application (a performance defect), so they are classed environment with LOW confidence.
ENV_WEAK = re.compile(r"timed? ?out waiting for (?:url|navigation)|\bDNS\b|(?:page\.)?goto: Timeout \d+ms exceeded|navigating to \"[^\"]*\", waiting until", re.I)
STACK_FRAME = re.compile(r"^[ \t]*(?:at[ \t].+|[\w./\\:-]+\.(?:ts|js|tsx|jsx|mjs):\d+(?::\d+)?\b.*|>?[ \t]*\d+[ \t]*\|.*)$", re.M)
VALUE_LINE = re.compile(r"^[ \t]*(?:Expected|Received)\b[^\n]*$", re.M | re.I)
# An assertion that compared two real values: an Expected AND a Received value were reported, and the Received value is not "the element was not found".
RECEIVED = re.compile(r"Received[^\n:]*:[ \t]*([^\n]*)", re.I)
RESOLVED = re.compile(r"locator resolved to|unexpected value", re.I)           # the call log of an assertion whose locator WAS found and whose value differed
# Locator failures: the control could not be found or used. "Locator:" itself is only context (Playwright prints it for every locator assertion, passing or not).
NOT_FOUND = re.compile(r"element\(s\) not found|strict mode violation|element is not (?:visible|attached|stable|enabled)|no element found|not found by|intercepts pointer events|resolved to \d+ elements"
                       r"|waiting for locator\(|waiting for selector|locator\.\w+: (?:Timeout|Error)|Timeout \d+ms exceeded[^\n]*(?:\n[^\n]*)*?waiting for (?:getBy\w+|locator)", re.I)
NO_VALUE_TIMEOUT = re.compile(r"Timed out \d+ms waiting for expect\(locator\)", re.I)   # an assertion that timed out without ever reporting a Received value
SCRIPT_ERROR = re.compile(r"\b(?:TypeError|ReferenceError|SyntaxError)\b|Cannot read propert|is not a function", re.I)   # an exception in the test code itself
DATA = re.compile(r"test data|fixture|credential|invalid (?:user|password)|already exists|duplicate key|seed", re.I)
SPEC = re.compile(r"expected .* (?:received|but got|to equal|to be|to have text)|AssertionError|toBe|toEqual|toHaveText|toContain|expected:.*actual", re.I)
NOT_IMPLEMENTED = re.compile(r"fixme|not[- ]implemented", re.I)


def _mismatch(msg):
    """(expected, received) when the failure compared two real values (or the call log proves the locator resolved and the value was unexpected), else None."""
    if not re.search(r"\bExpected\b", msg):
        return None
    got = [r.strip() for r in RECEIVED.findall(msg) if r.strip()]
    real = [g for g in got if not g.startswith("<element(s) not found>")]
    if not real:
        return (None, None) if RESOLVED.search(msg) else None
    exp = re.search(r"Expected[^\n:]*:[ \t]*(.+?)(?=[ \t]+Received|\n|$)", msg, re.I)
    return (exp.group(1).strip() if exp else "", real[0])


def suggest_detail(msg):
    """(class, why, rule). Evidence order, each rule narrow on purpose:
       1. environment: infrastructure wording in the failure text (stack frames, code frames and asserted values removed first);
       2. assertion mismatch: Expected and Received values were both reported, or the call log says the locator resolved to an element and the value was unexpected;
          this wins over anything about locators because the control WAS found;
       3. locator failure: the control was not found or could not be used (element(s) not found, strict mode, not attached/visible, locator action timeout, assertion timeout with no value),
          or the test code itself threw (TypeError, ReferenceError ...);
       4. test data; 5. assertion wording as a last resort; 6. unclassified."""
    body = VALUE_LINE.sub(" ", STACK_FRAME.sub(" ", msg))
    if ENV_STRONG.search(body):
        return "environment-issue", "network, server or browser-installation error", "environment: infrastructure wording"
    if ENV_WEAK.search(body):
        return ("environment-issue", "a navigation timeout or a DNS mention: possibly the environment, possibly a slow application (performance defect); confirm before acting",
                "environment: weak signal (navigation timeout or bare DNS mention)")
    mm = _mismatch(msg)
    if mm is not None:
        exp, got = mm
        detail = f" (expected {exp!r}, received {got!r})" if got else ""
        return ("application-defect-or-spec-mismatch", "an assertion compared a real value and it differed" + detail + ": a product defect or an outdated expectation; confirm against the requirement",
                "assertion-mismatch: Expected and Received values reported")
    if NOT_FOUND.search(msg) or NO_VALUE_TIMEOUT.search(msg):
        return ("automation-defect", "the locator was not found or timed out: wrong accessible name, wrong screen or wrong wait. Confirm in the running app before calling it a product defect",
                "locator-failure: element not found or not usable")
    if SCRIPT_ERROR.search(body):
        return "automation-defect", "an exception in the test code itself", "script-error: exception in test code"
    if DATA.search(msg):
        return "test-data-problem", "message points at test data or fixtures", "test-data: wording"
    if SPEC.search(msg):
        return "application-defect-or-spec-mismatch", "an assertion on application behaviour failed: confirm against the requirement", "assertion-wording: no values reported"
    return "unclassified", "no recognised pattern: analyse manually", "none"


AUTH_SIGNS = re.compile(r"\b401\b|\b403\b|unauthori[sz]ed|forbidden|session (?:has )?expired|sign[ -]?in (?:failed|required|page)|log[ -]?in (?:failed|required|page)|auth\.config\.json|storageState", re.I)
DEPENDENCY_SIGNS = re.compile(r"executable doesn't exist|download new browsers|playwright install|cannot find module|browserType\.launch|ffmpeg", re.I)


def category(cls, rule, msg):
    """A finer, additive category next to the class (F-07): authentication, dependency, network, locator, script, assertion, test-data or unclassified. The class is unchanged."""
    text = msg or ""
    if AUTH_SIGNS.search(text):
        return "authentication"
    if DEPENDENCY_SIGNS.search(text):
        return "dependency"
    if cls == "environment-issue":
        return "network"
    if rule.startswith("locator-failure"):
        return "locator"
    if rule.startswith("script-error"):
        return "script"
    if cls == "application-defect-or-spec-mismatch":
        return "assertion"
    if cls == "test-data-problem":
        return "test-data"
    return "unclassified"


def suggest(msg):
    """(class, why) - kept for existing callers; see suggest_detail for the rule that decided."""
    return suggest_detail(msg)[:2]


def confidence(cls, rule):
    """Confidence follows the evidence behind the rule, not the class: a specific infrastructure error is high, a bare DNS word or a navigation timeout is low; two reported values are medium
    (product defect or outdated spec is still open); wording alone is low. Nothing here is ever 'high' for a product defect: that needs the live app."""
    if cls == "environment-issue":
        return "high" if "infrastructure wording" in rule else "low"
    if cls == "application-defect-or-spec-mismatch":
        return "medium" if rule.startswith("assertion-mismatch") else "low"
    if cls == "automation-defect":
        return "medium"
    return "low"


def _ids(*texts):
    ids = sorted({m.upper().replace("_", "-") for t in texts for m in ID_RX.findall(t or "")})
    tc = next((i for i in ids if i.startswith("TC")), "")
    ac = [i for i in ids if i.startswith("AC")]
    req = [i for i in ids if i.split("-")[0] in REQ_PREFIXES]
    return tc, ac, req


def _record(source, file, title, classname, status, duration_ms, message, trace, attempts=(), attachments=0, extra_text="", skipped_reason=""):
    """One test, whatever the format. `attempts` lists earlier attempts as (status, message); a test that failed first and passed later is flaky."""
    tc, ac, req = _ids(title, classname, extra_text)
    msg = (message or "").strip()
    rec = {"source": source, "tcId": tc, "acIds": ",".join(ac), "reqIds": ",".join(req), "title": title, "status": status, "durationMs": duration_ms, "attempts": len(attempts) + 1,
           "message": msg[:600], "trace": (trace or "").strip()[:1500], "attachments": attachments, "file": file}
    if status in ("failed", "broken", "flaky"):
        text = msg if status != "flaky" else " ".join(m for s, m in attempts if m) or msg
        cls, why, rule = suggest_detail(text)
        conf = confidence(cls, rule)
        rec.update({"suggestedClass": cls, "category": category(cls, rule, text), "suggestedWhy": why, "rule": rule, "confidence": conf,
                    "verdict": "provisional: confirm against the running app and the requirement; reproduce before acting",
                    "evidence": [{"kind": "failure-message", "text": text.strip()[:300]}] + ([{"kind": "attachments", "count": attachments}] if attachments else [])})
        if status == "flaky":
            rec.update({"flaky": True, "attemptMessages": [m[:300] for s, m in attempts if m], "suggestedWhy": "passed on a retry after failing: unstable (" + why + ")"})
    if status == "skipped":
        rec["reason"] = (skipped_reason or "").strip()[:300]
        rec["notImplemented"] = bool(NOT_IMPLEMENTED.search(title + " " + (skipped_reason or "") + " " + extra_text))
    return rec


# --- readers --------------------------------------------------------------------------------------------------------------------------------------------------------------
def parse_file(path):
    """Failures (and broken tests) of one JUnit file, in the shared shape (compatibility entry point)."""
    return [r for r in read_junit(path) if r["status"] in ("failed", "broken")]


def read_junit(path):
    out = []
    root = ET.parse(path).getroot()
    folder = os.path.dirname(os.path.abspath(path))
    evid = os.path.join(folder, "test-results") if os.path.isdir(os.path.join(folder, "test-results")) else ""
    for case in root.iter("testcase"):
        title, cn = case.get("name", ""), case.get("classname") or ""
        dur = int(float(case.get("time") or 0) * 1000)
        props = " ".join(str(p.get("name", "")) + " " + str(p.get("value", "")) for p in case.iter("property"))
        bad, kind = case.find("failure"), "failed"
        if bad is None:
            bad, kind = case.find("error"), "broken"
        flaky = [e for tag in ("flakyFailure", "flakyError") for e in case.findall(tag)]
        reruns = [e for tag in ("rerunFailure", "rerunError") for e in case.findall(tag)]
        attempts = [("failed", (e.get("message") or "") + " " + (e.text or "")) for e in flaky + reruns]
        if bad is not None:
            r = _record("junit", os.path.basename(path), title, cn, kind, dur, (bad.get("message") or "") + " " + (bad.text or ""), bad.text, attempts, extra_text=props)
        elif case.find("skipped") is not None:
            sk = case.find("skipped")
            r = _record("junit", os.path.basename(path), title, cn, "skipped", dur, "", "", extra_text=props, skipped_reason=(sk.get("message") or sk.text or ""))
        elif flaky:
            r = _record("junit", os.path.basename(path), title, cn, "flaky", dur, "", "", attempts, extra_text=props)
        else:
            r = _record("junit", os.path.basename(path), title, cn, "passed", dur, "", "", extra_text=props)
        r["evidenceFolder"] = evid
        r["_key"] = (os.path.basename(path), cn, title)
        out.append(r)
    return _merge_repeats(out)


def _merge_repeats(items):
    """The same test appearing twice in one file is a retry: failed then passed = flaky; passed then failed or failed twice = the last attempt decides."""
    by, order = {}, []
    for r in items:
        k = r.get("_key")
        if k is None or k not in by:
            by[k] = [r]
            order.append(k if k is not None else id(r))
        else:
            by[k].append(r)
    merged = []
    for k in order:
        grp = by.get(k) or []
        if len(grp) == 1:
            merged.append(grp[0])
            continue
        last, early = grp[-1], grp[:-1]
        attempts = [(e["status"], e["message"]) for e in early if e["status"] in ("failed", "broken")]
        if last["status"] == "passed" and attempts:
            last = _record(last["source"], last["file"], last["title"], "", "flaky", last["durationMs"], "", "", attempts)
        elif last["status"] in ("failed", "broken") and attempts:
            last["attempts"] = len(grp)
        merged.append(last)
    return merged


def read_allure(folder):
    """`*-result.json` files. Results sharing a historyId are attempts of one test: the last decides, an earlier failure followed by a pass is flaky."""
    groups, order, unreadable = {}, [], []
    for f in sorted(glob.glob(os.path.join(folder, "*-result.json"))):
        try:
            with open(f, encoding="utf-8") as h:
                r = json.load(h)
            if not isinstance(r, dict):
                raise ValueError("not an object")
        except (OSError, ValueError) as e:
            unreadable.append(f"{f}: {e}")
            continue
        k = r.get("historyId") or f
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(r)
    out = []
    for k in order:
        rs = sorted(groups[k], key=lambda x: x.get("start") or 0)
        last, early = rs[-1], rs[:-1]
        d = last.get("statusDetails") or {}
        labels = last.get("labels") or []
        label_text = " ".join(str(x.get("value", "")) for x in labels if x.get("name") in ("tag", "story", "feature", "epic"))
        title = str(last.get("name") or "")
        attempts = [(e.get("status"), (e.get("statusDetails") or {}).get("message") or "") for e in early if e.get("status") in ("failed", "broken")]
        st = last.get("status")
        dur = int((last.get("stop") or 0) - (last.get("start") or 0)) if last.get("stop") and last.get("start") else 0
        att = len(last.get("attachments") or [])
        if st in ("failed", "broken"):
            r = _record("allure", os.path.basename(folder.rstrip("/\\")) or folder, title, "", st, dur, d.get("message"), d.get("trace"), attempts, att, label_text)
        elif st == "skipped":
            r = _record("allure", os.path.basename(folder.rstrip("/\\")) or folder, title, "", "skipped", dur, "", "", extra_text=label_text, skipped_reason=d.get("message") or "")
        elif st == "passed" and (attempts or d.get("flaky")):
            r = _record("allure", os.path.basename(folder.rstrip("/\\")) or folder, title, "", "flaky", dur, "", "", attempts or [("failed", "marked flaky by the reporter")], att, label_text)
        else:
            r = _record("allure", os.path.basename(folder.rstrip("/\\")) or folder, title, "", "passed" if st == "passed" else "skipped", dur, "", "", extra_text=label_text)
        r["historyId"] = str(last.get("historyId") or "")
        out.append(r)
    return out, unreadable


def read_pwjson(path):
    with open(path, encoding="utf-8") as h:
        j = json.load(h)
    out = []

    def walk(suite, trail):
        here = trail + ([suite.get("title")] if suite.get("title") else [])
        for spec in suite.get("specs") or []:
            for t in spec.get("tests") or []:
                res = t.get("results") or []
                last = res[-1] if res else {}
                err = (last.get("error") or {}).get("message") or ""
                tags = " ".join(str(x) for x in (spec.get("tags") or []))
                ann = t.get("annotations") or []
                ann_text = " ".join(str(a.get("type", "")) + " " + str(a.get("description", "")) for a in ann)
                st = t.get("status")
                earlier = [("failed", (r.get("error") or {}).get("message") or "") for r in res[:-1] if r.get("status") in ("failed", "timedOut", "interrupted")]
                att = len(last.get("attachments") or [])
                title = str(spec.get("title") or "")
                if st == "skipped" or last.get("status") == "skipped":
                    out.append(_record("playwright-json", os.path.basename(path), title, "", "skipped", 0, "", "", extra_text=tags + " " + ann_text, skipped_reason=ann_text.strip()))
                elif st == "flaky":
                    out.append(_record("playwright-json", os.path.basename(path), title, "", "flaky", int(last.get("duration") or 0), "", "", earlier or [("failed", err)], att, tags))
                elif st == "unexpected" or last.get("status") in ("failed", "timedOut", "interrupted"):
                    out.append(_record("playwright-json", os.path.basename(path), title, "", "broken" if last.get("status") == "interrupted" else "failed", int(last.get("duration") or 0), err,
                                       (last.get("error") or {}).get("stack"), earlier, att, tags))
                else:
                    out.append(_record("playwright-json", os.path.basename(path), title, "", "passed", int(last.get("duration") or 0), "", "", extra_text=tags))
        for c in suite.get("suites") or []:
            walk(c, here)
    for s in j.get("suites") or []:
        walk(s, [])
    return out


def totals(path):
    """Tests, failures, skipped and errors of a JUnit file, from the file itself (never inferred)."""
    r = ET.parse(path).getroot()
    cases = list(r.iter("testcase"))
    return {"tests": len(cases), "failed": sum(1 for c in cases if c.find("failure") is not None), "errors": sum(1 for c in cases if c.find("error") is not None),
            "skipped": sum(1 for c in cases if c.find("skipped") is not None)}


# --- joining results to the test cases ---------------------------------------------------------------------------------------------------------------------------
def load_map(path):
    """TC id -> {'links': [...], 'implemented': bool|None} from automation-traceability.csv (TC ID, Links, ..., Implemented) or a test-case JSON (testCases[].id/acId/requirementIds)."""
    m = {}
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as h:
            data = json.load(h)
        for c in (data.get("testCases") if isinstance(data, dict) else data) or []:
            if isinstance(c, dict) and c.get("id"):
                m[str(c["id"]).upper()] = {"links": [x for x in [c.get("acId")] + list(c.get("requirementIds") or []) if x], "implemented": None}
        return m
    with open(path, encoding="utf-8-sig", newline="") as h:
        for row in csv.DictReader(h):
            tc = (row.get("TC ID") or "").strip().upper()
            if tc:
                links = [x.strip() for x in re.split(r"[;,]", row.get("Links") or "") if x.strip()]
                m[tc] = {"links": links, "implemented": (row.get("Implemented") or "").strip().lower() == "yes" if row.get("Implemented") else None}
    return m


def apply_map(items, mapping):
    """Fills AC / requirement ids of a failure from the test case it names; returns the TC ids found in the results but absent from the map (results that may not belong to this suite)."""
    foreign = set()
    for r in items:
        tc = r.get("tcId")
        hit = mapping.get(tc) if tc else None
        if tc and hit is None:
            foreign.add(tc)
        if hit:
            ac = {x for x in r["acIds"].split(",") if x} | {x for x in hit["links"] if x.upper().startswith("AC")}
            req = {x for x in r["reqIds"].split(",") if x} | {x for x in hit["links"] if not x.upper().startswith(("AC", "TC"))}
            r["acIds"], r["reqIds"] = ",".join(sorted(ac)), ",".join(sorted(req))
    return sorted(foreign)


def _corroborate(failures):
    """The same infrastructure error in three or more tests is far stronger evidence of an environment problem than one weak signal."""
    sig = {}
    for r in failures:
        if r.get("suggestedClass") == "environment-issue":
            sig.setdefault(re.sub(r"\d+", "#", r["message"].splitlines()[0][:120] if r["message"] else ""), []).append(r)
    for rs in sig.values():
        if len(rs) >= 3:
            for r in rs:
                r["corroboratedBy"] = len(rs)
                if r["confidence"] == "low":
                    r["confidence"] = "medium"


def _compact(r):
    """One test, one line: what the traceability record and the run report need from EVERY test (passed ones included), not only from the failures."""
    out = {"tcId": r["tcId"], "acIds": r["acIds"], "reqIds": r["reqIds"], "title": r["title"][:200], "status": r["status"], "source": r["source"]}
    if r.get("flaky"):
        out["flaky"] = True
    if r["status"] == "skipped":
        out["notImplemented"] = bool(r.get("notImplemented"))
    return out


def _test_key(r):
    return ("tc", r["tcId"]) if r["tcId"] else ("title", re.sub(r"\s+", " ", r["title"]).strip().lower())


def _dedupe_sources(by_source):
    """The same run reported in several formats must count each test once. A test (its TC id, else its title) found by an earlier format is dropped from a later one; repeats INSIDE one format
    (browser projects, parametrised tests) are kept. When the earlier format only says 'passed' and the later one saw a failure or a retry, the later one is kept (JUnit cannot show flakiness).
    Returns (items, titles dropped)."""
    kept, owner, dropped = [], {}, []
    for src, group in by_source:
        add = []
        for r in group:
            k = _test_key(r)
            first = owner.get(k)
            if first is None or first == src:
                owner.setdefault(k, src)
                add.append(r)
            elif r["status"] in ("failed", "broken", "flaky") and all(x["status"] == "passed" for x in kept if _test_key(x) == k and x is not r):
                kept = [x for x in kept if _test_key(x) != k]
                owner[k] = src
                add.append(r)
                dropped.append(r["title"][:60])
            else:
                dropped.append(r["title"][:60])
        kept += add
    return kept, dropped


def build(junit_inputs=(), allure_dir="", pwjson="", mapping=None):
    """The whole analysis as a dict: outcome, totals, failures, flaky, skipped, warnings, untraced."""
    files, unreadable, items, notfound = [], [], [], []
    by_source = []                       # [(source name, items)] in the order given: used to count a test that several result formats report once
    for t in junit_inputs:
        if os.path.isdir(t):
            files += [os.path.join(t, f) for f in sorted(os.listdir(t)) if f.lower().endswith(".xml")]
        elif os.path.isfile(t):
            files.append(t)
        else:
            notfound.append(t)
    for f in files:
        try:
            got = read_junit(f)
            items += got
            by_source.append(("junit", got))
        except (ET.ParseError, OSError) as e:
            unreadable.append(f"{f}: {e}")
    sources = len(files)
    if allure_dir:
        if os.path.isdir(allure_dir):
            got, bad = read_allure(allure_dir)
            sources += len(glob.glob(os.path.join(allure_dir, "*-result.json")))
            items += got
            by_source.append(("allure", got))
            unreadable += bad
        else:
            notfound.append(allure_dir)
    if pwjson:
        if os.path.isfile(pwjson):
            sources += 1
            try:
                got = read_pwjson(pwjson)
                items += got
                by_source.append(("playwright-json", got))
            except (OSError, ValueError, AttributeError) as e:
                unreadable.append(f"{pwjson}: {e}")
        else:
            notfound.append(pwjson)
    items, dropped = _dedupe_sources(by_source) if len({k for k, _ in by_source if _}) > 1 else (items, [])
    for r in items:
        r.pop("_key", None)
    failures = [r for r in items if r["status"] in ("failed", "broken")]
    flaky = [r for r in items if r["status"] == "flaky"]
    skipped = [r for r in items if r["status"] == "skipped"]
    passed = [r for r in items if r["status"] == "passed"]
    warnings = []
    foreign = apply_map(items, mapping) if mapping else []
    if foreign:
        warnings.append(f"{len(foreign)} test case id(s) in the results are not in the suite's traceability file ({', '.join(foreign[:8])}): confirm that these results belong to this suite")
    _corroborate(failures)
    n = len(items)
    executed = n - len(skipped)
    tot = {"tests": n, "passed": len(passed), "failed": sum(1 for r in failures if r["status"] == "failed"), "errors": sum(1 for r in failures if r["status"] == "broken"), "flaky": len(flaky),
           "skipped": len(skipped), "notImplemented": sum(1 for r in skipped if r.get("notImplemented")), "executed": executed,
           "passRate": round(len(passed) / executed, 4) if executed else None}
    if not sources:
        outcome = "no-results"
    elif not n and unreadable and len(unreadable) >= sources:
        outcome = "unreadable"
    elif not n:
        outcome = "no-tests"
    elif failures:
        outcome = "failures"
    elif not executed:
        outcome = "nothing-ran"
    elif flaky:
        outcome = "flaky"
    else:
        outcome = "all-passed"
    if n and skipped and len(skipped) * 2 >= n:
        warnings.append(f"{len(skipped)} of {n} tests were skipped ({tot['notImplemented']} marked fixme/not-implemented): the pass rate covers only the {executed} that ran")
    if outcome == "nothing-ran":
        warnings.append("no test ran: every test was skipped, so nothing was verified")
    if flaky:
        warnings.append(f"{len(flaky)} flaky test(s) passed only after a retry: they are listed under `flaky` and are not clean passes")
    if dropped:
        warnings.append(f"{len(dropped)} test(s) were reported by more than one result format (JUnit, Allure, Playwright JSON) and are counted once: {', '.join(dropped[:6])}{' ...' if len(dropped) > 6 else ''}")
    if unreadable:
        warnings.append(f"{len(unreadable)} result file(s) could not be read: the analysis is incomplete")
    for nf in notfound:
        warnings.append(f"not found: {nf}")
    untraced = [r["title"] for r in failures + flaky if not (r["tcId"] or r["acIds"] or r["reqIds"])]
    if untraced:
        warnings.append(f"{len(untraced)} failing/flaky test(s) carry no TC, AC or requirement id and cannot be traced")
    return {"outcome": outcome, "complete": not unreadable, "totals": tot, "failures": failures, "count": len(failures), "flaky": flaky, "skipped": skipped,
            "untraced": untraced, "unreadable": unreadable, "warnings": warnings, "sources": sources, "duplicatesAcrossFormats": len(dropped),
            "testResults": [_compact(r) for r in items]}


EXIT = {"no-results": 1, "unreadable": 4, "no-tests": 5}
MESSAGES = {"no-results": "No result files were found (empty folder or wrong path): nothing to analyse.", "unreadable": "Result files were found but none could be read.",
            "no-tests": "Result files were read but they contain zero tests.",
            "failures": "Failures found.", "flaky": "No failures, but some tests are flaky.", "all-passed": "All tests passed.", "nothing-ran": "No test ran (all skipped)."}


def _opt(argv, name):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return ""


def main(argv):
    for stream in (sys.stdout, sys.stderr):                  # test titles and traces hold non-ASCII text: a cp1252 console must not turn the report into a UnicodeEncodeError
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    opts = {"--out", "--allure", "--pwjson", "--map"}
    inputs = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] not in opts)]
    out = _opt(argv, "--out")
    try:
        mapping = load_map(_opt(argv, "--map")) if _opt(argv, "--map") else None
    except (OSError, ValueError, csv.Error) as e:
        print(f"cannot read --map: {e}", file=sys.stderr)
        return 2
    res = build(inputs, _opt(argv, "--allure"), _opt(argv, "--pwjson"), mapping)
    print(MESSAGES[res["outcome"]] + " " + "; ".join(res["warnings"]), file=sys.stderr)
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if out:
        if os.path.exists(out):
            print(f"{out} exists; existing files are never overwritten", file=sys.stderr)
            return 3
        with open(out, "w", encoding="utf-8") as h:
            h.write(text)
        print(f"outcome: {res['outcome']}  tests: {res['totals']['tests']}  failures: {res['count']}  flaky: {len(res['flaky'])}  skipped: {len(res['skipped'])}  written to {out}")
    else:
        print(text)
    code = EXIT.get(res["outcome"], 0)
    return 4 if code == 0 and not res["complete"] else code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
