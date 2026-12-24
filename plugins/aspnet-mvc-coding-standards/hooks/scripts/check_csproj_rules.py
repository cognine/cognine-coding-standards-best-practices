#!/usr/bin/env python3
"""
PreToolUse hook — Bash, Write, Edit, MultiEdit, create_file, str_replace.

Enforces three .csproj-level rules from Cognine ASP.NET Core MVC Coding Standards:

  Layer dependency direction (blocks):
      Domain         -> (nothing)            no EF Core / ASP.NET Core packages or framework refs
      Application    -> Domain               no EF Core / ASP.NET Core packages or framework refs
      Infrastructure -> Domain, Application  never Web
      Web            -> Application (+ Infrastructure for DI wiring only)
      Tests          -> anything
    Checked on ProjectReference/PackageReference/FrameworkReference in .csproj edits, and on
    `dotnet add <proj> reference <proj>` / `dotnet add <proj> package <pkg>` commands.

  Nullable settings — every NEW .csproj (full write) must set Nullable=enable, ImplicitUsings=enable,
    EnforceCodeStyleInBuild=true, a controlled AnalysisLevel/AnalysisMode, and WarningsAsErrors CS8600;CS8602;CS8603;CS8604 — unless a
    Directory.Build.props above it already supplies them (blocks).

  Central Package Management — a <PackageReference ... Version="..."> is blocked when
    a Directory.Packages.props with ManagePackageVersionsCentrally=true exists above the project;
    otherwise a note recommends adopting CPM.

Layer is inferred from the project file name suffix (.Domain, .Application, .Infrastructure,
.Web, .Tests / .UnitTests / .IntegrationTests / .ArchitectureTests). Unknown suffix -> skipped.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, bash_command, file_change, norm_path, run  # noqa: E402

ALLOWED_REFS = {
    "domain": set(),
    "application": {"domain"},
    "infrastructure": {"domain", "application"},
    "web": {"application", "infrastructure", "domain"},
    "tests": {"domain", "application", "infrastructure", "web", "tests"},
}
PURE_LAYERS = {"domain", "application"}
FRAMEWORK_PKG_RE = re.compile(r"^(microsoft\.entityframeworkcore|microsoft\.aspnetcore)", re.I)
REQUIRED_PROPS = {
    "Nullable": re.compile(r"<Nullable>\s*enable\s*</Nullable>", re.I),
    "ImplicitUsings": re.compile(r"<ImplicitUsings>\s*enable\s*</ImplicitUsings>", re.I),
    "EnforceCodeStyleInBuild": re.compile(r"<EnforceCodeStyleInBuild>\s*true\s*</EnforceCodeStyleInBuild>", re.I),
    "AnalysisLevel or AnalysisMode": re.compile(r"<Analysis(Level|Mode)>\s*[^<\s]+\s*</Analysis(Level|Mode)>", re.I),
}
REQUIRED_WAE = ("CS8600", "CS8602", "CS8603", "CS8604")


def layer_of(project_path: str):
    name = os.path.basename(norm_path(project_path)).lower()
    name = re.sub(r"\.csproj$", "", name)
    if re.search(r"\.(unit|integration|architecture|functional)?tests?$", name):
        return "tests"
    for layer in ("domain", "application", "infrastructure", "web"):
        if name.endswith("." + layer) or name == layer:
            return layer
    return None


def find_upwards(start_dir: str, filename: str):
    d = os.path.abspath(start_dir or ".")
    while True:
        candidate = os.path.join(d, filename)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception:
        return ""


def reference_violation(src_layer, target_path):
    tgt = layer_of(target_path)
    if not src_layer or not tgt or tgt in ALLOWED_REFS[src_layer]:
        return None
    return (f"{src_layer.title()} must not reference {tgt.title()} "
            f"('{os.path.basename(norm_path(target_path))}'). Allowed from {src_layer.title()}: "
            f"{', '.join(sorted(x.title() for x in ALLOWED_REFS[src_layer])) or 'nothing'}.")


def package_violation(src_layer, pkg):
    if src_layer in PURE_LAYERS and FRAMEWORK_PKG_RE.match(pkg):
        return (f"{src_layer.title()} must not reference '{pkg}' — "
                + ("Domain is pure C# with no EF Core / ASP.NET Core dependencies."
                   if src_layer == "domain" else
                   "Application knows nothing about EF Core or HTTP; that belongs in Infrastructure/Web."))
    return None


def check_bash(command, cwd):
    problems = []
    for m in re.finditer(r"dotnet\s+add\s+(\S+\.csproj|\S+)\s+reference\s+([^&;|]+)", command):
        src = layer_of(m.group(1) if m.group(1).endswith(".csproj") else m.group(1) + ".csproj")
        for target in m.group(2).split():
            if target.startswith("-"):
                continue
            v = reference_violation(src, target if target.endswith(".csproj") else target + ".csproj")
            if v:
                problems.append(v)
    for m in re.finditer(r"dotnet\s+add\s+(\S+)\s+package\s+([A-Za-z0-9_.\-]+)", command):
        proj = m.group(1)
        src = layer_of(proj if proj.endswith(".csproj") else proj + ".csproj")
        v = package_violation(src, m.group(2))
        if v:
            problems.append(v)
    return problems, []


def check_csproj(path, text, full_write):
    problems, notes = [], []
    src = layer_of(path)

    for m in re.finditer(r'<ProjectReference\s+Include\s*=\s*"([^"]+)"', text, re.I):
        v = reference_violation(src, m.group(1))
        if v:
            problems.append(v)
    for m in re.finditer(r'<PackageReference\s+Include\s*=\s*"([^"]+)"', text, re.I):
        v = package_violation(src, m.group(1))
        if v:
            problems.append(v)
    if src in PURE_LAYERS and re.search(r'<FrameworkReference\s+Include\s*=\s*"Microsoft\.AspNetCore\.App"', text, re.I):
        problems.append(f"{src.title()} must not have a FrameworkReference to Microsoft.AspNetCore.App.")
    if src in PURE_LAYERS and re.search(r'Sdk\s*=\s*"Microsoft\.NET\.Sdk\.Web"', text, re.I):
        problems.append(f"{src.title()} must use Microsoft.NET.Sdk (class library), not Microsoft.NET.Sdk.Web.")

    proj_dir = os.path.dirname(path)
    cpm_file = find_upwards(proj_dir, "Directory.Packages.props")
    cpm_on = bool(cpm_file and re.search(
        r"<ManagePackageVersionsCentrally>\s*true\s*</ManagePackageVersionsCentrally>", read(cpm_file), re.I))
    versioned = re.findall(r'<PackageReference\s+Include\s*=\s*"([^"]+)"[^>]*\bVersion\s*=\s*"', text, re.I)
    if versioned:
        if cpm_on:
            problems.append(
                "Central Package Management is enabled (Directory.Packages.props) — remove the "
                f"Version attribute from: {', '.join(versioned)}; declare versions once as "
                "<PackageVersion> in Directory.Packages.props.")
        else:
            notes.append(
                "Note: the standard requires Central Package Management — consider creating a "
                "solution-root Directory.Packages.props and moving these versions there: "
                + ", ".join(versioned))

    if full_write:
        build_props = find_upwards(proj_dir, "Directory.Build.props")
        inherited = read(build_props) if build_props else ""
        combined = text + "\n" + inherited
        missing = [k for k, rx in REQUIRED_PROPS.items() if not rx.search(combined)]
        wae = " ".join(re.findall(r"<WarningsAsErrors>([^<]*)</WarningsAsErrors>", combined, re.I))
        missing_wae = [c for c in REQUIRED_WAE if c not in wae]
        if missing or missing_wae:
            parts = []
            if missing:
                parts.append("missing " + ", ".join(missing))
            if missing_wae:
                parts.append("WarningsAsErrors lacks " + ";".join(missing_wae))
            problems.append(
                "Mandatory project settings not found in this .csproj or an inherited "
                "Directory.Build.props: " + "; ".join(parts) + ". Required:\n"
                "        <Nullable>enable</Nullable>\n"
                "        <ImplicitUsings>enable</ImplicitUsings>\n"
                "        <EnforceCodeStyleInBuild>true</EnforceCodeStyleInBuild>\n"
                "        <AnalysisLevel>latest-Recommended</AnalysisLevel>\n"
                "        <WarningsAsErrors>CS8600;CS8602;CS8603;CS8604</WarningsAsErrors>")
    return problems, notes


def main():
    payload = read_payload()
    command = bash_command(payload)
    if command:
        if "dotnet" not in command:
            sys.exit(0)
        problems, notes = check_bash(command, payload.get("cwd"))
    else:
        path, text, full_write = file_change(payload)
        if not path or not path.lower().endswith(".csproj") or not text:
            sys.exit(0)
        problems, notes = check_csproj(path, text, full_write)

    if problems:
        sys.stderr.write(
            "Cognine ASP.NET Core MVC Coding Standards (layer dependencies / "
            "nullable settings / Central Package Management) blocked this change:\n"
            + "\n".join(f"  - {p}" for p in problems)
            + "\n\nSee the mvc-project-structure and mvc-linting-formatting skills.\n")
        sys.exit(2)
    if notes:
        print("\n".join(notes))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
