"""Finds which test cases and automated tests are affected when the specification changes, over the artifacts the pipeline really writes.

Usage: python spec_impact.py --old OLD_SPEC.json --new NEW_SPEC.json --cases TESTCASES.json [--automation automation-traceability.csv] [--out impact.json] [--fail-on-impact]

Specification: `requirements-analysis_*.json` (`specification.requirements[]`: id, uid, text, acceptanceCriteria, featureAcceptanceCriteria), a bare `requirements[]` list, or the legacy
`features[].acceptanceCriteria[]` shape. Test cases: `testcases_*.json` (`testCases[]`: id, acId, requirementIds) or the legacy `testCases[].acId`.
A unit is keyed by its business id (FR-01, AC-03 ...); a generated id (ART-...) is not stable between runs, so such a unit is keyed by its normalised text and a text edit then shows as removed + added.
Several acceptance criteria / requirements sharing one id are all kept (never collapsed). A test case is affected when ANY id it cites (acId, requirementIds, uid) belongs to a changed or removed unit.
Exit code 0 = analysed (see `impact` in the output); 3 only with --fail-on-impact when impact is found; 4 = output exists (never overwritten); 2 = unreadable input.
"""
import argparse
import csv
import json
import os
import re
import sys

GENERATED = re.compile(r"^ART-", re.I)


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip().lower()


def _load(path):
    with open(path, encoding="utf-8-sig") as h:
        return json.load(h)


def units(spec):
    """{key: {'text', 'ids', 'kind'}} of the requirements and acceptance criteria of a specification of any supported shape."""
    out = {}

    def add(ids, text, kind):
        ids = [str(i) for i in ids if i]
        biz = next((i for i in ids if not GENERATED.match(i)), "")
        key = f"{kind}:{biz}" if biz else f"{kind}:text:{_norm(text)}"
        n, k = 2, key
        while k in out and biz:                                       # duplicate ids stay distinct units
            k, n = f"{key}#{n}", n + 1
        out[k] = {"text": _norm(text), "ids": set(ids), "kind": kind}

    if not isinstance(spec, dict):
        return out
    reqs = (spec.get("specification") or {}).get("requirements") if isinstance(spec.get("specification"), dict) else None
    reqs = reqs if reqs is not None else spec.get("requirements")
    for r in reqs or []:
        if not isinstance(r, dict):
            continue
        add([r.get("id"), r.get("uid")] + list(r.get("featureAcceptanceCriteria") or []), r.get("text") or r.get("acceptanceCriteria"), "requirement")
    for f in spec.get("features") or []:                              # legacy shape
        for a in (f.get("acceptanceCriteria") or []) if isinstance(f, dict) else []:
            if isinstance(a, dict):
                add([a.get("id")], "|".join(str(a.get(x, "")) for x in ("given", "when", "then")), "acceptance-criterion")
    return out


def cited_ids(case):
    ids = {str(case.get("acId") or ""), str(case.get("uid") or "")}
    ids.update(str(x) for x in (case.get("requirementIds") or []))
    return {i for i in ids if i}


def _label(k):
    return "(text) " + k.split(":text:", 1)[1][:80] if ":text:" in k else k.split(":", 1)[1]


def analyse(old, new, cases, automation=()):
    o, n = units(old), units(new)
    changed = [k for k in o if k in n and o[k]["text"] != n[k]["text"]]
    removed = [k for k in o if k not in n]
    added = [k for k in n if k not in o]
    touched = {}
    for k in changed + removed:
        for i in o[k]["ids"] | (n[k]["ids"] if k in n else set()):
            touched.setdefault(i, k)
    auto = {}
    for row in automation:
        auto.setdefault((row.get("TC ID") or "").strip(), []).append(row)
    rows = []
    for c in cases:
        hit = sorted(i for i in cited_ids(c) if i in touched)
        if not hit:
            continue
        kinds = {("removed" if touched[i] in removed else "changed") for i in hit}
        reason = "source removed: retire or re-map the test" if kinds == {"removed"} else "source text changed: re-check steps, data and expected result"
        tests = [f"{a.get('Spec file', '')} :: {a.get('Test title', '')}" for a in auto.get(str(c.get("id")), []) if (a.get("Implemented") or "Yes").lower() == "yes"]
        rows.append({"tcId": c.get("id"), "via": hit, "reason": reason, "reviewStatus": str(c.get("reviewStatus") or ""), "automatedTests": tests})
    return {"impact": bool(changed or removed or added), "changed": [_label(k) for k in changed], "removed": [_label(k) for k in removed], "added": [_label(k) for k in added],
            "affectedTestCases": rows, "newItemsNeedingCases": [_label(k) for k in added],
            "note": "Units are keyed by business id; a generated ART- id is keyed by text, so an edit of such a unit appears as removed + added."}


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--automation", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--fail-on-impact", action="store_true")
    a = ap.parse_args(argv)
    try:
        old, new, cs = _load(a.old), _load(a.new), _load(a.cases)
        auto = []
        if a.automation and os.path.isfile(a.automation):
            with open(a.automation, encoding="utf-8-sig", newline="") as h:
                auto = list(csv.DictReader(h))
    except (OSError, ValueError) as e:
        print(f"cannot read an input: {e}", file=sys.stderr)
        return 2
    cases = [c for c in ((cs.get("testCases") if isinstance(cs, dict) else cs) or []) if isinstance(c, dict)]
    res = analyse(old, new, cases, auto)
    text = json.dumps(res, indent=2, ensure_ascii=False)
    if a.out:
        if os.path.exists(a.out):
            print(f"{a.out} exists; existing files are never overwritten", file=sys.stderr)
            return 4
        with open(a.out, "w", encoding="utf-8") as h:
            h.write(text)
    else:
        print(text)
    print(f"Changed: {len(res['changed'])}  Removed: {len(res['removed'])}  Added: {len(res['added'])}  Affected test cases: {len(res['affectedTestCases'])}" + (f"  Written to {a.out}" if a.out else ""),
          file=sys.stderr)
    return 3 if (a.fail_on_impact and res["impact"]) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
