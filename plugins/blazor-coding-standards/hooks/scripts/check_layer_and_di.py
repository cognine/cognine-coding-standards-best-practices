#!/usr/bin/env python3
"""
PreToolUse hook — Bash, Write, Edit, MultiEdit, create_file, str_replace.

Enforces the Cognine Blazor layer and dependency-injection rules:

  Layering — Blazor references the Application layer, never Infrastructure directly:
    - a Blazor project (*.Blazor / *.Client / Blazor WASM SDK) .csproj ProjectReference to
      *.Infrastructure, unless annotated <!-- composition-root: WORK-123 reason -->         -> BLOCK
    - `dotnet add <Blazor project> reference <*.Infrastructure>`                             -> BLOCK
    - a component (.razor / .razor.cs / component .cs) injecting a DbContext,
      IDbContextFactory, repository or IUnitOfWork, or importing an *.Infrastructure namespace -> BLOCK
  DI lifetimes:
    - AddSingleton<...DbContext> / AddSingleton<...State> (shared by every user on the server)
      and AddDbContext(..., ServiceLifetime.Singleton)                                        -> BLOCK

Only violations NEW in this edit are blocked. Exit 0 -> allow. Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (read_payload, bash_command, file_states, block, run, line_no,  # noqa: E402
                     new_findings, is_component_file, strip_razor_comments)

BLAZOR_NAME_RE = re.compile(r"\.(blazor|client)(\.client)?\.csproj$", re.I)
INFRA_REF_RE = re.compile(r'<ProjectReference\s+Include\s*=\s*"([^"]*\.Infrastructure[^"]*\.csproj)"', re.I)
MARKER_RE = re.compile(r"composition-root:\s*[A-Z][A-Z0-9]+-\d+")
COMPONENT_FORBIDDEN = [
    (re.compile(r"@inject\s+[\w.]*(DbContext|DbContextFactory\s*<[^>]*>)\s+\w+"), "a DbContext"),
    (re.compile(r"\[\s*Inject\s*\][^;{]*?\b(\w*DbContext\b|IDbContextFactory\s*<[^>]*>)"), "a DbContext"),
    (re.compile(r"@inject\s+I\w*Repository\b|\[\s*Inject\s*\][^;{]*?\bI\w*Repository\b"), "a repository"),
    (re.compile(r"@inject\s+IUnitOfWork\b|\[\s*Inject\s*\][^;{]*?\bIUnitOfWork\b"), "IUnitOfWork"),
    (re.compile(r"^\s*@?using\s+[\w.]*\.Infrastructure\b", re.M), "the Infrastructure layer"),
]
SINGLETON_RE = re.compile(r"AddSingleton\s*<\s*([\w.]*?(DbContext|State))\s*[,>]")
DBCTX_SINGLETON_RE = re.compile(r"AddDbContext\s*<[^>]+>\s*\([^;]*ServiceLifetime\.Singleton")


def is_blazor_project(path, text):
    return bool(BLAZOR_NAME_RE.search(path)) or "Microsoft.NET.Sdk.BlazorWebAssembly" in (text or "") \
        or bool(re.search(r'Include\s*=\s*"Microsoft\.AspNetCore\.Components\.WebAssembly"', text or ""))


def check_csproj(text, path):
    out = []
    if not is_blazor_project(path, text):
        return out
    for m in INFRA_REF_RE.finditer(text):
        window = text[max(0, m.start() - 300): m.end() + 300]
        if not MARKER_RE.search(window):
            ln = line_no(text, m.start())
            out.append((ln, m.group(0), "Blazor must reference the Application layer, never Infrastructure directly. "
                        "If this Blazor Server project is the approved composition root, confirm with the user and "
                        "add <!-- composition-root: WORK-123 reason --> beside the reference"))
    return out


def check_component(text, is_razor):
    out = []
    code = strip_razor_comments(text) if is_razor else text
    lines = text.splitlines()
    for rx, what in COMPONENT_FORBIDDEN:
        for m in rx.finditer(code):
            ln = line_no(code, m.start())
            out.append((ln, lines[ln - 1].strip(), f"component depends on {what} — inject an Application service "
                        "interface (Blazor Server) or a client service that calls the API (WASM)"))
    return out


def check_di(text):
    out = []
    lines = text.splitlines()
    for rx in (SINGLETON_RE, DBCTX_SINGLETON_RE):
        for m in rx.finditer(text):
            ln = line_no(text, m.start())
            out.append((ln, lines[ln - 1].strip(), "DbContext / state service registered as Singleton — in Blazor "
                        "Server a Singleton is shared by EVERY user; register it as Scoped"))
    return out


def main():
    payload = read_payload()
    command = bash_command(payload)
    if command:
        problems = []
        for m in re.finditer(r"dotnet\s+add\s+(\S+)\s+reference\s+([^&;|]+)", command):
            src = m.group(1)
            if BLAZOR_NAME_RE.search(src if src.endswith(".csproj") else src + ".csproj"):
                for t in m.group(2).split():
                    if re.search(r"\.Infrastructure", t):
                        problems.append(f"{os.path.basename(src)} -> {os.path.basename(t)}: Blazor never references "
                                        "Infrastructure directly (reference the Application project instead)")
        if problems:
            block("Cognine Blazor Coding Standards (Project Structure) blocked this command:", problems,
                  "See the blazor-project-structure skill.")
        sys.exit(0)

    path, before, after, _ = file_states(payload)
    if not path or not after:
        sys.exit(0)
    low = path.lower()
    if "/obj/" in low or "/bin/" in low:
        sys.exit(0)
    findings = []
    if low.endswith(".csproj"):
        findings = new_findings(check_csproj, before, after, path)
    elif low.endswith((".razor", ".cs")):
        if is_component_file(path, after):
            findings += new_findings(check_component, before, after, low.endswith(".razor"))
        if low.endswith(".cs"):
            findings += new_findings(check_di, before, after)
    if findings:
        block(f'Cognine Blazor Coding Standards (Layering & Dependency Injection) blocked this write to "{path}":',
              sorted(findings, key=lambda f: f[0]),
              "See the blazor-project-structure and blazor-dependency-injection skills.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
