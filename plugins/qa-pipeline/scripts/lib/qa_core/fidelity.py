"""Input-fidelity check: does a skill's output say something its inputs do not?

It runs for EVERY skill, on every JSON output (and on the JSON files inside a Playwright suite archive), against the run's inputs and the outputs of the
earlier skills the skill was given. It looks only at claims an output presents as coming from its sources, so it can be checked without judging wording:

  quoted     text the output quotes ("..." or the typographic quotes) must appear in an input;              blocking: a quote nobody wrote is an invention
  reference  an id the output cites as its source (requirementIds, acId, storyId, scenarioId, ...) must be   blocking: a link to nothing breaks traceability
             in an input or be an id the output itself defines
  value      a number with a unit or a limit stated in an expected result or test data (50 characters,     warning: a value may be legitimately derived (a boundary
             10%, 3 attempts, 5 MB) that no input states                                                     next to a stated limit), so a person checks it

Questions, notes, limitations and the plugin's own bookkeeping are not claims about the source and are not checked. Nothing is changed or guessed: the result
is a list of findings with where they are. With no readable input the check says it could not run; it never reports a clean result it did not compute."""
import json
import os
import re
import zipfile

_QUOTE = re.compile(r'"([^"\n]{3,400})"|“([^”\n]{3,400})”')
_REF_KEYS = ("requirementIds", "requirementId", "requirements", "forRequirement", "forRequirements", "sourceRequirementIds", "acId", "acIds", "storyId", "storyIds",
             "scenarioId", "scenarioIds", "sourceReqs", "sourceRef", "featureId", "testCaseId", "testCaseIds", "testCase")
_VALUE_KEYS = ("expected", "expectedResult", "expectedOutput", "testData", "data", "value", "values", "then", "outcome")
_SKIP_KEYS = {"openQuestions", "questions", "notes", "note", "limitations", "limitation", "warnings", "metadata", "basis", "reason", "reasons", "summary", "validation",
              "generatedOn", "createdAt", "status", "approvalStatus", "inputStatus", "upstreamUsed", "sources", "derivation", "productOwnerClarification", "history",
              "engineNotes", "clarification", "rationale", "assumptions", "derivedAssumptions", "coverage", "qualityGate", "validationGates"}
_ID_SHAPE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:[-.][A-Za-z0-9_]+)+$")
_VALUE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|characters?|chars?|digits?|attempts?|times|seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|"
                    r"kb|mb|gb|tb|bytes?|items?|rows?|records?|users?|files?|pages?|ms)\b", re.I)


def _skipped(key):
    """Bookkeeping, not a claim about the source: the listed keys and any field that explains the plugin's own reasoning (*Basis, *Reason, *Rationale, *Note)."""
    return key in _SKIP_KEYS or bool(re.search(r"(basis|reason|rationale|note|notes)$", str(key), re.I))


def _norm(t):
    t = str(t or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", t).strip().lower()


def _strings(v, path="", skip=True):
    """(json path, string) for every string of a JSON value; bookkeeping keys are skipped."""
    if isinstance(v, dict):
        for k, x in v.items():
            if skip and _skipped(k):
                continue
            yield from _strings(x, f"{path}.{k}" if path else str(k), skip)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from _strings(x, f"{path}[{i}]", skip)
    elif isinstance(v, str):
        yield path, v


def _json_docs(path):
    """The JSON documents of an output: the file itself, or the JSON members of a suite archive."""
    if path.lower().endswith(".zip"):
        out = []
        try:
            with zipfile.ZipFile(path) as z:
                for n in z.namelist():
                    if n.lower().endswith(".json") and "node_modules" not in n:
                        try:
                            out.append((n, json.loads(z.read(n).decode("utf-8-sig"))))
                        except ValueError:
                            continue
        except (OSError, zipfile.BadZipFile):
            return []
        return out
    try:
        with open(path, encoding="utf-8-sig") as h:
            return [(os.path.basename(path), json.load(h))]
    except (OSError, ValueError):
        return []


def _source_text(path):
    """All the text an input holds: a JSON file's strings (every key: an upstream output's questions are sources too), else what the shared reader extracts."""
    docs = _json_docs(path) if path.lower().endswith((".json", ".zip")) else []
    if docs:
        return " \n".join([s for _n, d in docs for _p, s in _strings(d, skip=False)] + [k for _n, d in docs for k in _keys(d)])    # an index keyed by id defines those ids
    try:
        from . import records, resolver
        parts = []
        for r in records.records(resolver.resolve_file(path)):
            parts += [str(r.get(k) or "") for k in ("id", "sourceId", "title", "text", "steps", "expected", "data", "pre", "ac")]
            parts += [str(x) for x in (r.get("fields") or {}).values()]
            ref = r.get("ref") if isinstance(r.get("ref"), dict) else {}
            parts += [str(x) for x in ref.values()]
        return " \n".join(parts)
    except Exception:                                                 # noqa: BLE001 - an unreadable input is reported as not read, never as matching
        return None


def _keys(v):
    if isinstance(v, dict):
        for k, x in v.items():
            yield str(k)
            yield from _keys(x)
    elif isinstance(v, list):
        for x in v:
            yield from _keys(x)


def _family(norm_id):
    """The id's family: "fr-99" -> "fr", "us-01-ac1" -> "us"; '' when it has none."""
    m = re.match(r"^([a-z][a-z0-9]*(?:-[a-z]+)*)-\d", norm_id)
    return m.group(1) if m else ""


def _own_ids(doc):
    ids = set()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("id", "uid", "canonicalId", "bizId") and isinstance(x, (str, int)):
                    ids.add(_norm(x))
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(doc)
    return ids


def _refs(doc, path=""):
    """(json path, id) for every id the output cites as its source."""
    if isinstance(doc, dict):
        for k, x in doc.items():
            if _skipped(k):
                continue
            p = f"{path}.{k}" if path else str(k)
            if k in _REF_KEYS:
                for v in (x if isinstance(x, list) else [x]):
                    if isinstance(v, (str, int)) and str(v).strip():
                        pieces = [x.strip() for x in re.split(r"[;,]\s*", str(v)) if x.strip()]
                        if not all(_ID_SHAPE.match(x) for x in pieces):          # a text reference ("4.3 Group, Shipped row") splits only at semicolons
                            pieces = [x.strip() for x in str(v).split(";") if x.strip()]
                        for one in pieces:
                            yield p, one
            else:
                yield from _refs(x, p)
    elif isinstance(doc, list):
        for i, x in enumerate(doc):
            yield from _refs(x, f"{path}[{i}]")


def _bare(t):
    """Letters and digits only, single-spaced: a section sign or a full stop after a section number does not matter."""
    return " ".join(re.findall(r"[a-z0-9]+", _norm(t)))


def _strip_location(ref, source_names):
    """A reference such as "design.docx, 4.3 Group, row 7" names a source file and a location label besides the document text: only the text is looked up."""
    t = str(ref)
    for n in sorted(source_names or [], key=len, reverse=True):
        if t.lower().startswith(n.lower()):
            t = t[len(n):].lstrip(" ,:;")
            break
    return re.sub(r"(?:,?\s*\b(?:row|page|sheet|slide|line|para(?:graph)?)\s+[\w.]+)+\s*$", "", t, flags=re.I).strip(" ,")


def _in(norm_corpus, text):
    t = _norm(text).strip(" .,:;")
    if not t:
        return True
    parts = [p.strip(" .,:;") for p in re.split(r"\.\.\.|…", t) if p.strip(" .,:;")]     # a quote shortened with "..." is checked piece by piece
    return all(p in norm_corpus for p in parts)


def check(output_path, source_paths):
    """-> {file, status, checked, sources, deviations[{kind, where, value, blocking}], blocking, warnings, note}. status: ok | deviations | not-checked."""
    docs = _json_docs(output_path)
    if not docs:
        return {"file": os.path.basename(output_path), "status": "not-checked", "checked": 0, "sources": [], "deviations": [], "blocking": 0, "warnings": 0,
                "note": "the output is not JSON and holds no JSON file, so it could not be compared with its inputs"}
    return _check(os.path.basename(output_path), docs, source_paths, exclude=output_path)


def check_doc(doc, source_paths, name="(in memory)"):
    """The same check on a document not yet written (a builder validates before it writes)."""
    return _check(name, [(name, doc)], source_paths)


def _check(name, docs, source_paths, exclude=None):
    res = {"file": name, "status": "not-checked", "checked": 0, "sources": [], "deviations": [], "blocking": 0, "warnings": 0, "note": ""}
    texts, unread = [], []
    for s in source_paths or []:
        if not s or (exclude and os.path.abspath(s) == os.path.abspath(exclude)) or not os.path.isfile(s):
            continue
        t = _source_text(s)
        (texts.append(t) if t else unread.append(os.path.basename(s)))
        if t:
            res["sources"].append(os.path.basename(s))
    if not texts:
        res["note"] = "no input could be read, so the output could not be compared with its inputs" + (f" (unreadable: {', '.join(unread)})" if unread else "")
        return res
    corpus = _norm(" \n".join(texts))
    bare_corpus = _bare(corpus)
    seen = set()
    for member, doc in docs:
        own = _own_ids(doc)
        for where, s in _strings(doc):
            for m in _QUOTE.finditer(s):
                q = m.group(1) or m.group(2)
                res["checked"] += 1
                if len(q.split()) >= 2 and not _in(corpus, q) and (q, "quoted") not in seen:
                    seen.add((q, "quoted"))
                    res["deviations"].append({"kind": "quoted", "where": f"{member}: {where}", "value": q, "blocking": True})
            if where.rsplit(".", 1)[-1].split("[")[0] in _VALUE_KEYS:
                for m in _VALUE.finditer(s):
                    res["checked"] += 1
                    v = m.group(0)
                    if _norm(v) not in corpus and re.sub(r"\s+", "", _norm(v)) not in corpus.replace(" ", "") and (v, "value") not in seen:
                        seen.add((v, "value"))
                        res["deviations"].append({"kind": "value", "where": f"{member}: {where}", "value": v, "blocking": False})
        for where, ref in _refs(doc):
            res["checked"] += 1
            r = _norm(ref)
            if not _ID_SHAPE.match(ref.strip()):                       # a section or heading reference ("4.1 Assembly - In Fabrication") is checked as text, punctuation aside
                text_ref = _strip_location(ref, res["sources"])
                parts = [x for x in re.split(r"\s+[-\u2013]\s+", text_ref) if _bare(x)]
                if any(_bare(x) not in bare_corpus for x in parts) and (ref, "reference") not in seen:
                    seen.add((ref, "reference"))
                    res["deviations"].append({"kind": "reference", "where": f"{member}: {where}", "value": ref, "blocking": True})
                continue
            if r not in own and not re.search(rf"(?<![a-z0-9]){re.escape(r)}(?![a-z0-9])", corpus) and (ref, "reference") not in seen:
                seen.add((ref, "reference"))
                fam = _family(r)                                       # FR-99 beside FR-01..FR-10 is invented; an AC-01 when no input uses AC- ids cannot be verified either way
                known_family = bool(fam) and bool(re.search(rf"(?<![a-z0-9]){re.escape(fam)}-\d", corpus))
                res["deviations"].append({"kind": "reference", "where": f"{member}: {where}", "value": ref, "blocking": known_family,
                                          **({} if known_family else {"note": "no input uses this kind of id, so it could not be verified"})})
    res["blocking"] = sum(1 for d in res["deviations"] if d["blocking"])
    res["warnings"] = len(res["deviations"]) - res["blocking"]
    res["status"] = "deviations" if res["deviations"] else "ok"
    if unread:
        res["note"] = f"not compared with unreadable input(s): {', '.join(unread)}"
    return res


def run(skill, paths, source_paths):
    return [dict(check(p, source_paths), skill=skill) for p in paths if p and os.path.isfile(p)]


def blockers(results):
    """Approval blockers: one line per output with blocking deviations (quoted text or cited ids no input states)."""
    out = []
    for r in results or []:
        b = [d for d in r["deviations"] if d["blocking"]]
        if b:
            sample = "; ".join(f'{d["kind"]} "{d["value"][:80]}"' for d in b[:3])
            out.append(f"{r['file']} states {len(b)} thing(s) no input states ({sample}{'; ...' if len(b) > 3 else ''})")
    return out


def sentence(results):
    """One line for the run report's validation text."""
    if not results:
        return ""
    if all(r["status"] == "not-checked" for r in results):
        return "Input-fidelity check: not run (" + "; ".join(r["note"] for r in results if r["note"])[:200] + ")"
    b = sum(r["blocking"] for r in results)
    w = sum(r["warnings"] for r in results)
    n = sum(r["checked"] for r in results)
    if not b and not w:
        return f"Input-fidelity check: every quoted text, cited reference and stated value ({n} checked) is found in the inputs"
    return (f"Input-fidelity check: {b} statement(s) not found in the inputs" if b else "Input-fidelity check: no invented quote or reference") + \
           (f"; {w} value(s) to confirm (not stated in the inputs)" if w else "") + f" ({n} checked)"
