#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace.

Enforces the Cognine ASP.NET Core MVC platform baseline (.NET 10 LTS / C# 14), the analyzer
suppression rules, and the ASP.NET Core 10 obsoletion review items:

  .csproj / Directory.Build.props
    - TargetFramework(s) netcoreapp*, net5.0, net6.0, net7.0 (out of support)           -> BLOCK
    - a NEW project (file doesn't exist yet) on net8.0 / net9.0 without a
      `framework-exception: <WORK-ITEM> <reason>` comment                                -> BLOCK
      (existing projects on net8.0/net9.0 get a note: plan the upgrade to .NET 10)
    - <LangVersion> latest / latestMajor / preview, or <EnablePreviewFeatures>true       -> BLOCK
    - <NoWarn> without a `suppression-justified: <WORK-ITEM> <reason>` comment           -> BLOCK
  .editorconfig
    - dotnet_diagnostic.* / dotnet_analyzer_diagnostic.* severity = none without a
      work-item comment on the line above                                                 -> BLOCK
  .cs (generated files and Migrations/ exempt)
    - #pragma warning disable without a work-item reference on the same/previous line     -> BLOCK
    - [SuppressMessage(...)] without Justification = "...<WORK-ITEM>..."                  -> BLOCK
    - WithOpenApi(...)  (deprecated in ASP.NET Core 10)                                   -> BLOCK
    - AddRazorRuntimeCompilation()  (obsolete in ASP.NET Core 10)                         -> BLOCK
    - new WebHostBuilder(), WebHost.CreateDefaultBuilder, IWebHost  (obsolete hosting)    -> BLOCK
      (IWebHostBuilder / IWebHostEnvironment are fine.)

A work-item reference is anything shaped like ABC-123.
Exit 0 -> allow (possibly with a note on stdout). Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, strip_line_comment, run  # noqa: E402

TICKET_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
TFM_RE = re.compile(r"<TargetFrameworks?>\s*([^<]+?)\s*</TargetFrameworks?>", re.I)
OUT_OF_SUPPORT_RE = re.compile(r"^(netcoreapp\d+(\.\d+)?|net5\.0|net6\.0|net7\.0)(-\w+)?$", re.I)
NEARING_EOS_RE = re.compile(r"^(net8\.0|net9\.0)(-[\w.]+)?$", re.I)
LANGVERSION_RE = re.compile(r"<LangVersion>\s*(latest|latestmajor|preview)\s*</LangVersion>", re.I)
PREVIEW_FEATURES_RE = re.compile(r"<EnablePreviewFeatures>\s*true\s*</EnablePreviewFeatures>", re.I)
NOWARN_RE = re.compile(r"<NoWarn>\s*([^<]*)</NoWarn>", re.I)
EDITORCONFIG_NONE_RE = re.compile(r"^\s*(dotnet_diagnostic\.[\w.]+|dotnet_analyzer_diagnostic\.[\w.\-]+)\.severity\s*=\s*none\b", re.I)
PRAGMA_RE = re.compile(r"^\s*#pragma\s+warning\s+disable\b")
SUPPRESS_ATTR_RE = re.compile(r"\[\s*(?:assembly\s*:\s*|module\s*:\s*)?(?:System\.Diagnostics\.CodeAnalysis\.)?SuppressMessage(?:Attribute)?\s*\((?:[^()]|\([^()]*\))*\)\s*\]", re.S)
OBSOLETE_API = [
    (re.compile(r"\.WithOpenApi\s*\("), "WithOpenApi is deprecated in ASP.NET Core 10 — use [EndpointSummary]/[ProducesResponseType] metadata and OpenAPI document transformers"),
    (re.compile(r"\bAddRazorRuntimeCompilation\s*\("), "Razor runtime compilation is obsolete in ASP.NET Core 10 — use build-time compilation and Hot Reload"),
    (re.compile(r"\bnew\s+WebHostBuilder\s*\("), "WebHostBuilder is obsolete — use WebApplication.CreateBuilder(args)"),
    (re.compile(r"\bWebHost\.CreateDefaultBuilder\b"), "WebHost.CreateDefaultBuilder is obsolete — use WebApplication.CreateBuilder(args)"),
    (re.compile(r"\bIWebHost\b"), "IWebHost is obsolete — use the WebApplication / WebApplicationBuilder hosting model"),
]
EXEMPT_DIRS = ("/migrations/", "/obj/", "/bin/")
EXEMPT_SUFFIX = (".designer.cs", ".g.cs", ".g.i.cs")


def line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def check_project(path, text, full_write):
    findings, notes = [], []
    is_new = full_write and not os.path.exists(path)
    exception = bool(re.search(r"framework-exception:\s*[A-Z][A-Z0-9]+-\d+", text))

    for m in TFM_RE.finditer(text):
        for tfm in [t.strip() for t in m.group(1).split(";") if t.strip()]:
            if tfm.startswith("$("):
                continue
            n = line_of(text, m.start())
            if OUT_OF_SUPPORT_RE.match(tfm):
                findings.append((n, m.group(0).strip(),
                                 f"{tfm} is out of support — target net10.0 (.NET 10 LTS); out-of-support "
                                 "frameworks are rejected even with an exception"))
            elif NEARING_EOS_RE.match(tfm):
                if is_new and not exception:
                    findings.append((n, m.group(0).strip(),
                                     f"new projects target net10.0 (.NET 10 LTS); {tfm} reaches end of support "
                                     "in Nov 2026. If an approved constraint requires it, add "
                                     "<!-- framework-exception: WORK-123 reason --> next to it"))
                elif not is_new:
                    notes.append(f"Note: {os.path.basename(path)} targets {tfm}, which reaches end of support "
                                 "in November 2026 — make sure an upgrade plan to .NET 10 exists.")

    for m in LANGVERSION_RE.finditer(text):
        findings.append((line_of(text, m.start()), m.group(0),
                         "don't set LangVersion to latest/latestMajor/preview — omit it and use the target "
                         "framework's default (C# 14 on .NET 10)"))
    for m in PREVIEW_FEATURES_RE.finditer(text):
        findings.append((line_of(text, m.start()), m.group(0),
                         "preview features need explicit architecture approval and are not allowed in "
                         "production code"))
    for m in NOWARN_RE.finditer(text):
        codes = m.group(1).replace("$(NoWarn)", "").strip(" ;")
        if not codes:
            continue
        window = text[max(0, m.start() - 300): m.end() + 300]
        if not re.search(r"suppression-justified:\s*[A-Z][A-Z0-9]+-\d+", window):
            findings.append((line_of(text, m.start()), m.group(0).strip(),
                             "global analyzer suppression via <NoWarn> — fix the warnings, or keep a narrow "
                             "set with <!-- suppression-justified: WORK-123 reason --> beside it"))
    return findings, notes


def check_editorconfig(text):
    findings = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if EDITORCONFIG_NONE_RE.match(line):
            prev = lines[i - 1] if i > 0 else ""
            same_comment = line.split("#", 1)[1] if "#" in line else ""
            if not (TICKET_RE.search(same_comment) or (prev.strip().startswith(("#", ";")) and TICKET_RE.search(prev))):
                findings.append((i + 1, line.strip(),
                                 "analyzer rule switched off (severity = none) without a justification — add "
                                 "'# WORK-123: reason' on the line above, scope it narrowly, or fix the warnings"))
    return findings


def check_cs(path, text):
    findings = []
    lines = text.splitlines()
    for i, raw in enumerate(lines):
        if PRAGMA_RE.match(raw):
            prev = lines[i - 1] if i > 0 else ""
            if not (TICKET_RE.search(raw) or (prev.strip().startswith("//") and TICKET_RE.search(prev))):
                findings.append((i + 1, raw.strip(),
                                 "#pragma warning disable needs a reason + work item, e.g. "
                                 "'#pragma warning disable CA1062 // WORK-123: reason', and a matching restore"))
        code = strip_line_comment(raw)
        for rx, why in OBSOLETE_API:
            if rx.search(code):
                findings.append((i + 1, raw.strip(), why))
                break
    for m in SUPPRESS_ATTR_RE.finditer(text):
        attr = m.group(0)
        just = re.search(r'Justification\s*=\s*"([^"]*)"', attr)
        if not (just and TICKET_RE.search(just.group(1))):
            findings.append((line_of(text, m.start()), " ".join(attr.split())[:140],
                             "SuppressMessage needs Justification = \"WORK-123: reason\" (narrow, justified, "
                             "documented — never a blanket suppression)"))
    return findings


def main():
    payload = read_payload()
    path, text, full_write = file_change(payload)
    if not path or not text:
        sys.exit(0)
    low = "/" + path.lower()
    base = os.path.basename(low)
    findings, notes = [], []

    if base.endswith(".csproj") or base in ("directory.build.props", "directory.build.targets"):
        findings, notes = check_project(path, text, full_write)
    elif base == ".editorconfig" or base.endswith(".globalconfig"):
        findings = check_editorconfig(text)
    elif base.endswith(".cs"):
        if any(d in low for d in EXEMPT_DIRS) or base.endswith(EXEMPT_SUFFIX):
            sys.exit(0)
        findings = check_cs(path, text)
    else:
        sys.exit(0)

    if findings:
        block(f'Cognine ASP.NET Core MVC Coding Standards (Platform Baseline & Analyzer Rules) blocked '
              f'this write to "{path}":', findings,
              "See the mvc-platform-baseline and mvc-linting-formatting skills. If you don't know the "
              "work-item ID for an exception or suppression, ask the user — never invent one.")
    if notes:
        print("\n".join(notes))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
