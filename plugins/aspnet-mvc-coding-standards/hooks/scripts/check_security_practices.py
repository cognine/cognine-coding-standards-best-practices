#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace.

Enforces Cognine ASP.NET Core MVC Coding Standards (Security Practices) on writes to
.cs, .cshtml, .razor, appsettings*.json, *.config, pipeline/compose YAML and Dockerfiles:

  Secrets            — hardcoded passwords/keys/tokens, connection strings with Password=/Pwd=/
                       AccountKey=/SharedAccessKey=, live-key-shaped secrets.
  SQL injection      — SQL built by concatenation or $"..." interpolation; FromSqlRaw /
                       ExecuteSqlRaw given an interpolated string (use FromSqlInterpolated).
  CSRF               — asp-antiforgery="false"; [IgnoreAntiforgeryToken] outside an
                       [ApiController]; Html.BeginForm without @Html.AntiForgeryToken();
                       [HttpPost/Put/Patch/Delete] MVC actions without [ValidateAntiForgeryToken].
  Cookies            — Cookie.HttpOnly = false; CookieSecurePolicy other than Always.
  Hardening          — RequireHttpsMetadata = false outside a Development check; antiforgery
                       disabled globally (IgnoreAntiforgeryTokenAttribute filter); CSP with
                       'unsafe-inline'/'unsafe-eval' without a `csp-exception: WORK-123` comment;
                       KnownNetworks/KnownIPNetworks/KnownProxies.Clear() (trusting all proxies).
  Error leakage      — exception StackTrace/ToString()/Message returned to clients from controllers,
                       middleware or ProblemDetails.
  Secrets (infra)    — secret-named keys with literal values in *.yml/*.yaml and Dockerfile ENV/ARG.

Heuristic and local — complements, not replaces, SonarLint / SAST in CI.
Exit 0 -> allow. Exit 2 -> block with matched lines.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, run  # noqa: E402

CODE_EXT = (".cs", ".cshtml", ".razor")

SAFE_MARKERS = (
    "keyvault", "defaultazurecredential", "getconnectionstring", "configuration[",
    "config[", "environment.getenvironmentvariable", "ioptions", "user-secrets", "usersecrets",
    "fromsqlinterpolated", "executesqlinterpolated", "integrated security", "trusted_connection",
    "managed identity",
)
PLACEHOLDER_RE = re.compile(r"^(\.{3}|<[^>]*>|\{[^}]*\}|\$\{|#\{|__\w+__|\*+|x+|changeme|your[-_ ]?\w*|)$", re.I)

# identifier must END with the keyword: _apiKey, ClientSecret, AccessToken — not TokenType
SECRET_ASSIGN_RE = re.compile(
    r'(?i)\b\w*?(api[_-]?key|client[_-]?secret|secret|token|password|pwd|access[_-]?key|signing[_-]?key)'
    r'\s*=\s*"([^"$]{4,})"')
JSON_SECRET_RE = re.compile(
    r'(?i)"(\w*?(?:apikey|api_key|clientsecret|secret|password|pwd|token|signingkey|accesskey))"\s*:\s*"([^"]+)"')
# credential INSIDE a string literal (connection strings) — not `user.Password = vm.Password`
STRING_LITERAL_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')
CONN_SECRET_RE = re.compile(r'(?i)\b(password|pwd|accountkey|sharedaccesskey)\s*=\s*([^;\s]+)')
LIVE_KEY_RES = [
    re.compile(r"\bsk-live-[A-Za-z0-9]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}"),
]

SQL_KW = r"(SELECT|INSERT|UPDATE|DELETE|DROP|EXEC|MERGE)\b"
SQL_INTERP_RE = re.compile(r'\$@?"\s*' + SQL_KW + r'[^"]*\{', re.I)
SQL_CONCAT_RE = re.compile(r'"[^"]*\b' + SQL_KW + r'[^"]*"\s*\+', re.I)
RAW_SQL_INTERP_RE = re.compile(r"\.(FromSqlRaw|ExecuteSqlRaw|ExecuteSqlRawAsync|SqlQueryRaw)\s*\(\s*\$", re.I)

ANTIFORGERY_OFF_RE = re.compile(r'asp-antiforgery\s*=\s*"false"', re.I)
IGNORE_AF_RE = re.compile(r"\[\s*IgnoreAntiforgeryToken\b")
BEGINFORM_RE = re.compile(r"Html\.BeginForm\s*\(")
MUTATING_ATTR_RE = re.compile(r"\[\s*(?:[^\]]*,\s*)?Http(Post|Put|Patch|Delete)\b")
COOKIE_HTTPONLY_OFF_RE = re.compile(r"Cookie\.HttpOnly\s*=\s*false", re.I)
COOKIE_SECURE_WEAK_RE = re.compile(r"CookieSecurePolicy\.(None|SameAsRequest)\b")
HTTPS_METADATA_OFF_RE = re.compile(r"RequireHttpsMetadata\s*=\s*false\b")
GLOBAL_AF_OFF_RE = re.compile(r"Filters\.Add\s*(<\s*IgnoreAntiforgeryToken(Attribute)?\s*>|\(\s*new\s+IgnoreAntiforgeryToken(Attribute)?\b)")
CSP_UNSAFE_RE = re.compile(r"'unsafe-(inline|eval)'")
FORWARDED_CLEAR_RE = re.compile(r"\.(KnownNetworks|KnownIPNetworks|KnownProxies)\.Clear\s*\(")
TICKET_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
LEAK_DETAIL_RE = re.compile(r"\bDetail\s*=\s*(\w+)\.(StackTrace\b|ToString\s*\(\)|Message\s*[,}\n])")
LEAK_RESULT_RE = re.compile(r"\b(Ok|BadRequest|Content|Json|Problem|StatusCode|NotFound|Conflict|UnprocessableEntity|ObjectResult)\s*\([^;]*\b(ex|exception|e|err|error)\.(Message|StackTrace|ToString\s*\(\))")
LEAK_WRITE_RE = re.compile(r"\.Write(As(Json)?)?Async\s*\([^;]*\b(ex|exception|e|err)\.(StackTrace|ToString\s*\(\))")
YAML_SECRET_RE = re.compile(
    r'^\s*-?\s*["\']?([\w.\-]*?(password|passwd|pwd|secret|apikey|api_key|api-key|token|connectionstring|accountkey|clientsecret))["\']?\s*[:=]\s*["\']?([^"\'\s#]+)', re.I)
DOCKER_SECRET_RE = re.compile(
    r"^\s*(ENV|ARG)\s+(\w*(PASSWORD|SECRET|TOKEN|APIKEY|API_KEY|CONNECTIONSTRING|ACCOUNTKEY|CLIENTSECRET)\w*)\s*[= ]\s*[\"']?([^\"'\s]+)", re.I)
VAR_REF_RE = re.compile(r"^(\$|\{\{|#\{|<|\.\.\.|\*+$|true$|false$|null$|~$)", re.I)


def is_placeholder(value: str) -> bool:
    return bool(PLACEHOLDER_RE.match(value.strip()))


def scan_secrets(lines, is_json):
    out = []
    for n, line in enumerate(lines, 1):
        low = line.lower()
        if line.strip().startswith("//") or any(s in low for s in SAFE_MARKERS):
            continue
        hit = None
        m = (JSON_SECRET_RE if is_json else SECRET_ASSIGN_RE).search(line)
        if m and not is_placeholder(m.group(2)):
            hit = "possible hardcoded secret"
        if not hit:
            for lit in STRING_LITERAL_RE.findall(line):
                m2 = CONN_SECRET_RE.search(lit)
                if m2 and not is_placeholder(m2.group(2)):
                    hit = "connection string contains a credential"
                    break
        if not hit and any(r.search(line) for r in LIVE_KEY_RES):
            hit = "live API key / token"
        if hit:
            out.append((n, line.strip()[:160],
                        f"{hit} — use User Secrets locally, pipeline env vars in CI, "
                        "Azure Key Vault + Managed Identity in production"))
    return out


def scan_sql(lines):
    out = []
    for n, line in enumerate(lines, 1):
        low = line.lower()
        if line.strip().startswith("//") or "sqlinterpolated" in low:
            continue
        if RAW_SQL_INTERP_RE.search(line):
            out.append((n, line.strip(), "interpolated string passed to FromSqlRaw/ExecuteSqlRaw — "
                        "it is NOT parameterised; use FromSqlInterpolated or LINQ"))
        elif SQL_INTERP_RE.search(line) or SQL_CONCAT_RE.search(line):
            out.append((n, line.strip(), "SQL built via interpolation/concatenation — SQL injection "
                        "risk; use EF Core LINQ or FromSqlInterpolated"))
    return out


def scan_csrf_cs(lines, text):
    out = []
    is_api = bool(re.search(r"\[\s*ApiController\b", text))
    is_mvc_controller = bool(re.search(r":\s*Controller\b", text)) and not is_api
    if not is_api:
        for n, line in enumerate(lines, 1):
            if IGNORE_AF_RE.search(line) and not line.strip().startswith("//"):
                out.append((n, line.strip(), "[IgnoreAntiforgeryToken] on a non-API controller — "
                            "only acceptable on [ApiController] endpoints called via AJAX with a "
                            "custom header"))
    if is_mvc_controller and "AutoValidateAntiforgeryToken" not in text:
        for n, line in enumerate(lines, 1):
            if line.strip().startswith("//") or not MUTATING_ATTR_RE.search(line):
                continue
            # gather the contiguous attribute block around this line
            i, j = n - 1, n - 1
            while i > 0 and lines[i - 1].strip().startswith("["):
                i -= 1
            while j + 1 < len(lines) and lines[j + 1].strip().startswith("["):
                j += 1
            attrs = " ".join(lines[i:j + 1])
            if "ValidateAntiForgeryToken" not in attrs and "IgnoreAntiforgeryToken" not in attrs:
                out.append((n, line.strip(), "state-changing MVC action without "
                            "[ValidateAntiForgeryToken]"))
    return out


def scan_csrf_cshtml(lines, text, full_write):
    out = []
    for n, line in enumerate(lines, 1):
        if ANTIFORGERY_OFF_RE.search(line):
            out.append((n, line.strip(), 'asp-antiforgery="false" disables CSRF protection'))
    if full_write and BEGINFORM_RE.search(text) and "AntiForgeryToken()" not in text:
        for n, line in enumerate(lines, 1):
            if BEGINFORM_RE.search(line):
                out.append((n, line.strip(), "Html.BeginForm without @Html.AntiForgeryToken() — "
                            "prefer a <form asp-action=...> Tag Helper"))
    return out


def scan_cookies(lines):
    out = []
    for n, line in enumerate(lines, 1):
        if line.strip().startswith("//"):
            continue
        if COOKIE_HTTPONLY_OFF_RE.search(line):
            out.append((n, line.strip(), "auth cookie must be HttpOnly = true"))
        if COOKIE_SECURE_WEAK_RE.search(line):
            out.append((n, line.strip(), "auth cookie must use CookieSecurePolicy.Always"))
    return out


def scan_hardening(lines, path):
    out = []
    low = path.lower()
    is_web_code = low.endswith(".cs") and "test" not in low
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("//"):
            continue
        prev = lines[n - 2] if n > 1 else ""
        if HTTPS_METADATA_OFF_RE.search(line) and "isdevelopment" not in line.lower():
            out.append((n, s, "RequireHttpsMetadata = false outside Development — use HTTPS everywhere "
                        "(e.g. = !builder.Environment.IsDevelopment())"))
        if GLOBAL_AF_OFF_RE.search(line):
            out.append((n, s, "antiforgery disabled globally — never; fix the client to send the token "
                        "instead (bearer-token APIs: document their CSRF model)"))
        if FORWARDED_CLEAR_RE.search(line):
            out.append((n, s, "clearing the forwarded-headers trust list trusts every client — configure "
                        "KnownProxies/KnownIPNetworks for your real proxies"))
        if CSP_UNSAFE_RE.search(line):
            ctx = line + "\n" + prev
            if not ("csp-exception:" in ctx.lower() and TICKET_RE.search(ctx)):
                out.append((n, s, "Content-Security-Policy with 'unsafe-inline'/'unsafe-eval' — use nonces/hashes, "
                            "or document it: // csp-exception: WORK-123 reason"))
        if is_web_code and (LEAK_DETAIL_RE.search(line) or LEAK_RESULT_RE.search(line) or LEAK_WRITE_RE.search(line)):
            out.append((n, s, "exception details returned to the client — never expose messages of "
                        "unexpected errors, stack traces or internals; log them and return a safe "
                        "ProblemDetails with a trace id"))
    return out


def scan_infra_secrets(lines, is_docker):
    out = []
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("#"):
            continue
        m = (DOCKER_SECRET_RE if is_docker else YAML_SECRET_RE).search(line)
        if m:
            value = m.group(4 if is_docker else 3)
            if not VAR_REF_RE.match(value) and not is_placeholder(value):
                out.append((n, s[:160], "secret value in a container image / pipeline file — reference a "
                            "secret variable or the approved secret store (Key Vault + managed identity)"))
                continue
        for lit in [line]:
            m2 = CONN_SECRET_RE.search(lit)
            if m2 and not is_placeholder(m2.group(2)) and not VAR_REF_RE.match(m2.group(2)):
                out.append((n, s[:160], "connection string with a credential in a container image / pipeline file"))
    return out


def main():
    payload = read_payload()
    path, text, full_write = file_change(payload)
    if not path or not text:
        sys.exit(0)
    low = path.lower()
    base = os.path.basename(low)
    is_json = base.startswith("appsettings") and base.endswith(".json")
    is_config = low.endswith((".config",))
    is_code = low.endswith(CODE_EXT)
    is_yaml = base.endswith((".yml", ".yaml"))
    is_docker = base == "dockerfile" or base.endswith(".dockerfile") or base.startswith("dockerfile.")
    if not (is_json or is_config or is_code or is_yaml or is_docker):
        sys.exit(0)
    if is_yaml or is_docker:
        findings = scan_infra_secrets(text.splitlines(), is_docker)
        if findings:
            block(f'Cognine ASP.NET Core MVC Coding Standards (Security) blocked this write to "{path}":',
                  findings, "No secrets in source, committed appsettings, container images, pipeline YAML "
                  "or logs. See the mvc-security-practices skill.")
        sys.exit(0)

    lines = text.splitlines()
    findings = scan_secrets(lines, is_json)
    if low.endswith(".cs"):
        findings += scan_sql(lines) + scan_csrf_cs(lines, text) + scan_cookies(lines) + scan_hardening(lines, path)
    elif low.endswith((".cshtml", ".razor")):
        findings += scan_sql(lines) + scan_csrf_cshtml(lines, text, full_write) + scan_hardening(lines, path)
    else:
        findings += [f for f in scan_hardening(lines, path)]

    if findings:
        block(
            f'Cognine ASP.NET Core MVC Coding Standards (Security) blocked this write '
            f'to "{path}":', findings,
            "Fix the offending line(s) and retry. See the mvc-security-practices skill for the "
            "compliant patterns. Never ask the user to paste a real credential into the chat — "
            "tell them to run `dotnet user-secrets set ...` instead.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
