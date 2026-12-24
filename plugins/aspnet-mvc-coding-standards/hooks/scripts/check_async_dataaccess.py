#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace (.cs files).

Enforces the Cognine ASP.NET Core MVC async/cancellation and EF Core data-access rules in
request-processing code (tests, Program.cs, Migrations/ and generated files are exempt):

  Async & concurrency
    - .GetAwaiter().GetResult(), .Wait(...), Task.WaitAll/WaitAny                          -> BLOCK
    - XxxAsync(...).Result, someTask.Result                                                -> BLOCK
    - async void methods (except (object sender, XxxEventArgs e) event handlers)          -> BLOCK
    - Task.Run / Task.Factory.StartNew in controllers, Application and Infrastructure code
      (hosted/background services are exempt)                                             -> BLOCK
    - fire-and-forget discards:  _ = DoWorkAsync(...);                                    -> BLOCK
  EF Core
    - SaveChanges / SaveChangesAsync inside a for / foreach / while / do loop             -> BLOCK

Exit 0 -> allow. Exit 2 -> block with matched lines.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, strip_line_comment, run  # noqa: E402

SYNC_OVER_ASYNC = [
    (re.compile(r"\.GetAwaiter\s*\(\s*\)\s*\.GetResult\s*\("), "GetAwaiter().GetResult() blocks a thread — await the task instead"),
    (re.compile(r"\.Wait\s*\("), ".Wait() blocks a thread — await the task (or SemaphoreSlim.WaitAsync(ct))"),
    (re.compile(r"\bTask\.Wait(All|Any)\s*\("), "Task.WaitAll/WaitAny block a thread — use await Task.WhenAll/WhenAny"),
    (re.compile(r"\w+Async\s*\([^;]*?\)\s*\.Result\b"), ".Result on an async call blocks a thread — await it"),
    (re.compile(r"\b\w*[Tt]ask\.Result\b"), ".Result on a Task blocks a thread — await it"),
]
ASYNC_VOID_RE = re.compile(r"\basync\s+void\s+\w+\s*\(([^)]*)\)")
EVENT_HANDLER_PARAMS_RE = re.compile(r"^\s*object\??\s+\w+\s*,\s*[\w.]*EventArgs\??\s+\w+\s*$")
TASK_RUN_RE = re.compile(r"\bTask\.(Run|Factory\.StartNew)\s*\(")
FIRE_FORGET_RE = re.compile(r"^\s*_\s*=\s*(?!await\b)[\w.?!]*Async\s*\(")
LOOP_RE = re.compile(r"\b(foreach|for|while)\s*\(|\bdo\s*\{")
SAVE_RE = re.compile(r"\bSaveChanges(Async)?\s*\(")


def layer_from_path(path):
    p = "/" + path.lower()
    m = re.search(r"\.(domain|application|infrastructure|web|(?:unit|integration|architecture)?tests?)/", p)
    if m:
        return "tests" if "test" in m.group(1) else m.group(1)
    m = re.search(r"/(domain|application|infrastructure|web|tests?)/", p)
    if m:
        return "tests" if m.group(1).startswith("test") else m.group(1)
    return None


def strip_comments_and_strings(text):
    """Blank out comments and string literals (keeping newlines) so brace matching is reliable."""
    out, i, n = [], 0, len(text)
    while i < n:
        c, nxt = text[i], text[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i)); i = j
        elif c == "/" and nxt == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in text[i:j])); i = j
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append('"' + " " * max(0, j - i - 2) + ('"' if j - i >= 2 else "")); i = j
        else:
            out.append(c); i += 1
    return "".join(out)


def loop_bodies(code):
    """Yield (start, end) index ranges of loop bodies."""
    for m in LOOP_RE.finditer(code):
        i = m.end()
        if m.group(0).startswith("do"):
            start = i - 1  # at '{'
        else:
            depth = 1
            while i < len(code) and depth:
                depth += {"(": 1, ")": -1}.get(code[i], 0)
                i += 1
            while i < len(code) and code[i] in " \t\r\n":
                i += 1
            if i >= len(code):
                continue
            if code[i] != "{":
                j = code.find(";", i)
                yield (i, len(code) if j < 0 else j + 1)
                continue
            start = i
        depth, j = 0, start
        while j < len(code):
            if code[j] == "{":
                depth += 1
            elif code[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        yield (start, j + 1)


def main():
    payload = read_payload()
    path, text, _ = file_change(payload)
    if not path or not text or not path.lower().endswith(".cs"):
        sys.exit(0)
    low = "/" + path.lower()
    base = os.path.basename(low)
    layer = layer_from_path(path)
    if (layer == "tests" or "/tests/" in low or base.endswith("tests.cs") or base == "program.cs"
            or any(d in low for d in ("/migrations/", "/obj/", "/bin/"))
            or base.endswith((".designer.cs", ".g.cs", ".g.i.cs"))):
        sys.exit(0)

    is_hosted = bool(re.search(r":\s*(BackgroundService|IHostedService)\b", text))
    is_controller = "/controllers/" in low or bool(re.search(r"class\s+\w+Controller\b", text))
    task_run_scope = (is_controller or layer in ("application", "infrastructure")) and not is_hosted

    findings = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = strip_line_comment(raw)
        if not line.strip():
            continue
        s = raw.strip()
        for rx, why in SYNC_OVER_ASYNC:
            if rx.search(line):
                findings.append((n, s, why))
                break
        m = ASYNC_VOID_RE.search(line)
        if m and not EVENT_HANDLER_PARAMS_RE.match(m.group(1)):
            findings.append((n, s, "async void — return Task (only framework event handlers may be async void)"))
        if task_run_scope and TASK_RUN_RE.search(line):
            findings.append((n, s, "Task.Run/StartNew in request code — use naturally async APIs; for work that must "
                             "outlive the request use a hosted/background service or queue"))
        if FIRE_FORGET_RE.search(line):
            findings.append((n, s, "fire-and-forget `_ = XxxAsync(...)` — await it, or enqueue it to a "
                             "hosted/background service"))

    code = strip_comments_and_strings(text)
    reported = set()
    for start, end in loop_bodies(code):
        for m in SAVE_RE.finditer(code, start, end):
            ln = code.count("\n", 0, m.start()) + 1
            if ln not in reported:
                reported.add(ln)
                findings.append((ln, text.splitlines()[ln - 1].strip(),
                                 "SaveChanges inside a loop — make all changes, then call SaveChangesAsync once "
                                 "(or use ExecuteUpdateAsync/ExecuteDeleteAsync for set-based work)"))

    if findings:
        block(f'Cognine ASP.NET Core MVC Coding Standards (Async & Data Access) blocked this write to "{path}":',
              sorted(findings, key=lambda f: f[0]),
              "See the mvc-async-concurrency and mvc-efcore-data-access skills.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
