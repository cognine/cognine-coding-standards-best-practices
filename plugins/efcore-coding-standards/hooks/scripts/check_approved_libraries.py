#!/usr/bin/env python3
"""
PreToolUse hook — matches Bash, Edit, Write, str_replace, create_file.

Enforces the approved-library list for EF Core projects whenever Claude:
  - runs `dotnet add package <Name>`, or
  - edits/creates a .csproj file containing <PackageReference Include="...">

Two tiers of response:
  1. BANNED_ALTERNATIVES: a different EF Core database provider (non-SQL-Server), or a
     competing ORM/micro-ORM, when the standards apply specifically to EF Core 7/8 on SQL
     Server. These are BLOCKED (exit 2).
  2. Anything else not on the approved list: allowed, but an informational note is printed
     (visible in verbose/transcript mode) since this plugin doesn't try to enumerate every
     legitimate NuGet package an EF Core project might need.

Exit 0 -> allow (with or without an informational note on stdout).
Exit 2 -> block; stderr reason is surfaced back to Claude.
"""
import json
import re
import sys

APPROVED = {
    "microsoft.entityframeworkcore",
    "microsoft.entityframeworkcore.sqlserver",
    "microsoft.entityframeworkcore.tools",
    "microsoft.entityframeworkcore.inmemory",
    "efcore.bulkextensions",
    "bogus",
    "respawn",
    "testcontainers.mssql",
}

# package name (lowercase) -> (reason, approved replacement)
BANNED_ALTERNATIVES = {
    "microsoft.entityframeworkcore.sqlite": (
        "is a non-SQL-Server EF Core provider",
        "Microsoft.EntityFrameworkCore.SqlServer (the standards apply to SQL Server specifically)",
    ),
    "npgsql.entityframeworkcore.postgresql": (
        "is a non-SQL-Server EF Core provider",
        "Microsoft.EntityFrameworkCore.SqlServer",
    ),
    "pomelo.entityframeworkcore.mysql": (
        "is a non-SQL-Server EF Core provider",
        "Microsoft.EntityFrameworkCore.SqlServer",
    ),
    "mysql.entityframeworkcore": (
        "is a non-SQL-Server EF Core provider",
        "Microsoft.EntityFrameworkCore.SqlServer",
    ),
    "dapper": (
        "is a competing data-access library",
        "EF Core LINQ, or FromSqlInterpolated/ExecuteSqlInterpolatedAsync for raw SQL EF Core "
        "can't express",
    ),
    "nhibernate": ("is a competing ORM", "Entity Framework Core"),
    "linq2db": ("is a competing ORM/micro-ORM", "Entity Framework Core"),
}


def package_from_dotnet_command(command: str):
    m = re.search(r"dotnet\s+add\s+package\s+([A-Za-z0-9_.\-]+)", command)
    return m.group(1) if m else None


def packages_from_csproj_text(text: str):
    return re.findall(r'<PackageReference\s+Include="([^"]+)"', text or "")


def evaluate(package_name: str):
    key = package_name.lower()
    if key in BANNED_ALTERNATIVES:
        reason, replacement = BANNED_ALTERNATIVES[key]
        return True, f'Package "{package_name}" {reason}. Use {replacement} instead.'
    if key not in APPROVED:
        return False, (
            f'Note: "{package_name}" is not on the approved EF Core library list. Confirm '
            "nothing approved already covers this need before adding it."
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
            "This change was blocked by the EF Core approved-libraries check:\n"
            + "\n".join(f"  - {m}" for m in blocked_messages)
            + "\n"
        )
        sys.exit(2)

    if notes:
        print("\n".join(notes))

    sys.exit(0)


if __name__ == "__main__":
    main()
