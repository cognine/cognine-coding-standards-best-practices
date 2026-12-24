"""Read-only project discovery and Existing/New classification from actual evidence.

* The plugin's own installation (found from the running code and CLAUDE_PLUGIN_ROOT, compared by canonical real paths) and any plugin package
  (a folder holding `.claude-plugin/`) or plugin-development folder (python files that import qa_core) are never scanned as project content.
  Nothing is excluded by a folder NAME such as "qa" or "plugin", so a project's own QA folders are kept.
* Symbolic links are never followed, and a file or folder whose real path is inside a plugin root is skipped, so the installation cannot be reached
  through another path.
* A candidate's kind comes from its content first (JSON keys, sheet names, document text, test-framework imports) and from its file name second.
* The classification (Existing / New / Unknown) is a recorded judgement with its evidence and confidence; when the evidence is weak or missing it
  asks ONE question instead of guessing. Nothing is ever written or modified.
"""
import datetime
import hashlib
import json
import os
import re
import zipfile
from . import safe

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "allure-report", ".idea", ".vscode", ".qa-cache", ".temp-cache"}   # .qa-cache: the extraction cache holds copies of sources, never inputs
LIMIT = 500
SNIFF_BYTES = 200_000

RULES = [
    ("run-report", r"^QA_Plugin_Run_.*\.xlsx$"),
    ("duplicate-dataset-list", r"^DuplicateDatasetList_"),
    ("user-stories", r"^(stories|UserStories_|user-stories)"),
    ("specification", r"^(spec[._-]|spec\.json|TestRequirements_|requirements-analysis)"),
    ("test-cases", r"^(testcases|TestScenariosAndCases_)"),
    ("rtm", r"^(rtm[._-]|rtm\.json|RTM_)"),
    ("test-data", r"^(testdata|TestData_)"),
    ("automation-config", r"^playwright\.config\.(ts|js)$"),
    ("execution-results", r"(^results.*\.json$|^junit.*\.xml$|-result\.json$)"),
    ("requirements-doc", r"(brd|frd|prd|srs|requirement|spec).*\.(docx|pdf|md|txt|xlsx)$"),
]
RULES = [(kind, re.compile(rx, re.I)) for kind, rx in RULES]

BASELINE = {"test-cases", "test-data", "automation", "automation-config", "execution-results", "rtm"}   # an established QA baseline (the plugin's own run workbooks are outputs, never evidence)
SOURCES = {"requirements-doc", "specification", "user-stories"}                                                       # what a project's QA starts from


def kind_of(name):
    for kind, rx in RULES:
        if rx.search(name):
            return kind
    return None


def _norm(path):
    return os.path.normcase(os.path.realpath(path))


def plugin_roots(extra=()):
    """Canonical real paths of the plugin installation: this running copy, its marketplace folder (which also holds the sibling pane plugin),
    CLAUDE_PLUGIN_ROOT and anything the caller adds."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))   # .../qa-pipeline
    roots = {_norm(here)}
    parent = os.path.dirname(here)
    if os.path.isfile(os.path.join(parent, ".claude-plugin", "marketplace.json")):
        roots.add(_norm(parent))
    env = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if env and os.path.isdir(env):
        roots.add(_norm(env))
    roots.update(_norm(e) for e in extra if e)
    return roots


def inside(path, roots):
    p = _norm(path)
    return any(p == r or p.startswith(r + os.sep) for r in roots)


def _is_plugin_dir(folder, files):
    if os.path.isdir(os.path.join(folder, ".claude-plugin")):
        return True                                                   # a plugin package, whatever its name or location
    for name in files:
        if name.endswith(".py"):                                      # plugin development / internal test fixtures: code that imports the engine
            try:
                with open(os.path.join(folder, name), encoding="utf-8", errors="ignore") as h:
                    if re.search(r"^\s*(from|import)\s+qa_core\b", h.read(4096), re.M):
                        return True
            except OSError:
                pass
    return False


def _text_of(path, ext):
    try:
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                xml = safe.zread(z, "word/document.xml").decode("utf-8", "ignore")
            return re.sub(r"<[^>]+>", " ", xml)[:SNIFF_BYTES]
        if ext == ".xlsx":
            with zipfile.ZipFile(path) as z:
                return " ".join(re.findall(r'<sheet [^>]*name="([^"]+)"', safe.zread(z, "xl/workbook.xml").decode("utf-8", "ignore")))
        with open(path, encoding="utf-8-sig", errors="ignore") as h:
            return h.read(SNIFF_BYTES)
    except (OSError, KeyError, zipfile.BadZipFile):
        return ""


def sniff(path):
    """Kind from the file's CONTENT (None when it says nothing)."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".json", ".md", ".txt", ".csv", ".docx", ".xlsx", ".ts", ".js", ".feature", ".xml"):
        return None
    try:
        if os.path.getsize(path) > 25_000_000:
            return None
    except OSError:
        return None
    text = _text_of(path, ext)
    low = text.lower()
    if ext == ".json":
        try:
            data = json.loads(text) if len(text) < SNIFF_BYTES else None
        except ValueError:
            data = None
        if isinstance(data, dict):
            keys = {k.lower() for k in data}
            for k, kind in (("testcases", "test-cases"), ("scenarios", "test-cases"), ("stories", "user-stories"), ("requirements", "specification"),
                            ("features", "specification"), ("datasets", "test-data"), ("testdata", "test-data")):
                if k in keys:
                    return kind
        return None
    if ext in (".ts", ".js"):
        return "automation" if re.search(r"@playwright/test|from ['\"]cypress|describe\(|selenium", text) and re.search(r"\btest\(|\bit\(", text) else None
    if ext == ".feature" or re.search(r"^\s*(Scenario|Feature):", text, re.M):
        return "test-cases"
    if ext == ".xml":
        return "execution-results" if "<testsuite" in low else None
    if ext == ".xlsx":
        if re.search(r"test ?cases?|scenario", low):
            return "test-cases"
        if "test data" in low or "testdata" in low:
            return "test-data"
        if "user stor" in low:
            return "user-stories"
        if "requirement" in low:
            return "requirements-doc"
        return None
    if "test case id" in low or ("test case" in low and "expected result" in low and "steps" in low):
        return "test-cases"
    if "user story" in low or re.search(r"\bas an? .{3,60}\bi want\b", low):
        return "user-stories"
    if re.search(r"\bshall\b|\bmust\b|requirement|validate that|verify that|acceptance criteria", low):
        return "requirements-doc"
    return None


def info(path, kind, source):
    stat = os.stat(path)
    row = {"path": path, "kind": kind, "source": source, "bytes": stat.st_size,
           "modified": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")}
    if stat.st_size <= 50_000_000:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        row["sha256"] = h.hexdigest()
        if path.lower().endswith(".json"):
            try:
                with open(path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict) and "version" in data:
                    row["version"] = data["version"]
            except (OSError, ValueError):
                row["unreadable"] = True
    return row


_GENERATED = re.compile(r"_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}")
_OUTPUT_DIRS = {"outputs", "artifacts"}


_DATED = re.compile(r"\d{4}-\d{2}-\d{2}|^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-\d{4}$|^\d{2}-(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)$")   # dated names and the day-folder layout (layout.py)


def _generated_output(full, name):
    """Something this plugin wrote: below an outputs/ or artifacts/ folder, anything whose name or whose folder carries a date or timestamp
    (older versions wrote outputs/artifacts as artifacts/<date>/<suite>_<timestamp>/..., newer ones outputs/<date>/<time>_<id>_<mode>/...)."""
    comps = os.path.normpath(full).split(os.sep)
    low = [x.lower() for x in comps[:-1]]
    for i, c in enumerate(low):
        if c in _OUTPUT_DIRS and any(_DATED.search(x) for x in comps[i + 1:]):
            return True
    return False


_PLUGIN_MARK = re.compile(r"^(run\.json|run_.+\.json|QA_Plugin_Run_.+\.xlsx)$|_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(_\d+)?\.json$", re.I)
OTHER_DOCS = (".docx", ".doc", ".xlsx", ".xls", ".pdf", ".pptx", ".ppt")       # documents a person keeps in the project: offered even when their kind is not recognised


def plugin_output_folder(path):
    """True for an outputs/ or artifacts/ folder this plugin writes to: it holds a run record, a run workbook or a timestamped skill output at its top.
    Everything below it (run records, evidence, release notes, snapshots) is the plugin's own material, never a project input."""
    if os.path.basename(path).lower() not in _OUTPUT_DIRS:
        return False
    try:
        if any(_PLUGIN_MARK.search(n) for n in os.listdir(path)):
            return True
        from . import layout                                  # the day-folder layout: outputs/<Mon-YYYY>/<DD-Mon>/ holds the run records and outputs
        return any(_PLUGIN_MARK.search(n) for d in layout.day_dirs(path) for n in os.listdir(d))
    except OSError:
        return False


def walk(root, extra_exclude=()):
    """Candidates under `root` (read-only). Returns (rows, skipped) where skipped counts what the plugin-exclusion rules left out."""
    roots = plugin_roots(extra_exclude)
    rows, skipped = [], {"plugin": 0}
    if inside(root, roots):
        return rows, {"plugin": 1, "rootIsPlugin": True}
    for folder, dirs, files in os.walk(root, followlinks=False):
        keep = []
        for d in sorted(dirs):
            full = os.path.join(folder, d)
            if d in SKIP:
                continue
            if safe.is_assistant_config(d, is_dir=True):                  # .claude / .claude-plugin: the assistant's configuration, never project content
                skipped["assistant"] = skipped.get("assistant", 0) + 1
                continue
            if os.path.islink(full):                                  # links are never followed (a link into the plugin must not expose it)
                skipped["plugin"] += 1 if inside(full, roots) else 0
                continue
            if inside(full, roots):
                skipped["plugin"] += 1
                continue
            if plugin_output_folder(full):
                skipped["generated"] = skipped.get("generated", 0) + 1    # the plugin's output folder: earlier outputs are reused through "Specific files", never offered as project files
                continue
            keep.append(d)
        dirs[:] = keep
        if _is_plugin_dir(folder, files):
            skipped["plugin"] += 1
            dirs[:] = []
            continue
        if os.path.basename(folder).lower() == "allure-results":
            if _generated_output(folder, ""):                         # results of a suite this plugin generated earlier
                skipped["generated"] = skipped.get("generated", 0) + 1
                dirs[:] = []
                continue
            rows.append({"path": folder, "kind": "execution-results (folder)", "source": "name"})
            dirs[:] = []
            continue
        run_folder = "run.json" in files or any(re.match(r"^run_.+\.json$", n) for n in files)                              # a run folder of this plugin: everything in it was generated by a run
        for name in sorted(files):
            full = os.path.join(folder, name)
            if len(rows) >= LIMIT or inside(full, roots):
                continue
            if safe.is_excel_lock_file(name):                         # `~$book.xlsx`: Excel's lock file for an open workbook, not content
                skipped["lock"] = skipped.get("lock", 0) + 1
                continue
            if safe.is_assistant_config(name):                         # CLAUDE.md, .mcp.json ...: instructions for the assistant, never offered as an input
                skipped["assistant"] = skipped.get("assistant", 0) + 1
                continue
            if run_folder or _generated_output(full, name):
                skipped["generated"] = skipped.get("generated", 0) + 1   # earlier outputs are not project inputs (use "Specific files" to reuse one)
                continue
            by_name = kind_of(name)
            by_content = sniff(full)
            kind = by_content or by_name
            if by_name == "requirements-doc" and by_content == "user-stories":
                kind = by_name                                        # a document NAMED as requirements (BRD, SRS ...) that also holds stories is a requirements document
            if not kind and name.lower().endswith(OTHER_DOCS):
                kind = "document"                                     # a project document of no recognised kind: listed, never pre-selected; the person decides
            if kind == "run-report":                                  # the plugin's own run workbook (this run's is created before discovery): never a candidate
                continue
            if kind:
                rows.append(info(full, kind, "content" if by_content else "name"))
    return rows, skipped


_VER = re.compile(r"([._-]v\d+|[._-]\d{4}-\d{2}-\d{2}[_-]\d{2}-\d{2}-\d{2}(_\d+)?|[._-]\d{8}[_-]\d{6}|\.approved|[._-]draft|[._-]final)", re.I)


def classify(rows, skipped=None):
    """The judgement, its evidence and confidence, and at most ONE clarification question. Internal metadata: the wizard shows none of it."""
    by_kind = {}
    for r in rows:
        by_kind.setdefault(r["kind"], []).append(r)
    base = {k: v for k, v in by_kind.items() if k in BASELINE or k.startswith("execution-results")}
    src = {k: v for k, v in by_kind.items() if k in SOURCES}
    evidence = [{"kind": k, "files": len(v), "basis": sorted({x["source"] for x in v})} for k, v in sorted(by_kind.items())]
    ask = None
    if len(base) >= 2:
        cls, conf = "Existing", "high"
    elif len(base) == 1:
        only = next(iter(base.values()))
        if len(only) >= 2 or any(x["source"] == "content" for x in only):
            cls, conf = "Existing", "medium"
        else:
            cls, conf = "Unknown", "low"
            ask = f"I found one possible QA file ({os.path.basename(only[0]['path'])}). Is this an existing QA project, or should I treat it as new?"
    elif src:
        cls, conf = "New", "high" if any(x["source"] == "content" for v in src.values() for x in v) or len(src) > 1 else "medium"
    else:
        cls, conf = "Unknown", "low"
        ask = "I could not find requirements or QA material in this folder. Which files or links should I use?"
    groups = {}
    for r in rows:
        key = (r["kind"], _VER.sub("", os.path.splitext(os.path.basename(r["path"]))[0]).lower())
        groups.setdefault(key, []).append(r)
    versions = [{"kind": k[0], "name": k[1], "files": [os.path.basename(x["path"]) for x in v], "paths": [x["path"] for x in v]} for k, v in groups.items() if len({os.path.basename(x["path"]).lower() for x in v}) > 1]   # versions differ in name; the same name in other folders is not a version
    return {"classification": cls, "confidence": conf, "evidence": evidence, "needsClarification": ask, "versions": versions,
            "candidates": len(rows), "excludedPluginFolders": (skipped or {}).get("plugin", 0)}


def discover(root, extra_exclude=()):
    root = os.path.abspath(root)
    rows, skipped = walk(root, extra_exclude)
    return {"root": root, "rows": rows, "result": classify(rows, skipped)}
