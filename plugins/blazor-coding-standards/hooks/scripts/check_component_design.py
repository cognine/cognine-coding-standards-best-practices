#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace (.razor, .razor.cs, component .cs).

Enforces Cognine Blazor component-design rules (only violations NEW in this edit are blocked):

  - [Parameter] event parameters typed Action / Action<T> / Func<..., Task>      -> BLOCK (use EventCallback)
  - EventCallback parameters not named On... (except {Param}Changed binding)      -> BLOCK
  - [Parameter] / [CascadingParameter] without an XML summary doc comment          -> BLOCK
  - @foreach rendering markup without @key (<option> lists exempt)                 -> BLOCK
  - plain HTML <form> in a .razor file (use EditForm)                               -> BLOCK
  - injected services named with a leading underscore                              -> BLOCK
  - component over ~200 lines, or a .razor @code block over ~30 lines             -> NOTE (not blocked)

Exit 0 -> allow (possibly with notes). Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (read_payload, file_states, block, run, strip_razor_comments, match_paren,  # noqa: E402
                     line_no, new_findings, is_component_file)

TYPE = r"((?:[\w.]+)(?:<(?:[^<>]|<[^<>]*>)*>)?\??)"
PARAM_RE = re.compile(
    r"\[\s*(?:[\w.]+\s*(?:\([^)]*\))?\s*,\s*)*(Parameter|CascadingParameter)\b[^\]]*\]"
    r"(?:\s*\[[^\]]*\])*\s*(?:public|private|protected|internal)?\s*(?:required\s+)?"
    + TYPE + r"\s+(\w+)\s*\{")
FUNC_TASK_RE = re.compile(r"^Func\s*<.*\b(Task|ValueTask)\b(\s*<.*>)?\s*>\??$")
FOREACH_RE = re.compile(r"@foreach\s*\(")
FORM_RE = re.compile(r"<form\b")
INJECT_UNDERSCORE = [
    re.compile(r"^\s*@inject\s+[\w.<>,?\s]+?\s+(_\w+)\s*$", re.M),
    re.compile(r"\[\s*Inject\s*\][^;{]*?\s(_\w+)\s*\{"),
]


def check(text, is_razor):
    findings = []
    if not text:
        return findings
    code = strip_razor_comments(text) if is_razor else text
    lines = text.splitlines()

    for m in PARAM_RE.finditer(code):
        kind, ptype, pname = m.group(1), m.group(2).replace(" ", ""), m.group(3)
        ln = line_no(code, m.start())
        snippet = lines[ln - 1].strip() if ln - 1 < len(lines) else m.group(0)
        if kind == "Parameter":
            if ptype.startswith("Action") or FUNC_TASK_RE.match(ptype):
                findings.append((ln, f"{ptype} {pname}",
                                 "event parameter typed Action/Func-returning-Task — use EventCallback / "
                                 "EventCallback<T> so the parent re-renders after the callback"))
            if ptype.startswith("EventCallback") and not (re.match(r"On[A-Z]", pname) or pname.endswith("Changed")):
                findings.append((ln, f"{ptype} {pname}",
                                 f"EventCallback '{pname}' must be named On + PascalCase verb phrase "
                                 "(e.g. OnEmployeeSaved); only {Param}Changed binding callbacks are exempt"))
        # XML doc: walk upward over attribute lines to the first non-attribute line
        i = ln - 2
        while i >= 0 and re.match(r"^\s*\[", lines[i]):
            i -= 1
        prev = lines[i].strip() if i >= 0 else ""
        if not prev.startswith("///"):
            findings.append((ln, snippet,
                             f"[{kind}] '{pname}' has no XML summary comment — every parameter is public API: "
                             "document meaning, required/optional, default and behaviour"))

    if is_razor:
        for m in FOREACH_RE.finditer(code):
            p_end = match_paren(code, m.end() - 1)
            if p_end < 0:
                continue
            b = code.find("{", p_end)
            if b < 0 or code[p_end:b].strip():
                continue
            b_end = match_paren(code, b, "{", "}")
            body = code[b:b_end if b_end > 0 else len(code)]
            tags = [t for t in re.findall(r"<([A-Za-z][\w.:-]*)", body) if t.lower() not in ("option", "text")]
            if tags and "@key" not in body:
                ln = line_no(code, m.start())
                findings.append((ln, lines[ln - 1].strip(),
                                 f"@foreach renders <{tags[0]}> without @key — add @key=\"item.Id\" (a stable "
                                 "unique id) so Blazor only re-renders changed items"))
        for m in FORM_RE.finditer(code):
            ln = line_no(code, m.start())
            findings.append((ln, lines[ln - 1].strip(),
                             "plain HTML <form> — all Blazor forms use <EditForm> (validation, EditContext, submit state)"))

    for rx in INJECT_UNDERSCORE:
        for m in rx.finditer(code):
            ln = line_no(code, m.start())
            findings.append((ln, lines[ln - 1].strip(),
                             f"injected service '{m.group(1)}' — injected services are PascalCase without "
                             "an underscore (e.g. EmployeeService)"))
    return findings


def notes_for(path, text, is_razor):
    notes = []
    n = len(text.splitlines())
    if n > 200:
        notes.append(f"Note: {os.path.basename(path)} is {n} lines — components over ~200 lines usually have more "
                     "than one responsibility; consider splitting it (describe it in one sentence without 'and').")
    if is_razor:
        m = re.search(r"@code\s*\{", text)
        if m:
            end = match_paren(text, m.end() - 1, "{", "}")
            if end > 0:
                code_lines = text[m.end():end].count("\n")
                if code_lines > 30:
                    notes.append(f"Note: the @code block in {os.path.basename(path)} is ~{code_lines} lines — move it "
                                 "to a {Name}.razor.cs code-behind partial class (code-behind pattern).")
    return notes


def main():
    payload = read_payload()
    path, before, after, _ = file_states(payload)
    if not path or not after:
        sys.exit(0)
    low = path.lower()
    if "/obj/" in low or "/bin/" in low or not is_component_file(path, after):
        sys.exit(0)
    is_razor = low.endswith(".razor")
    findings = new_findings(check, before, after, is_razor)
    if findings:
        block(f'Cognine Blazor Coding Standards (Component Design) blocked this write to "{path}":',
              sorted(findings, key=lambda f: f[0]),
              "See the blazor-component-design, blazor-comments-documentation, blazor-forms-validation and "
              "blazor-naming-conventions skills.")
    notes = notes_for(path, after, is_razor)
    if notes:
        print("\n".join(notes))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
