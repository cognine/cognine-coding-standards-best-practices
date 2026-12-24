"""Universal input resolver: ONE place that turns files, folders, URLs and pasted text into normalized artifacts.

resolve(inputs) never raises for a bad input: each input yields an artifact whose status says what was and was
not achieved (EXTRACTED, NEEDS_VISUAL_ANALYSIS, BROWSER_REQUIRED, UNSUPPORTED, ERROR) plus alternatives.
URLs are classified only; they are opened by Claude-in-Chrome (see browser.py), never by an HTTP request here.
"""
from pathlib import Path
import os
import re

from . import fetchers, model, safe, store
from .adapters import REGISTRY, parser_version
from .adapters import documents as _documents
from .model import STATUS_BROWSER, STATUS_UNSUPPORTED, new_artifact, limit, sha256_bytes
from . import urls
from .urls import classify_url

REGISTRY.update({"ts": _documents.read_code, "js": _documents.read_code, "py": _documents.read_code})
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "allure-report", "allure-results", ".qa-cache", ".temp-cache"}   # the two cache folder names of older versions are never read as input
FORMAT_GROUPS = {
    "documents": ["docx", "doc", "pdf", "txt", "md", "xml", "html", "pptx"],
    "data": ["json", "csv", "xlsx", "xls"],
    "visual": ["png", "jpg", "jpeg", "svg", "vsdx", "drawio"],
    "code": ["ts", "js"],
}
URL_RE = re.compile(r"^(https?://|www\.)", re.I)


def detect_format(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext == "":
        head = open(path, "rb").read(8)
        if head.startswith(b"PK"):
            return "zip"
        return "txt"
    return ext


def looks_like_url(s):
    s = s.strip()
    return bool(URL_RE.match(s)) or bool(re.match(r"^(localhost|127\.0\.0\.1)(:\d+)?(/|$)", s, re.I))


def _browser_evidence(raw):
    """The ingested UI artifact when `raw` is a browser evidence file (source claude-in-chrome or mock, with pages), else None. Evidence that fails the proof check is not used."""
    import json
    from . import browser
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return None
    if (isinstance(data, dict) and data.get("artifactType") == "ui-design" and isinstance(data.get("units"), list) and isinstance(data.get("status"), dict)
            and isinstance(data.get("origin"), dict) and isinstance((data.get("meta") or {}).get("browserEvidence"), dict)):
        # The file `browser-ingest` wrote (ui-evidence_*.json) is the UI artifact itself, already proof-checked: it is read back as that artifact, never as a generic JSON document
        # (which would turn every JSON key into a "statement"). It keeps its recorded status; only its id is renewed so it cannot collide with another input's.
        from . import model
        data["id"] = model.next_id()
        data.setdefault("tables", [])
        return data
    if not (isinstance(data, dict) and data.get("source") in (*browser.REAL_SOURCES, "mock") and "pages" in data):
        return None
    try:
        return browser.ingest(data)["artifact"]
    except Exception:
        return None


def resolve_file(path):
    return model.repair_artifact(_read_file(path))


def _read_file(path):
    name = os.path.basename(path)
    art = new_artifact(name, {"kind": "file", "path": os.path.abspath(path)}, "unknown")
    if not os.path.isfile(path):
        return limit(art, f"file not found: {path}", ["check the path", "attach the file"], "ERROR", False)
    fmt = detect_format(path)
    art["format"] = fmt
    cap_mb = fetchers._int_env("QA_MAX_FILE_MB", 100)       # never read an unbounded file into memory
    if os.path.getsize(path) > cap_mb * 1024 * 1024:
        art["meta"]["bytes"] = os.path.getsize(path)
        return limit(art, f"file is larger than the {cap_mb} MB limit (QA_MAX_FILE_MB) and was not read", ["split or export a smaller file", "raise QA_MAX_FILE_MB if the machine can hold it"], STATUS_UNSUPPORTED, False)
    raw = Path(path).read_bytes()
    art["meta"]["sha256"], art["meta"]["bytes"] = sha256_bytes(raw), len(raw)
    art["meta"]["source"] = {"type": "file", "key": "file:" + art["meta"]["sha256"][:20], "location": os.path.abspath(path)}   # same bytes = same source
    if not raw:
        return limit(art, "file is empty", ["provide a non-empty file"], "ERROR", False)
    if fmt == "json":
        ev = _browser_evidence(raw)      # a Claude-in-Chrome evidence file is a UI source (ui-design), not a generic JSON document
        if ev is not None:
            ev["name"], ev["meta"]["sha256"], ev["meta"]["bytes"], ev["meta"]["source"] = name, art["meta"]["sha256"], art["meta"]["bytes"], art["meta"]["source"]
            ev["meta"].setdefault("extractedAt", store._iso())
            return ev
    adapter = REGISTRY.get(fmt)
    if adapter is None:
        return limit(art, f"unsupported format '.{fmt}'", ["export to PDF, DOCX, XLSX, CSV, TXT, PNG or SVG", "paste the content as text"], STATUS_UNSUPPORTED, False)
    pv = parser_version(fmt)
    try:
        adapter(path, art)
    except Exception as err:  # an adapter bug must not abort a multi-input run
        limit(art, f"{fmt} adapter failed: {type(err).__name__}: {err}", ["export to another format", "paste the content as text"], "ERROR", False)
    from .records import detect_artifact_type
    art["artifactType"] = detect_artifact_type(art)
    art["meta"]["parserVersion"], art["meta"]["extractedAt"] = pv, store._iso()
    return art


def _plan_url(url):
    """Classify a link and allocate its artifact (and id) NOW, in input order; the slow part (fetching) can then run in parallel."""
    info = classify_url(url)
    hide = info["type"] in ("sharepoint", "microsoft365")
    shown = fetchers.safe_url(info["url"], hide) if info["valid"] else info["url"]
    art = new_artifact(shown, {"kind": "url", "url": shown}, "url")
    art["meta"]["url"] = dict(info, url=shown)
    if info["valid"]:
        art["meta"]["source"] = {"type": info["type"], "key": fetchers.source_key(info), "location": shown}   # identity even when the link is only classified
    art["artifactType"] = "ui-design" if info["type"] in ("figma", "balsamiq", "application", "web") else "architecture" if info["type"] in ("visio", "drawio", "lucidchart") else "unknown"
    if not info["valid"]:
        limit(art, "invalid URL: " + "; ".join(info["problems"]), ["check the link", "export the design and pass the file"], "ERROR", False)
    return art, info


def _complete_url(art, info, result):
    """result: (fetched artifact or None, why-not) from fetchers.fetch, or None when no retrieval path applies."""
    why = ""
    if result is not None:
        fetched, why = result
        if fetched is not None:
            fetched["id"] = art["id"]
            return model.repair_artifact(fetched)
    if info["type"] == "remote-file":
        return limit(art, "link points directly at a file; it was not downloaded", ["download it and pass the local file"], STATUS_UNSUPPORTED, False)
    art["status"]["stage"] = STATUS_BROWSER
    art["status"]["urlStatus"] = "URL_RECEIVED"   # ladder: URL_RECEIVED < URL_OPENED < PAGE_INSPECTED < UI_EXTRACTED < ANALYSIS_COMPLETED
    limit(art, f"{info['note']}: received but NOT opened or inspected. Open it with Claude-in-Chrome (browser.py plan) to extract content.",
          ["pass an export (PDF/PNG/SVG) or screenshots instead"] if info["likelyAuth"] else [])
    if why:
        limit(art, f"direct retrieval was not used: {fetchers.redact(why)}")
    if info["likelyAuth"]:
        art["status"]["limitations"].append("probably needs sign-in: use the already-authenticated browser session; the plugin never logs in or bypasses access")
    return art


def resolve_text(text, name="pasted-text"):
    art = new_artifact(name, {"kind": "text"}, "text")
    art["meta"]["source"] = {"type": "text", "key": "text:" + sha256_bytes(text.encode("utf-8"))[:20], "location": name}
    for n, line in enumerate(text.splitlines(), start=1):
        model.add_unit(art, line, {"line": n})
    model.repair_artifact(art)
    from .records import detect_artifact_type
    art["artifactType"] = detect_artifact_type(art)
    return art


_NOISE_RX = re.compile(r"(?i)^(?:package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|.+\.lock|[tj]sconfig.*\.json|.+\.config\.(?:js|ts|mjs|cjs)|\.eslintrc.*|\.oxlintrc.*|\.prettierrc.*)$")


def noise_reason(name):
    """Why a file found while expanding a FOLDER is not an input (a lock file or a tool configuration), or ''. A file the user names is never filtered."""
    if _NOISE_RX.match(name):
        return "lock file" if re.search(r"(?i)lock|shrinkwrap", name) else "tool configuration file"
    return ""


def expand(inputs, skipped_files=None):
    """Turn files/dirs/URLs/text into a flat list of ('file'|'url'|'text', value). Files left out of a folder as lock files or tool configuration are appended to
    `skipped_files` (when given) as {"file", "reason"}."""
    out, cap, skipped = [], fetchers._int_env("QA_MAX_FILES", 300), 0
    for item in inputs if isinstance(inputs, (list, tuple)) else [inputs]:
        if isinstance(item, dict) and "text" in item:
            out.append(("text", item))
            continue
        s = str(item).strip().strip('"')
        s = str(urls.file_url_to_path(s)) if s.lower().startswith("file:") else s          # a file:// link is the local file it names
        if not s:
            continue
        if looks_like_url(s):
            out.append(("url", s))
        elif os.path.isdir(s):
            for folder, dirs, files in os.walk(s):
                if skipped_files is not None:
                    skipped_files.extend({"file": os.path.join(folder, d), "reason": "dependency, build or version-control folder: not read"} for d in sorted(dirs) if d in SKIP_DIRS)
                if skipped_files is not None:
                    skipped_files.extend({"file": os.path.join(folder, d), "reason": "assistant configuration folder: not read"} for d in sorted(dirs) if safe.is_assistant_config(d, is_dir=True))
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not safe.is_assistant_config(d, is_dir=True)]
                for f in sorted(files):
                    if safe.is_excel_lock_file(f):                       # `~$book.xlsx` beside an open workbook is a lock file, never an input
                        continue
                    if safe.is_assistant_config(f):                      # CLAUDE.md and the like: instructions for the assistant, not a requirements source
                        if skipped_files is not None:
                            skipped_files.append({"file": os.path.join(folder, f), "reason": "assistant configuration file: not a requirements source (name the file to include it)"})
                        continue
                    why = noise_reason(f)
                    if why:
                        if skipped_files is not None:
                            skipped_files.append({"file": os.path.join(folder, f), "reason": why + ": not a requirements source (name the file to include it)"})
                        continue
                    if os.path.splitext(f)[1].lower().lstrip(".") in REGISTRY:   # folders: only formats we know; named files are always reported
                        if sum(1 for k, _ in out if k == "file") >= cap:
                            skipped += 1
                        else:
                            out.append(("file", os.path.join(folder, f)))
        elif "\n" in s and not os.path.exists(s):
            out.append(("text", {"text": s}))
        else:
            out.append(("file", s))
    if skipped:
        out.append(("limit", f"{skipped} more file(s) in the folder were not read: the limit is {cap} files per request (QA_MAX_FILES); pass a narrower folder or raise the limit"))
    return out


def _run_remote(jobs, workers):
    """Run {index: callable} in at most `workers` daemon threads and wait only as long as the retrieval budget allows. Returns {index: ('ok', value) |
    ('err', exception) | ('late', None)}. A call that is still running when the budget ends (a hung connection, a stalled DNS lookup) is abandoned:
    its thread is a daemon, so it can never keep the process alive, and the input is reported as not finished."""
    import threading
    results, gate = {}, threading.Semaphore(workers)

    def run(i, fn):
        with gate:
            try:
                results[i] = ("ok", fn())
            except Exception as err:  # noqa: BLE001
                results[i] = ("err", err)
    threads = {i: threading.Thread(target=run, args=(i, fn), daemon=True) for i, fn in jobs.items()}
    for t in threads.values():
        t.start()
    for i, t in threads.items():
        left = fetchers.time_left()
        t.join(None if left is None else left + 1.0)               # +1 s: let a request that hits the deadline report its own time-limit error
    return {i: results.get(i, ("late", None)) for i in jobs}


def resolve(inputs):
    """Resolve any mix of inputs. Returns {'artifacts': [...], 'summary': [...], 'timing': {...}} (JSON-serializable).
    Remote links are fetched in parallel (QA_FETCH_WORKERS, default 4) while local files are parsed, inside one retrieval time budget
    (QA_RETRIEVAL_SECONDS, default 60). A link not read in time is reported as such: the result is partial and says what is unfinished."""
    import time
    started = time.monotonic()
    model.reset_ids()
    noise = []
    items = expand(inputs, noise)
    fetchers.set_deadline(fetchers.retrieval_seconds())
    artifacts, plans, jobs = [None] * len(items), {}, {}
    try:
        for i, (kind, value) in enumerate(items):               # ids are allocated here, in input order, never inside a worker
            if kind == "url":
                art, info = _plan_url(value)
                plans[i] = (art, info)
                if info["valid"] and fetchers.applicable(info):
                    jobs[i] = (lambda info=info: fetchers.fetch(info))
        workers = max(1, min(fetchers._int_env("QA_FETCH_WORKERS", 4), len(jobs) or 1))
        done = {}
        import threading
        runner = threading.Thread(target=lambda: done.update(_run_remote(jobs, workers)), daemon=True)
        runner.start()                                           # remote fetches run in the background ...
        for i, (kind, value) in enumerate(items):
            if kind == "file":
                artifacts[i] = resolve_file(value)               # ... while local files are parsed here
            elif kind == "text":
                artifacts[i] = resolve_text(value["text"], value.get("name", "pasted-text"))
            elif kind == "limit":
                artifacts[i] = limit(new_artifact("input-limit", {"kind": "limit"}, "unknown"), value, ["narrow the input"], STATUS_UNSUPPORTED, False)
        runner.join()
        for i, (art, info) in plans.items():
            if not info["valid"]:
                artifacts[i] = art
                continue
            state, value = done.get(i, ("ok", None)) if i in jobs else ("ok", None)
            result = value if state == "ok" else None
            if state == "err":
                limit(art, fetchers.redact(f"retrieval failed: {type(value).__name__}: {value}"))
            elif state == "late":
                limit(art, f"{art['name']} was not read: the retrieval time limit ({fetchers.retrieval_seconds()} s) was reached", ["retry later", "open it in the browser session or pass an export"], model.STATUS_INACCESSIBLE, False)
                art["status"]["retrieval"] = "INACCESSIBLE"
                artifacts[i] = art
                continue
            artifacts[i] = _complete_url(art, info, result)
    finally:
        fetchers.set_deadline(None)
    elapsed = time.monotonic() - started
    unfinished = [a["name"] for a in artifacts if any("time limit" in x for x in a["status"]["limitations"])]
    timing = {"elapsedMs": int(elapsed * 1000), "budgetSeconds": fetchers.retrieval_seconds(), "exhausted": bool(unfinished), "unfinished": unfinished}
    return {"artifacts": artifacts, "summary": [summarize(a) for a in artifacts], "timing": timing, "skipped": noise}


def summarize(a):
    """The short per-input line the wizard shows (name, type, status): never the content. Source identity, retrieval and cache fields are optional
    and only present when known."""
    s = a["status"]
    row = {"id": a["id"], "name": a["name"], "format": a["format"], "artifactType": a["artifactType"],
           "status": s["stage"], "ok": s["ok"], "units": len(a["units"]), "tables": len(a["tables"]), "retrieval": model.retrieval_of(a)}
    if a["origin"]["kind"] == "url":
        row["urlType"] = a["meta"].get("url", {}).get("type")
        if "urlStatus" in s or s["stage"] == model.STATUS_BROWSER:
            row["urlStatus"] = s.get("urlStatus", "URL_RECEIVED")
    src = a["meta"].get("source") or {}
    meta = a["meta"]
    for k, v in (("sourceType", src.get("type") or a["origin"]["kind"]), ("sourceKey", src.get("key")), ("location", src.get("location")),
                 ("sha256", meta.get("sha256") or meta.get("payloadSha")), ("remoteVersion", meta.get("remoteVersion")), ("bytes", meta.get("bytes")),
                 ("modifiedAt", meta.get("modified")), ("extractedAt", meta.get("extractedAt")), ("parserVersion", meta.get("parserVersion")),
                 ("cacheStatus", (meta.get("cache") or {}).get("status")), ("freshness", (meta.get("cache") or {}).get("freshness")), ("cacheKey", meta.get("cacheKey"))):
        if v not in (None, ""):
            row[k] = v
    if s["limitations"]:
        row["limitations"] = s["limitations"]
    if s["alternatives"]:
        row["alternatives"] = s["alternatives"]
    return row
