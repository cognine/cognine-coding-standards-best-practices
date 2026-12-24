"""The run's ONE authoritative traceability record (traceability-record_<runId>.json), built incrementally from the outputs of the producer skills.

Which skills take part, which artifact fields carry their ids and which fields cite upstream records is declared once, in skills_contract.json (`traceability`); nothing here
keeps a second list of skills. The record holds NODES (one per record of a producer's output: its original id, its alias ids such as the consolidated id, its type, the skill and
execution that produced it, the artifact checksum, the ids it cites). Edges are always recomputed from the nodes, so reconciling the same outputs twice changes nothing
(idempotent), a changed output replaces its nodes (an edge that no longer holds is kept as obsolete, never silently dropped) and a repeated completion event cannot add a
duplicate. Relationships come from explicit evidence only (a declared field that cites an id, an id written in the record's own text); a link is never made because two
artifacts merely belong to the same run. Coverage is computed from those mappings alone.
"""
import csv
import io
import json
import os
import re
import zipfile

from . import contract, report_sheets
from .records import REQ_ID, is_generated_id
from .trace import ids_in

SCHEMA = 1
EXEC_TYPE = "execution-result"                                          # one node per test result (passed, failed, flaky, skipped, not implemented) read from the failure-analysis output
EXEC_STATUSES = ("passed", "failed", "error", "flaky", "skipped", "not-implemented")
EXECUTED_STATUSES = ("passed", "failed", "error", "flaky")             # a skipped or not-implemented test did not run: it is a recorded result but not an execution
NO_EXEC_WHY = ("no execution-results artifact is part of this record: run Test Failure Analysis on the real Playwright / JUnit / Allure results (scripts/parse_junit.py lists every test, passed ones included); "
               "until then it is not measurable and is never estimated")
ORDER = list(contract.TRACE_CONFIG.get("nodeTypeOrder", []))
if EXEC_TYPE not in ORDER:                                              # the execution results sit after the automation and before the failure findings
    ORDER.insert(ORDER.index("failure") if "failure" in ORDER else len(ORDER), EXEC_TYPE)
LEVELS = [dict(l) for l in contract.TRACE_CONFIG.get("coverageLevels", [])]
for _l in LEVELS:
    if _l.get("level") == "execution" and not _l.get("nodeType"):    # the contract may still say "nodeType null": the level is measured from the execution-result nodes
        _l["nodeType"] = EXEC_TYPE
        _l["whyNotMeasurable"] = NO_EXEC_WHY
        _l["meaning"] = "a requirement is reached by a test case (or a test that names it) that has a recorded execution result: passed, failed or flaky. Skipped and not-implemented tests did not run and do not count."
COVERAGE_TYPES = {l["nodeType"] for l in LEVELS if l.get("nodeType")}                  # the artifact types that count toward coverage: defined once, in the contract
LEVEL_OF = {l["nodeType"]: l for l in LEVELS if l.get("nodeType")}
SOURCE_TYPES = ("requirement", "specification-requirement")          # the level coverage is measured at: the first one present in the run
# Levels that do not decide whether a requirement is "Covered": test data may legitimately not exist for a case that states none, and automation is a later, optional stage.
# They are still measured and reported on their own axis. A level can say so in the contract (`optional: true`); this is the default when it does not.
OPTIONAL_LEVELS = ({l["level"] for l in LEVELS if l.get("optional")} or {"test-data", "automation"}) | {"execution"}      # execution is its own axis: a requirement is not "not covered" because its tests have not run yet
# Reference fields the producers' skills really write (the SKILL schemas) beyond what the contract lists. They are read in addition to the contract's, so a record built from a file
# that cites its requirement only through `requirementIds` still links. (The contract is the primary list; this only widens it.)
EXTRA_REFS = {"test-scenario-design": ("requirementIds", "acIds", "links", "sourceReqs", "storyIds"),
              "test-case-generation": ("requirementIds", "acIds", "sourceReqs", "storyIds", "scenarioIds"),
              "test-data-generation": ("testCaseId", "testCaseIds", "testCases", "links"),
              "test-failure-analysis": ("tcId", "acIds", "reqIds")}
NON_COVERAGE_RELS = ("consolidation", "feature grouping")             # edges that group records; they never make a downstream record cover a requirement


def _rank(t):
    return ORDER.index(t) if t in ORDER else len(ORDER)


def _canon(i):
    return str(i or "").strip().upper().replace("_", "-").replace(" ", "-")


def _dig(d, dotted):
    for k in dotted.split("."):
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def _flat(v):
    """The ids a field cites: a string, a list of strings, or a list of {id: ...} objects."""
    if v is None:
        return []
    if isinstance(v, (str, int)):
        t = str(v).strip()
        if not t:
            return []
        parts = [x.strip() for x in re.split(r"[;,]", t)]
        if len(parts) > 1 and all(x and REQ_ID.fullmatch(x) for x in parts):       # parse_junit writes acIds / reqIds as "AC-01,AC-02"
            return parts
        return [str(v)]
    if isinstance(v, dict):
        return _flat(v.get("id"))
    if isinstance(v, (list, tuple)):
        return [x for i in v for x in _flat(i)]
    return []


def _sha(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# --------------------------------------------------------------------------------------------------------------------------------------------------------------
# extraction: one artifact -> its nodes
# --------------------------------------------------------------------------------------------------------------------------------------------------------------
def extract(skill, path):
    """Nodes of one producer output, as the contract describes them. [] when the output has none (the artifact is then recorded with zero nodes, never skipped silently)."""
    spec = contract.TRACE_SPEC.get(skill) or {}
    if spec.get("role") != "producer":
        return []
    nodes = []
    if spec.get("archive"):
        return _archive_node(skill, path, spec)
    try:
        with open(path, encoding="utf-8-sig") as h:
            data = json.load(h)
    except (OSError, ValueError):
        return []
    items = next((x for x in (_dig(data, p) for p in spec.get("items", [])) if isinstance(x, list)), [])
    ref_fields = list(spec.get("refs", [])) + [f for f in EXTRA_REFS.get(skill, ()) if f not in spec.get("refs", [])]
    taken = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        rid = str(it.get(spec.get("id", "id")) or "").strip()
        uid = str(it.get("uid") or "").strip()                         # the unique statement id: read defensively, next to the id, whichever the producer made unique
        if not rid:
            rid = uid or next((f"{spec['nodeType']}:{it[f]}" for f in spec.get("idFallback", []) if it.get(f)), "")
        if not rid and spec["nodeType"] == "failure":                  # parse_junit failures carry no id: the test case (or the title) names the finding
            name = str(it.get("tcId") or it.get("testCase") or it.get("testCaseId") or it.get("testId") or "").strip() or str(it.get("title") or "").strip()[:80]
            rid = _unique(taken, "FAIL:" + name) if name else ""
        if not rid:
            continue
        aliases = [str(it[a]) for a in spec.get("aliases", []) if it.get(a) and str(it[a]) != rid]
        if uid and uid != rid and uid not in aliases:
            aliases.append(uid)
        refs = {}
        for f in ref_fields:
            vals = [v for v in _flat(it.get(f)) if _canon(v) != _canon(rid)] if f != "id" else [rid]
            if vals:
                refs[f] = vals
        text = " ".join(str(it.get(f) or "") for f in spec.get("text", []))
        textrefs = sorted({_canon(i) for i in ids_in(text) if not is_generated_id(i)} - {_canon(rid)})      # a denied or cross-referenced id ("not applicable to FR-05") is not a link
        node = {"id": rid, "aliases": aliases, "type": spec["nodeType"], "refs": refs, "textRefs": textrefs, "strict": list(spec.get("strict", []))}
        if spec["nodeType"] == "failure":
            node["label"] = str(it.get("title") or it.get("message") or "")[:120]
            node["status"] = str(it.get("status") or "")
        if uid:
            node["uid"] = uid
        if spec["nodeType"] == "requirement":                          # ONE definition of what counts as a requirement: a statement the producer typed `requirement` (or an untyped one)
            kind = str(it.get("type") or "")
            node["statementType"] = kind
            node["countsAsRequirement"] = kind in ("", "requirement")
        nodes.append(node)
    if skill == "test-failure-analysis":                               # EVERY test result (not only the failures) is an execution-result node: this is what makes execution coverage measurable
        nodes += _execution_nodes(data)
    if skill == "requirements-discovery":                              # features group requirements: a scenario that names only a feature is linked at feature level, not orphaned
        for f in (data.get("features") or []) if isinstance(data, dict) else []:
            if isinstance(f, dict) and f.get("id"):
                nodes.append({"id": str(f["id"]), "aliases": [], "type": "feature", "refs": {"requirementIds": [str(x) for x in (f.get("requirementIds") or []) if x]} if f.get("requirementIds") else {},
                              "textRefs": [], "strict": [], "label": str(f.get("name") or "")[:120]})
    if skill == "requirements-discovery":                              # the consolidated requirements the reader sees (UI-001 ...) cite the originals they consolidate
        for c in report_sheets.ui_consolidated(path, data.get("inventory")):
            nodes.append({"id": c["id"], "aliases": [], "type": "consolidated-requirement", "refs": {"consolidates": c["sourceIds"]} if c["sourceIds"] else {},
                          "textRefs": [], "strict": [], "note": ("; ".join(["observed behaviour: no source requirement record"] if not c["sourceIds"] and not c["unmatched"] else
                                                                      [f"no inventory record for {u}" for u in c["unmatched"]])) or None, "label": c["text"][:120]})
    return nodes


def _unique(taken, rid):
    """`rid`, or `rid#2`, `rid#3` ... when an earlier record of the same output already used it (the record never merges two different tests into one node)."""
    base, n = rid, 1
    while rid in taken:
        n += 1
        rid = f"{base}#{n}"
    taken.add(rid)
    return rid


def result_status(r):
    """passed | failed | error | flaky | skipped | not-implemented, from one `testResults` entry (the shape parse_junit.py writes)."""
    st = str(r.get("status") or "").lower()
    if r.get("flaky") or st == "flaky":
        return "flaky"
    if st == "skipped":
        return "not-implemented" if r.get("notImplemented") else "skipped"
    return {"passed": "passed", "failed": "failed", "broken": "error", "error": "error"}.get(st, "")


def _execution_nodes(data):
    out, taken = [], set()
    rows = data.get("testResults") if isinstance(data, dict) else None
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        st = result_status(r)
        tc = str(r.get("tcId") or r.get("testCase") or "").strip()
        title = str(r.get("title") or "").strip()
        if not st or not (tc or title):
            continue
        refs = {}
        for f, vals in (("testCase", _flat(tc)), ("acIds", _flat(r.get("acIds"))), ("reqIds", _flat(r.get("reqIds")))):
            if vals:
                refs[f] = vals
        out.append({"id": _unique(taken, "RESULT:" + (tc or title[:80])), "aliases": [], "type": EXEC_TYPE, "refs": refs, "textRefs": [], "strict": [], "status": st,
                    "executed": st in EXECUTED_STATUSES, "label": title[:120], "resultSource": str(r.get("source") or "")})
    return out


_TEST_CALL = re.compile(r"\btest(?:\.(only|fixme|skip|fail|slow))?\s*\(")


def _mask(text):
    """The source with the CONTENT of strings and comments blanked (same length), so brackets, `=>` and `expect(` are found only in real code."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and text[i:i + 2] == "//":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif c == "/" and text[i:i + 2] == "/*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in text[i:j]))
            i = j
        elif c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            j = min(j, n - 1)
            out.append(c + "".join("\n" if ch == "\n" else "_" for ch in text[i + 1:j]) + text[j:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def scan_tests(text):
    """(implemented_ids, implemented, stubs) of one Playwright spec file. A test is IMPLEMENTED only when it is a plain test()/test.only() whose body (comments ignored) asserts something
    and it is not tagged @not-implemented; test.fixme/test.skip and empty or comment-only bodies are stubs. Ids are read from the title and tags only, never from the body or comments."""
    masked = _mask(text)
    ids, impl, stubs = set(), 0, 0
    for m in _TEST_CALL.finditer(masked):
        depth, j = 0, m.end() - 1
        while j < len(masked):
            ch = masked[j]
            depth += ch in "([{"
            depth -= ch in ")]}"
            if depth == 0:
                break
            j += 1
        args_m, args_raw = masked[m.end():j], text[m.end():j]
        arrow = args_m.find("=>")
        arrow = arrow if arrow >= 0 else args_m.find("function")
        head_raw = args_raw[:arrow] if arrow >= 0 else args_raw
        body = args_m[arrow:] if arrow >= 0 else ""
        real = m.group(1) in (None, "only") and re.search(r"\bexpect\s*[.(]|\bassert\w*\s*\(", body) and "not-implemented" not in head_raw.lower() and "fixme" not in head_raw.lower()
        if real:
            impl += 1
            ids |= {_canon(x.group(0)) for x in REQ_ID.finditer(head_raw) if not is_generated_id(x.group(0))}
        else:
            stubs += 1
    return ids, impl, stubs


def _archive_node(skill, path, spec):
    """An automation archive: one node. It cites a test case ONLY through a test that is really implemented: from `traceability/automation-traceability.csv` (rows marked Implemented = Yes)
    when the suite carries it, otherwise by reading the spec files (test() with an assertion, id in its title or tags). An id that merely appears in a comment, a locator name, a data file
    or a test.fixme stub is not automation coverage."""
    ids, impl, stubs, source = set(), 0, 0, "spec files"
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if "node_modules" not in n]
            csv_name = next((n for n in names if n.replace("\\", "/").lower().endswith("traceability/automation-traceability.csv")), None)
            if csv_name:
                source = "automation-traceability.csv"
                for r in csv.DictReader(io.StringIO(z.read(csv_name)[:2000000].decode("utf-8-sig", "ignore"))):
                    if (r.get("Implemented") or "").strip().lower() == "yes":
                        impl += 1
                        tc = _canon(r.get("TC ID"))
                        if tc and not is_generated_id(tc):
                            ids.add(tc)
                    else:
                        stubs += 1
            else:
                for n in names:
                    if n.lower().endswith((".spec.ts", ".spec.js", ".test.ts", ".test.js")):
                        i, k, st = scan_tests(z.read(n)[:400000].decode("utf-8", "ignore"))
                        ids |= i
                        impl += k
                        stubs += st
    except (OSError, zipfile.BadZipFile):
        return []
    return [{"id": os.path.basename(path), "aliases": [], "type": spec["nodeType"], "refs": {}, "textRefs": sorted(ids), "strict": [], "implementedTests": impl, "stubTests": stubs,
             "standalone": not ids, "evidence": source,
             "note": f"{impl} implemented test(s), {stubs} stub(s) (test.fixme, empty or assertion-less) not counted as automation; read from {source}"}]


# --------------------------------------------------------------------------------------------------------------------------------------------------------------
# the record
# --------------------------------------------------------------------------------------------------------------------------------------------------------------
def new_record(run_id):
    return {"schema": SCHEMA, "runId": run_id, "revision": 0, "artifacts": {}, "nodes": [], "edges": [], "obsolete": [], "unresolved": [], "ambiguous": [], "history": [], "coverage": {}}


def identity(skill, execution_id, path):
    return f"{skill}:{execution_id or os.path.basename(path)}"


def reconcile(record, artifacts):
    """Fold the given outputs [{skill, executionId, path, sha256?}] into the record. Returns (record, report) where report says what changed: processed / unchanged / replaced /
    obsolete edges. The same output (same identity, same checksum) is never processed twice; a changed or re-run output replaces that skill's nodes."""
    rep = {"processed": [], "unchanged": [], "replaced": [], "missing": []}
    old_edges = {_ekey(e) for e in record["edges"]}
    for a in artifacts:
        skill, path = a["skill"], a["path"]
        if skill not in contract.TRACE_PRODUCERS:
            continue
        if not os.path.isfile(path):
            rep["missing"].append(os.path.basename(path))
            continue
        sha = a.get("sha256") or _sha(path)
        ident = identity(skill, a.get("executionId"), path)
        if record["artifacts"].get(ident, {}).get("sha256") == sha:
            rep["unchanged"].append(ident)
            continue
        # one skill has one current output in the record: a new execution or a changed file replaces the earlier nodes of that skill
        replaced = [i for i, v in record["artifacts"].items() if v["skill"] == skill]
        if replaced:
            rep["replaced"] += replaced
        for i in replaced:
            del record["artifacts"][i]
        record["nodes"] = [n for n in record["nodes"] if n["skill"] != skill]
        nodes = extract(skill, path)
        seen, unique, first_uid = set(), [], {}
        for n in nodes:                                                # a repeated id with the same uid inside one output is one node; a repeated id with ANOTHER uid is another statement
            n.update(skill=skill, executionId=a.get("executionId"), artifact=os.path.basename(path), sha256=sha, key=f"{skill}|{n['id']}")
            if n["key"] in seen and n.get("uid") and n["uid"] != first_uid.get(n["key"]):
                n["key"] = f"{n['key']}#{n['uid']}"
            if n["key"] not in seen:
                seen.add(n["key"])
                first_uid[n["key"]] = n.get("uid")
                unique.append(n)
        record["nodes"] += unique
        lvl = LEVEL_OF.get((contract.TRACE_SPEC.get(skill) or {}).get("nodeType")) or next((LEVEL_OF[n["type"]] for n in unique if n["type"] in LEVEL_OF), None)      # failure analysis counts through its execution-result nodes
        record["artifacts"][ident] = {"skill": skill, "executionId": a.get("executionId"), "artifact": os.path.basename(path), "sha256": sha, "nodes": len(unique),
                                      "countsTowardCoverage": lvl["label"] if lvl else None,
                                      "role": "counts toward " + lvl["label"] if lvl else "traceable only: " + str((contract.TRACE_SPEC.get(skill) or {}).get("coverageNote") or "no coverage level")}
        rep["processed"].append(ident)
    _recompute(record)
    new_edges = {_ekey(e) for e in record["edges"]}
    gone = old_edges - new_edges
    have = {_ekey(e) for e in record["obsolete"]}
    for e in _edges_from_keys(gone):                                   # an edge that no longer holds is kept, marked obsolete, once
        if _ekey(e) not in have:
            record["obsolete"].append({**e, "status": "Obsolete", "reason": "its source output changed or was replaced"})
    record["obsolete"] = [e for e in record["obsolete"] if _ekey(e) not in new_edges]      # an edge that holds again is no longer obsolete
    if rep["processed"]:
        record["revision"] += 1
        record["history"] = (record["history"] + [{"revision": record["revision"], "processed": rep["processed"], "replaced": rep["replaced"],
                                                   "coverage": record["coverage"].get("summary")}])[-50:]
    return record, rep


def _ekey(e):
    return (e["from"], e["to"], e["relationship"], e.get("basis", ""))


def _edges_from_keys(keys):
    return [{"from": a, "to": b, "relationship": r, "basis": bs} for a, b, r, bs in keys]


def _index(nodes):
    idx = {}
    for n in nodes:
        for name in [n["id"]] + n["aliases"]:
            idx.setdefault(_canon(name), []).append(n)
    return idx


def _pick(cands, me):
    """Resolve one cited id to ONE node: the candidate at the lowest (most source-like) level; two nodes at that level is ambiguous. Never the citing node itself."""
    cands = [c for c in cands if c["key"] != me["key"]]
    if not cands:
        return None, []
    best = min(_rank(c["type"]) for c in cands)
    top = [c for c in cands if _rank(c["type"]) == best]
    if len(top) == 1:
        return top[0], []
    return None, top


def _recompute(record):
    nodes = record["nodes"]
    idx = _index(nodes)
    by_key = {n["key"]: n for n in nodes}
    edges, ambiguous, unresolved, seen = [], [], [], set()

    def add(frm, to, rel, basis, evidence, via=None):
        k = (frm["key"], to["key"], rel)                               # ONE edge per pair and relationship: a second route (field and text mention) is not a second link
        if k not in seen and frm["key"] != to["key"]:
            seen.add(k)
            edges.append({"from": frm["key"], "to": to["key"], "relationship": rel, "basis": basis, "evidence": evidence, **({"via": via} if via else {})})

    for n in nodes:
        for field, vals in n["refs"].items():
            for v in vals:
                to, amb = _pick(idx.get(_canon(v), []), n)
                if to is not None:
                    rel = ("consolidation" if field == "consolidates" else "feature grouping" if n["type"] == "feature" else "same source record" if field == "id" else "direct")      # analysis carries the requirement's own id: that is not a citation
                    add(n, to, rel, f"field '{field}'", f"{n['artifact']}: {n['id']}.{field} = {v}")
                elif amb:
                    ambiguous.append({"from": n["key"], "cited": v, "field": field, "candidates": [c["key"] for c in amb], "problem": f"'{v}' matches {len(amb)} records at the same level"})
                elif field in n["strict"]:
                    unresolved.append({"from": n["key"], "cited": v, "field": field, "problem": f"cites '{v}', which no recorded artifact contains"})
        for v in n["textRefs"]:
            to, amb = _pick(idx.get(v, []), n)
            if to is not None:
                add(n, to, "direct", "id written in its own text", f"{n['artifact']}: {n['id']} mentions {v}")
            elif amb:
                ambiguous.append({"from": n["key"], "cited": v, "field": "text", "candidates": [c["key"] for c in amb], "problem": f"'{v}' matches {len(amb)} records at the same level"})
    # derived: a downstream record reaches a source record through a chain of direct links (never a link of its own)
    up = {}
    for e in edges:
        up.setdefault(e["from"], []).append(e)
    direct_pairs = {(e["from"], e["to"]) for e in edges}
    for n in nodes:
        stack, visited = [(n["key"], [n["key"]])], {n["key"]}
        while stack:
            cur, path = stack.pop()
            for e in up.get(cur, []):
                nxt = e["to"]
                if nxt in visited:
                    continue
                visited.add(nxt)
                p2 = path + [nxt]
                if len(p2) > 2 and (n["key"], nxt) not in direct_pairs and e["relationship"] not in NON_COVERAGE_RELS:
                    add(n, by_key[nxt], "derived", "chain of direct links", " -> ".join(by_key[k]["id"] for k in p2), via=[by_key[k]["id"] for k in p2[1:-1]])
                stack.append((nxt, p2))
    record["edges"], record["ambiguous"], record["unresolved"] = edges, ambiguous, unresolved
    record["coverage"] = _coverage(record)


def _coverage(record):
    """Coverage, one figure per LEVEL (user story traceability, test scenario, test case, test data, automation, test execution), each with its numerator and denominator.
    A level is measurable only once an artifact of that kind is in the record; otherwise it says "not measurable yet" and why. A story link is never presented as being tested.
    The overall status of a requirement is relative to the REQUIRED levels present: Covered = reached at every required level present, Partially covered = some, Not covered = none.
    Optional levels (test data, automation) are measured on their own axis and never lower the overall status. Per requirement, `ladder` says for every level reached / missing /
    optional-not-reached / not-run, so a stage that has not run is never confused with a gap. The denominator counts only statements typed `requirement` (printed in `denominator`)."""
    nodes, edges = record["nodes"], record["edges"]
    by_key = {n["key"]: n for n in nodes}
    src_type = next((t for t in SOURCE_TYPES if any(n["type"] == t for n in nodes)), None)
    all_src = [n for n in nodes if n["type"] == src_type] if src_type else []
    sources = [n for n in all_src if n.get("countsAsRequirement", True)]
    excluded = {}
    for n in all_src:
        if not n.get("countsAsRequirement", True):
            excluded[n.get("statementType") or "other"] = excluded.get(n.get("statementType") or "other", 0) + 1
    present = sorted({n["type"] for n in nodes if n["type"] in COVERAGE_TYPES}, key=_rank)
    required_present = [t for t in present if LEVEL_OF[t]["level"] not in OPTIONAL_LEVELS]
    basis_types = required_present or present
    covered_by = {s["key"]: {} for s in sources}
    results_of = {s["key"]: {} for s in sources}                      # requirement -> {result node key: status}: every recorded result that reaches it, executed or not
    for e in edges:
        if e["relationship"] in NON_COVERAGE_RELS:
            continue
        frm, to = by_key.get(e["from"]), by_key.get(e["to"])
        if frm and to and to["key"] in covered_by and frm["type"] in COVERAGE_TYPES:
            if frm["type"] == EXEC_TYPE:
                results_of[to["key"]][frm["key"]] = frm.get("status", "")
                if not frm.get("executed"):                         # a skipped / not-implemented test did not run: it is not execution coverage
                    continue
            covered_by[to["key"]].setdefault(frm["type"], set()).add(frm["id"])
    per, counts = [], {"Covered": 0, "Partially covered": 0, "Not covered": 0}
    for s in sources:
        types = sorted(covered_by[s["key"]], key=_rank)
        if not present:
            status = "No downstream artifacts yet"
        elif set(types) >= set(basis_types):
            status = "Covered"
        elif types:
            status = "Partially covered"
        else:
            status = "Not covered"
        if status in counts:
            counts[status] += 1
        ladder = {}
        for lv in LEVELS:
            nt = lv.get("nodeType")
            ladder[lv["level"]] = ("reached" if nt in types else ("missing" if lv["level"] not in OPTIONAL_LEVELS else "optional-not-reached") if nt in present else "not-run")
        row = {"requirement": s["id"], "key": s["key"], "display": s["aliases"][0] if s["aliases"] else s["id"], "status": status, "coveredBy": {t: sorted(v) for t, v in covered_by[s["key"]].items()},
               "missingTypes": [t for t in basis_types if t not in types], "optionalNotReached": [t for t in present if t not in basis_types and t not in types], "ladder": ladder}
        if EXEC_TYPE in present:
            sts = list(results_of[s["key"]].values())
            tally = {k: sts.count(k) for k in EXEC_STATUSES if sts.count(k)}
            row["execution"] = {"results": tally, "status": ("Failed" if tally.get("failed") or tally.get("error") else "Flaky" if tally.get("flaky") else "Passed" if tally.get("passed")
                                                             else "Not executed" if tally else "No result")}
        per.append(row)
    total = len(sources)
    levels = []
    for lv in LEVELS:
        nt = lv.get("nodeType")
        optional = lv["level"] in OPTIONAL_LEVELS
        if nt and nt in present:
            num = sum(1 for s in sources if nt in covered_by[s["key"]])
            levels.append({"level": lv["level"], "label": lv["label"], "measurable": True, "required": not optional, "numerator": num, "denominator": total,
                           "percent": round(100 * num / total, 1) if total else None, "meaning": lv["meaning"], "eligibility": f"requirements reached by at least one {nt} record (direct or derived link)"})
        else:
            why = lv.get("whyNotMeasurable") or f"no {nt} artifact is in the record yet"
            if nt == EXEC_TYPE and any(n["type"] == "failure" for n in nodes):
                why = "the failure analysis in the record lists failures only (it has no per-test results): regenerate it with the current scripts/parse_junit.py so passed, skipped and not-implemented tests are recorded too"
            levels.append({"level": lv["level"], "label": lv["label"], "measurable": False, "required": not optional, "numerator": None, "denominator": total, "percent": None,
                           "meaning": lv["meaning"], "why": why, "status": "not run"})
    reaches = _reaches_source(nodes, edges, src_type)
    feature_keys = {e["from"] for e in edges if by_key.get(e["to"], {}).get("type") == "feature"}
    unexplained = [n for n in nodes if n["type"] in COVERAGE_TYPES and n["type"] != EXEC_TYPE and n["key"] not in reaches]      # results that name no known test case are counted under `execution`, not as orphans
    feature_level = [n["key"] for n in unexplained if n["key"] in feature_keys]
    observed = [n["key"] for n in unexplained if n["key"] not in feature_keys and _observed_only(n)]
    standalone = [n["key"] for n in unexplained if n["key"] not in feature_keys and n.get("standalone")]
    explained = set(feature_level) | set(observed) | set(standalone)
    orphaned = [n["key"] for n in unexplained if n["key"] not in explained]
    pct = round(100 * counts["Covered"] / total, 1) if total and present else None
    src_keys = {s["key"] for s in sources}
    merged = sum(1 for e in edges if e["relationship"] == "consolidation" and e["to"] in src_keys)      # statements folded into a requirement they repeat
    denominator = {"counts": "source statements typed `requirement` (an untyped one counts); statements of other kinds stay in the record as citable nodes but are not counted",
                   "counted": total, "excludedByType": excluded, "mergedStatements": merged,
                   "text": f"{total} requirement(s) from {total + merged} source statements" + (f"; excluded as not requirements: {', '.join(f'{v} {k}' for k, v in sorted(excluded.items()))}" if excluded else "") + (f"; {merged} repeated statement(s) merged" if merged else "")}
    if not total:
        status_text = "not computable: no requirement record in the run"
    elif not present:
        status_text = "not computable yet: no downstream artifact in the run"
    else:
        status_text = "computed"
    execution = _execution_summary(nodes, reaches, per) if EXEC_TYPE in present else None
    return {"summary": {"sourceType": src_type, "execution": execution, "sourceRequirements": total, "sourceStatements": total + merged, "mergedStatements": merged, "downstreamTypesPresent": present, **counts, "coveragePercent": pct,
                        "coverageStatus": status_text, "denominator": denominator,
                        "coverageFraction": f"{counts['Covered']} of {total}" if total and present else None,
                        "levelsInOverallStatus": [LEVEL_OF[t]["level"] for t in basis_types], "optionalLevels": sorted(OPTIONAL_LEVELS),
                        "basis": "Covered = reached at EVERY required downstream level present in the run (optional levels such as test data and automation are reported on their own axis and never lower it); "
                                 "Partially covered = some of them; Not covered = none. Valid direct and derived mappings only. "
                                 "This is traceability, not test status: only the levels listed under `levels` say what a requirement is covered by.",
                        "levels": levels, "orphanedArtifacts": len(orphaned), "featureLevelOnly": len(feature_level), "observedOnly": len(observed),
                        "automationWithoutImplementedTests": sum(1 for n in nodes if n["type"] == "automation" and not n.get("implementedTests")),
                        "ambiguousMappings": len(record["ambiguous"]), "unresolvedReferences": len(record["unresolved"]),
                        "manyToOne": _multi(edges, by_key, "many-to-one"), "oneToMany": _multi(edges, by_key, "one-to-many")},
            "perRequirement": per, "orphaned": orphaned, "featureLevelOnly": feature_level, "observedOnly": observed}


def _execution_summary(nodes, reaches, per):
    """What the execution-result nodes say: results per status, the pass rate of the tests that ran, the requirements per execution status, and the results that reach no requirement."""
    res = [n for n in nodes if n["type"] == EXEC_TYPE]
    tally = {k: sum(1 for n in res if n.get("status") == k) for k in EXEC_STATUSES}
    ran = sum(tally[k] for k in EXECUTED_STATUSES)
    reqs = {}
    for r in per:
        k = (r.get("execution") or {}).get("status")
        if k:
            reqs[k] = reqs.get(k, 0) + 1
    return {"results": len(res), "byStatus": tally, "executed": ran, "passRate": round(tally["passed"] / ran, 4) if ran else None,
            "requirementsByExecutionStatus": reqs, "resultsWithoutRequirement": sum(1 for n in res if n["key"] not in reaches),
            "basis": "one node per test result; a requirement is execution-covered when a test case (or test) that reaches it ran (passed, failed or flaky); skipped and not-implemented tests did not run"}


def execution_text(record):
    """One sentence on the execution results, or the plain statement that they cannot be measured."""
    s = (record.get("coverage") or {}).get("summary") or {}
    ex = s.get("execution")
    if not ex:
        lv = next((x for x in s.get("levels", []) if x.get("level") == "execution"), None)
        return "execution coverage is not measurable: " + ((lv or {}).get("why") or NO_EXEC_WHY)
    b = ex["byStatus"]
    rate = f"pass rate {round(100 * ex['passRate'], 1)}% of {ex['executed']} executed" if ex.get("passRate") is not None else "no test ran, so no pass rate"
    return (f"{ex['results']} test result(s): {b['passed']} passed, {b['failed'] + b['error']} failed, {b['flaky']} flaky, {b['skipped']} skipped, {b['not-implemented']} not implemented; {rate}; "
            f"{ex['resultsWithoutRequirement']} result(s) reach no requirement")


def _observed_only(n):
    """A scenario / case whose only reference is a free-text source note about observed behaviour ('observed in the live application: ...'): legitimately requirement-less, not broken."""
    refs = n.get("refs") or {}
    return bool(refs) and set(refs) <= {"sourceRef"} and all(re.search(r"observed", str(v), re.I) for v in refs.get("sourceRef", []))


def _reaches_source(nodes, edges, src_type):
    if not src_type:
        return set()
    by_key = {n["key"]: n for n in nodes}
    out = set()
    for e in edges:
        if e["relationship"] not in NON_COVERAGE_RELS and by_key.get(e["to"], {}).get("type") == src_type:
            out.add(e["from"])
    return out


def _multi(edges, by_key, kind):
    """Downstream records citing more than one source requirement (many-to-one), or source requirements reached by more than one downstream record of one type (one-to-many)."""
    if kind == "many-to-one":
        m = {}
        for e in edges:
            if e["relationship"] == "direct" and by_key.get(e["to"], {}).get("type") in SOURCE_TYPES:
                m.setdefault(e["from"], set()).add(e["to"])
        return sum(1 for v in m.values() if len(v) > 1)
    m = {}
    for e in edges:
        f, t = by_key.get(e["from"]), by_key.get(e["to"])
        if e["relationship"] == "direct" and f and t and t["type"] in SOURCE_TYPES and f["type"] in COVERAGE_TYPES:
            m.setdefault((e["to"], f["type"]), set()).add(e["from"])
    return sum(1 for v in m.values() if len(v) > 1)


# --------------------------------------------------------------------------------------------------------------------------------------------------------------
# the mapping as rows (what the workbook and the traceability skill read)
# --------------------------------------------------------------------------------------------------------------------------------------------------------------
MAP_HEADERS = ["Source Requirement ID", "Consolidated Requirement ID", "Downstream Artifact ID", "Artifact Type", "Producing Skill", "Relationship", "Mapping Status", "Evidence / Provenance"]


def mapping_rows(record):
    """One row per mapping: Source Requirement ID | Consolidated Requirement ID | Downstream Artifact ID | Artifact Type | Producing Skill | Relationship | Mapping Status | Evidence.
    Then the requirements with no downstream coverage, the artifacts with no source requirement, ambiguous and unresolved references, each stated as such."""
    by_key = {n["key"]: n for n in record["nodes"]}
    cons = {}
    for e in record["edges"]:                                          # original id -> the consolidated ids that consolidate it
        if e["relationship"] == "consolidation" and e["from"] in by_key and e["to"] in by_key:
            cons.setdefault(e["to"], []).append(by_key[e["from"]]["id"])
    src_type = (record.get("coverage", {}).get("summary") or {}).get("sourceType")
    src_nodes = {n["key"]: n for n in record["nodes"] if n["type"] == src_type}
    rows, not_run = [], []
    for e in record["edges"]:
        if e["relationship"] in NON_COVERAGE_RELS:
            continue
        frm, to = by_key.get(e["from"]), by_key.get(e["to"])
        if not frm or not to or to["type"] != src_type:
            continue
        rows.append([to["id"], ", ".join(sorted(cons.get(to["key"], []))) or "", frm["id"], frm["type"], frm["skill"], e["relationship"], "Mapped",
                     (f"result: {frm.get('status')}; " if frm["type"] == EXEC_TYPE else "") + e["evidence"]])
    for r in (record.get("coverage", {}).get("perRequirement") or []):
        node = src_nodes.get(r.get("key")) or next((v for v in src_nodes.values() if v["id"] == r["requirement"]), None)
        if r["status"] == "No downstream artifacts yet":                          # a stage that has not run is not a gap: one line says so, not a row per requirement
            not_run.append(r["requirement"])
        elif r["status"] == "Not covered":
            rows.append([r["requirement"], ", ".join(sorted(cons.get(node["key"], []))) if node else "", "", "", "", "", r["status"],
                         "no downstream artifact cites this requirement" if r["status"] == "Not covered" else "no downstream artifact has been produced yet"])
        elif r["status"] == "Partially covered":
            rows.append([r["requirement"], ", ".join(sorted(cons.get(node["key"], []))) if node else "", "", ", ".join(r["missingTypes"]), "", "", "Partially covered",
                         "no artifact of these types reaches this requirement: " + ", ".join(r["missingTypes"])])
    if not_run:
        rows.append([f"{len(not_run)} requirement(s)", "", "", "", "", "", "Not applicable yet", "No downstream skill has produced an artifact in this run, so there is nothing to trace and no gap to report."])
    for k in record.get("coverage", {}).get("featureLevelOnly", []):
        n = by_key[k]
        feats = sorted({by_key[e["to"]]["id"] for e in record["edges"] if e["from"] == k and by_key.get(e["to"], {}).get("type") == "feature"})
        rows.append(["", "", n["id"], n["type"], n["skill"], "feature", "Linked at feature level", "cites feature " + ", ".join(feats) + " only: no single requirement is named (not an orphan, and not requirement coverage)"])
    for k in record.get("coverage", {}).get("observedOnly", []):
        n = by_key[k]
        rows.append(["", "", n["id"], n["type"], n["skill"], "", "Observed behaviour", "derived from observed application behaviour: no source requirement exists (expected, not a defect)"])
    for k in record.get("coverage", {}).get("orphaned", []):
        n = by_key[k]
        rows.append(["", "", n["id"], n["type"], n["skill"], "", "Orphaned", "no source requirement can be reached from this artifact"])
    for a in record.get("ambiguous", []):
        n = by_key.get(a["from"], {})
        rows.append([a["cited"], "", n.get("id", ""), n.get("type", ""), n.get("skill", ""), "", "Ambiguous", a["problem"]])
    for u in record.get("unresolved", []):
        n = by_key.get(u["from"], {})
        rows.append([u["cited"], "", n.get("id", ""), n.get("type", ""), n.get("skill", ""), "", "Unresolved reference", u["problem"]])
    return rows


def summary_text(record):
    """One readable statement per level, each as numerator of denominator, then the overall status. States plainly when a level cannot be measured yet."""
    s = (record.get("coverage") or {}).get("summary") or {}
    if not s.get("sourceRequirements"):
        return "no source requirements recorded yet"
    parts = []
    for lv in s.get("levels", []):
        if lv["measurable"]:
            parts.append(f"{lv['label']}: {lv['numerator']} of {lv['denominator']} requirements ({lv['percent']}%)")
        elif lv.get("level") == "execution":
            parts.append(f"{lv['label']}: not measurable ({lv.get('why') or NO_EXEC_WHY})")
        else:
            parts.append(f"{lv['label']}: not measurable yet")
    overall = (f"overall {s['Covered']} covered at every level present, {s['Partially covered']} partially, {s['Not covered']} not covered" if s.get("downstreamTypesPresent")
               else "no downstream artifacts yet, so no requirement can be called covered")
    basis = f"Denominator: {(s.get('denominator') or {}).get('text') or str(s['sourceRequirements']) + ' requirements'}. "
    tail = f" Execution results: {execution_text(record)}." if s.get("execution") else ""
    return basis + "; ".join(parts) + f". {overall}; {s['orphanedArtifacts']} orphaned, {s['ambiguousMappings']} ambiguous.{tail}"


def load(path):
    try:
        with open(path, encoding="utf-8") as h:
            d = json.load(h)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("schema") == SCHEMA else None


def save(path, record):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(record, h, indent=1, ensure_ascii=False)
    os.replace(tmp, path)
