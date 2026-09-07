#!/usr/bin/env python3
"""
approved_packages_guard.py

Fires on:
  - PreToolUse / Bash            -> `dotnet add package ...` commands
  - PreToolUse / Write, Edit     -> edits to *.csproj files

Behaviour:
  - BLOCK only for concrete, mechanically-certain violations:
      1. An approved package pinned below its documented minimum version.
      2. Both a "traditional Swagger" package and a "FastEndpoints Swagger"
         package present in the same project (the standards require picking
         exactly one API style/toolchain, not mixing OpenAPI generators).
  - WARN (non-blocking) for any package that simply isn't on the approved
    list. The approved-library table in the standards document is a
    curated list of notable choices, not an exhaustive allowlist of every
    legal NuGet package, so an unlisted package is a nudge to check, not
    a violation.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hookutil import read_input, allow, warn, block, get_tool_name, get_tool_input, get_cwd  # noqa: E402

# name (lowercased) -> minimum version tuple, or None if "match SDK version" (not checked)
APPROVED = {
    "fastendpoints": (5, 0),
    "fastendpoints.swagger": (5, 0),
    "asp.versioning.mvc": (8, 0),
    "fluentvalidation.aspnetcore": (11,),
    "automapper.extensions.microsoft.dependencyinjection": (12,),
    "serilog.aspnetcore": (8, 0),
    "serilog.enrichers.correlationid": (3, 0),
    "microsoft.aspnetcore.authentication.jwtbearer": None,
    "swashbuckle.aspnetcore": (6, 6),
    "microsoft.aspnetcore.outputcaching": None,
    "stackexchange.redis": (2, 7),
    "polly": (8, 0),
    "microsoft.aspnetcore.diagnostics.healthchecks": None,
    "testcontainers.mssql": (3, 8),
    "netarchtest.rules": (1, 3),
}

# Packages that are obviously fine (framework / common test tooling) and
# should never trigger even the soft "not on the approved list" warning.
KNOWN_SAFE_PREFIXES = (
    "microsoft.aspnetcore.",
    "microsoft.extensions.",
    "microsoft.entityframeworkcore",
    "microsoft.net.test.sdk",
    "microsoft.csharp",
    "system.",
    "azure.",
)
KNOWN_SAFE_EXACT = {
    "xunit", "xunit.runner.visualstudio", "moq", "fluentassertions",
    "coverlet.collector", "newtonsoft.json", "automapper",
    "fluentvalidation",
}

FASTENDPOINTS_SWAGGER_NAMES = {"fastendpoints.swagger"}
TRADITIONAL_SWAGGER_NAMES = {"swashbuckle.aspnetcore"}


def parse_version(v):
    if not v:
        return None
    v = v.strip().lstrip("vV")
    # strip pre-release / build metadata: 5.0.0-beta1+sha -> 5.0.0
    v = re.split(r"[-+]", v, 1)[0]
    parts = []
    for p in v.split("."):
        m = re.match(r"^\d+", p)
        if not m:
            break
        parts.append(int(m.group(0)))
    return tuple(parts) if parts else None


def version_below_minimum(actual, minimum):
    if actual is None or minimum is None:
        return False
    # pad shorter tuple with zeros for comparison
    length = max(len(actual), len(minimum))
    a = actual + (0,) * (length - len(actual))
    m = minimum + (0,) * (length - len(minimum))
    return a < m


def check_package(name, version, findings):
    key = name.lower()
    if key in APPROVED:
        minimum = APPROVED[key]
        actual = parse_version(version)
        if minimum is not None and version and version_below_minimum(actual, minimum):
            findings["blocking"].append(
                f"  - {name} {version} is below the required minimum "
                f"{'.'.join(str(x) for x in minimum)} (see Section 13, Approved Libraries)."
            )
    else:
        if not key.startswith(KNOWN_SAFE_PREFIXES) and key not in KNOWN_SAFE_EXACT:
            findings["advisory"].append(
                f"  - {name} is not on the Section 13 approved-libraries list. "
                f"Confirm this choice is intentional (the list is curated, not exhaustive)."
            )


def collect_package_names(text):
    names = set()
    for m in re.finditer(r'<PackageReference[^>]*\bInclude="([^"]+)"[^>]*/?>', text, re.IGNORECASE):
        names.add(m.group(1).lower())
    return names


def scan_csproj_text(text, findings):
    # Attributes can appear in either order, so extract Include/Version independently
    # per <PackageReference ...> tag.
    for tag in re.finditer(r"<PackageReference\b[^>]*/?>", text, re.IGNORECASE):
        tag_text = tag.group(0)
        inc = re.search(r'Include="([^"]+)"', tag_text, re.IGNORECASE)
        ver = re.search(r'Version="([^"]+)"', tag_text, re.IGNORECASE)
        if inc:
            check_package(inc.group(1), ver.group(1) if ver else None, findings)

    names = collect_package_names(text)
    if names & FASTENDPOINTS_SWAGGER_NAMES and names & TRADITIONAL_SWAGGER_NAMES:
        findings["blocking"].append(
            "  - Both FastEndpoints.Swagger and Swashbuckle.AspNetCore are referenced in the "
            "same project. Section 2 requires picking one approach (Web API controllers with "
            "Swashbuckle, or FastEndpoints with FastEndpoints.Swagger) and applying it "
            "consistently -- not mixing OpenAPI toolchains."
        )


def scan_dotnet_add_command(command, cwd, findings):
    m = re.search(r"dotnet\s+add\s+(?:[^\s]+\s+)?package\s+([A-Za-z0-9_.\-]+)", command, re.IGNORECASE)
    if not m:
        return
    name = m.group(1)
    ver_m = re.search(r"(?:--version|-v)\s+([0-9][0-9A-Za-z.\-+]*)", command)
    version = ver_m.group(1) if ver_m else None
    check_package(name, version, findings)

    # Detect the forbidden combo by looking at csproj files already on disk plus
    # the package about to be added.
    added_key = name.lower()
    try:
        for root, _dirs, files in os.walk(cwd):
            if "/bin/" in root or "/obj/" in root or "/node_modules/" in root:
                continue
            for f in files:
                if f.endswith(".csproj"):
                    path = os.path.join(root, f)
                    try:
                        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                            existing = collect_package_names(fh.read())
                    except OSError:
                        continue
                    combined = existing | {added_key}
                    if combined & FASTENDPOINTS_SWAGGER_NAMES and combined & TRADITIONAL_SWAGGER_NAMES:
                        findings["blocking"].append(
                            f"  - Adding '{name}' to {path} would result in both "
                            "FastEndpoints.Swagger and Swashbuckle.AspNetCore in the same "
                            "project. Pick one API style/toolchain (see Section 2)."
                        )
    except OSError:
        pass


def main():
    payload = read_input()
    tool_name = get_tool_name(payload)
    tool_input = get_tool_input(payload)
    cwd = get_cwd(payload)

    findings = {"blocking": [], "advisory": []}

    if tool_name == "Bash":
        command = tool_input.get("command", "") or ""
        if "dotnet" in command and "add" in command and "package" in command:
            scan_dotnet_add_command(command, cwd, findings)

    elif tool_name == "Write":
        file_path = tool_input.get("file_path", "") or ""
        if file_path.endswith(".csproj"):
            scan_csproj_text(tool_input.get("content", "") or "", findings)

    elif tool_name == "Edit":
        file_path = tool_input.get("file_path", "") or ""
        if file_path.endswith(".csproj"):
            old_string = tool_input.get("old_string", "") or ""
            new_string = tool_input.get("new_string", "") or ""
            current = ""
            try:
                if os.path.isfile(file_path):
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
                        current = fh.read()
            except OSError:
                current = ""
            projected = current.replace(old_string, new_string, 1) if current else new_string
            scan_csproj_text(projected, findings)
    else:
        allow()

    if findings["blocking"]:
        block(
            "Approved-libraries check failed (Section 13):\n"
            + "\n".join(findings["blocking"])
        )

    if findings["advisory"]:
        warn(
            "Approved-libraries advisory (Section 13) -- not blocked, please confirm:\n"
            + "\n".join(findings["advisory"])
        )

    allow()


if __name__ == "__main__":
    main()
