#!/usr/bin/env python3
"""
PreToolUse hook — Bash, Write, Edit, MultiEdit, create_file, str_replace.

Enforces the Cognine Blazor approved-library list when Claude runs `dotnet add [project] package
<Name> [--version X]` or writes a .csproj / Directory.Packages.props:

  - an approved package pinned BELOW its minimum version                                -> BLOCK
  - Microsoft.AspNetCore.Components.Authorization whose major version doesn't match the
    project's target .NET major ("Match SDK")                                            -> BLOCK
  - a package that is not approved and not a standard companion                          -> NOTE
    (it needs a security and licence review before adoption)

Exit 0 -> allow (possibly with a note). Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, bash_command, file_change, run  # noqa: E402

APPROVED_MIN = {
    "mudblazor": (6, 0),
    "blazored.fluentvalidation": (2, 1),
    "blazored.localstorage": (4, 0),
    "blazored.sessionstorage": (2, 0),
    "fluxor": (5, 0), "fluxor.blazor.web": (5, 0), "fluxor.blazor.web.reduxdevtools": (5, 0),
    "bunit": (1, 26), "bunit.web": (1, 26), "bunit.core": (1, 26),
    "serilog.extensions.logging": (7, 0),
    "append.blazor.printing": (2, 0),
}
MATCH_SDK = {"microsoft.aspnetcore.components.authorization"}
COMPANIONS = {
    "fluentvalidation", "xunit", "xunit.runner.visualstudio", "mstest", "mstest.testframework",
    "mstest.testadapter", "moq", "fluentassertions", "microsoft.net.test.sdk", "coverlet.collector",
    "microsoft.playwright", "microsoft.playwright.mstest", "microsoft.playwright.nunit", "automapper",
    "serilog", "serilog.aspnetcore", "serilog.sinks.console",
}
PACKAGE_FILES = (".csproj", "directory.packages.props", "directory.build.props")


def vt(v):
    m = re.search(r"(\d+)(?:\.(\d+))?", v or "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


def tfm_major(text):
    m = re.search(r"<TargetFrameworks?>\s*net(\d+)\.\d", text or "", re.I)
    return int(m.group(1)) if m else None


def tfm_from_disk(start):
    d = os.path.abspath(start or ".")
    while True:
        for name in ("Directory.Build.props",):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                t = tfm_major(open(p, encoding="utf-8", errors="ignore").read())
                if t:
                    return t
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def main():
    payload = read_payload()
    command = bash_command(payload)
    found, sdk_major = [], None
    if command:
        for m in re.finditer(r"dotnet\s+add\s+(?:(\S+)\s+)?package\s+([A-Za-z0-9_.\-]+)([^&;|]*)", command):
            ver = re.search(r"(?:--version|-v)\s+(\S+)", m.group(3))
            found.append((m.group(2), ver.group(1) if ver else None))
            proj = m.group(1)
            if proj and proj.endswith(".csproj") and os.path.isfile(proj):
                sdk_major = tfm_major(open(proj, encoding="utf-8", errors="ignore").read())
    else:
        path, text, _ = file_change(payload)
        if not path or not path.lower().endswith(PACKAGE_FILES) or not text:
            sys.exit(0)
        for m in re.finditer(r"<(PackageReference|PackageVersion)\b([^>]*)>", text, re.I):
            inc = re.search(r'\b(?:Include|Update)\s*=\s*"([^"]+)"', m.group(2))
            ver = re.search(r'\bVersion\s*=\s*"([^"]+)"', m.group(2))
            if inc:
                found.append((inc.group(1), ver.group(1) if ver else None))
        disk = None
        if os.path.isfile(path):
            disk = open(path, encoding="utf-8", errors="ignore").read()
        sdk_major = tfm_major(text) or tfm_major(disk) or tfm_from_disk(os.path.dirname(path))

    blocked, notes = [], []
    for name, version in found:
        key = name.lower()
        v = vt(version) if version and not version.startswith("$(") else None
        if key in APPROVED_MIN:
            if v and v < APPROVED_MIN[key]:
                mn = APPROVED_MIN[key]
                blocked.append(f'"{name}" {version} is below the approved minimum (≥ {mn[0]}.{mn[1]}).')
        elif key in MATCH_SDK:
            if v and sdk_major and v[0] != sdk_major:
                blocked.append(f'"{name}" {version} must match the SDK — the project targets net{sdk_major}.0, so use '
                               f'{sdk_major}.x.')
        elif key in COMPANIONS or key.startswith(("microsoft.aspnetcore.", "microsoft.extensions.", "microsoft.jsinterop")):
            pass
        else:
            notes.append(f'Note: "{name}" is not on the approved Blazor library list. Check whether MudBlazor, an '
                         "approved package or the framework already covers it; otherwise it needs a security and "
                         "licence review before adoption — tell the user.")
    if blocked:
        sys.stderr.write("Cognine Blazor Coding Standards (Approved Libraries) blocked this change:\n"
                         + "\n".join(f"  - {b}" for b in blocked)
                         + "\n\nSee the blazor-approved-libraries skill.\n")
        sys.exit(2)
    if notes:
        print("\n".join(notes))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
