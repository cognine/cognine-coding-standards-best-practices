#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace.

Enforces Cognine Blazor security and error-handling rules (only violations NEW in this edit block):

  Circuit security (.cs)
    - DetailedErrors = true (must be builder.Environment.IsDevelopment())                    -> BLOCK
    - MapBlazorHub() without .RequireAuthorization() and without a
      `// anonymous-hub: WORK-123 reason` comment                                             -> BLOCK
  Sensitive data
    - SetItemAsync / SetItemAsStringAsync / localStorage.setItem under a sensitive key
      (token, jwt, password, secret, apikey, refresh, credential, bearer)                     -> BLOCK
    - hardcoded secrets / credentialed connection strings in .cs, .razor and appsettings*.json
      (including WASM wwwroot/appsettings.json, which every browser downloads)                -> BLOCK
  Error leakage (components)
    - exception rendered inside <ErrorContent>                                               -> BLOCK
    - ex.Message / ex.StackTrace / ex.ToString() from catch (Exception ex) put into UI state -> BLOCK

Exit 0 -> allow. Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (read_payload, file_states, block, run, line_no, new_findings, match_paren,  # noqa: E402
                     is_component_file, strip_razor_comments)

TICKET = r"[A-Z][A-Z0-9]+-\d+"
DETAILED_RE = re.compile(r"\bDetailedErrors\s*=\s*true\b")
HUB_RE = re.compile(r"\bMapBlazorHub\s*\(")
SENSITIVE = r"(?i)(token|jwt|password|passwd|secret|api[_-]?key|refresh|credential|bearer)"
STORAGE_RE = re.compile(r"\.(SetItemAsync|SetItemAsStringAsync|SetItem)\s*(?:<[^>]*>)?\s*\(\s*\"([^\"]*)\"")
JS_STORAGE_RE = re.compile(r"Invoke(?:Void)?Async\s*(?:<[^>]*>)?\s*\(\s*\"(?:window\.)?(local|session)Storage\.setItem\"\s*,\s*\"([^\"]*)\"")
ERRCONTENT_RE = re.compile(r"<ErrorContent\b([^>]*)>(.*?)</ErrorContent>", re.S)
CATCH_RE = re.compile(r"catch\s*\(\s*(?:System\.)?Exception\s+(\w+)\s*\)")
PLACEHOLDER_RE = re.compile(r"^(\.{3}|<[^>]*>|\{[^}]*\}|\$\{|#\{|__\w+__|\*+|x+|changeme|your[-_ ]?\w*|)$", re.I)
SECRET_ASSIGN_RE = re.compile(r'(?i)\b\w*?(api[_-]?key|client[_-]?secret|secret|token|password|pwd|access[_-]?key)\s*=\s*"([^"$]{4,})"')
JSON_SECRET_RE = re.compile(r'(?i)"(\w*?(?:apikey|api_key|clientsecret|secret|password|pwd|token|accesskey))"\s*:\s*"([^"]+)"')
STRING_LITERAL_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')
CONN_SECRET_RE = re.compile(r"(?i)\b(password|pwd|accountkey|sharedaccesskey)\s*=\s*([^;\s]+)")
SAFE = ("getconnectionstring", "configuration[", "keyvault", "user-secrets", "integrated security",
        "trusted_connection", "managed identity", "environment.getenvironmentvariable")


def check_circuit(text):
    out, lines = [], text.splitlines()
    for m in DETAILED_RE.finditer(text):
        ln = line_no(text, m.start())
        out.append((ln, lines[ln - 1].strip(), "DetailedErrors = true exposes server internals to the browser — use "
                    "options.DetailedErrors = builder.Environment.IsDevelopment()"))
    for m in HUB_RE.finditer(text):
        end = text.find(";", m.end())
        stmt = text[m.start(): end if end > 0 else len(text)]
        ln = line_no(text, m.start())
        ctx = "\n".join(lines[max(0, ln - 2): ln + stmt.count("\n")])
        if "RequireAuthorization" not in stmt and not re.search(r"anonymous-hub:\s*" + TICKET, ctx):
            out.append((ln, lines[ln - 1].strip(), "Blazor hub endpoint without .RequireAuthorization() — an "
                        "unauthenticated circuit can interact with any component; add it, or document an approved "
                        "exception with // anonymous-hub: WORK-123 reason"))
    return out


def check_storage(text):
    out, lines = [], text.splitlines()
    for rx in (STORAGE_RE, JS_STORAGE_RE):
        for m in rx.finditer(text):
            if re.search(SENSITIVE, m.group(2)):
                ln = line_no(text, m.start())
                out.append((ln, lines[ln - 1].strip(), f"sensitive value '{m.group(2)}' written to plain browser "
                            "storage — never store tokens/passwords there; use ProtectedLocalStorage/"
                            "ProtectedSessionStorage (Server) or keep tokens in the auth handler (WASM)"))
    return out


def check_errors(text, is_razor):
    out, lines = [], text.splitlines()
    code = strip_razor_comments(text) if is_razor else text
    if is_razor:
        for m in ERRCONTENT_RE.finditer(code):
            ctx = re.search(r'Context\s*=\s*"(\w+)"', m.group(1))
            name = ctx.group(1) if ctx else "context"
            if re.search(r"@\(?\s*" + re.escape(name) + r"\b", m.group(2)):
                ln = line_no(code, m.start(2) + re.search(r"@\(?\s*" + re.escape(name) + r"\b", m.group(2)).start())
                out.append((ln, lines[ln - 1].strip(), "exception rendered in ErrorContent — never show exception "
                            "messages or stack traces to users; show a friendly message and rely on logging"))
    for m in CATCH_RE.finditer(code):
        var = m.group(1)
        b = code.find("{", m.end())
        if b < 0 or code[m.end():b].strip():
            continue
        e = match_paren(code, b, "{", "}")
        body = code[b:e if e > 0 else len(code)]
        for lm in re.finditer(r"[^\n]*\b" + re.escape(var) + r"\.(Message|StackTrace|ToString\s*\(\s*\))[^\n]*", body):
            code_part = re.sub(r"//.*$", "", lm.group(0))   # ignore trailing // comments
            if not re.search(r"\b" + re.escape(var) + r"\.(Message|StackTrace|ToString)", code_part):
                continue
            if re.search(r"\bLog\w*\s*\(", code_part):
                continue
            ln = line_no(code, b + lm.start())
            out.append((ln, lm.group(0).strip(), f"{var}.{lm.group(1)} from an unexpected exception shown to the user — "
                        "log it and show a generic message; only known business exceptions (e.g. DomainException) "
                        "may surface their message"))
    return out


def check_secrets(text, is_json):
    out, lines = [], text.splitlines()
    for n, line in enumerate(lines, 1):
        low = line.lower()
        if line.strip().startswith("//") or any(s in low for s in SAFE):
            continue
        m = (JSON_SECRET_RE if is_json else SECRET_ASSIGN_RE).search(line)
        hit = m and not PLACEHOLDER_RE.match(m.group(2).strip())
        if not hit:
            for lit in STRING_LITERAL_RE.findall(line):
                c = CONN_SECRET_RE.search(lit)
                if c and not PLACEHOLDER_RE.match(c.group(2)):
                    hit = True
                    break
        if hit:
            out.append((n, line.strip()[:160], "hardcoded secret / credential — use User Secrets locally and the approved "
                        "secret store when deployed (never in WASM wwwroot config, which every browser downloads)"))
    return out


def main():
    payload = read_payload()
    path, before, after, _ = file_states(payload)
    if not path or not after:
        sys.exit(0)
    low = path.lower()
    base = os.path.basename(low)
    if "/obj/" in low or "/bin/" in low:
        sys.exit(0)
    is_json = base.startswith("appsettings") and base.endswith(".json")
    findings = []
    if is_json:
        findings = new_findings(check_secrets, before, after, True)
    elif low.endswith((".cs", ".razor")):
        is_razor = low.endswith(".razor")
        findings += new_findings(check_secrets, before, after, False)
        findings += new_findings(check_storage, before, after)
        if low.endswith(".cs"):
            findings += new_findings(check_circuit, before, after)
        if is_component_file(path, after) and "/tests/" not in low:
            findings += new_findings(check_errors, before, after, is_razor)
    if findings:
        block(f'Cognine Blazor Coding Standards (Security & Error Handling) blocked this write to "{path}":',
              sorted(findings, key=lambda f: f[0]),
              "See the blazor-security-practices and blazor-error-handling skills. Never ask the user to paste "
              "a real credential into the chat.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
