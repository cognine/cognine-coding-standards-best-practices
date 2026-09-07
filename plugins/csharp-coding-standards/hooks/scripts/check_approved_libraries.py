#!/usr/bin/env python3
"""
PreToolUse hook — matches Bash, Edit, Write, str_replace, create_file.

Enforces Cognine C# Coding Standards, Section 4 (Approved Libraries) whenever Claude:
  - runs `dotnet add package <Name>`, or
  - edits/creates a .csproj file containing <PackageReference Include="...">

Two tiers of response:
  1. BANNED_ALTERNATIVES: the package directly duplicates something already approved for the
     same job (e.g. Newtonsoft.Json vs the approved System.Text.Json). These are BLOCKED
     (exit 2) with the approved replacement named.
  2. Anything else not on the approved list: this plugin does not maintain an exhaustive list
     of every legitimate NuGet package (ASP.NET Core, EF Core providers, Azure SDKs, etc. are
     all fine and not enumerated in Section 4). These are allowed, but a note is printed so a
     human reviewer can see it in verbose/transcript mode and decide if Architecture Board
     sign-off is needed per Section 4.

Exit 0 -> allow (with or without an informational note on stdout).
Exit 2 -> block; stderr reason is surfaced back to Claude.
"""
import json
import re
import sys

APPROVED = {
    "fluentvalidation", "automapper", "serilog", "serilog.sinks.seq", "mediatr", "polly",
    "refit", "xunit", "fluentassertions", "moq", "bogus", "testcontainers.mssql",
    "microsoft.identity.web", "hangfire.aspnetcore", "system.text.json",
}

# package name (lowercase) -> (reason, approved replacement)
BANNED_ALTERNATIVES = {
    "newtonsoft.json": (
        "duplicates the approved built-in JSON serialiser",
        "System.Text.Json (built-in, .NET 7+)",
    ),
    "nunit": ("duplicates the approved test framework", "xUnit"),
    "mstest.testframework": ("duplicates the approved test framework", "xUnit"),
    "mstest.testadapter": ("duplicates the approved test framework", "xUnit"),
    "autofixture": ("duplicates the approved test-data generator", "Bogus"),
    "nsubstitute": ("duplicates the approved mocking library", "Moq"),
    "fakeiteasy": ("duplicates the approved mocking library", "Moq"),
    "nlog": ("duplicates the approved logging library", "Serilog"),
    "log4net": ("duplicates the approved logging library", "Serilog"),
    "restsharp": ("duplicates the approved typed HTTP client library", "Refit"),
    "quartz": ("duplicates the approved background job library", "Hangfire.AspNetCore"),
}


def package_from_dotnet_command(command: str):
    m = re.search(r"dotnet\s+add\s+package\s+([A-Za-z0-9_.\-]+)", command)
    return m.group(1) if m else None


def packages_from_csproj_text(text: str):
    return re.findall(r'<PackageReference\s+Include="([^"]+)"', text or "")


def evaluate(package_name: str):
    """Return (blocked: bool, message: str or None)."""
    key = package_name.lower()
    if key in BANNED_ALTERNATIVES:
        reason, replacement = BANNED_ALTERNATIVES[key]
        return True, (
            f'Package "{package_name}" {reason}. '
            f"Cognine C# Coding Standards Section 4 requires using {replacement} instead."
        )
    if key not in APPROVED:
        return False, (
            f'Note: "{package_name}" is not on Cognine\'s Section 4 approved library list. '
            "Confirm nothing approved already covers this need, and flag for Architecture "
            "Board sign-off if it's a genuinely new capability."
        )
    return False, None


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}
    candidates = []

    if tool_name == "Bash":
        command = tool_input.get("command", "") or ""
        pkg = package_from_dotnet_command(command)
        if pkg:
            candidates.append(pkg)

    elif tool_name in ("Write", "create_file"):
        path = tool_input.get("file_path") or tool_input.get("path") or ""
        if path.endswith(".csproj"):
            content = tool_input.get("content") or tool_input.get("file_text") or ""
            candidates.extend(packages_from_csproj_text(content))

    elif tool_name in ("Edit", "str_replace"):
        path = tool_input.get("file_path") or tool_input.get("path") or ""
        if path.endswith(".csproj"):
            new_text = tool_input.get("new_string") or tool_input.get("new_str") or ""
            candidates.extend(packages_from_csproj_text(new_text))

    if not candidates:
        sys.exit(0)

    blocked_messages = []
    notes = []
    for pkg in candidates:
        blocked, message = evaluate(pkg)
        if blocked:
            blocked_messages.append(message)
        elif message:
            notes.append(message)

    if blocked_messages:
        sys.stderr.write(
            "Cognine C# Coding Standards, Section 4 (Approved Libraries) blocked this change:\n"
            + "\n".join(f"  - {m}" for m in blocked_messages)
            + "\n"
        )
        sys.exit(2)

    if notes:
        print("\n".join(notes))

    sys.exit(0)


if __name__ == "__main__":
    main()
