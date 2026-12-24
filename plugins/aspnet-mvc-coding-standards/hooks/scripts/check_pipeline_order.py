#!/usr/bin/env python3
"""
PreToolUse hook — Write, Edit, MultiEdit, create_file, str_replace (Program.cs only).

Enforces Cognine ASP.NET Core MVC Coding Standards:

  1. Middleware order (blocks any inversion among the calls present):
       ExceptionHandlingMiddleware -> CorrelationIdMiddleware -> RequestLoggingMiddleware
       -> UseHsts / UseHttpsRedirection -> UseStaticFiles -> UseCookiePolicy -> UseRouting
       -> UseResponseCaching -> UseAuthentication -> UseAuthorization
       -> MapControllerRoute / MapControllers / MapDefaultControllerRoute
     The CRITICAL rule: UseRouting before UseAuthentication/UseAuthorization, and
     UseAuthentication before UseAuthorization (reversal = silent 401/403 on every request).

  2. Two-phase bootstrap: no `builder.Services.` registrations after `builder.Build()`.

For Edit/MultiEdit only the replacement snippet is visible, so order is checked within it.
Exit 0 -> allow. Exit 2 -> block.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, strip_line_comment, run  # noqa: E402

# (rank, label, regex)
STEPS = [
    (1, "UseMiddleware<ExceptionHandlingMiddleware>", r"ExceptionHandlingMiddleware\s*>"),
    (2, "UseMiddleware<CorrelationIdMiddleware>", r"CorrelationIdMiddleware\s*>"),
    (3, "UseMiddleware<RequestLoggingMiddleware>", r"RequestLoggingMiddleware\s*>"),
    (3.5, "UseExceptionHandler", r"\.UseExceptionHandler\s*\("),
    (3.5, "UseStatusCodePages", r"\.UseStatusCodePages\w*\s*\("),
    (4, "UseHsts", r"\.UseHsts\s*\("),
    (4, "UseHttpsRedirection", r"\.UseHttpsRedirection\s*\("),
    (5, "UseStaticFiles", r"\.UseStaticFiles\s*\("),
    (6, "UseCookiePolicy", r"\.UseCookiePolicy\s*\("),
    (7, "UseRouting", r"\.UseRouting\s*\("),
    (8, "UseResponseCaching", r"\.UseResponseCaching\s*\("),
    (9, "UseAuthentication", r"\.UseAuthentication\s*\("),
    (10, "UseAuthorization", r"\.UseAuthorization\s*\("),
    (11, "MapControllerRoute/MapControllers", r"\.Map(ControllerRoute|Controllers|DefaultControllerRoute)\s*\("),
]
# Extra pairwise rules for middleware without a fixed slot in the linear order:
# (must come first, then) — checked only when both are present.
PAIR_RULES = [("UseRouting", r"\.UseRouting\s*\(", "UseRateLimiter", r"\.UseRateLimiter\s*\(")]
CRITICAL = {("UseRouting", "UseAuthentication"), ("UseRouting", "UseAuthorization"),
            ("UseAuthentication", "UseAuthorization")}


def first_lines(lines):
    found = {}
    for n, raw in enumerate(lines, 1):
        line = strip_line_comment(raw)
        for rank, label, rx in STEPS:
            if label not in found and re.search(rx, line):
                found[label] = (n, rank)
    return found


def main():
    payload = read_payload()
    path, text, _ = file_change(payload)
    if not path or os.path.basename(path).lower() != "program.cs" or not text:
        sys.exit(0)

    lines = text.splitlines()
    found = first_lines(lines)
    findings = []
    items = sorted(found.items(), key=lambda kv: kv[1][0])  # by line
    for i, (a, (la, ra)) in enumerate(items):
        for b, (lb, rb) in items[i + 1:]:
            if rb < ra:  # b appears later in file but must come earlier
                tag = "CRITICAL — " if (b, a) in CRITICAL else ""
                findings.append(f"{tag}{b} (line ~{lb}) must come BEFORE {a} (line ~{la})")

    for a_label, a_rx, b_label, b_rx in PAIR_RULES:
        la = next((n for n, l in enumerate(lines, 1) if re.search(a_rx, strip_line_comment(l))), None)
        lb = next((n for n, l in enumerate(lines, 1) if re.search(b_rx, strip_line_comment(l))), None)
        if la and lb and lb < la:
            findings.append(f"{b_label} (line ~{lb}) must come AFTER {a_label} (line ~{la}) — endpoint-specific "
                            "rate-limit policies need routing information")

    build_line = next((n for n, l in enumerate(lines, 1)
                       if re.search(r"\bbuilder\.Build\s*\(", strip_line_comment(l))), None)
    if build_line:
        for n, l in enumerate(lines, 1):
            if n > build_line and re.search(r"\bbuilder\.Services\.", strip_line_comment(l)):
                findings.append(f"builder.Services registration at line ~{n} after builder.Build() "
                                f"(line ~{build_line}) — register services first, then build, then "
                                "configure the pipeline")

    if findings:
        block(f'Cognine ASP.NET Core MVC Coding Standards (Middleware & Pipeline) '
              f'blocked this write to "{path}":', findings,
              "Required order: ExceptionHandling -> CorrelationId -> RequestLogging -> "
              "UseExceptionHandler/UseStatusCodePages (API projects) -> UseHsts/UseHttpsRedirection -> UseStaticFiles -> UseCookiePolicy -> UseRouting -> "
              "UseResponseCaching -> UseAuthentication -> UseAuthorization -> MapControllerRoute; "
              "UseRateLimiter after UseRouting.\n"
              "Reordering routing/auth incorrectly causes silent 401/403 on every authenticated "
              "request. See the mvc-middleware-pipeline skill for the canonical Program.cs.")
    sys.exit(0)


if __name__ == "__main__":
    run(main)
