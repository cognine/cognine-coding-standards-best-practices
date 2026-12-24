#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace (.razor, .razor.cs, component .cs).

Enforces Cognine Blazor lifecycle, disposal and JS-interop rules. The component's .razor and
.razor.cs are read together, and only violations NEW in this edit are blocked:

  - event subscription (x.OnChange += ..., ...Changed +=, Elapsed +=) with no matching -=  -> BLOCK
  - Dispose()/DisposeAsync() defined but no @implements IDisposable/IAsyncDisposable      -> BLOCK
  - IJSObjectReference imported but never DisposeAsync()'d                               -> BLOCK
  - DotNetObjectReference.Create(...) never disposed                                      -> BLOCK
  - JS interop (Invoke[Void]Async("...")) in OnInitialized/OnParametersSet[Async]         -> BLOCK
  - IJSRuntime.Invoke[Void]Async("globalFn") — only "import" is allowed (use JS modules)  -> BLOCK
  - StateHasChanged() inside a Timer / hub .On(...) / Elapsed callback without InvokeAsync -> BLOCK

Exit 0 -> allow. Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (read_payload, file_states, block, run, strip_razor_comments, match_paren,  # noqa: E402
                     line_no, new_findings, is_component_file, sibling_text)

GEN = r"(?:<(?:[^<>]|<[^<>]*>)*>)?"
SUB_RE = re.compile(r"([\w.]*\b(On[A-Z]\w*|\w+Changed|Elapsed|\w+Event))\s*\+=\s*(?!\d)")
DISPOSE_DEF_RE = re.compile(r"\b(public|protected)\s+(virtual\s+|override\s+)?(async\s+)?(ValueTask|void)\s+Dispose(Async)?\s*\(\s*\)")
IMPLEMENTS_RE = re.compile(r"@implements\s+I(Async)?Disposable\b|:\s*[^{]*\bI(Async)?Disposable\b|\bOwningComponentBase\b")
JS_IMPORT_RE = re.compile(r"Invoke(Async)?\s*<\s*IJSObjectReference\s*>")
DOTNETREF_RE = re.compile(r"(?:(\w+)\s*=\s*)?DotNetObjectReference\.Create\s*\(")
INIT_METHOD_RE = re.compile(r"\b(?:override\s+)(?:async\s+)?(?:Task|void)\s+(OnInitialized|OnParametersSet)(Async)?\s*\(\s*\)")
JS_CALL_RE = re.compile(r"\.Invoke(?:Void)?Async\s*" + GEN + r"\s*\(\s*\"")
JSRUNTIME_NAME_RES = [re.compile(r"@inject\s+(?:Microsoft\.JSInterop\.)?IJSRuntime\s+(\w+)"),
                      re.compile(r"(?:Microsoft\.JSInterop\.)?IJSRuntime\s+(\w+)\s*\{")]
CALLBACK_START_RE = re.compile(r"new\s+(?:System\.Threading\.)?Timer\s*\(|\.On\s*" + GEN + r"\s*\(\s*\"|\bElapsed\s*\+=")


def body_after(text, idx):
    """Method body starting at/after idx: a {...} block or an expression body up to ';'."""
    j = idx
    while j < len(text) and text[j] in " \t\r\n":
        j += 1
    if text.startswith("=>", j):
        k = text.find(";", j)
        return text[j:k if k > 0 else len(text)]
    if j < len(text) and text[j] == "{":
        e = match_paren(text, j, "{", "}")
        return text[j:e if e > 0 else len(text)]
    return ""


def check(text, is_razor, sibling):
    findings = []
    if not text:
        return findings
    code = strip_razor_comments(text) if is_razor else text
    allcode = code + "\n" + (strip_razor_comments(sibling) if sibling else "")
    lines = text.splitlines()

    def add(idx, why):
        ln = line_no(code, idx)
        findings.append((ln, lines[ln - 1].strip() if ln - 1 < len(lines) else "", why))

    for m in SUB_RE.finditer(code):
        target = m.group(1)
        if not re.search(re.escape(target) + r"\s*-=", allcode):
            add(m.start(), f"'{target} +=' has no matching '-=' — unsubscribe in Dispose, otherwise the component "
                           "stays alive for the whole circuit (memory leak)")

    if DISPOSE_DEF_RE.search(code) and not IMPLEMENTS_RE.search(allcode):
        add(DISPOSE_DEF_RE.search(code).start(),
            "Dispose/DisposeAsync defined but the component doesn't implement IDisposable/IAsyncDisposable — add "
            "'@implements IAsyncDisposable' (or the interface on the code-behind class) or Blazor never calls it")

    if JS_IMPORT_RE.search(code) and not re.search(r"\.DisposeAsync\s*\(", allcode):
        add(JS_IMPORT_RE.search(code).start(),
            "IJSObjectReference module imported but never disposed — call _module.DisposeAsync() in DisposeAsync")

    for m in DOTNETREF_RE.finditer(code):
        var = m.group(1)
        if not var or not re.search(re.escape(var) + r"\s*\??\.Dispose\s*\(", allcode):
            add(m.start(), "DotNetObjectReference created but never disposed — keep it in a field and call "
                           "_dotNetRef?.Dispose() in DisposeAsync (it is a GC root that keeps the component alive)")

    for m in INIT_METHOD_RE.finditer(code):
        body = body_after(code, m.end())
        jm = JS_CALL_RE.search(body)
        if jm:
            add(m.start(), f"JS interop inside {m.group(1)}{m.group(2) or ''} — the DOM isn't ready (and there is no JS "
                           "runtime during prerendering); move it to OnAfterRenderAsync(firstRender)")

    names = {n for rx in JSRUNTIME_NAME_RES for n in rx.findall(allcode)}
    for name in names:
        for m in re.finditer(r"\b" + re.escape(name) + r"\.Invoke(?:Void)?Async\s*" + GEN + r"\s*\(\s*\"([^\"]*)\"", code):
            if m.group(1) != "import":
                add(m.start(), f"global JS function '{m.group(1)}' called on IJSRuntime — isolate JS in a module "
                               "(wwwroot/js/xxxInterop.js) imported via \"import\" and call it on the IJSObjectReference")

    for m in CALLBACK_START_RE.finditer(code):
        if m.group(0).lstrip().startswith("Elapsed") or "Elapsed" in m.group(0):
            k = code.find(";", m.end())
            region = code[m.end():k if k > 0 else len(code)]
            # a lambda body with braces may contain ';' — extend to the matching brace when present
            b = code.find("{", m.end())
            if 0 < b < (k if k > 0 else len(code)):
                e = match_paren(code, b, "{", "}")
                region = code[m.end():e if e > 0 else len(code)]
        else:
            p = code.rfind("(", m.start(), m.end())
            e = match_paren(code, p)
            region = code[p:e if e > 0 else len(code)]
        cleaned = region
        for im in list(re.finditer(r"InvokeAsync\s*\(", region))[::-1]:
            pe = match_paren(region, im.end() - 1)
            if pe > 0:
                cleaned = cleaned[:im.start()] + " " * (pe - im.start()) + cleaned[pe:]
        if re.search(r"\bStateHasChanged\s*\(\s*\)", cleaned):
            add(m.start(), "StateHasChanged() from a timer / hub / background callback — use "
                           "await InvokeAsync(StateHasChanged) to marshal onto the renderer's sync context")
    return findings


def main():
    payload = read_payload()
    path, before, after, _ = file_states(payload)
    if not path or not after:
        sys.exit(0)
    low = path.lower()
    if "/obj/" in low or "/bin/" in low or "/tests/" in low or not is_component_file(path, after):
        sys.exit(0)
    is_razor = low.endswith(".razor")
    findings = new_findings(check, before, after, is_razor, sibling_text(path))
    if findings:
        block(f'Cognine Blazor Coding Standards (Lifecycle, Disposal & JS Interop) blocked this write to "{path}":',
              sorted(findings, key=lambda f: f[0]),
              "See the blazor-component-lifecycle, blazor-js-interop and blazor-rendering-performance skills.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
