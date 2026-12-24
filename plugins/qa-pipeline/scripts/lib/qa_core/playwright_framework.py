"""The fixed framework of a generated Playwright suite, the sign-in strategies, case suitability, case-sourced test data and the ONE readiness model.

Everything here is application-independent: nothing names a screen, a label, an account or a value of a particular application. Values that only the person can supply (test
accounts, login form labels, a saved session) are left for them to fill and are reported as pending; they are never invented or written into the suite.

Readiness (F-02): each dimension is reported separately and the overall state is computed by `readiness()`, used both when the suite is generated and when it is re-checked on disk
(`qa_core.py suite-readiness`). A suite is EXECUTION_READY only when every dimension is ready AND at least one test case is implemented; compiling or verified selectors alone never
make it ready. `executionReadiness` (READY / PARTIAL / NOT_READY) is kept for older readers and follows the overall state.
"""
import json
import re

# --- sign-in (decided by the person in the wizard; never assumed) ---------------------------------------------------------------------------------------------------------------------
AUTH_STRATEGIES = {
    "none": "No sign-in: the application is open to the test browser",
    "config-file": "Config file in the suite root (auth.config.json, filled by you for an approved test account; git-ignored and never zipped)",
    "live-session": "Session taken from a live sign-in (a saved browser session, or a header value copied from the signed-in session into .env)",
    "manual": "Manual sign-in at every run: the run opens a browser, you sign in, the automation continues",
    "custom": "Another way, described by you: the sign-in step is written for this suite and stays BLOCKED until it is implemented",
}
AUTH_QUESTION = "Which sign-in method do you prefer for this automation?"
AUTH_OPTIONS = [("config-file", "Config file in project root"), ("live-session", "Token from live session"), ("manual", "Manual login each run"), ("none", "No sign-in needed")]
CUSTOM_MARKER = "SIGN-IN NOT IMPLEMENTED"
SESSION_FILE = "auth/session.json"          # written by a setup project at run time; auth/ is git-ignored and never zipped
SETUP_FILES = {"config-file": "setup/config-login.setup.ts", "manual": "setup/manual-login.setup.ts", "custom": "setup/custom-sign-in.setup.ts"}
BROWSERS = ("chromium", "firefox", "webkit")
_DEVICE = {"chromium": "Desktop Chrome", "firefox": "Desktop Firefox", "webkit": "Desktop Safari"}


def auth_strategy(value):
    """The strategy key for a wizard answer (key or option label, any case). None when nothing was chosen; 'custom' for any other described way."""
    if value is None or not str(value).strip():
        return None
    v = str(value).strip().lower()
    for key, label in AUTH_OPTIONS:
        if v in (key, label.lower()):
            return key
    return v if v in AUTH_STRATEGIES else "custom"


def browsers_of(value):
    """The requested browsers (chromium, firefox, webkit) in a stable order; unknown names are refused, never guessed."""
    if not value:
        return ["chromium"]
    wanted = [b.strip().lower() for b in (value.split(",") if isinstance(value, str) else value) if str(b).strip()]
    bad = [b for b in wanted if b not in BROWSERS]
    if bad:
        raise ValueError(f"unknown browser(s): {', '.join(bad)} (use chromium, firefox, webkit)")
    return [b for b in BROWSERS if b in wanted] or ["chromium"]


# --- suitability, automation type, data readiness of a supplied test case (F-05) ----------------------------------------------------------------------------------------------------
_TYPES = (("api-assisted ui", "API-assisted UI"), ("api assisted ui", "API-assisted UI"), ("hybrid", "Hybrid"), ("integration", "Integration"), ("api", "API"), ("ui", "UI"),
          ("e2e", "UI"), ("end to end", "UI"), ("web", "UI"))


def automation_type(value):
    """The automation approach the source states (UI, API, API-assisted UI, Hybrid, Integration); 'Not stated' otherwise. Never derived from the steps."""
    v = re.sub(r"[\s_/-]+", " ", str(value or "")).strip().lower()
    if not v:
        return "Not stated"
    for key, label in _TYPES:
        if re.search(rf"\b{re.escape(key)}\b", v):
            return label
    return f"Other ({str(value).strip()})"


def suitability(auto_value):
    """Automation Candidate / Manual Only / Needs Evaluation / Blocked from the source's Automation Candidate column (None = not stated)."""
    if auto_value is None:
        return "Needs Evaluation"
    v = str(auto_value).strip().lower()
    if v in ("y", "yes", "true", "1", "automate", "automated", "automation", "candidate", "automation candidate"):
        return "Automation Candidate"
    if "block" in v:
        return "Blocked"
    if v in ("n", "no", "false", "0", "manual", "manual only") or v.startswith("manual"):
        return "Manual Only"
    return "Needs Evaluation"


_PLACEHOLDER = re.compile(r"<(?!env:)[^<>]{1,60}>|\[(?:missing|tbd|to be (?:provided|confirmed))[^\]]*\]|\bTBD\b|\bto be provided\b|\?\?", re.I)


def data_readiness(text):
    """(state, missing parts) of a case's own Test Data: READY when stated without a placeholder, DATA_REQUIRED when it holds one, NOT_STATED when the case states none."""
    t = str(text or "").strip()
    if not t:
        return "NOT_STATED", []
    gaps = [m.group(0) for m in _PLACEHOLDER.finditer(t)]
    return ("DATA_REQUIRED", gaps) if gaps else ("READY", [])


def test_data_file(cases, case_metadata, parse_values):
    """test-data/test-cases.json: per carried test case the data its source states, word for word, with the pairs that can be read from it. Nothing is added."""
    out = {}
    for c in cases:
        state, gaps = data_readiness(c.get("data"))
        meta = case_metadata(c)
        out[str(c["id"])] = {"source": meta["source"] or "the supplied test case", "data": str(c.get("data") or ""), "values": parse_values(c.get("data")) if state != "NOT_STATED" else {},
                             "readiness": state, "missing": gaps}
    return json.dumps(out, indent=2, ensure_ascii=False) + "\n"


# --- framework files (F-08 / F-09) ----------------------------------------------------------------------------------------------------------------------------------------------------
def _ts(value):
    from .playwright_gen import js_str
    return js_str(value)


def config_ts(origin, browsers, auth):
    """playwright.config.ts: .env loader, base URL, one project per browser, global setup, reporters, the chosen sign-in."""
    setup = SETUP_FILES.get(auth)
    head = ("import { defineConfig, devices } from '@playwright/test';\nimport * as fs from 'fs';\nimport * as path from 'path';\n\n"
            "// Reads .env without a dependency. A value that is already in the environment wins. .env is never committed or zipped.\n"
            "function loadEnv(file: string): void {\n  if (!fs.existsSync(file)) return;\n"
            "  for (const line of fs.readFileSync(file, 'utf8').split(/\\r?\\n/)) {\n"
            "    const m = line.match(/^\\s*([A-Za-z_][A-Za-z0-9_]*)\\s*=\\s*(.*?)\\s*$/);\n"
            "    if (m && process.env[m[1]] === undefined) process.env[m[1]] = m[2].replace(/^(['\"])(.*)\\1$/, '$2');\n  }\n}\n"
            "loadEnv(path.join(__dirname, '.env'));\n\n"
            f"// Sign-in: {AUTH_STRATEGIES.get(auth, 'not chosen yet: a saved session is used when the file exists')}.\n")
    signed = ""
    if auth in (None, "live-session"):
        head += ("// A signed-in browser session saved once by the person (see README). It holds cookies and storage, never a password, and is git-ignored.\n"
                 "const storageState = process.env.STORAGE_STATE || 'auth/storageState.json';\n")
        signed = "    ...(fs.existsSync(storageState) ? { storageState } : {}),\n"
        if auth == "live-session":
            head += ("// Or a header value copied from the signed-in session (for applications that do not keep the session in cookies or storage).\n"
                     "const authHeader = process.env.AUTH_HEADER_VALUE ? { [process.env.AUTH_HEADER_NAME || 'Authorization']: process.env.AUTH_HEADER_VALUE } : undefined;\n")
            signed += "    ...(authHeader ? { extraHTTPHeaders: authHeader } : {}),\n"
    head += f"\nconst browsers = (process.env.BROWSERS || {_ts(','.join(browsers))}).split(',').map((b) => b.trim()).filter(Boolean);\n"
    head += "const deviceOf: Record<string, string> = { chromium: 'Desktop Chrome', firefox: 'Desktop Firefox', webkit: 'Desktop Safari' };\n\n"
    projects = "  projects: [\n"
    if setup:
        headed = ", use: { headless: false }" if auth == "manual" else ""
        projects += f"    {{ name: 'sign-in', testDir: './setup', testMatch: {_ts(setup.split('/', 1)[1])}{headed} }},\n"
        projects += (f"    ...browsers.map((name) => ({{ name, use: {{ ...devices[deviceOf[name] ?? 'Desktop Chrome'], storageState: {_ts(SESSION_FILE)} }}, dependencies: ['sign-in'] }})),\n")
    else:
        projects += "    ...browsers.map((name) => ({ name, use: { ...devices[deviceOf[name] ?? 'Desktop Chrome'] } })),\n"
    projects += "  ],\n"
    return (head + "export default defineConfig({\n  testDir: './tests',\n  retries: 1,\n  globalSetup: './global-setup.ts',\n"
            "  reporter: [['list'], ['html', { open: 'never' }], ['junit', { outputFile: 'test-results/junit.xml' }], ['allure-playwright', { resultsDir: 'allure-results' }]],\n"
            "  use: {\n"
            f"    baseURL: process.env.BASE_URL || {_ts(origin)},\n"
            "    trace: 'on-first-retry', screenshot: 'only-on-failure', video: 'retain-on-failure',\n"
            + signed + "  },\n" + projects + "});\n")


def global_setup_ts(auth):
    return ("import * as fs from 'fs';\nimport * as os from 'os';\nimport * as path from 'path';\nimport type { FullConfig } from '@playwright/test';\n\n"
            "// Writes the Allure environment and failure categories before every run (Allure reads them from allure-results).\n"
            "export default async function globalSetup(config: FullConfig): Promise<void> {\n"
            "  const dir = path.join(__dirname, 'allure-results');\n  fs.mkdirSync(dir, { recursive: true });\n"
            "  const base = config.projects.find((p) => p.use?.baseURL)?.use?.baseURL ?? '';\n"
            "  const lines = [\n    `BaseURL=${base}`,\n    `Browsers=${config.projects.map((p) => p.name).filter((n) => n !== 'sign-in').join(', ')}`,\n"
            f"    `SignIn={auth or 'not chosen'}`,\n    `OS=${{os.platform()}} ${{os.release()}}`,\n    `Node=${{process.version}}`,\n    `RunDate=${{new Date().toISOString()}}`,\n  ];\n"
            "  fs.writeFileSync(path.join(dir, 'environment.properties'), lines.join('\\n') + '\\n');\n"
            "  fs.copyFileSync(path.join(__dirname, 'allure-config', 'categories.json'), path.join(dir, 'categories.json'));\n}\n")


CATEGORIES = [
    {"name": "Sign-in issues", "matchedStatuses": ["failed", "broken"], "messageRegex": "(?s).*(\\b401\\b|\\b403\\b|[Uu]nauthori[sz]ed|[Ff]orbidden|sign[ -]?in|log[ -]?in|session (expired|timed out)).*"},
    {"name": "Dependency issues", "matchedStatuses": ["broken", "failed"], "messageRegex": "(?s).*(Executable doesn't exist|browserType\\.launch|Cannot find module|ffmpeg|download new browsers).*"},
    {"name": "Environment issues", "matchedStatuses": ["broken", "failed"], "messageRegex": "(?s).*(ECONNREFUSED|ENOTFOUND|ECONNRESET|net::ERR_|\\b50[0-9]\\b).*"},
    {"name": "Locator issues (test defects)", "matchedStatuses": ["failed", "broken"], "messageRegex": "(?s).*(strict mode violation|waiting for (getBy|locator)|element\\(s\\) not found|not attached).*"},
    {"name": "Product defects (assertion failed: confirm against the requirement)", "matchedStatuses": ["failed"]},
    {"name": "Test defects", "matchedStatuses": ["broken"]},
]

ALLURE_TS = """import * as allure from 'allure-js-commons';

// Allure labels from the test case's own fields. A field the test case does not state is left out; nothing is derived.
export type CaseInfo = { id: string; module?: string; scenario?: string; links?: string[]; priority?: string; expected?: string };

const SEVERITY: Record<string, string> = {
  p0: 'blocker', p1: 'critical', p2: 'normal', p3: 'minor', p4: 'trivial',
  critical: 'critical', high: 'critical', medium: 'normal', low: 'minor',
};

export async function labelTestCase(c: CaseInfo): Promise<void> {
  await allure.tag(c.id);
  if (c.module) await allure.epic(c.module);
  if (c.scenario) await allure.story(c.scenario);
  for (const id of c.links ?? []) await allure.tag(id);
  const severity = c.priority ? SEVERITY[c.priority.trim().toLowerCase()] : undefined;
  if (severity) await allure.severity(severity);
  if (c.expected) await allure.description(`Expected (from the test case): ${c.expected}`);
}
"""

TEST_DATA_TS = """import * as fs from 'fs';
import * as path from 'path';

// The test data each test case states, kept word for word in test-data/test-cases.json. A case whose data still holds a placeholder is refused, never filled in.
export type CaseData = { source: string; data: string; values: Record<string, string>; readiness: string; missing: string[] };

const all = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'test-data', 'test-cases.json'), 'utf8')) as Record<string, CaseData>;

export function caseData(id: string): CaseData {
  const d = all[id];
  if (!d) throw new Error(`No test data is recorded for ${id}`);
  if (d.readiness === 'DATA_REQUIRED') throw new Error(`${id} needs test data first: ${d.missing.join(', ')}`);
  return d;
}

// A value kept outside the suite (an account, a token): read from the environment or .env, never written into a file of the suite.
export function requiredEnv(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`Set ${name} in the environment or in .env`);
  return v;
}
"""


def fixtures_ts(page_classes, ident):
    """fixtures/index.ts: `test` with every page object injected (one fixture per page), and `expect`."""
    imports = "".join(f"import {{ {c} }} from '../pages/{c}';\n" for c in page_classes)
    names = [(c, ident(c)) for c in page_classes]
    typ = "; ".join(f"{n}: {c}" for c, n in names)
    body = "".join(f"  {n}: async ({{ page }}, use) => {{\n    await use(new {c}(page));\n  }},\n" for c, n in names)
    return ("import { test as base } from '@playwright/test';\n" + imports + "\n"
            "// Page objects injected into every test: `test('...', async ({ " + (names[0][1] if names else "page") + " }) => { ... })`.\n"
            f"type Pages = {{ {typ} }};\n\nexport const test = base.extend<Pages>({{\n{body}}});\nexport {{ expect }} from '@playwright/test';\n")


CONFIG_SIGN_IN_TS = """import { test as setup, type Page } from '@playwright/test';
import * as crypto from 'crypto';
import * as fs from 'fs';

type Field = { label: string; value: string };
type Button = { role: string; name: string };
type Mfa = { codeLabel?: string; submit?: Button; totpSecret?: string; waitSeconds?: number };
type AuthConfig = { loginPath: string; fields: Field[]; submit: Button; signedIn: { urlContains?: string; role?: string; name?: string }; mfa?: Mfa };
type Role = Parameters<Page['getByRole']>[0];

const file = process.env.AUTH_CONFIG || 'auth.config.json';
const session = @SESSION@;

function valueOf(v: string): string {
  if (!v.startsWith('env:')) return v;
  const name = v.slice(4);
  const got = process.env[name];
  if (!got) throw new Error(`Set ${name} in the environment or in .env (it is named in ${file})`);
  return got;
}

// The 6-digit code of an authenticator app (RFC 6238, 30-second steps), from the account's base32 secret, built on Node's crypto: no extra package.
function totp(secret: string, now: number = Date.now()): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = '';
  for (const ch of secret.replace(/[\\s=-]/g, '').toUpperCase()) {
    const i = alphabet.indexOf(ch);
    if (i < 0) throw new Error('The MFA secret is not a base32 authenticator secret');
    bits += i.toString(2).padStart(5, '0');
  }
  const key = Buffer.alloc(Math.floor(bits.length / 8));
  for (let i = 0; i < key.length; i++) key[i] = parseInt(bits.slice(i * 8, i * 8 + 8), 2);
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(now / 30000)));
  const h = crypto.createHmac('sha1', key).update(counter).digest();
  const o = h[h.length - 1] & 0xf;
  return ((h.readUInt32BE(o) & 0x7fffffff) % 1000000).toString().padStart(6, '0');
}

setup('sign in with the test account of auth.config.json', async ({ page }) => {
  setup.skip(process.env.REUSE_SESSION === '1' && fs.existsSync(session), `REUSE_SESSION=1: the saved session ${session} is used`);
  if (!fs.existsSync(file)) throw new Error(`${file} is missing: copy auth.config.example.json to ${file} and fill it for an approved test account`);
  const cfg = JSON.parse(fs.readFileSync(file, 'utf8')) as AuthConfig;
  const empty = cfg.fields.filter((f) => !f.label).length + (cfg.submit.name ? 0 : 1);
  if (empty) throw new Error(`${file} is not filled: every field label and the sign-in button name are needed`);
  const mfa = cfg.mfa || {};
  const waitMs = Number(process.env.MFA_WAIT_SECONDS || mfa.waitSeconds || 30) * 1000;
  setup.setTimeout(waitMs + 60000);
  await page.goto(cfg.loginPath);
  for (const f of cfg.fields) await page.getByLabel(f.label, { exact: true }).fill(valueOf(f.value));
  await page.getByRole(cfg.submit.role as Role, { name: cfg.submit.name, exact: true }).click();
  const done = cfg.signedIn.urlContains;
  const marker = cfg.signedIn.role && cfg.signedIn.name ? page.getByRole(cfg.signedIn.role as Role, { name: cfg.signedIn.name }) : null;
  const codeBox = mfa.codeLabel ? page.getByLabel(mfa.codeLabel, { exact: true }) : null;
  const signedIn = async () => (!done || page.url().includes(done)) && (!marker || (await marker.isVisible()));
  let codeSent = false;
  const deadline = Date.now() + waitMs;
  // Signed in, OR asked for a code: an authenticator code is typed from mfa.totpSecret; a push, SMS or e-mail approval is waited for (headed runs) until the deadline.
  while (!(codeBox && !codeSent && (await codeBox.isVisible())) && !(await signedIn())) {
    if (Date.now() > deadline) throw new Error(`Not signed in after ${waitMs / 1000} s (now at ${page.url()}). If the account must approve a push, SMS or e-mail code, see README "Sign-in with MFA".`);
    await page.waitForTimeout(500);
  }
  if (codeBox && !(await signedIn()) && (await codeBox.isVisible())) {
    if (!mfa.totpSecret) throw new Error(`The sign-in asks for a verification code (MFA) but mfa.totpSecret is empty in ${file}: see README "Sign-in with MFA"`);
    await codeBox.fill(totp(valueOf(mfa.totpSecret)));
    if (mfa.submit && mfa.submit.name) await page.getByRole(mfa.submit.role as Role, { name: mfa.submit.name, exact: true }).click();
    else await codeBox.press('Enter');
    codeSent = true;
    while (!(await signedIn())) {
      if (Date.now() > deadline) throw new Error(`The verification code was entered but the sign-in did not finish within ${waitMs / 1000} s (now at ${page.url()}): check mfa.totpSecret and the clock of this machine`);
      await page.waitForTimeout(500);
    }
  }
  await page.context().storageState({ path: session });
});
"""


def auth_files(auth, custom_note=""):
    """The sign-in files of the chosen strategy. Labels, accounts and secrets are left for the person; nothing is invented."""
    if auth == "config-file":
        example = {"_help": "Copy to auth.config.json (git-ignored, never zipped) and fill it for an APPROVED TEST ACCOUNT. A value 'env:NAME' is read from the environment or .env, so a password can stay out of this file.",
                   "loginPath": "/", "fields": [{"label": "", "value": "env:TEST_USERNAME"}, {"label": "", "value": "env:TEST_PASSWORD"}],
                   "submit": {"role": "button", "name": ""}, "signedIn": {"urlContains": "", "role": "", "name": ""},
                   "mfa": {"_help": "Only when the test account is asked for a verification code: codeLabel is the label of the code box (leave it empty without MFA). totpSecret is the authenticator-app secret of the TEST account, as env:NAME. For push, SMS or e-mail codes see README, Sign-in with MFA.",
                           "codeLabel": "", "submit": {"role": "button", "name": ""}, "totpSecret": "env:TEST_TOTP_SECRET", "waitSeconds": 30}}
        setup = CONFIG_SIGN_IN_TS.replace("@SESSION@", _ts(SESSION_FILE))
        return {"auth.config.example.json": json.dumps(example, indent=2) + "\n", SETUP_FILES[auth]: setup}
    if auth == "manual":
        return {SETUP_FILES[auth]: ("import { test as setup } from '@playwright/test';\n\n"
                                    "// Opens the application in a visible browser and waits while YOU sign in; then the tests run in that session. Attended runs only.\n"
                                    "setup('sign in by hand, then the run continues', async ({ page }) => {\n  setup.setTimeout(10 * 60 * 1000);\n  await page.goto('/');\n"
                                    "  console.log('Sign in in the browser window, then press Resume in the Playwright Inspector.');\n  await page.pause();\n"
                                    f"  await page.context().storageState({{ path: {_ts(SESSION_FILE)} }});\n}});\n")}
    if auth == "custom":
        from .playwright_gen import comment
        return {SETUP_FILES[auth]: ("import { test as setup } from '@playwright/test';\n\n"
                                    f"// {CUSTOM_MARKER}: replace the body below with the sign-in that was described, then delete this line.\n"
                                    f"// Described as: {comment(custom_note) or '(no description was given)'}\n"
                                    "setup('custom sign-in', async ({ page }) => {\n"
                                    "  throw new Error('The custom sign-in of this suite is not implemented yet (setup/custom-sign-in.setup.ts): no signed-in session can be created');\n"
                                    f"  await page.context().storageState({{ path: {_ts(SESSION_FILE)} }});\n}});\n")}
    return {}


def readme(auth, browsers):
    """README.md of the suite: the user guide shipped in the zip (what is where, where to configure what, how to run it locally and in a pipeline, reports, sign-in with and
    without MFA, troubleshooting). Generic: it names only what the suite itself holds."""
    from .preflight import NODE_MIN_MAJOR
    how = {
        None: ("Sign-in: not chosen yet. If the application needs a sign-in: run `npx playwright codegen --save-storage=auth/storageState.json %BASE_URL%`, sign in in the browser that opens, "
               "close it. The config then reuses that session (override the path with `STORAGE_STATE`)."),
        "none": "Sign-in: none (the application is open to the test browser).",
        "config-file": ("Sign-in: config file. Copy `auth.config.example.json` to `auth.config.json`, fill the field labels, the button name and what shows you are signed in, for an APPROVED TEST "
                        "ACCOUNT; keep the password in `.env` (`env:TEST_PASSWORD`). The `sign-in` project signs in once per run."),
        "live-session": ("Sign-in: session from a live sign-in. Run `npx playwright codegen --save-storage=auth/storageState.json %BASE_URL%`, sign in in the browser that opens, close it "
                         "(override the path with `STORAGE_STATE`). If the application keeps its session elsewhere, copy the header value of a signed-in request into `.env` as "
                         "`AUTH_HEADER_VALUE` (and `AUTH_HEADER_NAME` if it is not `Authorization`). Sessions expire: record a new one when tests start at the sign-in page."),
        "manual": "Sign-in: by hand at every run. The run opens a browser; sign in, press Resume in the Playwright Inspector, and the tests continue. Unattended (CI) runs are not possible.",
        "custom": f"Sign-in: a custom way. `setup/custom-sign-in.setup.ts` must be implemented first (it says `{CUSTOM_MARKER}` until then); the suite is BLOCKED until it is.",
    }[auth]
    b = " ".join(browsers)
    mfa = ("" if auth != "config-file" else
           "### Sign-in with MFA\n\n"
           "| The test account ... | What to do | Runs unattended (CI)? |\n|---|---|---|\n"
           "| has no MFA | leave `mfa.codeLabel` empty | Yes |\n"
           "| uses an authenticator app (6-digit code) | fill `mfa.codeLabel` (the label of the code box) and `mfa.submit.name` (its button; empty = press Enter); "
           "set `TEST_TOTP_SECRET` to the account's authenticator secret (base32, shown as the text behind the QR code when the app is set up). The sign-in types the current code itself | Yes |\n"
           "| must approve a push, SMS or e-mail code | run once attended: `set MFA_WAIT_SECONDS=120` and `run-tests.bat --headed --project=sign-in`, approve on the phone; "
           "the session is saved in `auth/`. Later runs reuse it with `set REUSE_SESSION=1` until it expires | Only while the saved session is valid |\n\n"
           "For pipelines the most reliable option is a test account the identity team exempts from MFA, or one enrolled with an authenticator app. "
           "Never use a personal account, and never put a code or a secret in a file of this suite.\n\n")
    cfg_rows = ("| `auth.config.json` | Sign-in: login path, field labels, button name, what shows you are signed in, optional `mfa` block | Copy of `auth.config.example.json`; git-ignored, never zipped |\n"
                "| `TEST_USERNAME`, `TEST_PASSWORD`, `TEST_TOTP_SECRET` | The test account (named as `env:...` in `auth.config.json`) | `.env` locally; secret pipeline variables in CI |\n"
                "| `AUTH_CONFIG` | Another sign-in file, e.g. `auth.config.ci.json` (labels only, every value `env:...`) | Environment |\n"
                "| `REUSE_SESSION=1`, `MFA_WAIT_SECONDS` | Reuse the saved session; how long the sign-in waits for an MFA approval | Environment |\n"
                if auth == "config-file" else
                "| `STORAGE_STATE`, `AUTH_HEADER_NAME`, `AUTH_HEADER_VALUE` | A saved session, or a header of a signed-in request | `.env` locally; secret pipeline variables in CI |\n"
                if auth == "live-session" else "")
    return ("# Generated Playwright suite: user guide\n\n"
            "Status: see `traceability/suite-status.json` (`readinessState` and `readiness`). This suite has NOT been executed; no result exists until you run it.\n\n"
            "## 1. Quick start\n\n"
            f"1. Install Node.js LTS ({NODE_MIN_MAJOR} or later; and a JDK 17 if you want the Allure HTML report). `run-tests.bat` installs nothing outside this folder and tells you what is missing.\n"
            f"2. Run `run-tests.bat` (Windows) or `npm install && npx playwright install {b} && npx tsc --noEmit && npx playwright test`.\n"
            "3. `BASE_URL` (environment variable or `.env`, copy `.env.example`) selects the environment; every test opens a path relative to it. `BROWSERS` overrides the browser list.\n"
            f"4. {how} Passwords are never stored in this suite; `auth/`, `.env` and `auth.config.json` are git-ignored and never zipped.\n\n"
            "## 2. Where to configure what\n\n"
            "| Setting | What it controls | Where |\n|---|---|---|\n"
            "| `BASE_URL` | The environment under test (DEV, QA, UAT ...) | `.env` (copy `.env.example`) or an environment / pipeline variable |\n"
            f"| `BROWSERS` | Browsers to run, comma separated (default `{','.join(browsers)}`) | `.env` or environment |\n"
            + cfg_rows +
            "| `REPORT_ROOT`, `OPEN_REPORT=1` | Where Allure reports are kept; open the report after the run | Environment (`run-tests.bat`) |\n"
            "| `test-data/test-cases.json` | The data each test case states (a case marked DATA_REQUIRED stops with a message) | File in this suite |\n"
            "| `pages/` | Locators of each screen (page objects) | Code; update when the application changes |\n\n"
            "## 3. Sign-in\n\n"
            f"{how}\n\n" + mfa +
            "## 4. Running\n\n"
            "| Command | Does |\n|---|---|\n"
            "| `run-tests.bat` | Checks Node.js, installs the pinned packages and browsers, type-checks the suite, runs every test, builds the Allure report |\n"
            "| `run-tests.bat --headed` | The same with visible browsers |\n"
            "| `run-tests.bat --grep @smoke` / `--grep @TC-001` | Only the tests with that tag (every test is tagged with its test case id) |\n"
            "| `npm run typecheck` | The compile check alone (`tsc --noEmit`) |\n"
            "| `npx playwright test --list` | Lists the tests without opening a browser |\n\n"
            "## 5. Reports\n\n"
            "- **Allure** (`allure-results`, HTML in `REPORT_ROOT\\<timestamp>` and `REPORT_ROOT\\latest`, history and trends carried across runs): epic, feature, story and severity come from the test case.\n"
            "- **Playwright HTML** in `playwright-report` (`npx playwright show-report`).\n"
            "- **JUnit XML** in `test-results/junit.xml`: the format the Azure DevOps and GitLab test tabs read.\n"
            "- Screenshots and video are kept for failed tests, a trace on the first retry.\n\n"
            "## 6. Running in a pipeline (Azure DevOps or GitLab)\n\n"
            "No pipeline file is shipped: add these steps to your own pipeline.\n\n"
            f"1. Use Node.js {NODE_MIN_MAJOR} or later.\n"
            "2. `npm ci` (with a package-lock.json) or `npm install`, then `npx playwright install --with-deps <browsers>`.\n"
            "3. `npx tsc --noEmit` (stop if the suite does not compile), then `npx playwright test`.\n"
            "4. Give `BASE_URL` and the account values as **secret pipeline variables**, never in the repository.\n"
            "5. Publish `test-results/junit.xml` as the test result, and `allure-results` / `playwright-report` as build artifacts.\n\n"
            "**Notification on failure**: the pipeline's own e-mail. Azure DevOps mails the person who queued a failed run (more people: Project settings > Notifications, "
            "\"A build fails\"); GitLab mails the pipeline's author (each user: Preferences > Notifications, \"Failed pipeline\"). The suite sends no messages itself.\n\n"
            "## 7. What is automated and what is not\n\n"
            "Tests marked `test.fixme` and tagged `@not-implemented` are test cases (or controls with an ambiguous locator) carried over as stubs: they are NOT automated and never count as coverage.\n"
            "Locators marked UNVERIFIED were not confirmed in a running app (`traceability/selector-verification.csv`). "
            "`traceability/compile-check.json` records whether the suite compiled when it was packaged.\n\n"
            "## 8. Troubleshooting\n\n"
            "| Message | Fix |\n|---|---|\n"
            f"| Node.js ... is too old | Install Node.js LTS {NODE_MIN_MAJOR} or later |\n"
            "| The suite does not compile | Fix the TypeScript errors listed; usually a page object or a spec edited by hand |\n"
            "| Tests start at the sign-in page | The saved session expired: run the sign-in again |\n"
            + ("| asks for a verification code (MFA) | See \"Sign-in with MFA\" |\n" if auth == "config-file" else "") +
            "| No Allure HTML report | Install a JDK 17; the results are still in `allure-results` |\n\n"
            "Layout: `pages/` page objects (verified locators), `fixtures/` the page objects injected into tests, `utils/allure.ts` Allure labels from the test case, "
            "`utils/test-data.ts` + `test-data/test-cases.json` the data each test case states, `setup/` the sign-in, `global-setup.ts` the Allure environment and categories, "
            "`tests/` the specs (test cases grouped by module).\n"
            "Open the Allure report after a run with `set OPEN_REPORT=1` before `run-tests.bat`.\n")


# --- readiness (F-02) ------------------------------------------------------------------------------------------------------------------------------------------------------------------
LADDER = ("GENERATED", "STRUCTURALLY_VALID", "SELECTORS_VERIFIED", "DEPENDENCIES_READY", "AUTHENTICATION_READY", "TEST_DATA_READY", "EXECUTION_READY")
AUTH_OK = ("READY", "MANUAL_EACH_RUN")


def selectors_state(total, verified, ambiguous):
    if not total:
        return "NONE"
    if verified == total and not ambiguous:
        return "VERIFIED"
    return "PARTIAL" if verified else "UNVERIFIED"


def auth_state_at_generation(auth):
    return {None: "NOT_CHOSEN", "none": "READY", "manual": "MANUAL_EACH_RUN", "custom": "BLOCKED"}.get(auth, "PENDING_USER_ACTION")


def data_state(case_states):
    if not case_states:
        return "NOT_APPLICABLE"
    return "DATA_REQUIRED" if "DATA_REQUIRED" in case_states else "READY"


def readiness(dims, implemented_cases, runnable_tests, blockers=()):
    """(state, executionReadiness, reasons, ladder). `dims`: structurallyValid, selectorsVerified, dependenciesReady, authenticationReady, testDataReady, applicationReachable.
    BLOCKED: something stops every run (`blockers`, a failed structure check, a blocked sign-in, missing dependencies, an unreachable application). EXECUTION_READY: every dimension is ready
    and at least one test case is implemented. PARTIALLY_READY: not blocked and something can run. GENERATED: nothing beyond the files."""
    reasons = list(blockers)
    sv, sel, dep, auth, data, app = (dims.get(k) for k in ("structurallyValid", "selectorsVerified", "dependenciesReady", "authenticationReady", "testDataReady", "applicationReachable"))
    if sv == "FAILED":
        reasons.append("the structure check failed (see suiteCheck / typecheck)")
    if auth == "BLOCKED":
        reasons.append("the sign-in is not implemented (setup/custom-sign-in.setup.ts)")
    if dep == "BLOCKED":
        reasons.append("dependencies are missing (run the preflight: qa_core.py preflight playwright)")
    if app == "UNREACHABLE":
        reasons.append("the application did not answer at the base URL")
    blocked = bool(reasons)
    notes = []
    if not implemented_cases:
        notes.append("0 test cases are implemented: the suite cannot be execution ready")
    if sv in (None, "CONTENT_CHECKED", "NOT_CHECKED"):
        notes.append("not type-checked yet (qa_core.py suite-readiness <suite> --check-tools)")
    if sel in ("PARTIAL", "UNVERIFIED"):
        notes.append(f"selectors are {sel.lower()}")
    if dep in (None, "NOT_CHECKED"):
        notes.append("dependencies not checked yet (qa_core.py suite-readiness <suite> --check-tools)")
    if auth == "NOT_CHOSEN":
        notes.append("the sign-in method was not chosen")
    elif auth == "PENDING_USER_ACTION":
        notes.append("the sign-in still needs your action (see README step 4)")
    if data == "DATA_REQUIRED":
        notes.append("some test cases still need test data (test-data/test-cases.json)")
    if app in (None, "NOT_CHECKED"):
        notes.append("the application was not contacted yet")
    elif app == "NO_URL":
        notes.append("no application URL was provided")
    ok = {"structurallyValid": sv == "PASSED", "selectorsVerified": sel == "VERIFIED", "dependenciesReady": dep == "READY", "authenticationReady": auth in AUTH_OK,
          "testDataReady": data in ("READY", "NOT_APPLICABLE")}
    ladder = ["GENERATED"]
    for rung, key in zip(LADDER[1:6], ("structurallyValid", "selectorsVerified", "dependenciesReady", "authenticationReady", "testDataReady")):
        if not ok[key]:
            break
        ladder.append(rung)
    if blocked:
        state = "BLOCKED"
    elif all(ok.values()) and app == "REACHABLE" and implemented_cases:
        state = "EXECUTION_READY"
        ladder.append("EXECUTION_READY")
    elif runnable_tests:
        state = "PARTIALLY_READY"
    else:
        state = "GENERATED"
    legacy = {"EXECUTION_READY": "READY", "PARTIALLY_READY": "PARTIAL"}.get(state, "NOT_READY")
    return state, legacy, reasons + notes, ladder


def execution_state(parsed):
    """EXECUTION_PASSED / EXECUTION_FAILED / NOT_EXECUTED from parse_junit's result. Skipped and not-implemented tests are never counted as passed; a run where nothing ran is NOT_EXECUTED."""
    if not parsed:
        return "NOT_EXECUTED", {}
    t = parsed.get("totals") or {}
    counts = {k: t.get(k, 0) for k in ("tests", "executed", "passed", "failed", "errors", "flaky", "skipped", "notImplemented")}
    if parsed.get("outcome") in ("failures",) or t.get("failed") or t.get("errors"):
        return "EXECUTION_FAILED", counts
    if parsed.get("outcome") in ("all-passed", "flaky") and t.get("executed"):
        return "EXECUTION_PASSED", counts
    return "NOT_EXECUTED", counts


# --- re-checking a suite on disk (qa_core.py suite-readiness) ------------------------------------------------------------------------------------------------------------------------
def _env_file(folder):
    out = {}
    try:
        with open(f"{folder}/.env", encoding="utf-8") as h:
            for line in h:
                m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
                if m and m.group(2):
                    out[m.group(1)] = m.group(2)
    except OSError:
        pass
    return out


def auth_state_on_disk(folder, method, environ=None):
    """(state, what is missing) of the chosen sign-in in a suite folder. Names of missing settings only: a value is never read into the result."""
    import os
    env = dict(_env_file(folder))
    env.update({k: v for k, v in (environ if environ is not None else os.environ).items() if v})
    if method is None:
        return "NOT_CHOSEN", ["the sign-in method was not chosen"]
    if method == "none":
        return "READY", []
    if method == "manual":
        return "MANUAL_EACH_RUN", []
    if method == "custom":
        try:
            with open(os.path.join(folder, SETUP_FILES["custom"]), encoding="utf-8") as h:
                pending = CUSTOM_MARKER in h.read()
        except OSError:
            return "BLOCKED", [f"{SETUP_FILES['custom']} is missing"]
        return ("BLOCKED", [f"{SETUP_FILES['custom']} still says {CUSTOM_MARKER}"]) if pending else ("READY", [])
    if method == "live-session":
        state_file = os.path.join(folder, env.get("STORAGE_STATE") or "auth/storageState.json")
        if os.path.isfile(state_file) or env.get("AUTH_HEADER_VALUE"):
            return "READY", []
        return "PENDING_USER_ACTION", ["no saved session (auth/storageState.json or STORAGE_STATE) and no AUTH_HEADER_VALUE"]
    if method == "config-file":
        path = os.path.join(folder, env.get("AUTH_CONFIG") or "auth.config.json")
        try:
            with open(path, encoding="utf-8") as h:
                cfg = json.load(h)
        except OSError:
            return "PENDING_USER_ACTION", ["auth.config.json is missing (copy auth.config.example.json and fill it)"]
        except ValueError as err:
            return "PENDING_USER_ACTION", [f"auth.config.json is not valid JSON ({err})"]
        missing = []
        fields = cfg.get("fields") if isinstance(cfg, dict) else None
        if not fields or any(not isinstance(f, dict) or not str(f.get("label") or "").strip() for f in fields):
            missing.append("a field label in auth.config.json is empty")
        if not str(((cfg.get("submit") or {}) if isinstance(cfg, dict) else {}).get("name") or "").strip():
            missing.append("the sign-in button name in auth.config.json is empty")
        for f in fields or []:
            v = str((f or {}).get("value") or "") if isinstance(f, dict) else ""
            if v.startswith("env:") and not env.get(v[4:]):
                missing.append(f"{v[4:]} is not set (environment or .env)")
            elif not v:
                missing.append(f"the value of field '{(f or {}).get('label') or '?'}' is empty")
        mfa = cfg.get("mfa") if isinstance(cfg, dict) and isinstance(cfg.get("mfa"), dict) else {}
        if str(mfa.get("codeLabel") or "").strip():                    # MFA is configured: the code needs its secret, and the sign-in needs to know when it worked
            sec = str(mfa.get("totpSecret") or "")
            if sec.startswith("env:") and not env.get(sec[4:]):
                missing.append(f"{sec[4:]} is not set (environment or .env): the MFA code cannot be generated")
            si = cfg.get("signedIn") if isinstance(cfg.get("signedIn"), dict) else {}
            if not (str(si.get("urlContains") or "").strip() or (si.get("role") and si.get("name"))):
                missing.append("signedIn in auth.config.json is empty: with MFA the sign-in needs it to tell that it worked")
        return ("READY", []) if not missing else ("PENDING_USER_ACTION", missing)
    return "NOT_CHOSEN", [f"unknown sign-in method '{method}'"]


def suite_readiness(folder, check_tools=False, parsed=None, environ=None, preflight=None, validate_folder=None):
    """Recompute the readiness of a suite on disk from its suite-status.json and what is there now. Without check_tools nothing outside the folder is run or contacted;
    with it: tsc and `playwright test --list` (structure), the preflight (dependencies: node, npm, the browser revisions, FFmpeg) and one request to the base URL."""
    import os
    path = os.path.join(folder, "traceability", "suite-status.json")
    with open(path, encoding="utf-8") as h:
        status = json.load(h)
    dims = dict(status.get("readiness") or {})
    method = (status.get("signIn") or {}).get("method")
    browsers = status.get("browsers") or ["chromium"]
    notes = []
    content = validate_folder(folder) if validate_folder else {"ok": True, "problems": []}
    dims["structurallyValid"] = "FAILED" if not content["ok"] else "CONTENT_CHECKED"
    env = dict(_env_file(folder))
    env.update({k: v for k, v in (environ if environ is not None else os.environ).items() if v})
    base = env.get("BASE_URL") or status.get("baseUrl") or ""
    if check_tools and preflight is not None:
        v = preflight.validate_suite(folder)
        dims["structurallyValid"] = "PASSED" if v.get("ok") else "FAILED"
        if not v.get("ok"):
            notes.append(f"structure: {v.get('error') or 'type check or test listing failed'}")
        pf = preflight.playwright(folder, browsers, True, base or None)
        dims["dependenciesReady"] = "READY" if not [k for k in pf["executionMissing"] if k != "app"] else "BLOCKED"
        for k in pf["executionMissing"]:
            if k != "app":
                notes.append(f"dependency {k}: {pf['checks'][k].get('detail') or 'missing'}")
        dims["applicationReachable"] = ("REACHABLE" if pf["checks"]["app"]["ok"] else "UNREACHABLE") if "app" in pf["checks"] else "NO_URL"
        if "app" in pf["checks"] and not pf["checks"]["app"]["ok"]:
            notes.append(pf["checks"]["app"]["detail"])
    elif not base:
        dims["applicationReachable"] = "NO_URL"
    auth, missing = auth_state_on_disk(folder, method, environ)
    dims["authenticationReady"] = auth
    notes += [f"sign-in: {m}" for m in missing]
    try:
        with open(os.path.join(folder, "test-data", "test-cases.json"), encoding="utf-8") as h:
            data = json.load(h)
        dims["testDataReady"] = data_state([d.get("readiness") for d in data.values() if d.get("readiness") != "NOT_STATED"])
    except (OSError, ValueError):
        pass
    execution, counts = execution_state(parsed)
    dims["execution"] = execution
    tests = status.get("tests") or {}
    implemented_cases = int(tests.get("implementedTestCases") or 0)
    runnable = implemented_cases + int(tests.get("uiSmoke") or 0) if dims.get("selectorsVerified") in ("VERIFIED", "PARTIAL") or implemented_cases else 0
    blockers = [f"suite check: {p}" for p in content["problems"]]
    state, legacy, reasons, ladder = readiness(dims, implemented_cases, runnable, blockers)
    if execution in ("EXECUTION_PASSED", "EXECUTION_FAILED") and state != "BLOCKED":
        state = execution
    return {"suite": folder, "readinessState": state, "executionReadiness": legacy, "readiness": dims, "readinessLadder": ladder, "readinessReasons": reasons + notes,
            "signIn": {**(status.get("signIn") or {}), "state": auth}, "execution": {"state": execution, "counts": counts}, "toolsChecked": bool(check_tools), "status": status}


# --- packaging (qa_core.py package-suite) ----------------------------------------------------------------------------------------------------------------------------------------------
PACKAGE_EXCLUDED_DIRS = ("node_modules", "allure-results", "allure-report", "test-results", "playwright-report", "auth", ".auth")
PACKAGE_EXCLUDED_FILES = (".env", "auth.config.json")


def _excluded(rel):
    parts = rel.split("/")
    name = parts[-1]
    if any(p in PACKAGE_EXCLUDED_DIRS or p.startswith("allure-results_previous_") for p in parts[:-1]):
        return True
    return name in PACKAGE_EXCLUDED_FILES or (name.lower().startswith("storagestate") and name.lower().endswith(".json"))


COMPILE_CHECK_FILE = "traceability/compile-check.json"      # written into the zip by package_suite: did the suite compile when it was packaged


def compile_check(folder, validate):
    """The compile gate of packaging: `validate` (preflight.validate_suite) type-checks the suite and lists its tests WITHOUT opening a browser or contacting the application.
    PASSED, or NOT_CHECKED with the reason when Node.js or the shared tools are missing (never reported as passed). A suite that does not compile raises ValueError."""
    if validate is None:
        return {"status": "NOT_CHECKED", "reason": "no compile check was run"}
    v = validate(folder)
    if "tsc" not in v:
        return {"status": "NOT_CHECKED", "reason": v.get("error") or "the compile tools are not available"}
    listed = str(v.get("list") or "")
    if v.get("tsc") != "passed" or not listed.startswith("Total:"):
        problem = v.get("tsc") if v.get("tsc") != "passed" else listed
        raise ValueError(f"the suite does not compile (tsc --noEmit / playwright test --list): {str(problem)[:800]}: nothing was written")
    content = v.get("content") or {}
    return {"status": "PASSED", "typeCheck": "passed", "testList": listed, **({"contentProblems": content.get("problems")} if content.get("problems") else {})}


def package_suite(folder, out_dir, stamp, validate=None):
    """Zip a suite for hand-over without what must never travel: installed packages, run results, signed-in sessions, .env and auth.config.json. The zip gets a new name
    (`<suite>_suite_<stamp>.zip`); an existing file is never overwritten. With `validate` the suite must compile first (compile_check) and the result travels in the zip
    as traceability/compile-check.json. Returns {zip, files, excluded, compileCheck}."""
    import os
    import zipfile
    folder = os.path.abspath(folder)
    if not os.path.isfile(os.path.join(folder, "traceability", "suite-status.json")):
        raise ValueError(f"{folder} is not a generated suite (traceability/suite-status.json is missing)")
    name = f"{os.path.basename(folder.rstrip(os.sep)) or 'playwright'}_suite_{stamp}.zip"
    target = os.path.join(out_dir, name)
    if os.path.exists(target):
        raise FileExistsError(f"{target} already exists: nothing was written")
    keep, skipped = [], []
    for root, dirs, names in os.walk(folder):
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, folder).replace(os.sep, "/")
            (skipped if _excluded(rel) else keep).append((rel, full))
    if os.path.abspath(out_dir).startswith(folder + os.sep) or os.path.abspath(out_dir) == folder:
        keep = [(r, f) for r, f in keep if not r.endswith(".zip")]
    os.makedirs(out_dir, exist_ok=True)
    tmp = target + ".part"
    import datetime as _dt
    check = {**compile_check(folder, validate), "checkedAt": _dt.datetime.now().isoformat(timespec="seconds")}
    keep = [(r, f) for r, f in keep if r != COMPILE_CHECK_FILE]
    with zipfile.ZipFile(tmp, "x", zipfile.ZIP_DEFLATED) as z:
        for rel, full in sorted(keep):
            z.write(full, rel)
        z.writestr(COMPILE_CHECK_FILE, json.dumps(check, indent=2) + "\n")
    with zipfile.ZipFile(tmp) as z:
        bad = z.testzip()
    if bad:
        os.remove(tmp)
        raise OSError(f"the zip failed its own check at {bad}: nothing was written")
    os.replace(tmp, target)
    top = sorted({r.split("/")[0] + ("/" if "/" in r else "") for r, _ in skipped})
    return {"zip": target, "files": len(keep) + 1, "excluded": len(skipped), "excludedTop": top, "compileCheck": check}
