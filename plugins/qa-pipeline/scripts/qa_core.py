#!/usr/bin/env python3
"""Command line for the shared QA backend. Every skill calls this instead of parsing files itself.

  qa_core.py resolve <input>... [--out <dir>]            detect, extract, normalize any files/folders/URLs/text
  qa_core.py browser-plan <url>                          the Claude-in-Chrome steps for that URL
  qa_core.py browser-ingest <evidence.json> [--out <dir>] validate what the browser really did; normalize it
  qa_core.py discover|analyze|stories <input>... --out <dir>   the three requirement skills' backend
  qa_core.py dedup --source <in>[::type] [--target <in>[::type]] --out <dir>
  qa_core.py trace --source <in>[::type] --target <in>[::type] --out <dir> [--charts]
  qa_core.py execution-report --results <parsed results> --analysis <analysis.json> [--impact <spec impact>] --out <dir>   Test Failure Analysis: its ONE final JSON
  qa_core.py proposals --proposals <drafted proposals.json> [--report <execution report>] --out <dir>   Test Failure Analysis: its proposals, ONE new DRAFT file
  qa_core.py testdata --cases <in> [--context <in>...] --out <dir>
  qa_core.py architecture <input> --out <dir>
  qa_core.py playwright [--ui <evidence.json|html>] [--cases <in>] --out <dir>   at least one of --ui and --cases
  qa_core.py outline <input>... [--file <run.json>]       sections of an input: counts and approximate size (never the content)
  qa_core.py slice <input> [--section K] [--critical] [--from N] [--to N] [--max CHARS]   chosen sections (or only their critical units), bounded, with source references
  qa_core.py view <input>... --skill <id> [--budget CHARS]   what one skill needs within a character budget (BUDGET_INSUFFICIENT rather than truncation)
  qa_core.py recommend --request "<text>" [--inputs <in>...] [--states a=COMPLETED,b=SKIPPED]
  qa_core.py workflow <create|begin|ask|go|skip|stop|finish|cancel|refresh|view|complete|fail|heartbeat|recover|verify|restore> ...
Results are written as new timestamped files (never overwriting) and a short JSON summary is printed.
"""
import argparse
import csv
import glob
import json
import os
import re
import sys

sys.dont_write_bytecode = True   # never leave __pycache__ / .pyc beside the plugin (python -I ignores PYTHONDONTWRITEBYTECODE)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "lib"))

from qa_core import diag, contract, architecture, browser, charts, dedup, discovery, fetchers, playwright_gen, recommend as rec, reqs, resolver, state, store, testdata, trace, urls, view as qview  # noqa: E402
from qa_core.records import records  # noqa: E402


def _read_json(path):
    """A plugin JSON file (for example the Discovery output handed to analysis), or None when no path is given or it cannot be read."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8-sig") as h:
            data = json.load(h)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def out_json(out, base, data):
    if isinstance(data, dict) and "openQuestions" not in data:           # every JSON response carries its open questions (an empty list when there are none)
        clar = data.get("clarification")
        data = {**data, "openQuestions": list(clar.get("openQuestions", [])) if isinstance(clar, dict) else []}
    path = state.artifact_path(out, base, "json")
    with open(path, "w", encoding="utf-8") as h:
        json.dump(data, h, indent=2, ensure_ascii=False)
    return path


def run_input(spec, run_file):
    """The cached artifact a run recorded for input `IN-nnn` (no network, the source is not contacted), or None when `spec` is not a run input id."""
    import re
    if not run_file:
        return None
    live = state.Workflow(run_file).load()["inputs"]
    if not re.fullmatch(r"IN-\d+", spec or ""):         # the source itself, named the way the run registered it, is the same input: it is read from the run's kept extraction
        same = [i for i in live if not i.get("removed") and i.get("extractedPath") and spec and i.get("location") and
                os.path.normcase(os.path.abspath(i["location"])) == os.path.normcase(os.path.abspath(spec))]
        if len(same) != 1:
            return None
        spec = same[0]["id"]
    rec = next((i for i in live if i.get("id") == spec), None)
    if rec is None or rec.get("removed"):
        raise state.StateError(f"no live input {spec} in this workflow")
    loc = rec.get("location")
    if not loc:
        raise state.StateError(f"input {spec} has no recorded source: add it again with `workflow input --action replace --id {spec} --input <source>`")
    ep = rec.get("extractedPath")
    if ep:                                                 # the ONE extraction of this input in this run: read it, never extract the source again
        if os.path.isfile(loc) and rec.get("sha256") and state.sha256_file(loc) != rec["sha256"]:
            raise state.StateError(f"input {spec} changed on disk since it was extracted (the extracted copy is stale); replace it with `workflow input --action replace --id {spec} --input <file>` to extract it again")
        if not os.path.isfile(ep) or state.sha256_file(ep) != rec.get("extractedSha256"):
            raise state.StateError(f"the extracted copy of input {spec} is missing or was changed; replace the input with `workflow input --action replace --id {spec} --input <file>` to extract it again")
        with open(ep, encoding="utf-8") as h:
            art = json.load(h)
    else:                                                  # a run recorded before extraction was kept: extract once more, as such runs always did
        art = resolver.resolve([loc])["artifacts"][0]
        if rec.get("sha256") and art.get("meta", {}).get("sha256") and art["meta"]["sha256"] != rec["sha256"]:
            raise state.StateError(f"input {spec} changed on disk since the run started; replace it with `workflow input --action replace --id {spec} --input <file>`")
    art["inputId"], art["name"] = spec, rec.get("name") or art["name"]
    return art


def keep_extraction(wf, artifacts, only_ids=None):
    """Keep the one extraction of each registered input of this run as `extracted-input_<runId>_<IN-nnn>.json` in the run's output folder and record its path and SHA-256 on the input.
    Downstream skills read this artifact (`run_input`); the source is not extracted again. `artifacts` are the resolver's artifacts, in the order the inputs were registered."""
    st = wf.load()
    live = [i for i in st["inputs"] if not i.get("removed") and (only_ids is None or i.get("id") in only_ids)]
    out_dir = st.get("outputDir") or os.path.dirname(os.path.abspath(wf.path))
    kept = []
    for rec, art in zip(live, artifacts):
        if not isinstance(art, dict) or rec.get("extractedPath"):
            continue
        body = dict(art, inputId=rec["id"], runId=st.get("runId"))
        path = os.path.join(out_dir, f"extracted-input_{st.get('runId')}_{rec['id']}.json")
        with open(path, "w", encoding="utf-8") as h:
            json.dump(body, h, ensure_ascii=False)
        wf.attach_extraction(rec["id"], path, state.sha256_file(path))
        kept.append(rec["id"])
    return kept


def load(spec, run_file=None):
    """'path[::type]' or URL or run input id (IN-001, with the run file) -> (artifact, records). Browser evidence JSON is recognised and ingested."""
    cached = run_input(spec, run_file)
    if cached is not None:
        return cached, records(cached, None)
    forced = None
    if "::" in spec and not spec.lower().startswith(("http://", "https://")):
        spec, forced = spec.rsplit("::", 1)
    if spec.lower().endswith(".json") and os.path.isfile(spec):
        try:
            data = json.load(open(spec, encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("source") in (*browser.REAL_SOURCES, "mock") and "pages" in data:
                art = browser.ingest(data)["artifact"]
                return art, records(art, forced)
        except ValueError:
            pass
    art = resolver.resolve(spec)["artifacts"][0]
    if forced:
        art["artifactType"] = forced
    return art, records(art, forced)


def unusable(art):
    if art["status"]["stage"] in ("BROWSER_REQUIRED", "ERROR", "UNSUPPORTED", "NEEDS_VISUAL_ANALYSIS", "AUTH_REQUIRED", "PERMISSION_DENIED", "METADATA_ONLY", "INACCESSIBLE") or not art["status"]["ok"]:
        return {"ok": False, "input": art["name"], "status": art["status"]["stage"], "limitations": art["status"]["limitations"], "alternatives": art["status"]["alternatives"]}
    return None


MIN_USABLE_INPUTS = 1                                    # the run fails only when fewer inputs than this could be read; above it, one bad input never aborts the others
_SKIPPED_STAGES = ("UNSUPPORTED", "BROWSER_REQUIRED", "NEEDS_VISUAL_ANALYSIS", "METADATA_ONLY")     # not read by design: the person can supply another form; every other unusable stage is a FAILURE


def load_each(specs, run_file=None):
    """Load every input on its own. Returns (loaded, statuses, unusable_inputs): `loaded` is [(artifact, records)] for the inputs that could be read, `statuses` one entry per input
    ({input, source, status PROCESSED|FAILED|SKIPPED, stage, reason, alternatives}) in the order given, `unusable_inputs` the entries in the older {ok, input, status, limitations, alternatives} shape.
    A load that raises is recorded as a failed input with its exception type and message; it is never swallowed and never stops the other inputs."""
    loaded, statuses, bad = [], [], []
    for spec in specs:
        try:
            art, rs = load(spec, run_file)
        except Exception as e:                           # noqa: BLE001 - recorded per input below, not hidden
            reason = f"{type(e).__name__}: {e}"
            diag.warn("cli", "input_not_read", input=spec, error=reason)
            alt = ["check the path or link, or provide the content another way"]
            statuses.append({"input": spec, "source": spec, "status": "FAILED", "stage": "LOAD_ERROR", "reason": reason, "alternatives": alt})
            bad.append({"ok": False, "input": spec, "status": "LOAD_ERROR", "limitations": [reason], "alternatives": alt})
            continue
        u = unusable(art)
        if u:
            stage = u["status"]
            statuses.append({"input": art["name"], "source": spec, "status": "SKIPPED" if stage in _SKIPPED_STAGES else "FAILED", "stage": stage,
                             "reason": "; ".join(u["limitations"]) or stage, "alternatives": u["alternatives"]})
            bad.append(u)
            continue
        loaded.append((art, rs))
        statuses.append({"input": art["name"], "source": spec, "status": "PROCESSED", "stage": art["status"]["stage"], "records": len(rs)})
    return loaded, statuses, bad


def load_handoff(path, need, run_file=None):
    """The upstream Requirements Discovery output given with --handoff, VERIFIED: returns (data, problems). `problems` is empty when the file exists, is a JSON object, has the lists in `need`
    (a Discovery output has `inventory`; stories also need `requirements`) and, when the run file registers that very file, still has the SHA-256 it was registered with.
    No path given -> (None, []). A path that fails any check is a problem, never a silent 'no hand-off'."""
    if not path:
        return None, []
    if not os.path.isfile(path):
        return None, [f"the hand-off file does not exist: {path}"]
    try:
        with open(path, encoding="utf-8-sig") as h:
            data = json.load(h)
    except (OSError, ValueError) as e:
        return None, [f"the hand-off file is not readable JSON ({e}): {path}"]
    if not isinstance(data, dict):
        return None, [f"the hand-off file is not a JSON object: {path}"]
    problems = [f"the hand-off file is not a Requirements Discovery output: '{k}' is missing or not a list" for k in need if not isinstance(data.get(k), list)]
    if isinstance(data.get("inventory"), list) and not data["inventory"]:     # the inventory is what is handed over; an empty `requirements` list is a valid Discovery (user stories or UI items only)
        problems.append("the hand-off file holds an empty 'inventory': there is nothing to hand over")
    if run_file and not problems:
        try:
            registered = [x for u in state.Workflow(run_file).handoff(source="requirements-discovery")["upstream"] for x in u["artifacts"]]
        except (state.StateError, OSError, ValueError):
            registered = []                              # --file is not a usable run record: nothing registered to compare with
        mine = next((x for x in registered if os.path.abspath(x["path"]) == os.path.abspath(path)), None)
        if mine and not mine["unchanged"]:
            problems.append(f"the hand-off file changed after the run registered it (SHA-256 differs): {path}. Run Requirements Discovery again, or approve the edited file")
    return (data if not problems else None), problems


def upstream_output(run_file, source):
    """The JSON output a completed earlier skill registered in this run: {path, unchanged, approval}, or None when the run has none."""
    if not run_file:
        return None
    try:
        ups = state.Workflow(run_file).handoff(source=source)["upstream"]
    except (state.StateError, OSError, ValueError):
        return None
    arts = [x for u in ups for x in u["artifacts"] if str(x.get("path") or "").lower().endswith(".json")]
    own = [x for x in arts if os.path.basename(x["path"]).lower().startswith(contract.canonical(source) + "_")]
    return (own or arts or [None])[-1]


def load_spec(path, run_file=None):
    """The Specification Analysis output, VERIFIED like a hand-off: (data, problems). A file that is missing, unreadable, not an analysis output, or changed
    after the run registered it is a problem, never silently ignored."""
    if not path:
        return None, []
    if not os.path.isfile(path):
        return None, [f"the Specification Analysis file does not exist: {path}"]
    try:
        with open(path, encoding="utf-8-sig") as h:
            data = json.load(h)
    except (OSError, ValueError) as e:
        return None, [f"the Specification Analysis file is not readable JSON ({e}): {path}"]
    if not isinstance(data, dict) or not isinstance((data.get("specification") or {}).get("requirements"), list):
        return None, [f"the file is not a Specification Analysis output ('specification.requirements' is missing): {path}"]
    mine = upstream_output(run_file, "requirements-analysis") if run_file else None
    if mine and os.path.abspath(mine["path"]) == os.path.abspath(path) and not mine["unchanged"]:
        return None, [f"the Specification Analysis file changed after the run registered it (SHA-256 differs): {path}"]
    return data, []


def fail_inputs(arts):
    bad = [x for x in (unusable(a) for a in arts) if x]
    if bad:
        print(json.dumps({"ok": False, "error": "input not usable yet", "inputs": bad}, indent=2, ensure_ascii=False))
        return True
    return False


def _snapshot(folder):
    """{path: (mtime, size)} of every file under the run folder, except the run's own bookkeeping files."""
    snap = {}
    if folder and os.path.isdir(folder):
        for root, dirs, files in os.walk(folder):
            for f in files:
                if state.is_housekeeping(f):
                    continue
                full = os.path.join(root, f)
                try:
                    st = os.stat(full)
                    snap[os.path.abspath(full)] = (st.st_mtime_ns, st.st_size)
                except OSError:
                    pass
    return snap


_RUN = {"file": None}                                    # the run named with --run (engine commands read its registered upstream outputs)


def main(argv=None):
    """Engine commands may name the run they work for (`--run <run.json> --run-skill <id>`): their start and end are then recorded as activity events in
    that run (real operations only). Everything else is unchanged."""
    argv = list(sys.argv[1:] if argv is None else argv)
    for flag, var in (("--fresh", "QA_FRESH"), ("--allow-stale", "QA_ALLOW_STALE")):   # re-verify remote sources / knowingly accept an unverified cached copy
        if flag in argv:
            argv.remove(flag)
            os.environ[var] = "1"
    run = skill = None
    for flag in ("--run", "--run-skill"):
        if flag in argv:
            i = argv.index(flag)
            val = argv[i + 1] if i + 1 < len(argv) else None
            del argv[i:i + 2]
            if flag == "--run":
                run = val
            else:
                skill = val
    cmd = next((x for x in argv if not x.startswith("-")), "")
    _RUN["file"] = run
    wf = state.Workflow(run) if run and skill and cmd != "workflow" else None

    def note(text, status, err=None, elapsed_ms=None):
        if wf is not None:
            try:
                wf.activity(skill, text, status, error=err, elapsed_ms=elapsed_ms)
            except Exception:  # noqa: BLE001 - recording activity never changes what an engine does
                pass

    out_dir = None
    if wf is not None:
        try:
            out_dir = wf.load().get("outputDir")
        except Exception:  # noqa: BLE001 - recording never changes what an engine does
            out_dir = None
    before = _snapshot(out_dir)

    def record_outputs():
        """The files this engine call wrote into the run folder are recorded as produced by the running skill (checksums included)."""
        if wf is None or not out_dir:
            return
        try:
            after = _snapshot(out_dir)
            wf.produce(skill, [p for p, sig in after.items() if before.get(p) != sig])
        except Exception:  # noqa: BLE001
            pass

    import time
    started = time.time()
    note(f"Running {cmd}", "running")
    try:
        code = _main(argv)
    except state.StateError as err:              # a plain refusal (for example an unknown input id), never a traceback
        record_outputs()
        note(f"{cmd} stopped with a refusal", "failed", str(err))
        print(json.dumps({"ok": False, "refused": str(err)}, indent=2, ensure_ascii=False))
        return 3
    except Exception as err:  # noqa: BLE001
        record_outputs()
        note(f"{cmd} did not finish", "failed", str(err))
        raise
    record_outputs()
    note(f"{cmd} finished" if code == 0 else f"{cmd} stopped with a refusal", "completed" if code == 0 else "failed", elapsed_ms=(time.time() - started) * 1000)

    return code


def _build_parser():
    """The command line: one sub-parser per command (the handler of each is in _HANDLERS)."""
    ap = argparse.ArgumentParser(prog="qa_core.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("resolve", "discover", "analyze", "stories", "architecture"):
        p = sub.add_parser(name)
        p.add_argument("inputs", nargs="+")
        p.add_argument("--out")
        p.add_argument("--approver")
        p.add_argument("--approved-on")
        if name in ("analyze", "stories"):
            p.add_argument("--handoff", help="the Requirements Discovery output (JSON): its unresolved conflicts and its open Critical and High questions are carried into the analysis as the conflict register and follow-up questions")
        if name == "stories":
            p.add_argument("--spec", help="the Specification Analysis output (requirements-analysis JSON). With a run (--run or --file) and no --spec, the run's own registered Specification Analysis output is used")
            p.add_argument("--clarifications", help="Product Owner clarifications (JSON): {story or requirement id: answer} or {id: {role, capability, benefit, priority, acceptanceCriteria}}; a structured one is applied to the story and recorded with its origin")
            p.add_argument("--ac-style", help="how the acceptance criteria are written, as the person chose when the skill started: 'bdd' (Given / When / Then) or 'functional' (points); "
                                              "the option label of the question is accepted too. Recorded as acceptanceCriteriaStyle; each criterion keeps its text and gets `styled`")
        if name in ("discover", "analyze", "stories"):
            p.add_argument("--ui-as-requirements", action="store_true", help="read UI evidence (a mockup the person said is to be built) as requirements; each item keeps its evidence class (the same setting for every skill that reads requirements)")
        p.add_argument("--file", help="a run file: lets IN-001 style input ids be used, and marks conflicts whose one side is an authoritative input")
    for name in ("outline", "view"):
        p = sub.add_parser(name)
        p.add_argument("inputs", nargs="+")
        p.add_argument("--file")
        if name == "view":
            p.add_argument("--skill", required=True)
            p.add_argument("--budget", type=int)
    p = sub.add_parser("slice")
    p.add_argument("input")
    p.add_argument("--file")
    p.add_argument("--section")
    p.add_argument("--from", dest="start", type=int, default=0)
    p.add_argument("--to", dest="end", type=int)
    p.add_argument("--max", dest="max_chars", type=int, default=qview.DEFAULT_SLICE_CHARS)
    p.add_argument("--critical", action="store_true", help="only the critical units (requirements, criteria, constraints, dependencies, structured rows)")
    sub.add_parser("browser-plan").add_argument("url")
    p = sub.add_parser("browser-ingest")
    p.add_argument("evidence")
    p.add_argument("--out")
    p = sub.add_parser("dupcheck")
    p.add_argument("--skill", required=True)
    p.add_argument("--file", nargs="+", required=True)
    p = sub.add_parser("dupcheck-review")
    p.add_argument("--skill", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("dedup")
    p.add_argument("--source", required=True)
    p.add_argument("--target")
    p.add_argument("--out", required=True)
    p = sub.add_parser("trace")
    p.add_argument("--source", required=True)
    p.add_argument("--target")
    p.add_argument("--out", required=True)
    p.add_argument("--charts", action="store_true")
    p = sub.add_parser("execution-report", help="Test Failure Analysis: merge the parsed execution results, the classification of every failing/flaky test and an optional spec-impact result into ONE new execution-report_<time>.json (nothing is written when a check fails)")
    p.add_argument("--results", required=True, help="the parsed execution results (scripts/parse_junit.py --out, written outside the run's outputs folder)")
    p.add_argument("--analysis", required=True, help="the analysis JSON: classifications, and optional summary, applicationDefects, automationFixes, changeLog, openQuestions")
    p.add_argument("--impact", help="the spec-impact result (skills/test-failure-analysis/scripts/spec_impact.py --out), when a specification changed")
    p.add_argument("--out", required=True, help="the run's output folder")
    p = sub.add_parser("proposals", help="Test Failure Analysis: check the drafted fix, test-update and test-retirement proposals and write them as ONE new proposals_<time>.json, every proposal DRAFT / NOT APPROVED (nothing is written when a proposal is incomplete or claims an approval)")
    p.add_argument("--proposals", required=True, help="the drafted proposals JSON ({\"proposals\": [...]}), written outside the run's outputs folder")
    p.add_argument("--report", help="the execution report the proposals come from (its name and SHA-256 are recorded)")
    p.add_argument("--out", required=True, help="the run's output folder")
    p = sub.add_parser("testcase-plan", help="Test Case Generation step 1: the test-condition plan of the inputs (one condition per testable statement, with its source reference and the techniques its wording calls for); written to a scratch file, never to outputs")
    p.add_argument("inputs", nargs="+", help="scenarios, stories, a Discovery or Specification Analysis output, or raw documents")
    p.add_argument("--plan-out", required=True, help="where to write the plan (a scratch file outside the run's outputs folder)")
    p = sub.add_parser("testcase-build", help="Test Case Generation step 3: normalise the drafted cases (ISTQB layout: one expected result per step), validate them against the plan and write ONE testcases_<time>.json; nothing is written when a check fails")
    p.add_argument("--plan", required=True, help="the plan written by testcase-plan")
    p.add_argument("--draft", required=True, help="the drafted cases JSON ({testCases, notApplicable, openQuestions}), written outside the run's outputs folder")
    p.add_argument("--out", required=True, help="the run's output folder")
    p = sub.add_parser("guardrails", help="check a scenarios/test-cases file against the rules of Test Scenario Design and Test Case Generation (read-only)")
    p.add_argument("--cases", required=True)
    p.add_argument("--spec", help="the requirements side: Specification Analysis, User Story Generation or Requirements Discovery output (or a requirements file)")
    p.add_argument("--scenarios", help="the scenarios file the test cases refer to, when the scenarios are not in the cases file itself")
    p.add_argument("--file", help="the run record: the scenarios file this run registered is then used when --scenarios is not given")
    p.add_argument("--min-coverage", type=float, default=100.0, help="the share of testable requirements (percent, above 0 and at most 100) that must have a scenario or case or a specific reason; default 100. The gate cannot be switched off.")
    p = sub.add_parser("questions", help="the one-sentence count and the open questions of a Discovery or Analysis output, grouped by type for the prompts (read-only)")
    p.add_argument("file")
    p = sub.add_parser("usage", help="AI usage of a run from the provider-reported usage in the Claude Code session transcript (read-only; actual tokens, timestamp-attributed; no money, no estimates)")
    p.add_argument("--file", required=True, help="the run record (run_*.json)")
    p.add_argument("--transcript", help="a session transcript (.jsonl); default: every transcript of the project folder")
    p.add_argument("--root", help="the project folder (default: the folder of the run record's outputs/..)")
    p.add_argument("--markdown", action="store_true")
    p = sub.add_parser("testdata")
    p.add_argument("--cases", required=True)
    p.add_argument("--context", nargs="*", default=[])
    p.add_argument("--existing", help="an earlier testdata draft or approved file (JSON): its datasets keep their ids and new ids continue above the highest one")
    p.add_argument("--out", required=True)
    p = sub.add_parser("playwright")
    p.add_argument("--ui", help="browser evidence of the application (browser-ingest of its URL) or an HTML file; optional when --cases is given")
    p.add_argument("--cases", help="the test cases; optional when --ui is given. Give both to map the cases to the recorded elements")
    p.add_argument("--base-url")
    p.add_argument("--out", required=True)
    p.add_argument("--auth", choices=["config-file", "live-session", "manual", "none", "custom"],
                   help="the sign-in method the person chose in the wizard (qa_core.py playwright-auth-options gives the question); left out = recorded as not chosen, never assumed")
    p.add_argument("--auth-note", default="", help="with --auth custom: the person's description of their sign-in (written into setup/custom-sign-in.setup.ts as a comment)")
    p.add_argument("--browsers", default="chromium", help="browser projects, comma-separated: chromium, firefox, webkit (default chromium)")
    p.add_argument("--template-out", help="where the automation-ready template is written when the test cases are not in that format (default: the folder that holds --out)")
    p = sub.add_parser("automation-format", help="check test cases against the automation-ready format; when they do not fit, write the pre-filled template to fill in")
    p.add_argument("--cases", required=True)
    p.add_argument("--out", required=True, help="the outputs folder the template is written to")
    p.add_argument("--template", action="store_true", help="write the template even when the cases already fit (a blank-to-edit copy)")
    p.add_argument("--file", help="a run file, so run input ids (IN-001) can be used")
    p = sub.add_parser("playwright-auth-options", help="the sign-in question and its options for the wizard (read-only)")
    p = sub.add_parser("suite-readiness", help="recompute a generated suite's readiness from what is on disk now; --check-tools also type-checks it, runs the preflight and contacts the base URL once")
    p.add_argument("suite")
    p.add_argument("--check-tools", action="store_true")
    p.add_argument("--results", help="parse_junit.py output (JSON) of a run of this suite: sets EXECUTION_PASSED / EXECUTION_FAILED")
    p.add_argument("--write", action="store_true", help="also update traceability/suite-status.json (the earlier copy is kept as suite-status.previous_<time>.json)")
    p = sub.add_parser("package-suite", help="zip a suite for hand-over without node_modules, run results, .env, auth.config.json or saved sessions; never overwrites")
    p.add_argument("suite")
    p.add_argument("--out", required=True, help="folder for the zip")
    p = sub.add_parser("recommend")
    p.add_argument("--request", default="")
    p.add_argument("--inputs", nargs="*", default=[])
    p.add_argument("--states", default="")
    p.add_argument("--open-questions", type=int, default=0)
    p = sub.add_parser("discover-project")
    p.add_argument("--root", required=True)
    p.add_argument("--exclude", nargs="*", default=[])
    p.add_argument("--rows", action="store_true", help="also print the candidate rows")
    p = sub.add_parser("housekeeping", help="list runs that ended without completing (cancelled, failed) and the files only they own; --apply MOVES them to outputs/run-archive (nothing is deleted)")
    p.add_argument("--root", required=True)
    p.add_argument("--apply", action="store_true", help="move the listed files to outputs/run-archive/ (default: only list)")
    p.add_argument("--run-id", nargs="*", default=[], help="with --apply: only these run ids (the <date>_<time>_<id> part of run_<...>.json)")
    p = sub.add_parser("migrate-outputs", help="move the flat outputs/ of a project into the day folders outputs/<Mon-YYYY>/<DD-Mon>/ (default: only show the plan; --apply moves, after a backup of the run records)")
    p.add_argument("--root", required=True, help="the project folder that holds outputs/")
    p.add_argument("--apply", action="store_true", help="move the files and update the paths in the run records (refused while a run is open or a target exists)")
    p.add_argument("--list", action="store_true", help="also print every planned or performed move")
    p = sub.add_parser("discovery-guardrails", help="check the written explanation (`understanding`) of a Discovery output against its sources and role matrix (read-only); exit 1 when it fails")
    p.add_argument("--file", required=True, help="the Discovery output (requirements-discovery_*.json)")
    p.add_argument("--narrative", default=None, help="a narrative JSON to check instead of the `understanding` already in the file")
    p = sub.add_parser("discovery-understand", help="merge a checked narrative into a NEW timestamped Discovery output (never overwrites); nothing is written when the check fails")
    p.add_argument("--file", required=True)
    p.add_argument("--narrative", required=True)
    p.add_argument("--out", required=True, help="the folder to write the new output to")
    p = sub.add_parser("check-inputs")
    p.add_argument("inputs", nargs="*")
    p = sub.add_parser("save-text", help="keep text the person pasted as one input file in <root>/outputs (reads the text from stdin); prints its path")
    p.add_argument("--root", required=True)
    p.add_argument("--name", default="pasted-input")
    p = sub.add_parser("preflight", help="read-only dependency/configuration check; never installs anything")
    p.add_argument("target", choices=["playwright"])
    p.add_argument("--project", help="the folder the suite will live in (default: the working directory)")
    p.add_argument("--browsers", default="chromium", help="the suite's browsers, comma-separated (their builds must match the installed Playwright)")
    p.add_argument("--base-url", help="also contact the application once (one GET, no credentials)")
    p.add_argument("--no-video", action="store_true", help="the suite records no video: FFmpeg is not needed")
    p = sub.add_parser("install", help="install ONE missing Playwright component, only with --approved (the user's explicit yes); never overwrites")
    p.add_argument("component", choices=["package", "browsers", "lockfile", "mcp", "node", "npm", "npx"])
    p.add_argument("--project")
    p.add_argument("--approved", action="store_true")
    p.add_argument("--browsers", default="chromium")
    p = sub.add_parser("validate-suite", help="type-check a generated Playwright suite and list its tests with the shared tools folder (nothing is installed into the suite)")
    p.add_argument("suite")
    p = sub.add_parser("reports")
    p.add_argument("--root", required=True)
    p = sub.add_parser("workflow")
    p.add_argument("op")
    p.add_argument("--file")
    p.add_argument("--folder")
    p.add_argument("--skills", nargs="*", default=[])
    p.add_argument("--required", nargs="*", default=None)   # absent: the contract's mandatory phases (E2E) or the one skill (individual)
    p.add_argument("--mode", default="e2e", choices=["e2e", "individual"])
    p.add_argument("--project-name")
    p.add_argument("--project-root")
    p.add_argument("--parent", help="create: the E2E run.json this individual run is a linked child of (Run this skill)")
    p.add_argument("--classification")
    p.add_argument("--scope")
    p.add_argument("--formats", default="")   # extra output formats the user chose (comma list); empty = JSON + run report only
    p.add_argument("--input-source", choices=["project", "files"], help="create: where the inputs were chosen. Only `project` (picked from the project folder) lists the other project documents found there (notRegistered); files or links the person named never raise that question")
    p.add_argument("--inventory", help="JSON file written by discover_inputs.py --json (read-only discovery)")
    p.add_argument("--authoritative", nargs="*", default=[])
    p.add_argument("--kind")
    p.add_argument("--item")
    p.add_argument("--out")
    p.add_argument("--root", help="project root: the run's files go into the day folder <root>/outputs/<Mon-YYYY>/<DD-Mon>/ of the day it starts")
    p.add_argument("--facts", nargs="*", default=[], help="key=value facts the skill recorded (counts, limitations)")
    p.add_argument("--validation", help="the actual validation result of the outputs")
    p.add_argument("--artifact", help="exact file an approval is about (its SHA-256 is bound)")
    p.add_argument("--status", default="running", help="activity status: running | completed | failed")
    p.add_argument("--ref", help="optional input/output reference of an activity (a name, not content)")
    p.add_argument("--milestone", help="activity: the declared milestone key of this skill (skills_contract.json) this event belongs to")
    p.add_argument("--stopped", action="store_true", help="cancel: the running operation really was interrupted")
    p.add_argument("--adopt", action="store_true", help="recover: register valid expected output found in the run folder (never automatic)")
    p.add_argument("--force", action="store_true", help="recover: also act on a skill that is not yet marked stalled (use only if it has really stopped)")
    p.add_argument("--inputs", nargs="*", default=[])
    p.add_argument("--action", help="input: add | remove | replace | authority | clear-authority")
    p.add_argument("--id", help="input: the input id (IN-001) to remove, replace or mark authoritative")
    p.add_argument("--input", help="input: the file, folder, link or text to add or to replace with")
    p.add_argument("--skill")
    p.add_argument("--text")
    p.add_argument("--options", nargs="*", default=[])
    p.add_argument("--approval")
    p.add_argument("--decision", help="go on an approval prompt: Approved (default) | Rejected | Changes requested | Draft. Anything but Approved is recorded as a decision, never as an approval")
    p.add_argument("--role", help="the approver's role, only if they stated it")
    p.add_argument("--comment", help="the approver's comment, only if they gave one")
    p.add_argument("--summary", help="what the skill did, in its own words (shown in its section of the daily report)")
    p.add_argument("--about", nargs="*", default=[], help="ask: the story ids a story question is about; an answer Skip or Hold marks those stories Skipped / On hold (they then no longer block the approval)")
    p.add_argument("--context", help="what the question is about (the requirement and its source/sheet/row reference): the same question is then not asked twice in one run")
    p.add_argument("--prompt")
    p.add_argument("--question-id", dest="question_id", help="go: the open question's own id; an answer meant for another question or run is refused")
    p.add_argument("--if-rev", dest="if_rev", type=int, help="refuse the change if the run was changed after you read this revision (a stale writer)")
    p.add_argument("--url", help="auth-required: the application page that needs a sign-in")
    p.add_argument("--evidence", help="auth-resume: the browser evidence of the revisited page, proving the protected content is accessible")
    p.add_argument("--temporary", action="store_true", help="fail: a temporary failure that can be retried (`retry`)")
    p.add_argument("--answer")
    p.add_argument("--via", choices=["pane", "cli", "prompt"], help="go: the channel the answer came through (the pane passes 'pane' for its Approve button; the plugin's own answer hook passes 'prompt'); recorded with an approval as audit evidence")
    p.add_argument("--approver")
    p.add_argument("--artifacts", nargs="*", default=[])
    p.add_argument("--reason")
    p.add_argument("--skill-mode", help="the Mode answer: the Mode answer for a skill whose input is already its own output: refine | review | validate | generate")
    p.add_argument("--ui-source", choices=["requirement", "evidence"], help="project setting, asked once per run: UI sources are requirements to build, or evidence of what exists")
    p.add_argument("--work-mode", choices=["review", "apply"], help="recorded for the report only; it answers no skill's capability question (each skill is asked on its own, see `workflow mode`)")
    return ap


def _cmd_resolve(a):
    """`resolve`."""
    res = resolver.resolve(a.inputs)
    if a.out:
        res["file"] = out_json(a.out, "normalized-inputs", res["artifacts"])
    print(json.dumps({"summary": res["summary"], "file": res.get("file"), "timing": res["timing"], "skipped": res.get("skipped") or []}, indent=2, ensure_ascii=False))
    return 0


def _cmd_browser_plan(a):
    """`browser-plan`."""
    print(json.dumps(browser.plan_for(a.url), indent=2, ensure_ascii=False))
    return 0


def _cmd_browser_ingest(a):
    """`browser-ingest`."""
    res = browser.ingest(a.evidence, keep_dir=a.out)               # screenshots are kept in <out>/evidence so the run can be exported with its evidence
    if a.out:
        res["file"] = out_json(a.out, "ui-evidence", res["artifact"])
    res["artifact"] = resolver.summarize(res["artifact"])
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_discover(a):
    """`discover | analyze | stories`."""
    handoff, hp = load_handoff(getattr(a, "handoff", None), ("inventory", "requirements") if a.cmd == "stories" else ("inventory",), a.file)
    if hp:                                           # a hand-off that was asked for but cannot be trusted stops the run: it is never replaced by a silent re-read of the sources
        print(json.dumps({"ok": False, "error": "hand-off not usable", "handoff": getattr(a, "handoff", None), "problems": hp}, indent=2, ensure_ascii=False))
        return 2
    spec, spec_path = None, None
    if a.cmd == "stories":                            # the Specification Analysis output: given with --spec, else the one the run registered (E2E: always considered when it exists)
        run_file = a.file or _RUN.get("file")
        spec_path = getattr(a, "spec", None) or (upstream_output(run_file, "requirements-analysis") or {}).get("path")
        spec, sp = load_spec(spec_path, run_file)
        if sp:
            print(json.dumps({"ok": False, "error": "specification not usable", "spec": spec_path, "problems": sp}, indent=2, ensure_ascii=False))
            return 2
    loaded, input_status, bad_inputs = load_each(a.inputs, a.file)
    if len(loaded) < MIN_USABLE_INPUTS:              # the minimum viable bundle: at least one readable input
        print(json.dumps({"ok": False, "error": "input not usable yet", "inputs": bad_inputs, "inputStatus": input_status, "minimumUsableInputs": MIN_USABLE_INPUTS}, indent=2, ensure_ascii=False))
        return 2
    recs = [r for _, rs in loaded for r in rs]
    ui = bool(getattr(a, "ui_as_requirements", False))
    fn = {"discover": lambda r: reqs.discover(r, ui_as_requirements=ui), "analyze": lambda r: reqs.analyze(r, ui_as_requirements=ui, handoff=handoff),
          "stories": lambda r: reqs.draft_stories(r, {"approvedBy": a.approver} if a.approver else None, clarifications=clar, ui_as_requirements=ui, handoff=handoff, spec=spec)}[a.cmd]
    clar = None
    if a.cmd == "stories":
        if a.approver:                                   # a story is approved only by the Approve step of the workflow, bound to the file shown: drafting never approves
            print("--approver is ignored: stories are drafted as DRAFT. Approve them with the workflow Approve step (it binds the approval to the exact file).", file=sys.stderr)
        if getattr(a, "clarifications", None):
            try:
                with open(a.clarifications, encoding="utf-8-sig") as h:
                    clar = reqs.load_clarifications(json.load(h))
            except (ValueError, OSError) as e:
                print(f"--clarifications: {e}", file=sys.stderr)
                return 2
        from qa_core import ac_style
        ac_style_key = ac_style.style_of(a.ac_style) if getattr(a, "ac_style", None) else None
        if getattr(a, "ac_style", None) and ac_style_key is None:          # an unknown answer is refused, never guessed
            print(f"--ac-style: '{a.ac_style}' is not a style; use one of: {', '.join(ac_style.STYLES)}", file=sys.stderr)
            return 2
    res = fn(recs)
    run_file_ = a.file or _RUN.get("file")
    if run_file_ and os.path.isfile(run_file_):       # answers the person already recorded in this run are carried onto the matching questions (marked answered, never removed)
        from qa_core import answers as _answers, state as _state
        _answers.apply(res, _answers.recorded(_state.Workflow(run_file_).load()))
    if a.cmd == "stories":                            # what the stories were built from, so the report can say it (never a claim that an unread file was used)
        res["upstreamUsed"] = {"requirementsDiscovery": getattr(a, "handoff", None) if handoff else None, "specificationAnalysis": spec_path if spec else None}
        if ac_style_key:
            ac_style.apply(res, ac_style_key)
        from qa_core import storytrace
        storytrace.verify(res, [art for art, _ in loaded])          # every source id shown is looked up in the inputs themselves
    not_read = [x for x in input_status if x["status"] != "PROCESSED"]
    res["inputStatus"] = input_status                # per input: PROCESSED / FAILED / SKIPPED with the reason, in the order given
    res["outcome"] = "PARTIAL" if not_read else "COMPLETE"
    if not_read:                                     # never presented as a fully successful run
        res["note"] = (f"PARTIAL: {len(not_read)} of {len(input_status)} input(s) were not processed ("
                       + "; ".join(f"{x['input']}: {x['status']} - {x['reason']}" for x in not_read) + "). The result covers the processed inputs only. ") + str(res.get("note") or "")
    if a.file and a.cmd in ("discover", "analyze"):
        auth = [i["id"] for i in state.Workflow(a.file).load()["inputs"] if i.get("authoritative") and not i.get("removed")]
        reqs.apply_authority((res.get("clarification") or {}).get("contradictions", []) + (res.get("analysis") or {}).get("conflicts", []), auth)
    base = {"discover": "requirements-discovery", "analyze": "requirements-analysis", "stories": "user-stories"}[a.cmd]
    res["file"] = out_json(a.out, base, res) if a.out else None
    brief = {k: v for k, v in res.items() if k in ("status", "outcome", "file", "note", "summary", "inputStatus", "requirementIdCheck")}
    brief["summary"] = brief.get("summary") or res.get("analysis", {}).get("summary") or res.get("clarification", {}).get("summary")
    if isinstance(res.get("qualityGate"), dict) and res["qualityGate"].get("overall") is not None:       # the validation verdict and the gates that failed, so a failed gate is never only inside the file
        brief["qualityGate"] = res["qualityGate"]["overall"]
    print(json.dumps(brief, indent=2, ensure_ascii=False))
    return 0


def _cmd_outline(a):
    """`outline | slice | view`."""
    import time
    t0 = time.time()
    specs = a.inputs if a.cmd != "slice" else [a.input]
    import re
    input_status = []
    if a.cmd == "slice":                                   # one input: it is the whole request, so an unusable one is simply refused
        art = load(specs[0], a.file)[0]
        items = [(specs[0] if re.fullmatch(r"IN-\d+", specs[0]) else art["name"], art)]
        if unusable(art):
            fail_inputs([art])
            return 2
    else:                                                  # several inputs: each is read on its own, so one unusable input never hides the others
        loaded, input_status, bad_inputs = load_each(specs, a.file)
        if len(loaded) < MIN_USABLE_INPUTS:
            print(json.dumps({"ok": False, "error": "input not usable yet", "inputs": bad_inputs, "inputStatus": input_status, "minimumUsableInputs": MIN_USABLE_INPUTS}, indent=2, ensure_ascii=False))
            return 2
        used = [x["source"] for x in input_status if x["status"] == "PROCESSED"]
        items = [(sp if re.fullmatch(r"IN-\d+", sp) else art["name"], art) for sp, (art, _) in zip(used, loaded)]
        specs = used
    if a.cmd == "outline":
        res = {"outlines": [qview.outline(art, label) for label, art in items]}
    elif a.cmd == "slice":
        res = qview.slice_units(items[0][1], items[0][0], a.section, a.start, a.end, a.max_chars, a.critical)
    else:
        res = qview.view(items, a.skill, a.budget, specs)
    if any(x["status"] != "PROCESSED" for x in input_status):    # never presented as a complete view; compact: the model reads this
        res["outcome"] = "PARTIAL"
        res["inputStatus"] = [{k: v for k, v in x.items() if k in ("input", "status", "stage", "reason")} for x in input_status if x["status"] != "PROCESSED"]
    res["elapsedMs"] = int((time.time() - t0) * 1000)
    print(json.dumps(res, ensure_ascii=False, separators=(",", ":")))      # compact: this output is read by the model, so whitespace is cost
    return 0


def _cmd_architecture(a):
    """`architecture`."""
    art, _ = load(a.inputs[0])
    if fail_inputs([art]):
        return 2
    res = architecture.extract(art)
    res["file"] = out_json(a.out, "architecture-analysis", res) if a.out else None
    print(json.dumps({"summary": res["summary"], "file": res["file"], "ambiguities": res["ambiguities"][:5]}, indent=2, ensure_ascii=False))
    return 0


def _cmd_questions(a):
    """`questions`."""
    from qa_core import openq
    print(json.dumps(openq.question_groups(_read_json(a.file) or {}), indent=2, ensure_ascii=False))
    return 0


def _cmd_usage(a):
    """`usage`."""
    from qa_core import usage
    run_file = os.path.abspath(a.file)
    from qa_core import active
    root = a.root or active.root_of(os.path.dirname(os.path.abspath(run_file))) or os.path.dirname(os.path.dirname(run_file))
    calls = usage.collect(a.transcript, root)
    if not calls:
        print(json.dumps({"available": False, "reason": "no provider-reported usage was found: the transcript is missing or unreadable. Usage is UNAVAILABLE, not zero."}, indent=2))
        return 2
    rid = os.path.basename(run_file).split("_")[-1][:-5]
    res = usage.report(calls, os.path.dirname(run_file), rid)
    print(usage.fmt(res, calls) if a.markdown else json.dumps({"available": True, "source": "provider-reported (Claude Code session transcript)", "price": "not applied", "runs": res}, indent=2, default=str))
    return 0


def _other_scenarios(a):
    """(scenarios of another file or None, its name, note, problem): the file named with --scenarios, else the Test Scenario Design output the run registered, else a --spec that is itself a scenarios file."""
    up = None if a.scenarios else upstream_output(a.file, "test-scenario-design")
    path = a.scenarios or (up or {}).get("path")
    if path:
        d = _read_json(path)
        if not isinstance(d, dict) or not isinstance(d.get("scenarios"), list):
            return None, None, None, f"cannot read scenarios from {os.path.basename(str(path))}: it is missing, not valid JSON or has no `scenarios` list"
        note = f"{os.path.basename(path)} changed after the run registered it" if up and not up["unchanged"] else None
        return d["scenarios"], os.path.basename(path), note, None
    d = _read_json(a.spec) if str(a.spec or "").lower().endswith(".json") else None
    if isinstance(d, dict) and isinstance(d.get("scenarios"), list):
        return d["scenarios"], os.path.basename(a.spec), None, None
    return None, None, None, None


def _cmd_guardrails(a):
    """`guardrails`."""
    from qa_core import guardrails
    try:
        with open(a.cases, encoding="utf-8-sig") as h:
            data = json.load(h)
    except (OSError, ValueError) as e:
        print(json.dumps({"passed": False, "failures": [f"cannot read {os.path.basename(a.cases)}: {e}"]}, indent=2))
        return 2
    others, others_name, others_note, problem = _other_scenarios(a)
    if problem:
        print(json.dumps({"passed": False, "failures": [problem]}, indent=2, ensure_ascii=False))
        return 2
    req_ids = known = texts = None
    if a.spec:
        sp_art, sp = load(a.spec)
        if fail_inputs([sp_art]):
            return 2
        raw_spec = _read_json(a.spec) if str(a.spec).lower().endswith(".json") else None     # Discovery / Specification Analysis keep their business ids (FR-02, AC-01 ...) in the raw JSON
        rs = guardrails.requirement_set(sp, raw_spec if isinstance(raw_spec, dict) else None)
        req_ids, known, texts = rs["counted"], rs["known"], rs["texts"]
    try:
        res = guardrails.check(data, req_ids, known, texts, rs["acWithoutId"] if a.spec else 0, strict=True, min_coverage=a.min_coverage, ac_ids=rs["acs"] if a.spec else None, stories=rs["stories"] if a.spec else None, other_scenarios=others)
    except ValueError as e:
        print(json.dumps({"passed": False, "failures": [str(e)]}, indent=2))
        return 2
    res["cases"] = os.path.basename(a.cases)
    if a.spec and rs.get("generatedIds"):
        res["warnings"].append(f"{os.path.basename(a.spec)} defines no requirement ids: coverage is measured on the ids the Discovery engine gives its statements (REQ-nn, generated, never the document's own)")
        if isinstance(res.get("coverage"), dict):
            res["coverage"]["idOrigin"] = "generated"
    if others_name:
        res["scenariosFile"] = others_name
    if others_note:
        res["warnings"].append(others_note)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


def _cmd_dupcheck(a):
    """`dupcheck`."""
    from qa_core import contract as _contract, dupcheck
    res = dupcheck.run(_contract.canonical(a.skill), a.file)
    print(json.dumps({"results": res, "sentence": dupcheck.sentence(res)}, indent=2, ensure_ascii=False))
    return 0


def _cmd_dupcheck_review(a):
    """`dupcheck-review`."""
    from qa_core import contract as _contract, dupcheck
    s_art, s = load(a.source)
    if fail_inputs([s_art]):
        return 2
    rep = dupcheck.review_from_supplied(_contract.canonical(a.skill), s, [s_art["name"]])
    jp = out_json(a.out, "review", rep)
    print(json.dumps({"verdict": rep["review"]["verdict"], "findings": len(rep["review"]["findings"]), "checked": rep["review"]["counts"]["checked"], "json": jp, "approvalRequired": False}, indent=2, ensure_ascii=False))
    return 0


def _cmd_dedup(a):
    """`dedup`."""
    s_art, s = load(a.source)
    t_art, t = load(a.target) if a.target else (None, None)
    if fail_inputs([x for x in (s_art, t_art) if x]):
        return 2
    rep = dedup.analyze(s, t)
    rep["sources"] = [s_art["name"]] + ([t_art["name"]] if t_art else [])
    jp = out_json(a.out, "dedup-validation", rep)
    print(json.dumps({"summary": rep["summary"], "json": jp, "approvalRequired": True}, indent=2, ensure_ascii=False))
    return 0


def _cmd_trace(a):
    """`trace`."""
    s_art, s = load(a.source)
    if fail_inputs([s_art]):                                    # a source that cannot be read is an input error, never "0 records / only one artifact"
        return 2
    if not a.target:
        print(json.dumps(trace.single_artifact(s), indent=2, ensure_ascii=False))
        return 0
    t_art, t = load(a.target)
    if fail_inputs([s_art, t_art]):
        return 2
    res = trace.trace(s, t, s_art["artifactType"], t_art["artifactType"])
    res["sources"] = [s_art["name"], t_art["name"]]
    jp = out_json(a.out, "traceability", res)
    ch = charts.make_charts(res, a.out, state.stamp()) if a.charts else {"charts": [], "skipped": ["charts not requested"]}
    summary = {"total": res["coverage"]["sourceRecords"], "covered": res["coverage"]["covered"], "partiallyCovered": res["coverage"]["partial"], "uncovered": res["coverage"]["uncovered"]}
    print(json.dumps({"summary": summary, "mapping": [{"source": r["source"], "status": r["status"], "targets": r["targets"]} for r in res["matrix"]], "coverage": res["coverage"], "unmappedSource": len(res["unmappedSource"]), "unmappedTarget": len(res["unmappedTarget"]), "invalid": len(res["invalid"]),
                      "weak": len(res["weak"]), "json": jp, **ch}, indent=2, ensure_ascii=False))     # the matrix is inside the JSON; no separate file is written
    return 0


def _cmd_execution_report(a):
    """`execution-report`: Test Failure Analysis writes ONE final JSON. The parsed results and the spec impact are read, checked and embedded; they are not deliverables."""
    from qa_core import execution_report
    loaded, unreadable = {}, []
    for role, path in (("results", a.results), ("analysis", a.analysis), ("impact", a.impact)):
        if not path:
            continue
        data = _read_json(path)
        if data is None:
            unreadable.append(f"{role}: {os.path.basename(path)} is missing or not a JSON object")
        loaded[role] = data
    if unreadable:
        print(json.dumps({"ok": False, "problems": unreadable}, indent=2, ensure_ascii=False))
        return 2
    sources = {role: {"name": os.path.basename(p), "sha256": state.sha256_file(p)} for role, p in (("results", a.results), ("analysis", a.analysis), ("impact", a.impact)) if p}
    report, problems = execution_report.build(loaded["results"], loaded["analysis"], loaded.get("impact"), sources)
    if problems:                                                # nothing is written: a partial or unclassified report is never presented as the deliverable
        print(json.dumps({"ok": False, "problems": problems}, indent=2, ensure_ascii=False))
        return 2
    jp = out_json(a.out, "execution-report", report)
    print(json.dumps({"ok": True, "json": jp, "outcome": report["outcome"], "totals": report["totals"], "countsPerClass": report["summary"]["countsPerClass"],
                      "approvalRequired": True}, indent=2, ensure_ascii=False))
    return 0


def _cmd_testcase_plan(a):
    """`testcase-plan`: the deterministic first step of Test Case Generation."""
    from qa_core import tcplan
    try:
        plan = tcplan.plan(a.inputs)
    except ValueError as e:
        print(json.dumps({"ok": False, "problems": [str(e)]}, indent=2, ensure_ascii=False))
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(a.plan_out)) or ".", exist_ok=True)
    with open(a.plan_out, "w", encoding="utf-8") as h:
        json.dump(plan, h, indent=2, ensure_ascii=False)
    print(json.dumps({"ok": True, "plan": os.path.abspath(a.plan_out), "level": plan["level"], "summary": plan["summary"], "unreadable": plan["unreadable"]}, indent=2, ensure_ascii=False))
    return 0


def _cmd_testcase_build(a):
    """`testcase-build`: the deterministic last step of Test Case Generation. A file that fails a check is never written."""
    from qa_core import tcbuild
    plan, draft = _read_json(a.plan), _read_json(a.draft)
    bad = [f"{os.path.basename(p)} is missing or not a JSON object" for p, d in ((a.plan, plan), (a.draft, draft)) if d is None]
    if not bad and plan.get("kind") != "test-condition-plan":
        bad.append(f"{os.path.basename(a.plan)} is not a plan written by testcase-plan")
    if bad:
        print(json.dumps({"ok": False, "problems": bad}, indent=2, ensure_ascii=False))
        return 2
    result, failures = tcbuild.build(plan, draft, [p for p in plan.get("inputPaths") or [] if os.path.isfile(p)])
    if failures:
        print(json.dumps({"ok": False, "problems": failures, "warnings": result["validation"]["warnings"]}, indent=2, ensure_ascii=False))
        return 2
    result["plan"] = {"name": os.path.basename(a.plan), "sha256": state.sha256_file(a.plan)}
    jp = out_json(a.out, "testcases", result)
    print(json.dumps({"ok": True, "json": jp, "summary": result["summary"], "coverage": result["validation"]["coverage"], "warnings": result["validation"]["warnings"]},
                     indent=2, ensure_ascii=False))
    return 0


def _cmd_proposals(a):
    """`proposals`: Test Failure Analysis writes its proposals as ONE new file; nothing is applied."""
    from qa_core import proposals
    data = _read_json(a.proposals)
    if data is None:
        print(json.dumps({"ok": False, "problems": [f"{os.path.basename(a.proposals)} is missing or not a JSON object"]}, indent=2, ensure_ascii=False))
        return 2
    sources = {role: {"name": os.path.basename(path), "sha256": state.sha256_file(path)} for role, path in (("proposals", a.proposals), ("executionReport", a.report)) if path and os.path.isfile(path)}
    if a.report and "executionReport" not in sources:
        print(json.dumps({"ok": False, "problems": [f"--report {os.path.basename(a.report)} does not exist"]}, indent=2, ensure_ascii=False))
        return 2
    doc, problems = proposals.build(data, sources)
    if problems:                                                # nothing is written: an incomplete proposal is never presented for approval
        print(json.dumps({"ok": False, "problems": problems}, indent=2, ensure_ascii=False))
        return 2
    jp = out_json(a.out, "proposals", doc)
    print(json.dumps({"ok": True, "json": jp, "counts": doc["counts"], "status": doc["status"], "approvalRequired": True}, indent=2, ensure_ascii=False))
    return 0


def _cmd_testdata(a):
    """`testdata`."""
    c_art, cases = load(a.cases)
    ctx = [load(x) for x in a.context]
    if fail_inputs([c_art] + [x[0] for x in ctx]):
        return 2
    existing = None
    if getattr(a, "existing", None):                  # a file that was asked for but cannot be used stops the run: ids would otherwise restart silently at TD-001
        prior = _read_json(a.existing)
        if prior is None or not isinstance(prior.get("datasets"), list):
            print(json.dumps({"ok": False, "error": "--existing is not a usable testdata file (a JSON object with a `datasets` list)", "file": a.existing}, indent=2, ensure_ascii=False))
            return 2
        existing = prior["datasets"]
    src_path = a.cases.split("::")[0]
    source_cases = {"file": c_art["name"], "sha256": state.sha256_file(src_path)} if os.path.isfile(src_path) else None
    res = testdata.generate(cases, [r["text"] for _, rs in ctx for r in rs], existing=existing, source_cases=source_cases)
    if res.get("noTestCases"):                        # requirements are never turned into test cases here: say so and stop
        print(json.dumps({"ok": False, "error": res.get("error") or "the input holds no test case", "validation": res.get("validation")}, indent=2, ensure_ascii=False))
        return 2
    jp = out_json(a.out, "testdata-draft", {"status": "DRAFT / NOT APPROVED", **res})
    print(json.dumps({"datasets": len(res["datasets"]), "unsupported": len(res["unsupported"]), "validation": res["validation"], "json": jp, "status": "DRAFT / NOT APPROVED", **({"sourceCases": res["sourceCases"]} if res.get("sourceCases") else {})}, indent=2, ensure_ascii=False))
    return 0


def _cmd_playwright(a):
    """`playwright`."""
    def refuse(error, **more):
        print(json.dumps({"ok": False, "error": error, **more}, indent=2, ensure_ascii=False))
        return 2
    if not a.ui and not a.cases:
        return refuse(playwright_gen.NO_INPUT)
    u_art, u_recs = load(a.ui) if a.ui else (None, [])
    cases = []
    if a.cases:
        c_art, cases = load(a.cases)
        if fail_inputs([c_art]):
            return 2
        if not cases:
            return refuse(f"no test case could be read from {os.path.basename(a.cases)}")
        from qa_core import automation_format as af       # the cases must say which ones the business approved for automation: never guessed
        cases = af.test_cases(cases) or cases                # a filled template saved under any name is still test cases; its guidance sheets are not
        fmt = af.check(cases)
        if not fmt["ready"]:
            tdir = a.template_out or os.path.dirname(os.path.abspath(a.out))
            tpath = af.write_template(fmt, tdir, __import__("time").strftime("%Y-%m-%d_%H-%M-%S"), os.path.basename(a.cases))
            return refuse(f"the test cases in {os.path.basename(a.cases)} are not in the automation-ready format ({len(fmt['problems'])} of {fmt['cases']} case(s) lack a required column); "
                          f"fill in the template and generate again with it as --cases", needsFormat=True, template=tpath, problems=fmt["problems"][:50],
                          missingColumns=fmt["missingColumns"], formatColumns=af.COLUMNS, requiredColumns=list(af.REQUIRED))
    if u_art and not any(u["kind"] == "element" for u in u_art["units"]) and any(r["type"] == "test-case" for r in u_recs):
        if not a.cases or os.path.abspath(a.cases) == os.path.abspath(a.ui):      # a test cases file given as the screen: it is test cases, not a UI
            u_art, cases = None, u_recs
        else:
            return refuse(f"{os.path.basename(a.ui)} holds test cases, not screens: give --ui the browser evidence of the application or an HTML file")
    if u_art and u_art["origin"]["kind"] == "url" and u_art["status"].get("urlStatus") != "UI_EXTRACTED":
        target = u_art["origin"].get("url") or a.ui
        return refuse(f"the application at {target} was not inspected yet, so no element is known. Open it in the browser, record its screens (browser-plan, then browser-ingest) and pass that evidence file to --ui"
                      + (". To continue without the screens, leave --ui out: the test cases then become placeholder tests" if cases else ""),
                      urlStatus=u_art["status"].get("urlStatus") or "URL_RECEIVED", nextCommand=f"qa_core.py browser-plan {target}")
    from qa_core import playwright_framework as pwf
    try:
        browsers = pwf.browsers_of(a.browsers)
    except ValueError as e:
        return refuse(str(e))
    res = playwright_gen.generate(u_art, cases, a.base_url, auth=a.auth, browsers=browsers, auth_note=a.auth_note)
    if a.auth is None:
        res["warnings"].append("the sign-in method was not chosen: ask the person (qa_core.py playwright-auth-options) and generate again with --auth; until then the suite is not execution ready")
    if not res["files"]:
        return refuse("; ".join(res["warnings"][-1:]), warnings=res["warnings"], executionReadiness=res["executionReadiness"], excludedRecords=res.get("excludedRecords") or [])
    try:
        written = playwright_gen.write_suite(res["files"], a.out)
    except playwright_gen.OutputFolderNotEmpty as e:           # a rerun never mixes timestamped copies into an old suite (they would break it): use a new folder
        print(json.dumps({"ok": False, "error": str(e)}, indent=2, ensure_ascii=False))
        return 2
    extra = {k: res[k] for k in ("inputMode", "unmappedTestCases", "readinessState", "readiness", "signIn", "executionReadiness", "readinessReasons", "readinessSummary", "verifiedCount", "unverifiedCount", "ambiguousCount", "implementedTests", "implementedTestCases",
                                 "uiSmokeTests", "notImplementedTests", "excludedRecords", "suiteCheck") if k in res}
    print(json.dumps({"files": written, "locators": len(res["locators"]), "verified": sum(1 for x in res["locators"] if x["verified"]), "warnings": res["warnings"], **extra}, indent=2, ensure_ascii=False))
    return 0


def _cmd_automation_format(a):
    """`automation-format`: the format check alone (read-only on the cases); writes the template only when the cases do not fit, or with --template."""
    from qa_core import automation_format as af
    art, cases = load(a.cases, a.file)
    if fail_inputs([art]):
        return 2
    fmt = af.check(cases)
    tpath = af.write_template(fmt, a.out, __import__("time").strftime("%Y-%m-%d_%H-%M-%S"), os.path.basename(a.cases)) if (a.template or not fmt["ready"]) else None
    print(json.dumps({"ready": fmt["ready"], "cases": fmt["cases"], "automate": len(fmt["automate"]), "manual": len(fmt["manual"]), "problems": fmt["problems"][:50],
                      "problemCount": len(fmt["problems"]), "missingColumns": fmt["missingColumns"], "recommendedMissing": fmt["recommendedMissing"], "template": tpath,
                      "formatColumns": af.COLUMNS, "requiredColumns": list(af.REQUIRED), "note": fmt["note"]}, indent=2, ensure_ascii=False))
    return 0 if fmt["ready"] else 3


def _cmd_recommend(a):
    """`recommend`."""
    summ = resolver.resolve(a.inputs)["summary"] if a.inputs else []
    states = dict(x.split("=") for x in a.states.split(",") if "=" in x)
    res = rec.recommend(a.request, [s["artifactType"] for s in summ], states, a.open_questions)
    res["inputs"] = summ
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_discover_project(a):
    """`discover-project`."""
    found = discovery.discover(a.root, a.exclude)
    out = dict(found["result"], root=found["root"])
    if a.rows:
        out["rows"] = found["rows"]
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def _cmd_migrate_outputs(a):
    """`migrate-outputs`: plan (read-only) or apply the move to the day-folder layout. Exit 1 when it is refused or a file could not be moved or verified."""
    from qa_core import relocate
    out_dir = os.path.join(os.path.abspath(a.root), "outputs")
    try:
        res = relocate.apply(out_dir) if a.apply else relocate.plan(out_dir)
    except relocate.MigrationError as e:
        print(json.dumps({"ok": False, "refused": str(e)}, indent=2, ensure_ascii=False))
        return 1
    summary = {"ok": not (res.get("failed") or (res.get("verification") or {}).get("problems")), "applied": bool(a.apply), "runs": res["runs"],
               "toMove" if not a.apply else "moved": len(res["moves"]) if not a.apply else len(res["moved"]), "byDay": res["byDay"],
               "openRuns": res["openRuns"], "openIdle": res["openIdle"], "conflicts": len(res["conflicts"]), "unreadableRecords": res["unreadableRecords"],
               "keptInOutputs": [x["name"] for x in res["left"]]}
    if a.apply:
        summary.update(failed=res["failed"], recordsUpdated=res["recordsUpdated"], backup=res["backup"], verification=res["verification"])
    if a.list:
        summary["moves"] = [{k: m[k] for k in ("name", "to", "run", "basis")} for m in res["moves"]]
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["ok"] else 1


def _cmd_housekeeping(a):
    """`housekeeping`."""
    from qa_core import housekeeping
    out_dir = os.path.join(os.path.abspath(a.root), "outputs")
    res = housekeeping.apply(out_dir, set(a.run_id) or None) if a.apply else housekeeping.public(housekeeping.plan(out_dir))
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_discovery_guardrails(a):
    """`discovery-guardrails | discovery-understand`."""
    from qa_core import discovery_guardrails as dg
    try:
        with open(a.file, encoding="utf-8-sig") as h:
            data = json.load(h)
        narr = None
        if a.narrative:
            with open(a.narrative, encoding="utf-8-sig") as h:
                narr = json.load(h)
    except (OSError, ValueError) as e:
        print(json.dumps({"passed": False, "failures": [f"cannot read a file: {e}"]}, indent=2))
        return 2
    res = dg.check(data, narr)
    if a.cmd == "discovery-guardrails" or not res["passed"]:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["passed"] else 1
    merged = dg.merge(data, narr)
    os.makedirs(a.out, exist_ok=True)
    stamp = __import__("time").strftime("%Y-%m-%d_%H-%M-%S")
    path = os.path.join(a.out, f"requirements-discovery_{stamp}.json")
    n = 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(a.out, f"requirements-discovery_{stamp}_{n:02d}.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(merged, h, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    print(json.dumps({"passed": True, "file": path, "warnings": res["warnings"], "checked": res["checked"]}, indent=2, ensure_ascii=False))
    return 0


def _cmd_check_inputs(a):
    """`check-inputs`."""
    print(json.dumps(check_inputs(a.inputs), indent=2, ensure_ascii=False))
    return 0


def _cmd_save_text(a):
    """`save-text`."""
    print(json.dumps(save_text(a.root, a.name, sys.stdin.read()), indent=2, ensure_ascii=False))
    return 0


def _cmd_playwright_auth_options(a):
    """`playwright-auth-options`: the ONE wording of the sign-in question; its labels are what `playwright --auth` accepts (or their keys)."""
    from qa_core import playwright_framework as pwf
    print(json.dumps({"question": pwf.AUTH_QUESTION, "options": [{"key": k, "label": lbl, "meaning": pwf.AUTH_STRATEGIES[k]} for k, lbl in pwf.AUTH_OPTIONS],
                      "other": {"key": "custom", "meaning": pwf.AUTH_STRATEGIES["custom"], "pass": "--auth custom --auth-note '<their description>'"}}, indent=2, ensure_ascii=False))
    return 0


def _cmd_suite_readiness(a):
    """`suite-readiness`."""
    import datetime as _dt
    from qa_core import playwright_framework as pwf, preflight
    if not os.path.isfile(os.path.join(a.suite, "traceability", "suite-status.json")):
        print(json.dumps({"ok": False, "error": f"{a.suite} is not a generated suite (traceability/suite-status.json is missing)"}, indent=2))
        return 2
    parsed = None
    if a.results:
        try:
            with open(a.results, encoding="utf-8") as h:
                parsed = json.load(h)
        except (OSError, ValueError) as e:
            print(json.dumps({"ok": False, "error": f"the results file could not be read: {e}"}, indent=2))
            return 2
    res = pwf.suite_readiness(a.suite, a.check_tools, parsed, preflight=preflight, validate_folder=playwright_gen.validate_suite_folder)
    status = res.pop("status")
    if a.write:
        path = os.path.join(a.suite, "traceability", "suite-status.json")
        keep = os.path.join(a.suite, "traceability", f"suite-status.previous_{_dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json")
        with open(path, encoding="utf-8") as h:
            old = h.read()
        with open(keep, "x", encoding="utf-8") as h:
            h.write(old)
        new = dict(status, readinessState=res["readinessState"], executionReadiness=res["executionReadiness"], readiness=res["readiness"], readinessLadder=res["readinessLadder"],
                   readinessReasons=res["readinessReasons"], signIn=res["signIn"], executed=res["execution"]["state"] != "NOT_EXECUTED", lastChecked=_dt.datetime.now().isoformat(timespec="seconds"))
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as h:
            h.write(json.dumps(new, indent=2) + "\n")
        os.replace(tmp, path)
        res["written"] = path
        res["previous"] = keep
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["readinessState"] in ("EXECUTION_READY", "EXECUTION_PASSED") else 4


def _cmd_package_suite(a):
    """`package-suite`."""
    import datetime as _dt
    from qa_core import playwright_framework as pwf
    from qa_core import preflight
    try:
        res = pwf.package_suite(a.suite, a.out, _dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S"), validate=preflight.validate_suite)      # a suite that does not compile is never packaged
    except (ValueError, FileExistsError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 2
    print(json.dumps({"ok": True, **res}, indent=2, ensure_ascii=False))
    return 0


def _cmd_preflight(a):
    """`preflight`."""
    from qa_core import preflight
    from qa_core import playwright_framework as pwf
    try:
        browsers = pwf.browsers_of(a.browsers)
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 2
    res = preflight.playwright(a.project, browsers, not a.no_video, a.base_url)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["status"] == "READY" else 4


def _cmd_validate_suite(a):
    """`validate-suite`."""
    from qa_core import preflight
    res = preflight.validate_suite(a.suite)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["ok"] else 4


def _cmd_install(a):
    """`install`."""
    from qa_core import preflight
    from qa_core import playwright_framework as pwf
    res = preflight.install(a.component, a.project, a.approved, browsers=pwf.browsers_of(a.browsers))
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["ok"] else 4


def _cmd_reports(a):
    """`reports`."""
    print(json.dumps(list_reports(a.root), indent=2, ensure_ascii=False))
    return 0


def _artifact_skill(st, path):
    """The skill a file belongs to: the one it is registered for, else the skill of the open approval question about it, else the run's current skill."""
    ap = os.path.abspath(str(path or ""))
    for a_ in st.get("artifacts") or []:
        if os.path.abspath(str(a_.get("path") or "")) == ap:
            return a_.get("skill")
    p_ = st.get("prompt") or {}
    if isinstance(p_.get("artifact"), dict) and os.path.abspath(str(p_["artifact"].get("path") or "")) == ap:
        return p_.get("skill")
    return st.get("current") or (p_.get("skill") if p_ else None)


def _cmd_workflow(a):
    """`workflow`."""
    return workflow(a)


_HANDLERS = {
    "resolve": _cmd_resolve,
    "browser-plan": _cmd_browser_plan,
    "browser-ingest": _cmd_browser_ingest,
    "discover": _cmd_discover,
    "analyze": _cmd_discover,
    "stories": _cmd_discover,
    "outline": _cmd_outline,
    "slice": _cmd_outline,
    "view": _cmd_outline,
    "architecture": _cmd_architecture,
    "questions": _cmd_questions,
    "usage": _cmd_usage,
    "guardrails": _cmd_guardrails,
    "dupcheck": _cmd_dupcheck,
    "testcase-plan": _cmd_testcase_plan,
    "testcase-build": _cmd_testcase_build,
    "dupcheck-review": _cmd_dupcheck_review,
    "dedup": _cmd_dedup,
    "trace": _cmd_trace,
    "execution-report": _cmd_execution_report,
    "proposals": _cmd_proposals,
    "testdata": _cmd_testdata,
    "playwright": _cmd_playwright,
    "automation-format": _cmd_automation_format,
    "recommend": _cmd_recommend,
    "discover-project": _cmd_discover_project,
    "housekeeping": _cmd_housekeeping,
    "migrate-outputs": _cmd_migrate_outputs,
    "discovery-guardrails": _cmd_discovery_guardrails,
    "discovery-understand": _cmd_discovery_guardrails,
    "check-inputs": _cmd_check_inputs,
    "save-text": _cmd_save_text,
    "preflight": _cmd_preflight,
    "playwright-auth-options": _cmd_playwright_auth_options,
    "suite-readiness": _cmd_suite_readiness,
    "package-suite": _cmd_package_suite,
    "validate-suite": _cmd_validate_suite,
    "install": _cmd_install,
    "reports": _cmd_reports,
    "workflow": _cmd_workflow,
}


def _main(argv):
    for stream in (sys.stdout, sys.stderr):   # control icons and non-ASCII source text must print on a cp1252 Windows console
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    a = _build_parser().parse_args(argv)
    handler = _HANDLERS.get(a.cmd)
    return handler(a) if handler else 0


def save_text(root, name, text):
    """Pasted text is an input like any other: it is written once, verbatim, to today's folder <root>/outputs/<Mon-YYYY>/<DD-Mon>/<name>_<time>.txt (never a scratch
    or temp folder; the run created right after it uses the same day folder) so the run record names a stable file. Nothing is changed or normalized; an empty paste is refused."""
    if not text.strip():
        raise state.StateError("the pasted text is empty")
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "pasted-input"
    from qa_core import layout
    out = layout.day_dir(os.path.join(os.path.abspath(root), "outputs"))
    os.makedirs(out, exist_ok=True)
    import time
    path = os.path.join(out, f"{safe}_{time.strftime('%Y-%m-%d_%H-%M-%S')}.txt")
    with open(path, "w", encoding="utf-8", newline="") as h:
        h.write(text)
    return {"file": path, "bytes": len(text.encode("utf-8"))}


def check_inputs(inputs):
    """Plain per-input answer (name, ok, short reason) for the wizard's Inputs step: never a stack trace and never a silent substitution.
    A link is only classified here (no network, no credential used): it says how the link will be read and whether a credential is configured."""
    rows = []
    for item in inputs:
        item = str(urls.file_url_to_path(item)) if str(item).lower().startswith("file:") else item           # a file:// link is the local file it names
        if item.lower().startswith(("http://", "https://", "www.")):
            rows.append(fetchers.preflight(item if "://" in item else "https://" + item))
        elif not os.path.exists(item):
            rows.append({"input": item, "ok": False, "reason": "This file or folder was not found."})
        else:
            try:
                res = resolver.resolve([item])["summary"][0]
                ok = bool(res.get("ok"))
                rows.append({"input": os.path.basename(item), "ok": ok, "type": res.get("artifactType"),
                             "reason": "" if ok else "This file could not be read. " + "; ".join(res.get("alternatives") or []),
                             **({"warning": "; ".join(res["limitations"])} if ok and res.get("limitations") else {})})
            except Exception:  # noqa: BLE001 - never expose a trace
                rows.append({"input": os.path.basename(item), "ok": False, "reason": "This file could not be read."})
    return rows


def _input(wf, a):
    """workflow input --action add|remove|replace|authority|clear-authority [--input <x>] [--id IN-001]: the one operation behind the Inputs step."""
    spec = None
    if a.action in ("add", "replace"):
        if not a.input:
            raise state.StateError(f"{a.action} needs --input")
        resolved = resolver.resolve([a.input])
        spec = resolved["summary"][0]
        if spec.get("urlStatus") == "URL_RECEIVED" and spec.get("status") == "BROWSER_REQUIRED":
            spec["retrieval"] = "METADATA_ONLY"
    if a.action in ("remove", "replace", "authority", "clear-authority") and not a.id:
        raise state.StateError(f"{a.action} needs --id")
    res = wf.edit_input(a.action, spec, a.id)
    if a.action in ("add", "replace"):
        keep_extraction(wf, resolved["artifacts"], {res.get("input")})        # the new input is extracted exactly once, here
    return res


def _load_inventory(path):
    """The rows of a `discover_inputs.py --json` file (read-only discovery output); None when no file was given."""
    if not path:
        return None
    with open(path, encoding="utf-8-sig") as h:
        data = json.load(h)
    return data if isinstance(data, list) else data.get("files", data.get("candidates", []))


def _unregistered(root, inputs, exclude=()):
    """Requirement, story, specification, design and test documents found read-only in the project folder that are NOT inputs of the run (compared by checksum, so a
    renamed copy still counts as registered). Names and kinds only. Registering them (`workflow input --action add`) is only possible before a phase starts."""
    if not root or not os.path.isdir(root):
        return []
    try:
        rows = discovery.discover(root)["rows"]
    except Exception:       # discovery is a convenience check: a folder it cannot read never blocks the run
        return []
    have = {str(i.get("sha256")) for i in inputs if i.get("sha256")} | {os.path.normcase(os.path.abspath(str(i.get("location", "")))) for i in inputs if i.get("location")}
    skip = [os.path.normcase(os.path.abspath(d)) + os.sep for d in exclude if d]      # the plugin's own output folder holds run records and evidence, never project documents
    return [{"name": os.path.basename(r["path"]), "kind": r.get("kind", "")} for r in rows
            if r.get("kind") != "document" and str(r.get("sha256")) not in have and os.path.normcase(os.path.abspath(r["path"])) not in have
            and not any(os.path.normcase(os.path.abspath(r["path"])).startswith(s) for s in skip)]


def _project(wf, a):
    """Record the project. With a root the plugin classifies it itself from what it finds (read-only, plugin folders excluded) and keeps the evidence
    and confidence internally. A classification the user stated wins; the automatic result is kept beside it, so the record shows both."""
    cls, evidence, conf, detected, inv = a.classification, None, None, None, _load_inventory(a.inventory)
    # A run whose inputs are already registered does not scan the folder again: the folder scan answers "which files are here", which the run already knows, and its
    # "I could not find requirements in this folder" / Unknown classification only confused the person. Only a classification the person stated is recorded.
    if a.project_root and wf.load().get("inputs") and not a.classification:
        return wf.set_project(a.project_name, a.project_root, None, a.scope, inv, a.authoritative, ui_source=a.ui_source, work_mode=a.work_mode)
    if a.project_root:
        found = discovery.discover(a.project_root)
        auto = found["result"]
        detected = {"classification": auto["classification"], "confidence": auto["confidence"]}
        evidence = {"evidence": auto["evidence"], "versions": [v["name"] for v in auto["versions"]], "needsClarification": auto["needsClarification"]}
        if inv is None:
            inv = found["rows"]
        if cls:
            conf = "stated by the user"
        else:
            cls, conf = auto["classification"], auto["confidence"]
    elif cls:
        conf = "stated by the user"
    return wf.set_project(a.project_name, a.project_root, cls, a.scope, inv, a.authoritative, evidence=evidence, confidence=conf, detected=detected,
                          ui_source=a.ui_source, work_mode=a.work_mode)


def _report(wf):
    """Rebuild the run-owned workbook from the persisted state and say where it is (the path the state recorded; never a guess)."""
    st = wf.load()
    path = (st.get("report") or {}).get("path")
    if not path:
        raise state.StateError("this workflow has no run workbook")
    wf._refresh_report(st)
    if not os.path.exists(path):
        raise state.StateError(f"the workbook could not be built (see {path}.error.txt)")
    wf.derive_representations()                                      # a chosen CSV / Markdown / Word copy that is still missing is written now (idempotent)
    st = wf.load()
    more = [r["path"] for a in st.get("artifacts", []) for r in a.get("representations") or [] if os.path.exists(r.get("path", ""))]   # only what the run recorded
    return {"report": path, "name": os.path.basename(path), **({"also": more} if more else {})}


def list_reports(root):
    """Read-only: the run workbooks, run records and workflow files under <root>/artifacts (newest first)."""
    rows = []
    for pat in ("QA_Plugin_Run_*.xlsx", "QA_Plugin_Run_*.json", "workflow_*.json"):
        rows += glob.glob(os.path.join(root, "artifacts", "*", pat))                       # historical layout stays readable
    from qa_core import layout
    outs = os.path.join(root, "outputs")
    rows += layout.run_records(outs) + layout.find(outs, "QA-Run-Report_*.xlsx")              # flat outputs/ and the day folders outputs/<Mon-YYYY>/<DD-Mon>/
    rows += glob.glob(os.path.join(root, "outputs", "*", "*", "run.json")) + glob.glob(os.path.join(root, "outputs", "*", "*", "QA-Run-Report.xlsx"))   # legacy per-run folders
    rows = list(dict.fromkeys(rows))
    rows.sort(key=os.path.getmtime, reverse=True)                                             # newest first
    return [{"path": r, "name": os.path.basename(r), "modified": os.path.getmtime(r)} for r in rows]


def workflow(a):
    try:
        if a.op == "create":
            from qa_core import audit as _audit
            asked = [f.strip().lower() for f in str(a.formats or "").split(",") if f.strip()]
            unknown = [f for f in asked if f not in _audit.FORMAT_EXT]
            if unknown:                                         # a format that cannot be produced is refused before the run exists, never dropped silently
                raise state.StateError(f"--formats: {', '.join(unknown)} cannot be produced; the run-level output formats are {', '.join(_audit.FORMAT_EXT)} (comma list, or empty for JSON and the run report only)")
            a.formats = ",".join(_audit.wanted_formats(a.formats))
            parent = None
            if a.parent:                                        # Run this skill: a linked child run of an E2E run (never changes the parent's states or outcome)
                pwf = state.Workflow(a.parent)
                pst = pwf.load()
                if a.mode != "individual" or len(a.skills) != 1:
                    raise state.StateError("a linked child run runs exactly one skill: use --mode individual with one --skills value")
                existing = pwf.open_child(a.skills[0])
                if existing:                                    # double click / refresh: the open child is returned, no second one is created
                    print(json.dumps({"file": existing["file"], "runId": existing["runId"], "existing": True, "parent": os.path.abspath(a.parent)}, indent=2, ensure_ascii=False))
                    return 0
                parent = {"file": os.path.abspath(a.parent), "runId": pst.get("runId"), "mode": pst.get("mode")}
            resolved = resolver.resolve(a.inputs) if a.inputs else {}
            summaries = resolved.get("summary", [])
            project = {k: v for k, v in (("name", a.project_name), ("root", a.project_root), ("scope", a.scope), ("outputFormats", a.formats), ("classification", (a.classification or "").capitalize())) if v}
            wf = state.Workflow.create(a.folder, a.skills, summaries, a.required, mode=a.mode, project=project, root=a.root, parent=parent)
            if a.parent:
                state.Workflow(a.parent).link_child(wf.path, wf.load().get("runId"), a.skills[0])
            if resolved.get("artifacts"):
                keep_extraction(wf, resolved["artifacts"])                # each input is extracted once per run; later skills read this, not the source
            if a.mode == "e2e" and not a.parent:
                wf.chrome_checkpoint()                                    # part of input retrieval: raised only when an input can only be read in the browser (else NOT_NEEDED)
            out = {"file": wf.path, "outputDir": wf.load().get("outputDir"), "dailyReport": (wf.load().get("dailyReport") or {}).get("path"), "view": wf.view()}
            if resolved.get("skipped"):
                out["skipped"] = resolved["skipped"]            # lock files and tool configuration left out of a folder, never silently
            missed = _unregistered(a.project_root or a.root, wf.load().get("inputs") or [], exclude=[wf.load().get("outputDir")]) if a.input_source == "project" else []
            if missed:                                          # supplied or found in the project but not an input of this run: the coordinator must ask before any phase starts
                out["notRegistered"] = missed
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0
        wf = state.Workflow(a.file)
        wf.if_rev = a.if_rev
        ops = {
            "begin": lambda: wf.begin(a.skill), "ask": lambda: wf.ask(a.skill, a.text, a.options, a.approval, artifact=a.artifact, context=a.context, kind=a.kind, about=a.about),
            "reconcile": wf.reconcile, "auth-required": lambda: wf.auth_required(a.skill, a.url, a.reason), "auth-resume": lambda: wf.auth_resume(a.prompt, a.evidence), "chrome-checkpoint": wf.chrome_checkpoint, "retry": lambda: wf.retry(a.skill), "question-timeout": lambda: wf.question_timeout(a.prompt), "traceability": wf.traceability, "approval-check": lambda: (lambda st_: wf.approval_check(a.artifact, wf._story_resolutions(st_), wf._fidelity_sources(st_, _artifact_skill(st_, a.artifact), a.artifact), _artifact_skill(st_, a.artifact)))(wf.load()), "package": wf.package,
            "go": lambda: wf.go_ahead(a.prompt, a.answer, a.approver, role=a.role, comment=a.comment, decision=a.decision, question_id=a.question_id, via=a.via), "skip": lambda: wf.skip(a.skill), "finish": wf.finish,
            "status": wf.run_status, "resume": wf.resume, "pause": wf.pause, "resume-prompt": lambda: wf.resume_prompt(a.prompt), "abandon": lambda: wf.abandon(a.reason), "validate-inputs": wf.validate_inputs,
            "cancel": lambda: wf.cancel(stopped=a.stopped),
            "activity": lambda: wf.activity(a.skill, a.text or "", a.status, a.ref, a.reason, milestone=a.milestone), "refresh": wf.refresh, "view": wf.view, "complete": lambda: wf.complete(a.skill, a.artifacts, a.reason, dict(x.split("=", 1) for x in a.facts if "=" in x), a.validation, summary=a.summary),
            "fail": lambda: wf.fail(a.skill, a.reason or "failed", temporary=a.temporary),
            "block": lambda: wf.block(a.skill, a.reason), "prereq": lambda: wf.prerequisite(a.skill), "mode": lambda: wf.set_mode(a.skill, a.skill_mode, a.answer),
            "project": lambda: _project(wf, a),
            "input": lambda: _input(wf, a),
            "change": lambda: wf.record_change(a.kind, a.item, a.text or "", a.approver, a.artifacts, a.skill),
            "report": lambda: _report(wf),
            "heartbeat": lambda: wf.heartbeat(a.skill), "recover": lambda: wf.recover(a.skill, a.adopt, a.force),
            "verify": wf.verify, "restore": wf.restore, "next": wf.next_action, "diagnose": wf.diagnose, "handoff": lambda: wf.handoff(a.skill),
        }
        if a.op not in ops:
            raise state.StateError(f"unknown workflow operation {a.op}")
        print(json.dumps(ops[a.op](), indent=2, ensure_ascii=False))
        return 0
    except state.StateError as err:
        print(json.dumps({"ok": False, "refused": str(err)}, indent=2, ensure_ascii=False))
        return 3


if __name__ == "__main__":
    sys.exit(main())
