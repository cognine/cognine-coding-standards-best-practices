"""Direct Playwright generation from test cases alone, UI input alone (browser evidence or an HTML file), or both.

  test cases only   one `test.fixme` placeholder per case (steps, expected result, source ids); no page object and no locator; always NOT_READY
  UI only           page objects and visibility tests of the recorded elements
  both              the same, and each case whose every part maps to a verified element becomes an executable test (playwright_map); any other stays a placeholder with the reason
  neither           refused with a message (NoInput)

Honesty rules: a locator is `verified` only when it came from real (non-mocked) browser evidence that recorded a selector;
a locator built from a role and label is `unverified` and is marked so in the generated code. No validation message,
business rule or expected result is generated from a mockup: a test asserts only what was observed (element is visible) or what its test case states about a verified element,
and every other test case step is carried over as a comment for a human or the full playwright-generation skill to finish.

Everything that comes from the evidence or the test cases (screen names, labels, accessible names, selectors, placeholders, URLs, test case ids, titles, steps) reaches the generated
TypeScript through exactly TWO functions: `js_str` (a string literal, escaped so the TypeScript is valid and the value is exactly the original) and `comment` (one line of a `//`
comment). Display text and identifiers are separate: an identifier is built by `ident` / `class_name`, which only produce valid, non-reserved, unique names; the original text always
stays readable in descriptions and titles.
"""
import csv
import datetime
import io
import json
import os
import re
from urllib.parse import urlsplit

from . import casesteps
from . import playwright_framework as fw
from . import playwright_map
from .preflight import NODE_MIN_MAJOR, PINNED_PACKAGES      # ONE set of pinned versions: the suite ships with exactly what preflight installs and validate-suite checks it against

# Words that cannot be used as a member name in the generated page classes (JavaScript/TypeScript reserved words, strict-mode words and names the class itself already uses).
RESERVED = frozenset("""abstract arguments as async await boolean break case catch class const constructor continue debugger declare default delete do else enum eval export extends false finally for
from function get if implements import in instanceof interface let module namespace new null number object of package page private protected public readonly require return set static string super
switch symbol this throw true try type typeof undefined unknown var void while with yield any never""".split())
_LINE_BREAKS = re.compile(r"[\x00-\x1f\x7f  ]+")


def js_str(value):
    """A single-quoted TypeScript string literal whose value is exactly `value`: backslashes, quotes, line breaks and control characters are escaped; Unicode is kept as written."""
    out = []
    for ch in "" if value is None else str(value):
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == "'":
            out.append("\\'")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 0x20 or o in (0x7F, 0x2028, 0x2029):
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    return "'" + "".join(out) + "'"


def comment(value):
    """The text of a `//` comment on ONE line: no line break (of any kind) can end the comment and let the rest be read as code."""
    return _LINE_BREAKS.sub(" ", "" if value is None else str(value)).strip()


def _words(s):
    return re.findall(r"[^\W_]+", s or "", re.UNICODE)             # letters and digits of any script; punctuation, spaces, hyphens and underscores separate words


def ident(s, fallback="element"):
    """A valid, non-reserved camelCase member name from any text (display text is kept elsewhere). A name that would start with a digit gets a leading underscore."""
    w = _words(s)
    name = (w[0].lower() + "".join(x.capitalize() for x in w[1:])) if w else fallback
    if name[0].isdigit():
        name = "_" + name                                          # a name may not start with a digit; the digits are kept
    if not name.isidentifier():
        name = fallback
    if name in RESERVED:
        name += "_"
    return name


def class_name(s):
    """A valid PascalCase class stem from a screen name (the class is `<stem>Page`)."""
    stem = "".join(x.capitalize() for x in _words(s)) or "Page"
    if stem[0].isdigit():
        stem = "Screen" + stem                                     # a class name may not start with a digit; the digits are kept
    return stem if stem.isidentifier() else "Page"


def unique(name, used, ci=False):
    """`name`, or `name2`, `name3` ... when it is already taken (case-insensitively for names that become file names); the chosen name is added to `used`."""
    key = (lambda x: x.lower()) if ci else (lambda x: x)
    n, k = name, 2
    while key(n) in used:
        n, k = f"{name}{k}", k + 1
    used.add(key(n))
    return n


def unique_title(title, used):
    """Playwright refuses a file in which two tests in one `describe` share a title: a repeated title gets ' (2)', ' (3)' ... and the original text stays readable."""
    t, k = title, 2
    while t in used:
        t, k = f"{title} ({k})", k + 1
    used.add(t)
    return t


def _dynamic_prefix(label):
    """A name that carries a count or an id ('Notifications, 3 unread', 'Edit review PBI-5501') breaks as soon as the data changes: the stable leading words are returned so the locator can match on them."""
    m = re.search(r"\d", label or "")
    if not m:
        return None
    prefix = label[:m.start()].rstrip(" ,:;(#-/\u2013\u2014")
    return prefix if len(prefix) >= 3 else None


_RX_SPECIAL = re.compile(r"[.*+?^${}()|\[\]\\/]")


def _rx_escape(s):
    return _RX_SPECIAL.sub(lambda m: "\\" + m.group(0), s)


def _name_arg(label, exact=False):
    """The `name` value of a role/text/label locator: an exact string, or a start-anchored RegExp when the name embeds a count or id."""
    prefix = _dynamic_prefix(label)
    if prefix:
        pattern = js_str("^" + re.sub(r"[.*+?^${}()|[\]\\/]", lambda m: chr(92) + m.group(0), comment(prefix)))   # built outside the f-string: a backslash inside an f-string expression is a SyntaxError before Python 3.12
        return f"new RegExp({pattern})", "pattern"
    return js_str(label), ("exact" if exact else "plain")


# --- observed selectors written in Playwright's INTERNAL syntax (F-01) -------------------------------------------------------------------------------------------------------------------
# Playwright MCP, codegen and some browser tools report a selector such as `internal:role=textbox[name="Search…"s]`. That syntax is not a public API, and its quoted values are
# JSON-style strings: writing it unchanged into `page.locator('...')` escaped the backslash of `…` a second time, so a locator recorded as VERIFIED matched nothing.
# It is converted to the public locator API (getByRole / getByLabel / getByText / getByPlaceholder / getByAltText / getByTitle / getByTestId), with each quoted value decoded exactly
# once. A selector that cannot be expressed that way (positional `nth=`, `internal:has`, frames, unknown attributes) is NOT written: the caller falls back to a role/label locator
# that is marked UNVERIFIED, and the reason is recorded. Nothing is guessed.
class UnsupportedSelector(ValueError):
    """An internal selector that has no faithful public-API equivalent; the message is the reason recorded in selector-verification.csv."""


def _split_chain(selector):
    """Splits `a >> b` on ` >> ` outside quoted strings and /regex/ values."""
    parts, buf, quote, i = [], [], None, 0
    while i < len(selector):
        ch = selector[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(selector):
                buf.append(selector[i + 1])
                i += 1
            elif ch == quote:
                quote = None
        elif ch == '"' or (ch == "/" and buf and buf[-1] in "=["):
            quote = ch
            buf.append(ch)
        elif selector.startswith(" >> ", i):
            parts.append("".join(buf).strip())
            buf, i = [], i + 4
            continue
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf).strip())
    return [p for p in parts if p]


_QUOTED = re.compile(r'^"((?:[^"\\]|\\.)*)"([si]?)$', re.S)
_REGEX = re.compile(r"^/((?:[^/\\]|\\.)*)/([dgimsuvy]*)$", re.S)


def _sel_value(raw):
    """(TypeScript expression, exact?) for one selector value: a quoted string decoded ONCE (`s` = exact, `i` = case-insensitive substring) or a /regex/flags."""
    raw = raw.strip()
    m = _QUOTED.match(raw)
    if m:
        try:
            text = json.loads('"' + m.group(1) + '"')
        except ValueError as err:
            raise UnsupportedSelector(f"the quoted value {raw[:60]} is not a valid escaped string ({err})")
        return js_str(text), m.group(2) == "s"
    m = _REGEX.match(raw)
    if m:
        return (f"new RegExp({js_str(m.group(1))}, {js_str(m.group(2))})" if m.group(2) else f"new RegExp({js_str(m.group(1))})"), False
    raise UnsupportedSelector(f"the value {raw[:60]} is neither a quoted string nor a regular expression")


def _attrs(text):
    """`[name="x"s][checked=true]` -> [(key, raw value)], brackets inside quoted strings or regexes respected."""
    out, i = [], 0
    while i < len(text):
        if text[i] != "[":
            raise UnsupportedSelector(f"unexpected text in the attribute list: {text[i:i + 40]}")
        j, quote = i + 1, None
        while j < len(text):
            ch = text[j]
            if quote:
                if ch == "\\":
                    j += 1
                elif ch == quote:
                    quote = None
            elif ch == '"' or (ch == "/" and text[j - 1] == "="):
                quote = ch
            elif ch == "]":
                break
            j += 1
        else:
            raise UnsupportedSelector("an attribute is not closed with ]")
        key, sep, val = text[i + 1:j].partition("=")
        if not sep:
            raise UnsupportedSelector(f"attribute without a value: [{text[i + 1:j]}]")
        out.append((key.strip(), val.strip()))
        i = j + 1
    return out


_ROLE_FLAGS = {"checked": "checked", "disabled": "disabled", "expanded": "expanded", "pressed": "pressed", "selected": "selected", "include-hidden": "includeHidden"}
_ATTR_METHOD = {"placeholder": "getByPlaceholder", "alt": "getByAltText", "title": "getByTitle"}


def _public_part(part):
    """One internal selector part -> `getByX(...)` (without the receiver)."""
    m = re.match(r"^internal:role=([A-Za-z]+)(.*)$", part, re.S)
    if m:
        opts = []
        for key, val in _attrs(m.group(2)):
            if key == "name":
                expr, exact = _sel_value(val)
                opts.append(f"name: {expr}" + (", exact: true" if exact else ""))
            elif key in _ROLE_FLAGS and val in ("true", "false"):
                opts.append(f"{_ROLE_FLAGS[key]}: {val}")
            elif key == "level" and val.isdigit():
                opts.append(f"level: {int(val)}")
            else:
                raise UnsupportedSelector(f"role attribute [{key}={val[:30]}] has no public getByRole option")
        return f"getByRole({js_str(m.group(1))}" + (f", {{ {', '.join(opts)} }})" if opts else ")")
    m = re.match(r"^internal:(label|text)=(.+)$", part, re.S)
    if m:
        expr, exact = _sel_value(m.group(2))
        return f"{'getByLabel' if m.group(1) == 'label' else 'getByText'}({expr}" + (", { exact: true })" if exact else ")")
    m = re.match(r"^internal:attr=(.+)$", part, re.S)
    if m:
        attrs = _attrs(m.group(1))
        if len(attrs) == 1 and attrs[0][0] in _ATTR_METHOD:
            expr, exact = _sel_value(attrs[0][1])
            return f"{_ATTR_METHOD[attrs[0][0]]}({expr}" + (", { exact: true })" if exact else ")")
        raise UnsupportedSelector(f"internal:attr {m.group(1)[:40]} has no public locator method")
    m = re.match(r"^internal:testid=(.+)$", part, re.S)
    if m:
        attrs = _attrs(m.group(1))
        if len(attrs) == 1 and attrs[0][0] == "data-testid":
            expr, _ = _sel_value(attrs[0][1])
            return f"getByTestId({expr})"
        raise UnsupportedSelector("a test id attribute other than data-testid needs `testIdAttribute` in the config; it is not assumed")
    if part.startswith("nth="):
        raise UnsupportedSelector("a positional selector (nth=) picks one of several matches; scope the locator by region or row instead")
    raise UnsupportedSelector(f"'{part.split('=', 1)[0]}' has no public locator equivalent")


def is_internal_selector(selector):
    return any(p.startswith("internal:") for p in _split_chain(str(selector or "")))


def public_locator(selector):
    """`page.getBy...` for a selector written in Playwright's internal syntax (chains with ` >> ` included). Raises UnsupportedSelector with the reason when there is no faithful public equivalent."""
    expr = "page"
    for part in _split_chain(str(selector)):
        expr += "." + _public_part(part)
    return expr


def _locator(u, exact=False):
    """(locator expression, strategy, note). `note` explains a recorded selector that was not used."""
    d = u.get("data", {})
    label = u["text"] or ""
    note = ""
    if d.get("selector"):
        if not is_internal_selector(d["selector"]):
            return f"page.locator({js_str(d['selector'])})", "observed-selector", ""
        try:
            return public_locator(d["selector"]), "observed-selector-public", ""
        except UnsupportedSelector as err:
            note = f"recorded selector not used ({err})"
    loc, how = _built_locator(d, label, exact)
    return loc, how, note


def _built_locator(d, label, exact):
    role = d.get("role", "")
    if role in ("button", "link", "checkbox", "radio", "combobox", "textbox", "heading", "tab", "menuitem") and label:
        name, kind = _name_arg(label, exact)
        return f"page.getByRole({js_str(role)}, {{ name: {name}{', exact: true' if kind == 'exact' else ''} }})", ("role-and-name-pattern" if kind == "pattern" else "role-and-name")
    if d.get("type") in ("text", "email", "password", "number", "tel", "search") and label:
        name, kind = _name_arg(label)
        return f"page.getByLabel({name})", ("label-pattern" if kind == "pattern" else "label")
    if d.get("placeholder"):
        return f"page.getByPlaceholder({js_str(d['placeholder'])})", "placeholder"
    if label:
        name, kind = _name_arg(label)
        return f"page.getByText({name})", ("text-pattern" if kind == "pattern" else "text")
    return None, None


def run_tests_bat(suite_name="GeneratedSuite", browsers=("chromium",)):
    """The ONE run-tests.bat (skills/playwright-generation/references/run-tests-bat.md shows exactly this text). It installs nothing outside the suite folder: a missing Node.js or Java is
    reported with instructions, never installed unattended and never with licence agreements accepted on the user's behalf. `npm ci` is used only when a package-lock.json is present."""
    lines = [
        "@echo off", "setlocal EnableDelayedExpansion", 'cd /d "%~dp0"',
        f'set "SUITE_NAME={suite_name}"',
        'if not defined REPORT_ROOT set "REPORT_ROOT=C:\\QA\\AllureReports\\%SUITE_NAME%"',
        'set "LATEST=%REPORT_ROOT%\\latest"', "",
        "where node >nul 2>nul",
        "if errorlevel 1 (",
        "  echo [error] Node.js LTS was not found. Install it from https://nodejs.org, open a new terminal and rerun.",
        "  goto :fail", ")",
        "for /f \"tokens=1 delims=.\" %%v in ('node -v') do set \"NODE_MAJOR=%%v\"",
        'set "NODE_MAJOR=!NODE_MAJOR:v=!"',
        f"if !NODE_MAJOR! LSS {NODE_MIN_MAJOR} (",
        f"  echo [error] Node.js !NODE_MAJOR! is too old for this suite: version {NODE_MIN_MAJOR} or later is needed. Install the current LTS from https://nodejs.org and rerun.",
        "  goto :fail", ")",
        "where java >nul 2>nul",
        'if errorlevel 1 (echo [warn] Java 17 was not found: the tests run, but the Allure HTML report needs a JDK 17. Install one to get it.) else set "HAVE_JAVA=1"', "",
        "if not exist node_modules (",
        "  if exist package-lock.json (",
        "    echo [setup] Installing npm packages from package-lock.json...",
        "    call npm ci --ignore-scripts --no-audit --no-fund || goto :fail",
        "  ) else (",
        "    echo [setup] No package-lock.json: installing the pinned versions from package.json...",
        "    call npm install --ignore-scripts --no-audit --no-fund || goto :fail",
        "  )", ")",
        f'if not defined BROWSERS set "BROWSERS={",".join(browsers)}"',
        "echo [setup] Ensuring the Playwright browsers of this suite: %BROWSERS%",
        "call npx playwright install %BROWSERS:,= % || goto :fail",
        "if not exist .env if exist .env.example copy .env.example .env >nul", "",
        "echo [check] Type-checking the suite...",
        "call npx tsc --noEmit || (echo [error] The suite does not compile: fix the errors above before running. & goto :fail)", "",
        "for /f %%i in ('powershell -NoProfile -Command \"Get-Date -Format yyyyMMdd_HHmmss\"') do set \"TS=%%i\"",
        "REM Keep earlier results: move them aside under a timestamped name instead of deleting them",
        'if exist allure-results move allure-results "allure-results_previous_%TS%" >nul',
        "mkdir allure-results",
        "REM Carry Allure history forward so trends and retries show across runs",
        'if exist "%LATEST%\\history" xcopy /e /i /y /q "%LATEST%\\history" "allure-results\\history" >nul', "",
        "echo [run] Executing tests... extra arguments are passed through, for example --headed --grep @smoke",
        "call npx playwright test %*",
        'set "TEST_EXIT=%ERRORLEVEL%"', "",
        "if not defined HAVE_JAVA goto :done",
        "echo [report] Generating Allure report...",
        'if not exist "%REPORT_ROOT%" mkdir "%REPORT_ROOT%"',
        'call npx allure generate allure-results --clean -o "%REPORT_ROOT%\\%TS%" || (echo [warn] The Allure report could not be generated. & goto :done)',
        'if exist "%LATEST%" rmdir /s /q "%LATEST%"',
        'xcopy /e /i /y /q "%REPORT_ROOT%\\%TS%" "%LATEST%" >nul',
        "echo Report saved to: %REPORT_ROOT%\\%TS%   also copied to %LATEST%",
        'if "%OPEN_REPORT%"=="1" call npx allure open "%REPORT_ROOT%\\%TS%"', "",
        ":done", "exit /b %TEST_EXIT%", "",
        ":fail", "echo [error] Setup failed. See the messages above.", "exit /b 1", ""]
    return "\r\n".join(lines)


def _scaffold(url, suite="GeneratedSuite", browsers=("chromium",), auth=None):
    """Project files that make the zip runnable on its own: dependencies, config, the runner and a README. Nothing here asserts application behaviour and nothing holds a credential."""
    origin = ""
    parts = urlsplit(url or "")
    if parts.scheme and parts.netloc:
        origin = f"{parts.scheme}://{parts.netloc}"
    deps = {}
    for spec in PINNED_PACKAGES:
        name, ver = spec.rsplit("@", 1)
        if name != "dotenv":                                       # .env is read by the small loader in playwright.config.ts: no extra dependency
            deps[name] = ver
    dep_lines = ",\n".join(f'    "{k}": "{v}"' for k, v in deps.items())
    pkg = ('{\n  "name": "generated-playwright-suite",\n  "version": "1.0.0",\n  "private": true,\n  "scripts": {\n    "test": "playwright test",\n    "test:headed": "playwright test --headed",\n'
           '    "typecheck": "tsc --noEmit",\n    "report": "allure generate allure-results --clean -o allure-report && allure open allure-report"\n  },\n'
           f'  "engines": {{\n    "node": ">={NODE_MIN_MAJOR}"\n  }},\n'
           f'  "devDependencies": {{\n{dep_lines}\n  }}\n}}\n')
    cfg = fw.config_ts(origin, browsers, auth)
    readme = fw.readme(auth, browsers)
    tsconfig = ('{\n  "compilerOptions": {"target": "ES2020", "module": "commonjs", "moduleResolution": "node", "strict": true, "esModuleInterop": true, "skipLibCheck": true, "noEmit": true},\n'
                '  "include": ["tests/**/*.ts", "pages/**/*.ts", "fixtures/**/*.ts", "utils/**/*.ts", "setup/**/*.ts", "global-setup.ts", "playwright.config.ts"]\n}\n')
    env = f"BASE_URL={comment(origin or url)}\nBROWSERS={','.join(browsers)}\n"
    env += {None: "# STORAGE_STATE=auth/storageState.json\n", "live-session": "# STORAGE_STATE=auth/storageState.json\n# AUTH_HEADER_NAME=Authorization\n# AUTH_HEADER_VALUE=\n",
            "config-file": "# AUTH_CONFIG=auth.config.json\nTEST_USERNAME=\nTEST_PASSWORD=\n"}.get(auth, "")
    gitignore = ".env\nauth/\n.auth/\nauth.config.json\nnode_modules/\nallure-results/\nallure-results_previous_*/\nallure-report/\nplaywright-report/\ntest-results/\n"
    files = {"package.json": pkg, "playwright.config.ts": cfg, "tsconfig.json": tsconfig, "run-tests.bat": run_tests_bat(suite, browsers), "README.md": readme, ".env.example": env, ".gitignore": gitignore,
             "global-setup.ts": fw.global_setup_ts(auth), "allure-config/categories.json": json.dumps(fw.CATEGORIES, indent=2) + "\n", "utils/allure.ts": fw.ALLURE_TS, "utils/test-data.ts": fw.TEST_DATA_TS}
    return files


def _csv(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def _path_of(url):
    p = urlsplit(url or "")
    return (p.path or "/") + (f"?{p.query}" if p.query else "")


EXECUTABLE_SPEC = "tests/test-cases-executable.spec.ts"
NO_INPUT = ("Playwright Generation needs something to generate from: give --ui <browser evidence from the application's URL, or an HTML file> (its screens), --cases <file> (test cases), or both. "
            "Test cases alone give placeholder tests marked NOT_READY; screens alone give visibility tests; both together give executable tests where every step matches a verified element.")


# --- which supplied records become test cases (AT-011) ---------------------------------------------------------------------------------------------------------------------------------
_APPROVED = ("approved",)
_YES = ("y", "yes", "true", "1")


def _field(c, *names):
    """The value of a status-like field on a record: a top-level key, or a source column kept in `fields` (matched ignoring case, spaces and punctuation). None when the record does not state it."""
    want = {re.sub(r"[^a-z0-9]", "", n.lower()) for n in names}
    for src in (c, c.get("fields") or {}):
        for k, v in src.items():
            if re.sub(r"[^a-z0-9]", "", str(k).lower()) in want and v is not None and str(v).strip() != "":
                return str(v).strip()
    return None


def select_cases(cases):
    """Split the supplied records into (carried, excluded, unconfirmed). Only a record of type `test-case` that is not stated to be unapproved or manual is carried over as a stub:
    a requirement/story/scenario record, a Status other than Approved or an Automation Candidate other than Y is listed in `excluded` with the reason (it is manual, not automation).
    A case whose source does not state Status or Automation Candidate at all (for example a JSON export that has no such field) cannot be confirmed: it is carried, and its id is listed in `unconfirmed`
    so the caller can warn; it is never presented as approved."""
    carried, excluded, unconfirmed = [], [], []
    for c in cases or ():
        cid = str(c.get("id", ""))
        if c.get("type", "test-case") != "test-case":
            excluded.append({"id": cid, "reason": f"record type is '{c.get('type')}', not a test case"})
            continue
        status, auto = _field(c, "status", "approvalstatus"), _field(c, "automationcandidate", "automation", "automatable", "automationstatus")
        if status is not None and status.lower() not in _APPROVED:
            excluded.append({"id": cid, "reason": f"Status is '{status}', not Approved"})
        elif auto is not None and auto.lower() not in _YES:
            excluded.append({"id": cid, "reason": f"Automation Candidate is '{auto}', not Y: manual test"})
        else:
            carried.append(c)
            if status is None or auto is None:
                unconfirmed.append(cid)
    return carried, excluded, unconfirmed


# automation-traceability.csv: the first six columns are read by parse_junit, lineage and spec_impact (by name); later columns are additive (F-04).
AUTOMATION_COLUMNS = ["TC ID", "Links", "Spec file", "Test title", "Status", "Implemented", "Scenario ID", "Module", "Priority", "Source title",
                      "Suitability", "Automation Type", "Implementation", "Execution", "Data readiness", "Reason"]
NOT_AUTOMATED = "not-automated"     # a supplied test case kept as a row (manual, blocked, not approved) with its reason: no test, no stub, never coverage (F-05)


def case_assessment(c):
    """(suitability, automation type, data readiness) of a supplied test case, from what its source states (F-05)."""
    auto = _field(c, "automationcandidate", "automation", "automatable", "automationstatus")
    typ = fw.automation_type(_field(c, "automationtype", "testtype", "automationapproach", "testlevel"))
    return fw.suitability(auto), typ, fw.data_readiness(c.get("data"))[0]


def _comment_lines(value):
    """Every non-empty line of a source text as `//`-safe comment lines, complete (nothing is cut)."""
    return [comment(x) for x in str(value or "").splitlines() if comment(x)]


def _split_ids(value):
    return [x.strip() for x in re.split(r"[,;\n]", str(value or "")) if x.strip()]


def case_metadata(c):
    """The traceability fields of a supplied test case, taken from what the source states (record fields or its own columns); nothing is derived or invented.
    `links` keeps the record's links first, then any Requirement / Story ID column the source has, without duplicates."""
    links = [comment(x) for x in (c.get("links") or [])]
    for extra in _split_ids(_field(c, "requirementid", "requirementids", "reqid", "storyid", "userstoryid", "pbiid", "workitemid")):
        if comment(extra) not in links:
            links.append(comment(extra))
    ref = c.get("ref") or {}
    where = ", ".join(f"{k} {ref[k]}" for k in ("sheet", "row") if ref.get(k))
    return {"links": links, "scenario": comment(_field(c, "scenarioid", "testscenarioid", "scenarioref")),
            "module": comment(_field(c, "module", "featuremodule", "functionalarea", "area", "component", "epic")),
            "priority": comment(c.get("priority") or _field(c, "priority")),
            "source": comment(" ".join(x for x in (str(c.get("source") or ""), f"({where})" if where else "") if x))}


def _tc_tag(case_id):
    t = re.sub(r"[^\w.\-]", "", str(case_id))
    return "@" + t if t else ""


_TAGS = re.compile(r"tag: \[([^\]]*)\]")
_LOCATOR_GETTER = re.compile(r"Locator \{ return (.+?); \}")


def validate_suite_files(files, expected_ids=None):
    """Code check of what the generated suite promises (AT-012). `files` is {relative name: text}. Every expected test case id must appear exactly once as an `@<id>` tag in tests/*.spec.ts
    (a missing or duplicated one is a problem), a tag for a case nobody expected is a problem, the number of test.fixme stubs must equal the stub rows of automation-traceability.csv, and every
    locator in pages/ must be listed in selector-verification.csv. `expected_ids` defaults to the TC IDs listed in automation-traceability.csv. Returns {ok, problems, counts...}; a suite that is not ok must not be delivered as complete.
    It checks tagging and traceability only: it does not say that any test case is implemented as an executable test."""
    problems = []
    rows = list(csv.DictReader(io.StringIO(files.get("traceability/automation-traceability.csv", ""))))
    if expected_ids is None:
        expected_ids = [r["TC ID"] for r in rows if r.get("TC ID") and r.get("Status") != NOT_AUTOMATED]
    specs = {n: t for n, t in files.items() if n.startswith("tests/") and n.endswith(".spec.ts")}
    counts = {}
    for t in specs.values():
        for m in _TAGS.finditer(t):
            for tag in re.findall(r"'(@[^']*)'", m.group(1)):
                counts[tag] = counts.get(tag, 0) + 1
    want = {}
    for cid in expected_ids:
        tag = _tc_tag(cid)
        if not tag:
            problems.append(f"test case '{cid}' has no usable id, so it cannot be tagged")
        else:
            want[tag] = cid
    missing = sorted(c for t, c in want.items() if counts.get(t, 0) == 0)
    duplicated = sorted(c for t, c in want.items() if counts.get(t, 0) > 1)
    generic = {"@not-implemented", "@ambiguous-locator", "@ui-smoke"}
    unexpected = sorted(t for t in counts if t not in want and t not in generic)
    if missing:
        problems.append(f"{len(missing)} test case(s) are not tagged in any spec: " + ", ".join(missing))
    if duplicated:
        problems.append(f"{len(duplicated)} test case tag(s) appear more than once: " + ", ".join(duplicated))
    if unexpected:
        problems.append("tag(s) for test cases that were not expected: " + ", ".join(unexpected))
    fixme = sum(t.count("test.fixme(") for t in specs.values())
    stub_rows = sum(1 for r in rows if r.get("Implemented") != "Yes" and r.get("Status") != NOT_AUTOMATED)
    if fixme != stub_rows:
        problems.append(f"{fixme} test.fixme stub(s) in the specs but {stub_rows} not-implemented row(s) in automation-traceability.csv")
    listed = {r.get("Locator") for r in csv.DictReader(io.StringIO(files.get("traceability/selector-verification.csv", "")))}
    unlisted = []
    for n, t in files.items():
        if n.startswith("pages/") and n.endswith(".ts"):
            for m in _LOCATOR_GETTER.finditer(t):
                loc = m.group(1).replace("this.page.", "page.", 1)
                if loc not in listed:
                    unlisted.append(loc)
    if unlisted:
        problems.append(f"{len(unlisted)} locator(s) in pages/ are not in selector-verification.csv")
    smoke = sum(1 for r in rows if not r.get("TC ID") and r.get("Implemented") == "Yes")
    return {"ok": not problems, "problems": problems, "expectedTestCases": len(want), "missingTestCases": missing, "duplicatedTestCases": duplicated, "unexpectedTags": unexpected,
            "stubs": fixme, "uiSmoke": smoke, "implementedTestCases": sum(1 for r in rows if r.get("TC ID") and r.get("Implemented") == "Yes")}


def validate_suite_folder(folder):
    """validate_suite_files over a suite folder on disk (the TC IDs expected are the ones listed in its automation-traceability.csv)."""
    files = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("node_modules", "allure-results", "test-results", "playwright-report")]
        for n in names:
            if n.endswith((".ts", ".csv")):
                full = os.path.join(root, n)
                with open(full, encoding="utf-8") as fh:
                    files[os.path.relpath(full, folder).replace(os.sep, "/")] = fh.read()
    return validate_suite_files(files)


class NoInput(Exception):
    """Neither test cases nor UI input was given: there is nothing to generate from."""


class OutputFolderNotEmpty(Exception):
    """The suite folder already holds files: a rerun must never mix new content into an old suite."""


def write_suite(files, out):
    """Writes a generated suite into a new folder (or one that holds no file of the suite) and returns the written paths. A folder that already holds a file this suite would write is refused (OutputFolderNotEmpty): the old CLI wrote
    `<name>_<timestamp>.<ext>` copies next to the old files, which Playwright does not pick up (AT-014). Use a new folder for each run."""
    taken = [rel for rel in files if os.path.exists(os.path.join(out, rel))]      # a rerun is refused when it would collide with files of an earlier suite; unrelated files (UI evidence kept in the same folder) are fine
    if taken:
        raise OutputFolderNotEmpty(f"the output folder '{out}' already holds {len(taken)} file(s) of a suite ({', '.join(taken[:4])}{' ...' if len(taken) > 4 else ''}): choose a new folder (for example a timestamped one) so the earlier suite is never mixed with the new one. Nothing was written")
    written = []
    for rel, body in files.items():
        path = os.path.join(out, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)
        written.append(path)
    return written


def generate(artifact=None, cases=(), base_url=None, auth=None, browsers=("chromium",), auth_note=""):
    """Returns {'files': {name: content}, 'locators': [...], 'warnings': [...], 'executionReadiness': ..., counts}. Besides the suite it writes the two traceability CSVs and `traceability/suite-status.json`
    (machine-readable: a suite with no verified selector is never READY, a stub is never counted as implemented).
    `auth` is the sign-in method the person chose in the wizard (playwright_framework.AUTH_STRATEGIES; None = not chosen, recorded as such); `browsers` the browser projects;
    `auth_note` the person's description of a custom sign-in. Readiness follows playwright_framework.readiness (F-02): never EXECUTION_READY when generated, and never with 0 implemented test cases."""
    if artifact is None and not cases:
        raise NoInput(NO_INPUT)
    cases_only = artifact is None
    auth, browsers = fw.auth_strategy(auth), fw.browsers_of(browsers)
    supplied = list(cases or ())
    if cases_only:                                                  # no screen was given: placeholders only, no element and no locator exists
        artifact = {"meta": {}, "origin": {"kind": "none"}, "status": {}, "units": []}
    mocked = bool(artifact["meta"].get("mocked"))
    real_browser = artifact["origin"]["kind"] == "url" and not mocked and artifact["status"].get("urlStatus") == "UI_EXTRACTED"
    url = base_url or artifact["origin"].get("finalUrl") or artifact["origin"].get("url") or ""
    warnings = []
    cases, excluded, unconfirmed = select_cases(supplied)
    kept_out = [c for c in supplied if c.get("type", "test-case") == "test-case" and not any(c is x for x in cases)]       # test cases not carried: kept as rows with their reason (F-05)
    kept_reasons = [x["reason"] for x in excluded if not x["reason"].startswith("record type")]
    if excluded:
        warnings.append(f"{len(excluded)} supplied record(s) were not carried over (not an approved automation candidate): " + "; ".join(f"{x['id'] or '(no id)'}: {x['reason']}" for x in excluded))
    if unconfirmed:
        warnings.append(f"{len(unconfirmed)} carried test case(s) do not state Status and/or Automation Candidate, so approval is NOT confirmed: " + ", ".join(i or "(no id)" for i in unconfirmed))
    if artifact["origin"]["kind"] == "url" and artifact["status"].get("urlStatus") != "UI_EXTRACTED":
        return {"files": {}, "locators": [], "warnings": [f"URL status is {artifact['status'].get('urlStatus')}: UI was not extracted, nothing to generate from"], "executionReadiness": "NOT_READY"}
    if mocked:
        warnings.append("MOCKED evidence: generated for testing the generator only; nothing here was observed in a real browser")
    screens = {}
    for u in artifact["units"]:
        if u["kind"] == "element" and u["text"]:
            screens.setdefault(u["ref"].get("screen") or "Page", []).append(u)
    if cases_only and not cases:
        return {"files": {}, "locators": [], "warnings": warnings + ["none of the supplied records is an approved, automatable test case, so there is nothing to generate"], "executionReadiness": "NOT_READY", "excludedRecords": excluded}
    if not screens and not cases_only:
        return {"files": {}, "locators": [], "warnings": warnings + ["no named UI elements to build locators from"], "executionReadiness": "NOT_READY"}
    if not screens:                                                # test cases without UI evidence: their stubs and the scaffold, never an invented page object or selector
        warnings.append("no UI evidence was supplied: the suite holds the test cases as not-implemented stubs only; page objects and selectors need screens, a mock-up or the running app"
                        if cases_only else "the UI evidence names no UI element: the suite holds the test cases as not-implemented stubs only")
    locs, files, rows_auto = [], {}, []
    nav = [u["text"].strip() for u in artifact["units"] if u["kind"] == "navigation" and u["text"].strip()]
    landing = next(iter(screens), None)                            # the first screen read is the one the URL opens on (None: no UI evidence)
    used_classes = set()                                           # screens "Order-List" and "Order List" must stay two screens with two files
    goto = _path_of(url)
    for screen, els in screens.items():
        cls = unique(class_name(screen), used_classes, ci=True)    # ci: the class name becomes a file name, and file systems are case-insensitive
        lines = ["import { Page, Locator } from '@playwright/test';", "", f"export class {cls}Page {{", "  constructor(private readonly page: Page) {}", ""]
        names = set()
        label_count = {}
        for u in els:
            label_count[u["text"]] = label_count.get(u["text"], 0) + 1
        done = set()
        for u in els:
            dk = (u["text"], u.get("data", {}).get("selector") or "")
            if dk in done:                                         # one member per label: a repeated label is ONE ambiguous locator (reported), never silenced by picking one match
                continue
            done.add(dk)
            collide = any(o["text"] != u["text"] and u["text"].lower() in o["text"].lower() for o in els)       # 'Developer' is inside 'Reserve Developer': only then is an exact name needed
            loc, how, note = _locator(u, exact=collide)                # (an exact name everywhere would fail on names that carry an icon letter, e.g. "P Peer Reviewer")
            if not loc:
                continue
            count = label_count[u["text"]]
            observed = how.startswith("observed-selector")
            ambiguous = count > 1 and not observed                     # an observed selector already names ONE element
            n = unique(ident(u["text"]), names)                        # the identifier is separate from the display text, which stays in the test title
            verified = observed and real_browser
            if note:
                warnings.append(f"screen '{screen}': control '{u['text']}': {note}; a role/label locator is used instead and is UNVERIFIED")
            expr = loc.replace("page.", "this.page.", 1)
            locs.append({"screen": screen, "page": f"{cls}Page", "element": u["text"], "name": n, "strategy": how, "verified": verified, "ambiguous": ambiguous, "matches": count if ambiguous else 1,
                         "locator": loc, "evidenceClass": u.get("data", {}).get("evidenceClass"), "role": str(u.get("data", {}).get("role") or "").lower(), "type": str(u.get("data", {}).get("type") or "").lower(),
                         "options": [str(o.get("label") or o.get("text") or "") if isinstance(o, dict) else str(o) for o in (u.get("data", {}).get("options") or [])], "note": note})
            if ambiguous:
                tag = f"AMBIGUOUS: the label appears {count} times on this screen, so this locator matches {count} elements and strict mode will reject it. Scope it by region or row; it is deliberately not silenced by picking one match"
                warnings.append(f"screen '{screen}': label '{u['text']}' appears {count} times; its locator is ambiguous and its test is a not-implemented stub until the locator is scoped")
            else:
                tag = "VERIFIED against real browser evidence" if verified else "UNVERIFIED: not confirmed against the running app"
            lines += [f"  // {comment(tag)}", f"  get {n}(): Locator {{ return {expr}; }}", ""]
        lines.append("}")
        files[f"pages/{cls}Page.ts"] = "\n".join(lines) + "\n"
        spec_path = f"tests/{cls.lower()}.spec.ts"
        spec = ["import { test, expect } from '@playwright/test';", f"import {{ {cls}Page }} from '../pages/{cls}Page';", "",
                f"test.describe({js_str(screen + ' (generated from UI input)')}, () => {{",
                "  test.beforeEach(async ({ page }) => {",
                f"    await page.goto({js_str(goto)});" + ("" if url else "  // no URL was provided: set BASE_URL")]      # relative to baseURL, so BASE_URL really selects the environment
        if screen != landing:                                       # a screen other than the landing page must be opened first; the entry comes from the observed navigation, never from a guess
            entry = next((n for n in nav if n.lower() == screen.lower()), None) or next((n for n in nav if screen.lower() in n.lower() or n.lower() in screen.lower()), None)
            if entry:
                spec.append(f"    await page.getByRole('link', {{ name: {js_str(entry)}, exact: true }}).click();  // UNVERIFIED navigation: the visibility tests below are the check that the screen opened")
            else:
                spec.append(f"    // TODO: no navigation entry for '{comment(screen)}' was observed; open the screen here before the tests run")
                warnings.append(f"no navigation entry was observed for screen '{screen}': its tests start on the landing page and will fail until the navigation step is added")
        spec += ["  });", ""]
        titles = set()
        for l in (x for x in locs if x["screen"] == screen):
            title = unique_title(l["element"] + " is visible", titles)
            if l["ambiguous"]:
                spec += [f"  test.fixme({js_str(title)}, {{ tag: ['@not-implemented', '@ambiguous-locator'] }}, async ({{ page }}) => {{",
                         f"    await expect(new {cls}Page(page).{l['name']}).toBeVisible();  // AMBIGUOUS locator ({l['matches']} matches): scope it, then change test.fixme to test", "  });", ""]
                rows_auto.append(["", "", spec_path, title, "blocked-ambiguous-locator", "No", "", "", "", "", "", "UI", "Blocked", "Not Executed", "", f"the label appears {l['matches']} times: scope the locator"])
            else:
                spec += [f"  test({js_str(title)}, {{ tag: ['@ui-smoke'] }}, async ({{ page }}) => {{",
                         f"    await expect(new {cls}Page(page).{l['name']}).toBeVisible();  // observed control; no behaviour is asserted", "  });", ""]
                rows_auto.append(["", "", spec_path, title, "implemented-ui-smoke", "Yes", "", "", "", "", "", "UI", "Implemented", "Not Executed", "", "" if l["verified"] else "locator not verified"])
        spec.append("});")
        files[spec_path] = "\n".join(spec) + "\n"
    mapper = playwright_map.Mapper(artifact, locs, landing, url, js_str, comment) if cases and locs else None
    mapped, map_rows, text_rows, env_names = {}, [], [], []
    for k, c in enumerate(cases):
        m = mapper.map_case(c) if mapper else None
        if m and not _tc_tag(c["id"]):
            m["ok"] = False
        if m:
            mapped[k] = m
            map_rows += [[comment(c["id"]), p["kind"], comment(p["text"]), "Yes" if p["mapped"] else "No", p["page"], comment(p["element"]), p["locator"], comment(p["reason"])] for p in m["parts"]]
            if m["ok"]:
                env_names += [e for e in m["env"] if e not in env_names]
                text_rows += [t for t in m["texts"] if t["locator"] not in [x["locator"] for x in text_rows]]
    runnable = [(k, c) for k, c in enumerate(cases) if k in mapped and mapped[k]["ok"]]
    if runnable:
        pages = sorted({p for k, _ in runnable for p in mapped[k]["pages"]})
        ex = ["import { test, expect } from '@playwright/test';"] + [f"import {{ {p} }} from '../pages/{p}';" for p in pages] + [""]
        if env_names:
            ex += ["function requiredEnv(name: string): string {", "  const v = process.env[name];", "  if (!v) throw new Error(`Set ${name} in the environment or in .env`);", "  return v;", "}", ""]
        ex.append("test.describe('Test cases mapped to verified UI elements', () => {")
        ex_titles = set()
        for k, c in runnable:
            links = "; ".join(comment(x) for x in (c.get("links") or []))
            title = unique_title((str(c["id"]) + " " + comment(c.get("title"))).strip(), ex_titles)      # the full title: never cut (F-04)
            ex += [f"  // Traces to: {links or '(no requirement or story ID stated on the test case)'}", f"  test({js_str(title)}, {{ tag: [{js_str(_tc_tag(c['id']))}] }}, async ({{ page }}) => {{"] + mapped[k]["body"] + ["  });", ""]
            meta = case_metadata(c)
            suit, typ, data = case_assessment(c)
            rows_auto.append([comment(c["id"]), links, EXECUTABLE_SPEC, title, "implemented-test-case", "Yes", meta["scenario"], meta["module"], meta["priority"], comment(c.get("title")),
                              suit, typ, "Implemented", "Not Executed", data, ""])
        ex.append("});")
        files[EXECUTABLE_SPEC] = "\n".join(ex) + "\n"
        warnings.append(f"{len(runnable)} test case(s) are executable and will click and type in the application when run: use a test environment, never production")
    stub_cases = [(k, c) for k, c in enumerate(cases) if not (k in mapped and mapped[k]["ok"])]
    if stub_cases:                                                  # each supplied test case is carried over ONCE; grouped by the module the case states (F-09)
        module_file, used_slugs, by_file = {}, {"executable"}, {}
        for k, c in stub_cases:
            mod = case_metadata(c)["module"]
            if mod not in module_file:
                slug = re.sub(r"[^a-z0-9]+", "-", mod.lower()).strip("-") if mod else ""
                module_file[mod] = f"tests/test-cases-{unique(slug or 'module', used_slugs, ci=True)}.spec.ts" if mod else "tests/test-cases.spec.ts"
            by_file.setdefault(module_file[mod], []).append((k, c))
        for spec_file, group in by_file.items():
            mod = case_metadata(group[0][1])["module"]
            cs = ["import { test } from '@playwright/test';", "",
                  f"test.describe({js_str('Test cases carried over from the supplied test cases (NOT IMPLEMENTED)' + (f' - module {mod}' if mod else ''))}, () => {{"]
            case_titles = set()
            for k, c in group:
                meta = case_metadata(c)
                suit, typ, data = case_assessment(c)
                link_list = meta["links"]
                links = ", ".join(link_list) or "(no requirement or story ID stated on the test case)"
                steps = _comment_lines(casesteps.steps_text(c)) or ["(no steps supplied)"]
                title = unique_title((str(c["id"]) + " " + comment(c.get("title"))).strip(), case_titles)      # the full title: never cut (F-04)
                tags = ["@not-implemented"] + ([_tc_tag(c["id"])] if _tc_tag(c["id"]) else [])
                fixtures = {"API": "{ request }", "API-assisted UI": "{ page, request }", "Hybrid": "{ page, request }", "Integration": "{ page, request }"}.get(typ, "")
                cs += [f"  // Traces to: {links}"] + \
                      [f"  // {lbl}: {meta[f]}" for lbl, f in (("Scenario", "scenario"), ("Module", "module"), ("Priority", "priority"), ("Source", "source")) if meta[f]] + \
                      ([f"  // Automation type (from the test case): {typ}"] if typ != "Not stated" else []) + \
                      [f"  test.fixme({js_str(title)}, {{ tag: [{', '.join(js_str(t) for t in tags)}] }}, async ({fixtures}) => {{"]
                for head, key in (("Preconditions (from the test case):", "pre"), ("Test data (from the test case):", "data")):
                    body = _comment_lines(c.get(key))
                    if body:
                        cs += [f"    // {head}"] + [f"    //   {x}" for x in body]
                cs += ["    // Steps from the supplied test case, to be implemented against verified locators:"] + [f"    //   {x}" for x in steps]
                expected = _comment_lines(c.get("expected"))
                cs += (["    // Expected (from the test case):"] + [f"    //   {x}" for x in expected]) if expected else ["    // Expected (from the test case): (none supplied)"]
                why = ["waiting for UI elements: no application screen was supplied, so no locator exists yet"] if cases_only else \
                      [f"{p['kind']}" + (f" '{comment(p['text'])}'" if p["text"] else "") + f": {comment(p['reason'])}" for p in (mapped[k]["parts"] if k in mapped else []) if not p["mapped"]] or \
                      ["no verified UI element to map its steps to"]
                cs += (["    // Waiting for UI elements: no application screen was supplied, so no locator exists yet"] if cases_only else
                       [f"    // Not executable yet, {p['kind']}" + (f" '{comment(p['text'])}'" if p["text"] else "") + f": {comment(p['reason'])}" for p in (mapped[k]["parts"] if k in mapped else []) if not p["mapped"]])
                cs += ["  });", ""]
                rows_auto.append([comment(c["id"]), "; ".join(link_list), spec_file, title, "not-implemented", "No", meta["scenario"], meta["module"], meta["priority"], comment(c.get("title")),
                                  suit, typ, "Not Implemented", "Not Executed", data, comment("; ".join(why))])
            cs.append("});")
            files[spec_file] = "\n".join(cs) + "\n"
    for c, why in zip(kept_out, kept_reasons):                     # manual, blocked or unapproved test cases: a row with the reason, no test and no stub (F-05)
        meta = case_metadata(c)
        suit, typ, data = case_assessment(c)
        rows_auto.append([comment(c.get("id")), "; ".join(meta["links"]), "", comment(c.get("title")), NOT_AUTOMATED, "No", meta["scenario"], meta["module"], meta["priority"], comment(c.get("title")),
                          suit, typ, "Blocked" if suit == "Blocked" else "Not Implemented", "Not Executed", data, comment(why)])
    files.update(_scaffold(url, browsers=browsers, auth=auth))
    files.update(fw.auth_files(auth, auth_note))
    page_classes = sorted({l["page"] for l in locs})
    if page_classes:
        files["fixtures/index.ts"] = fw.fixtures_ts(page_classes, lambda c: ident(c, "pageObject"))
    files["test-data/test-cases.json"] = fw.test_data_file(cases, case_metadata, playwright_map.test_data)
    files[".env.example"] += "".join(f"{e}=\n" for e in env_names)
    if map_rows:
        files["traceability/test-case-mapping.csv"] = _csv(["TC ID", "Part", "Text", "Mapped", "Page object", "Element", "Locator", "Reason"], map_rows)
    today = datetime.date.today().isoformat()
    files["traceability/selector-verification.csv"] = _csv(["Page object", "Element", "Locator", "Verified", "Method", "Date"], [
        [l["page"], l["element"], l["locator"], "Yes" if l["verified"] else "No",
         ("observed selector from real browser evidence" + (" (converted to the public locator API)" if l["strategy"] == "observed-selector-public" else "")) if l["verified"]
         else ("not verified: label appears several times" if l["ambiguous"] else "not verified: built from role and name, not confirmed in a running app" + (f"; {l['note']}" if l.get("note") else "")), today] for l in locs]
        + [["(observed text)", t["text"], t["locator"], "Yes", "text seen in real browser evidence", today] for t in text_rows])
    files["traceability/automation-traceability.csv"] = _csv(AUTOMATION_COLUMNS, [r + [""] * (len(AUTOMATION_COLUMNS) - len(r)) for r in rows_auto])
    total, verified = len(locs), sum(1 for l in locs if l["verified"])
    unverified, ambiguous = total - verified, sum(1 for l in locs if l["ambiguous"])
    implemented = sum(1 for r in rows_auto if r[5] == "Yes")
    not_automated = sum(1 for r in rows_auto if r[4] == NOT_AUTOMATED)
    stubs = len(rows_auto) - implemented - not_automated
    implemented_cases = sum(1 for r in rows_auto if r[5] == "Yes" and r[0])      # an implemented test that carries a test case id; a TC-less ui-smoke row is not a test case
    ui_smoke = implemented - implemented_cases
    validation = validate_suite_files(files, [str(c["id"]) for c in cases])
    context = []
    if cases_only:
        context.append("no UI elements are available: only test cases were supplied. Add the application (URL) or its screens and generate a new suite")
    elif not screens:
        context.append("no UI evidence: no page object or selector was generated")
    elif verified == 0:
        context.append("no selector is verified against a running application")
    elif unverified:
        context.append(f"{unverified} of {total} selector(s) are not verified")
    if ambiguous:
        context.append(f"{ambiguous} locator(s) are ambiguous")
    data_states = [case_assessment(c)[2] for c in cases]
    dims = {"generated": "YES", "structurallyValid": "FAILED" if validation["problems"] else "CONTENT_CHECKED", "selectorsVerified": fw.selectors_state(total, verified, ambiguous),
            "dependenciesReady": "NOT_CHECKED", "authenticationReady": fw.auth_state_at_generation(auth), "testDataReady": fw.data_state([d for d in data_states if d != "NOT_STATED"]),
            "applicationReachable": "NOT_CHECKED" if url else "NO_URL", "execution": "NOT_EXECUTED"}
    blockers = (["evidence is mocked: nothing was observed in a real browser"] if mocked else []) + [f"suite check: {p}" for p in validation["problems"]]
    runnable = sum(1 for l in locs if l["verified"] and not l["ambiguous"]) + implemented_cases
    state, readiness, fw_reasons, ladder = fw.readiness(dims, implemented_cases, runnable, blockers)
    reasons = list(blockers) + context + [r for r in fw_reasons[len(blockers):] if r not in context and not r.startswith("selectors are")]
    if unverified:
        warnings.append(f"{unverified} of {total} locator(s) are UNVERIFIED; run the playwright-generation skill's selector verification before relying on them")
    summary = (f"{readiness} ({state}): {implemented_cases} implemented test case(s), {ui_smoke} ui-smoke visibility test(s) (not test cases), {stubs} not-implemented stub(s)"
               + (f", {not_automated} test case(s) not for automation (manual, blocked or not approved; listed with the reason)" if not_automated else ""))
    if not implemented_cases:
        warnings.append(f"{summary}: no supplied test case is automated, so the readiness describes the locators only")
    if stubs:
        warnings.append(f"{stubs} test(s) are not-implemented stubs (test.fixme): they are not automated and must not be counted as coverage")
    unmapped = [{"id": str(c["id"]), "reasons": [f"{p['kind']}" + (f" '{comment(p['text'])}'" if p["text"] else "") + f": {p['reason']}" for p in mapped[k]["parts"] if not p["mapped"]]} for k, c in stub_cases if k in mapped]
    if unmapped:
        warnings.append(f"{len(unmapped)} of {len(cases)} test case(s) could not be mapped completely to verified UI elements and stay placeholders; the reason per step is in traceability/test-case-mapping.csv")
    mode = "test-cases-only" if cases_only else ("test-cases-and-ui" if cases else "ui-only")
    suitability = {}
    for r in rows_auto:
        if r[0] and r[10]:
            suitability[r[10]] = suitability.get(r[10], 0) + 1
    sign_in = {"method": auth, "label": fw.AUTH_STRATEGIES.get(auth, "not chosen: ask the person which sign-in method they prefer"), "state": dims["authenticationReady"],
               "files": sorted(fw.auth_files(auth, auth_note)), "note": comment(auth_note) if auth == "custom" else ""}
    status = {"inputMode": mode, "readinessState": state, "readiness": dims, "readinessLadder": ladder, "executionReadiness": readiness, "readinessReasons": reasons, "executed": False,
              "baseUrl": _scaffold_origin(url), "browsers": browsers, "signIn": sign_in, "suitability": suitability,
              "locators": {"total": total, "verified": verified, "unverified": unverified, "ambiguous": ambiguous},
              "readinessSummary": summary,
              "tests": {"implemented": implemented, "implementedTestCases": implemented_cases, "uiSmoke": ui_smoke, "notImplemented": stubs, "testCasesCarriedOver": len(cases), "testCasesExcluded": len(excluded), "notAutomated": not_automated},
              "excludedRecords": excluded, "suiteCheck": {k: validation[k] for k in ("ok", "problems", "missingTestCases", "duplicatedTestCases")}}
    files["traceability/suite-status.json"] = json.dumps(status, indent=2) + "\n"
    return {"files": files, "locators": locs, "warnings": warnings, "inputMode": mode, "unmappedTestCases": unmapped, "executionReadiness": readiness, "readinessState": state, "readiness": dims, "signIn": sign_in, "readinessReasons": reasons, "verifiedCount": verified, "unverifiedCount": unverified,
            "ambiguousCount": ambiguous, "implementedTests": implemented, "notImplementedTests": stubs,
            "implementedTestCases": implemented_cases, "uiSmokeTests": ui_smoke, "readinessSummary": summary, "excludedRecords": excluded, "suiteCheck": validation}


def _scaffold_origin(url):
    p = urlsplit(url or "")
    return f"{p.scheme}://{p.netloc}" if p.scheme and p.netloc else ""
