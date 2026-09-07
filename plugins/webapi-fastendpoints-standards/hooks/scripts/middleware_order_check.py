#!/usr/bin/env python3
"""
middleware_order_check.py

Fires on: PostToolUse / Write, Edit -> Program.cs.

The middleware pipeline has already been written by the time this hook
runs (PostToolUse can't undo a write), so this is feedback rather than a
hard block: it re-reads the file and, if it finds one of the ordering
mistakes the standards document explicitly warns about, reports it back
so it can be corrected in a follow-up edit.

Checks performed (only when both calls are present in the file):
  - UseRouting must appear before UseAuthentication
  - UseAuthentication must appear before UseAuthorization
  - Exception-handling middleware should appear before UseAuthentication
  - UseAuthorization must appear before MapControllers/UseFastEndpoints
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _hookutil import read_input, allow, block, get_tool_name, get_tool_input  # noqa: E402

CALL_RE = re.compile(r"\bapp\.(Use\w+|Map\w+)\s*\(")

EXCEPTION_HANDLERS = {"UseExceptionHandler", "UseMiddleware", "UseDeveloperExceptionPage"}
ENDPOINT_MAPPERS = {"MapControllers", "UseFastEndpoints", "MapGet", "MapPost"}


def first_index(calls, names):
    for i, c in enumerate(calls):
        if c in names:
            return i
    return None


def check_order(text):
    calls = CALL_RE.findall(text)
    issues = []

    idx_routing = first_index(calls, {"UseRouting"})
    idx_authn = first_index(calls, {"UseAuthentication"})
    idx_authz = first_index(calls, {"UseAuthorization"})
    idx_exception = first_index(calls, EXCEPTION_HANDLERS)
    idx_endpoints = first_index(calls, ENDPOINT_MAPPERS)

    if idx_routing is not None and idx_authn is not None and idx_routing > idx_authn:
        issues.append("UseRouting() appears after UseAuthentication() -- routing must come first.")

    if idx_authn is not None and idx_authz is not None and idx_authn > idx_authz:
        issues.append("UseAuthentication() appears after UseAuthorization() -- authentication must run first.")

    if idx_exception is not None and idx_authn is not None and idx_exception > idx_authn:
        issues.append(
            "Exception-handling middleware appears after UseAuthentication() -- it should be "
            "registered first so it wraps the rest of the pipeline."
        )

    if idx_authz is not None and idx_endpoints is not None and idx_authz > idx_endpoints:
        issues.append("UseAuthorization() appears after endpoint mapping -- it must run before requests reach endpoints.")

    return issues


def main():
    payload = read_input()
    tool_name = get_tool_name(payload)
    tool_input = get_tool_input(payload)

    if tool_name not in ("Write", "Edit"):
        allow()

    file_path = tool_input.get("file_path", "") or ""
    if os.path.basename(file_path) != "Program.cs":
        allow()

    text = ""
    try:
        if os.path.isfile(file_path):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
    except OSError:
        allow()

    if not text:
        allow()

    issues = check_order(text)
    if issues:
        # PostToolUse: the file is already written, so this is strong feedback
        # for a follow-up correction rather than a block of the write itself.
        block(
            "Middleware pipeline ordering issue in Program.cs (Section 9.1, Canonical "
            "Bootstrap) -- please review and fix:\n"
            + "\n".join(f"  - {i}" for i in issues)
        )

    allow()


if __name__ == "__main__":
    main()
