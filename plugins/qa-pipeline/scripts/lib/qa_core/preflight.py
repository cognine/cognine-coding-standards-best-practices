"""Read-only preflight for Playwright Generation: what is installed and configured, and what is missing.

`playwright()` reports and never installs; `install()` runs ONE fix only after an explicit approval flag and never over an existing component: Node.js, npm, npx, the Playwright test package (project, then global), Playwright browsers, and the Claude Code MCP
configuration of a Playwright server (`claude mcp list`, project `.mcp.json`, user `~/.claude.json`). Whether the MCP server's tools are actually
reachable in the current session can only be confirmed by Claude Code itself (the tools appear in its tool list); this module says so.
Every check has a timeout; a check that cannot run is reported as such, never guessed.
"""
import glob
import json
import os
import shutil
import subprocess


def _run(argv, timeout=20, cwd=None):
    exe = shutil.which(argv[0])                    # finds npm.cmd / npx.cmd on Windows through PATHEXT
    if not exe:
        return None, f"{argv[0]} not found on PATH"
    try:
        p = subprocess.run([exe, *argv[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as err:
        return None, f"{argv[0]} could not run ({err.__class__.__name__})"
    if p.returncode != 0:
        return None, (p.stderr or p.stdout).strip()[:200] or f"{argv[0]} exited with {p.returncode}"
    return p.stdout.strip(), ""


def _tool(name):
    out, err = _run([name, "--version"])
    return {"name": name, "ok": out is not None, "version": (out or "").splitlines()[0] if out else None, "detail": err}


def tools_dir():
    """The ONE shared, persistent folder where the suite's npm packages are installed once and reused by every suite (suites are built in temporary
    folders, so a per-suite node_modules would be missing, and installed again, on every run). QA_PLAYWRIGHT_TOOLS overrides the location."""
    return os.path.abspath(os.environ.get("QA_PLAYWRIGHT_TOOLS") or os.path.join(os.path.expanduser("~"), ".qa-pipeline", "playwright-tools"))


def _package(project):
    """@playwright/test (or playwright) in the project's node_modules, else in the shared tools folder, else in the global npm root."""
    for base, where in ((os.path.join(project, "node_modules"), "project"), (os.path.join(tools_dir(), "node_modules"), "shared tools folder")):
        for pkg in ("@playwright/test", "playwright"):
            pj = os.path.join(base, *pkg.split("/"), "package.json")
            if os.path.isfile(pj):
                try:
                    return {"ok": True, "package": pkg, "where": where, "version": json.load(open(pj, encoding="utf-8")).get("version")}
                except (OSError, ValueError):
                    return {"ok": True, "package": pkg, "where": where, "version": None}
    root, _ = _run(["npm", "root", "-g"])
    if root:
        for pkg in ("@playwright/test", "playwright"):
            pj = os.path.join(root, *pkg.split("/"), "package.json")
            if os.path.isfile(pj):
                try:
                    return {"ok": True, "package": pkg, "where": "global", "version": json.load(open(pj, encoding="utf-8")).get("version")}
                except (OSError, ValueError):
                    return {"ok": True, "package": pkg, "where": "global", "version": None}
    return {"ok": False, "package": None, "where": None, "version": None, "detail": "neither @playwright/test nor playwright is installed in the project or globally"}


def browsers_dir():
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH") not in (None, "", "0"):
        return os.environ["PLAYWRIGHT_BROWSERS_PATH"]
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "ms-playwright")
    mac = os.path.expanduser("~/Library/Caches/ms-playwright")
    return mac if os.path.isdir(mac) else os.path.expanduser("~/.cache/ms-playwright")


def _installed_browsers():
    """{name: [revisions]} of the browser builds in the Playwright browsers folder (chromium, chromium_headless_shell, firefox, webkit, ffmpeg)."""
    out = {}
    for x in glob.glob(os.path.join(browsers_dir(), "*-*")):
        name, _, rev = os.path.basename(x).rpartition("-")
        if os.path.isdir(x) and name in ("chromium", "chromium_headless_shell", "firefox", "webkit", "ffmpeg"):
            out.setdefault(name, []).append(rev)
    return out


def required_revisions(project=None):
    """({name: revision}, source file) the installed Playwright needs, read from its own playwright-core/browsers.json (project first, then the shared tools folder); (None, None) when no
    Playwright is installed. A browser build from another Playwright version cannot be used by this one, so presence alone is not enough (F-06)."""
    bases = ([os.path.join(project, "node_modules")] if project else []) + [os.path.join(tools_dir(), "node_modules")]
    for base in bases:
        path = os.path.join(base, "playwright-core", "browsers.json")
        try:
            with open(path, encoding="utf-8") as h:
                data = json.load(h)
        except (OSError, ValueError):
            continue
        return {str(b.get("name")): str(b.get("revision")) for b in data.get("browsers") or [] if b.get("name") and b.get("revision")}, path
    return None, None


def _builds(names, project=None):
    """Are the builds `names` (browsersjson names: chromium, chromium-headless-shell, firefox, webkit, ffmpeg) installed in the revision the installed Playwright needs?"""
    need, src = required_revisions(project)
    have = _installed_browsers()
    if need is None:
        found = sorted(n for n in names if have.get(n.replace("-", "_")))
        return {"ok": len(found) == len(names), "folder": browsers_dir(), "installed": have, "required": None, "missing": [n for n in names if n not in found],
                "detail": "" if len(found) == len(names) else "not installed: " + ", ".join(n for n in names if n not in found) + " (the required revision is unknown: no Playwright package is installed)"}
    req = {n: need.get(n) for n in names}
    missing = [f"{n}-{r}" for n, r in req.items() if r and r not in have.get(n.replace("-", "_"), [])]
    unknown = [n for n, r in req.items() if not r]
    detail = ""
    if missing:
        detail = ("Playwright needs " + ", ".join(missing) + "; installed: " + (", ".join(f"{k}-{'/'.join(v)}" for k, v in sorted(have.items())) or "none")
                  + ". A build of another Playwright version cannot be used")
    if unknown:
        detail += ("; " if detail else "") + "this Playwright version does not list: " + ", ".join(unknown)
    return {"ok": not missing and not unknown, "folder": browsers_dir(), "installed": have, "required": req, "requiredBy": src, "missing": missing + unknown, "detail": detail}


def _browsers(project=None, browsers=("chromium",)):
    names = []
    for b in browsers:
        names += ["chromium", "chromium-headless-shell"] if b == "chromium" else [b]
    return _builds(names, project)


def _ffmpeg(project=None):
    """FFmpeg is needed only to record video; the generated config records video on failure."""
    return _builds(["ffmpeg"], project)


def _app(url, timeout=10):
    """Is the application answering at `url`? One GET, no credentials. A 401/403 means it answers and needs a sign-in (reachable); 5xx or no answer is not reachable."""
    import urllib.error
    import urllib.request
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "qa-pipeline-preflight"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code = r.status
    except urllib.error.HTTPError as err:
        code = err.code
        err.close()
    except (urllib.error.URLError, OSError, ValueError) as err:
        return {"ok": False, "url": url, "status": None, "detail": f"no answer from {url} ({getattr(err, 'reason', err)}): start the application or correct BASE_URL"}
    ok = code < 500
    return {"ok": ok, "url": url, "status": code, "signInRequired": code in (401, 403),
            "detail": "" if ok else f"{url} answered {code}: the application is not serving pages"}


def _mcp(project):
    """Is a Playwright MCP server configured for Claude Code? `claude mcp list` first (it also states whether the server connected), then the files."""
    out, err = _run(["claude", "mcp", "list"], timeout=60, cwd=project)
    listed = None
    if out is not None:
        lines = [ln for ln in out.splitlines() if "playwright" in ln.lower()]
        listed = {"configured": bool(lines), "lines": lines[:3], "connected": any(("connected" in ln.lower() or "✓" in ln) and "fail" not in ln.lower() for ln in lines)}
    files = []
    for path, scopes in ((os.path.join(project, ".mcp.json"), ("",)), (os.path.join(os.path.expanduser("~"), ".claude.json"), ("", project))):
        try:
            with open(path, encoding="utf-8-sig") as h:
                data = json.load(h)
        except (OSError, ValueError):
            continue
        for scope in scopes:                       # only real server definitions count: user scope, and the entry of THIS project
            holder = data if scope == "" else next((v for k, v in (data.get("projects") or {}).items()
                                                     if os.path.normcase(os.path.abspath(k)) == os.path.normcase(scope)), {})
            servers = (holder or {}).get("mcpServers") or {}
            if any("playwright" in (str(name) + json.dumps(cfg, default=str)).lower() for name, cfg in servers.items()):
                files.append(os.path.basename(path) + ("" if scope == "" else " (this project)"))
    configured = bool((listed or {}).get("configured")) or bool(files)
    state = "CONFIGURED" if configured else ("NOT_CONFIGURED" if listed is not None else "UNCONFIRMED")      # F-07: `claude mcp list` could not run and no file names a server: unknown, not missing
    return {"ok": configured, "configured": configured, "state": state, "claudeMcpList": listed if listed is not None else {"error": err}, "configFiles": files,
            "toolsReachable": "UNCONFIRMED: Claude Code must confirm that the Playwright MCP tools (browser_navigate, browser_snapshot, ...) are in its tool list in this session",
            "detail": "" if configured else ("no Playwright MCP server is configured for Claude Code" if state == "NOT_CONFIGURED" else
                                              "`claude mcp list` could not run and no configuration file names a Playwright server: if the Playwright MCP tools (browser_navigate, browser_snapshot) are in your tool list, they are available")}


PINNED_TEST = "1.65.1"   # versions that exist on the npm registry and were current when this was written; a pinned version is installed, never "latest"
PINNED_MCP = "0.0.85"
NODE_MIN_MAJOR = 20       # the oldest Node.js major the generated suite accepts (package.json "engines" and run-tests.bat check it); Node 18 is end-of-life

SUGGEST = {
    "node": "Install Node.js LTS from https://nodejs.org (includes npm and npx).",
    "npm": "npm ships with Node.js: reinstall Node.js LTS.",
    "npx": "npx ships with Node.js (npm 7+): reinstall Node.js LTS.",
    "package": f"Once, into the shared tools folder (reused by every suite): npm install --prefix <tools folder> @playwright/test@{PINNED_TEST} and the suite's other packages",
    "browsers": "qa_core.py install browsers --approved (installs the builds the pinned Playwright needs, with its own CLI)",
    "ffmpeg": "qa_core.py install browsers --approved (FFmpeg comes with the browser install of the pinned Playwright)",
    "app": "start the application (or correct BASE_URL); nothing can be installed for this",
    "lockfile": "qa_core.py install lockfile --project <suite folder> --approved (writes package-lock.json for the pinned versions; needs the npm registry)",
    "mcp": f"claude mcp add playwright -- npx @playwright/mcp@{PINNED_MCP}",
}


EXECUTION_CHECKS = ("node", "npm", "npx", "package", "browsers", "ffmpeg", "app")


def playwright(project=None, browsers=("chromium",), video=True, base_url=None):
    """Read-only. `status` is about RUNNING the suite (node, npm, npx, the package, the browser builds this Playwright needs, FFmpeg when video is recorded, the application when
    `base_url` is given); `verificationStatus` is about verifying selectors (the Playwright MCP server). `missing` lists both, as before."""
    project = os.path.abspath(project or os.getcwd())
    checks = {"node": _tool("node"), "npm": _tool("npm"), "npx": _tool("npx"), "package": _package(project), "browsers": _browsers(project, browsers)}
    if video:
        checks["ffmpeg"] = _ffmpeg(project)
    if base_url:
        checks["app"] = _app(base_url)
    checks["mcp"] = _mcp(project)
    execution = [k for k in EXECUTION_CHECKS if k in checks and not checks[k]["ok"]]
    mcp_state = checks["mcp"].get("state", "CONFIGURED" if checks["mcp"]["ok"] else "NOT_CONFIGURED")
    missing = execution + (["mcp"] if mcp_state == "NOT_CONFIGURED" else [])
    return {"check": "playwright", "project": project, "status": "READY" if not execution else "BLOCKED", "missing": missing, "executionMissing": execution,
            "verificationStatus": {"CONFIGURED": "READY", "NOT_CONFIGURED": "BLOCKED", "UNCONFIRMED": "UNCONFIRMED"}[mcp_state],
            "checks": checks, "browsersRequested": list(browsers), "video": bool(video),
            "suggestedFixes": {k: SUGGEST[k] for k in missing if k in SUGGEST},
            "note": ("Nothing was installed, downloaded or configured. Ask the user for explicit approval before running any suggested fix; never "
                     "overwrite an existing installation. If a fix is refused or fails, record Playwright Generation as Blocked with this reason."),
            "mcpToolsConfirmedByClaude": False}


PINNED_PACKAGES = [f"@playwright/test@{PINNED_TEST}", "allure-playwright@3.15.0", "allure-js-commons@3.15.0", "allure-commandline@2.46.1",
                   "dotenv@16.6.1", "typescript@5.9.3", "@types/node@22.20.5"]


def _pinned_cli():
    cli = os.path.join(tools_dir(), "node_modules", "@playwright", "test", "cli.js")
    return [shutil.which("node") or "node", cli] if os.path.isfile(cli) else ["npx", "playwright"]


def _argv_for(component, project, browsers=("chromium",)):
    return {"package": ["npm", "install", "--prefix", tools_dir(), "--no-audit", "--no-fund", *PINNED_PACKAGES],
            "browsers": [*_pinned_cli(), "install", *browsers],      # the pinned Playwright's own CLI: it installs the revisions IT needs (an `npx playwright` elsewhere may be another version)
            "lockfile": ["npm", "install", "--package-lock-only", "--ignore-scripts", "--no-audit", "--no-fund"],
            "mcp": ["claude", "mcp", "add", "playwright", "--", "npx", f"@playwright/mcp@{PINNED_MCP}"]}[component]


def install(component, project=None, approved=False, runner=None, browsers=("chromium",)):
    """Install ONE missing component. Refused unless `approved` (the user's explicit yes, given in the wizard), refused when the component is already
    present (nothing is overwritten), and node/npm/npx are never installed automatically. Verified afterwards; the result records the command,
    versions and any failure, and says to record Playwright Generation as Blocked when it did not work."""
    project = os.path.abspath(project or os.getcwd())
    before = playwright(project)
    res = {"component": component, "project": project, "approved": bool(approved), "before": {k: v.get("version") for k, v in before["checks"].items() if "version" in v}}
    if component not in ("package", "browsers", "mcp", "lockfile"):
        return {**res, "ok": False, "status": "REFUSED", "reason": "only the Playwright package, the browsers, a suite's package-lock.json and the MCP configuration can be installed here; Node.js, npm and npx must be installed by the user"}
    if not approved:
        return {**res, "ok": False, "status": "REFUSED", "reason": "no explicit user approval; nothing was downloaded, installed or configured", "command": " ".join(_argv_for(component, project, browsers))}
    if component == "lockfile":
        return _lockfile(project, runner, res)
    if component == "browsers":
        before["checks"]["browsers"] = _browsers(project, browsers)
    if before["checks"][component]["ok"]:
        return {**res, "ok": True, "status": "UNCHANGED", "reason": f"{component} is already present; nothing was installed or overwritten"}
    argv = _argv_for(component, project, browsers)
    if component == "package":
        os.makedirs(tools_dir(), exist_ok=True)
    out, err = (runner or _run)(argv, timeout=600, cwd=project)
    after = playwright(project, browsers)
    ok = after["checks"][component]["ok"]
    return {**res, "ok": ok, "status": "INSTALLED" if ok else "FAILED", "command": " ".join(argv), "output": (out or "")[-400:], "error": "" if ok else (err or "the component is still missing after the install"),
            "after": {k: v.get("version") for k, v in after["checks"].items() if "version" in v}, "playwrightStatus": after["status"],
            "mcpToolsConfirmedByClaude": False,
            "next": "" if ok else "record Playwright Generation as Blocked with this reason"}


def _lockfile(project, runner, res):
    """package-lock.json for a suite folder that has a package.json and no lock file yet (an existing one is never replaced). Needs the npm registry; installs no package."""
    if not os.path.isfile(os.path.join(project, "package.json")):
        return {**res, "ok": False, "status": "REFUSED", "reason": "no package.json in the folder: give --project <suite folder>"}
    lock = os.path.join(project, "package-lock.json")
    if os.path.isfile(lock):
        return {**res, "ok": True, "status": "UNCHANGED", "reason": "package-lock.json already exists; it was not replaced"}
    argv = _argv_for("lockfile", project)
    out, err = (runner or _run)(argv, timeout=600, cwd=project)
    ok = os.path.isfile(lock)
    return {**res, "ok": ok, "status": "INSTALLED" if ok else "FAILED", "command": " ".join(argv), "output": (out or "")[-400:], "error": "" if ok else (err or "no package-lock.json was written")}


def validate_suite(suite):
    """Type-check a generated suite and list its tests using the shared tools folder, WITHOUT installing anything into the suite: node_modules is
    linked in for the check and removed again. Returns {ok, tsc, list, tests, error}."""
    suite = os.path.abspath(suite)
    from . import playwright_gen                    # imported here: playwright_gen imports this module for PINNED_PACKAGES
    content = playwright_gen.validate_suite_folder(suite)       # tagging / stub / locator-listing check: needs no installed tools
    res = _validate_suite_tools(suite)
    res["content"] = content
    if not content["ok"]:
        res["ok"] = False
        res["error"] = (res.get("error") or "") + (" " if res.get("error") else "") + "suite content check failed: " + "; ".join(content["problems"])
    return res


def _validate_suite_tools(suite):
    nm_tools = os.path.join(tools_dir(), "node_modules")
    link = os.path.join(suite, "node_modules")
    if not os.path.isdir(nm_tools):
        return {"ok": False, "error": "the shared tools folder is not installed yet: run `qa_core.py install package --approved` once (after the user's yes)"}
    made = False
    try:
        if not os.path.exists(link):
            if os.name == "nt":
                p = subprocess.run(["cmd", "/c", "mklink", "/J", link, nm_tools], capture_output=True, text=True)
                made = p.returncode == 0
            else:
                os.symlink(nm_tools, link)
                made = True
            if not made:
                return {"ok": False, "error": "could not link the shared packages into the suite for the check"}
        node = shutil.which("node")
        tsc = subprocess.run([node, os.path.join(nm_tools, "typescript", "bin", "tsc"), "--noEmit"], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=suite, timeout=300)
        lst = subprocess.run([node, os.path.join(nm_tools, "@playwright", "test", "cli.js"), "test", "--list"], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=suite, timeout=300)
        total = [ln for ln in lst.stdout.splitlines() if ln.startswith("Total:")]
        return {"ok": tsc.returncode == 0 and lst.returncode == 0, "tsc": "passed" if tsc.returncode == 0 else (tsc.stdout or tsc.stderr)[:600],
                "list": total[-1] if total else (lst.stdout or lst.stderr)[:300], "error": ""}
    finally:
        if made:
            try:
                if os.name == "nt":
                    os.rmdir(link)                  # removes the junction only, never the packages it points to
                else:
                    os.unlink(link)
            except OSError:
                pass
