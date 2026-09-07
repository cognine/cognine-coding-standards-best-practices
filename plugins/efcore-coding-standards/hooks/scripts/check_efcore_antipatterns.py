#!/usr/bin/env python3
"""
PreToolUse hook — matches Write, Edit, str_replace, create_file.

Hard-blocks three EF Core mistakes this standard explicitly calls out as things to never do:

  1. Enabling lazy loading (`UseLazyLoadingProxies()`), which causes hard-to-spot N+1 queries.
  2. EF-only data annotations ([Key], [Column], [ForeignKey], [Table], [DatabaseGenerated],
     [ConcurrencyCheck], [Timestamp], [InverseProperty]) on anything other than an
     IEntityTypeConfiguration class — configuration must be Fluent API only.
  3. A repository interface method returning IQueryable<T>, which leaks query-building
     concerns past the repository boundary and can bypass global query filters.

Each check is deliberately narrow (unambiguous attribute names, an explicit proxies call, an
IQueryable<T> return type inside an interface whose name matches *Repository) to keep false
positives low while still catching the exact patterns the standard names.

Exit 0 -> allow. Exit 2 -> block; stderr reason surfaced to Claude so it can rewrite the code.
"""
import json
import re
import sys

CODE_EXTENSIONS = (".cs",)

LAZY_LOADING_PATTERN = re.compile(r'\.UseLazyLoadingProxies\s*\(')

# Data-annotation attributes that are unambiguously EF-Core-only (not used for anything else
# in this stack, since request validation goes through FluentValidation, not annotations).
EF_ONLY_ANNOTATIONS = (
    "Key", "Column", "ForeignKey", "Table", "DatabaseGenerated",
    "ConcurrencyCheck", "Timestamp", "InverseProperty", "ComplexType",
)
ANNOTATION_PATTERN = re.compile(
    r'\[\s*(' + "|".join(EF_ONLY_ANNOTATIONS) + r')\b'
)

REPOSITORY_INTERFACE_PATTERN = re.compile(r'\binterface\s+I\w*Repository\b')
IQUERYABLE_RETURN_PATTERN = re.compile(r'\bIQueryable<[^>]+>\s+\w+\s*\(')


def get_text_and_path(tool_name: str, tool_input: dict):
    path = tool_input.get("file_path") or tool_input.get("path") or ""
    if tool_name in ("Write", "create_file"):
        text = tool_input.get("content") or tool_input.get("file_text") or ""
    elif tool_name in ("Edit", "str_replace"):
        text = tool_input.get("new_string") or tool_input.get("new_str") or ""
    else:
        text = ""
    return path, text


def is_configuration_file(path: str, full_text: str) -> bool:
    return (
        "configuration" in path.lower()
        or "IEntityTypeConfiguration" in full_text
    )


def scan(path: str, text: str):
    findings = []
    is_config_file = is_configuration_file(path, text)
    is_repository_interface_file = bool(REPOSITORY_INTERFACE_PATTERN.search(text))

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("//"):
            continue

        if LAZY_LOADING_PATTERN.search(line):
            findings.append(
                (lineno, stripped,
                 "UseLazyLoadingProxies() enabled — lazy loading must remain disabled by "
                 "default; use Include()/ThenInclude() or explicit Entry().Collection()."
                 "LoadAsync() instead")
            )

        if not is_config_file:
            match = ANNOTATION_PATTERN.search(line)
            if match:
                findings.append(
                    (lineno, stripped,
                     f"[{match.group(1)}] is an EF-only data annotation on what doesn't look "
                     "like an IEntityTypeConfiguration class — all EF configuration must use "
                     "Fluent API in an IEntityTypeConfiguration<T> class, not attributes on "
                     "the entity")
                )

        if is_repository_interface_file and IQUERYABLE_RETURN_PATTERN.search(line):
            findings.append(
                (lineno, stripped,
                 "IQueryable<T> returned from a repository interface method — repositories "
                 "must return IList<T>/IReadOnlyList<T> so query-building stays inside the "
                 "repository and global query filters can't be bypassed by callers")
            )

    return findings


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}

    path, text = get_text_and_path(tool_name, tool_input)
    if not path.endswith(CODE_EXTENSIONS) or not text:
        sys.exit(0)

    findings = scan(path, text)
    if not findings:
        sys.exit(0)

    lines = [f'This write to "{path}" was blocked by the EF Core anti-pattern check:']
    for lineno, snippet, why in findings:
        lines.append(f"  - line ~{lineno}: {why}\n      {snippet}")
    lines.append(
        "\nRewrite the offending line(s) and retry. See the efcore-lazy-loading, "
        "efcore-dbcontext-configuration, and efcore-queryable-vs-enumerable skills for the "
        "compliant patterns."
    )
    sys.stderr.write("\n".join(lines) + "\n")
    sys.exit(2)


if __name__ == "__main__":
    main()
