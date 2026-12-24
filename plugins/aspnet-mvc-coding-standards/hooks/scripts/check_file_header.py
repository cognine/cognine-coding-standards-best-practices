#!/usr/bin/env python3
"""
PreToolUse hook — Write / create_file only (new or fully rewritten files).

Enforces Cognine ASP.NET Core MVC Coding Standards:

  .cs      — must begin with the standard header block containing File, Layer, Author/Created
             and Summary lines (within the first 20 lines).
  .cshtml  — every view under Views/ must begin with a @* ... *@ block containing View, Model
             and Purpose lines. _ViewImports.cshtml and _ViewStart.cshtml are exempt.

Exempt: anything under Migrations/, obj/, bin/; *.Designer.cs, *.g.cs, *.g.i.cs,
AssemblyInfo.cs; and Edit/str_replace calls (partial edits can't see the top of the file).
Exit 0 -> allow. Exit 2 -> block with the template to paste.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, run  # noqa: E402

CS_REQUIRED = {
    "File": re.compile(r"^\s*//\s*File\s*:", re.M),
    "Layer": re.compile(r"^\s*//\s*Layer\s*:", re.M),
    "Author/Created": re.compile(r"^\s*//\s*Author\s*:.*Created\s*:", re.M),
    "Summary": re.compile(r"^\s*//\s*Summary\s*:", re.M),
}
VIEW_REQUIRED = ("View", "Model", "Purpose")
EXEMPT_DIRS = ("/migrations/", "/obj/", "/bin/")
EXEMPT_SUFFIX = (".designer.cs", ".g.cs", ".g.i.cs", "assemblyinfo.cs")

CS_TEMPLATE = """// ============================================================================
// File    : {name}
// Layer   : <Domain|Application|Infrastructure|Web|Tests> — <Folder>
// Author  : [Author Name]  │  Created: <YYYY-MM-DD>
// Modified: <YYYY-MM-DD> │ [Modifier] │ <reason>        (add on significant change)
// ============================================================================
// Summary : <what this file does and why it exists>
// ============================================================================"""

VIEW_TEMPLATE = """@*
    View    : {path}
    Model   : <XxxViewModel | none>
    Layout  : Shared/_Layout.cshtml
    Purpose : <what this view renders>
    Author  : [Dev Name] │ <YYYY-MM-DD>
*@"""


def main():
    payload = read_payload()
    path, text, full_write = file_change(payload)
    if not path or not full_write or text is None:
        sys.exit(0)
    low = "/" + path.lower()
    name = os.path.basename(path)
    if any(d in low for d in EXEMPT_DIRS) or low.endswith(EXEMPT_SUFFIX):
        sys.exit(0)

    if low.endswith(".cs"):
        head = "\n".join(text.splitlines()[:20])
        missing = [k for k, rx in CS_REQUIRED.items() if not rx.search(head)]
        if missing:
            block(f'Cognine ASP.NET Core MVC Coding Standards (File Header) blocked '
                  f'creating "{path}":',
                  [f"missing header line(s): {', '.join(missing)}"],
                  "Every source file must begin with:\n\n" + CS_TEMPLATE.format(name=name) +
                  "\n\nUse [Author Name] if you don't know the author and tell the user to fill it in "
                  "— never invent a name.")
    elif low.endswith(".cshtml") and "/views/" in low:
        if name.lower() in ("_viewimports.cshtml", "_viewstart.cshtml"):
            sys.exit(0)
        m = re.match(r"\s*@\*(.*?)\*@", text, re.S)
        missing = list(VIEW_REQUIRED) if not m else [
            k for k in VIEW_REQUIRED if not re.search(r"^\s*" + k + r"\s*:", m.group(1), re.M)]
        if missing:
            rel = path[path.lower().find("views/"):] if "views/" in path.lower() else name
            block(f'Cognine ASP.NET Core MVC Coding Standards (Razor View Comments) '
                  f'blocked creating "{path}":',
                  [f"view header block missing or incomplete: {', '.join(missing)}"],
                  "Every view must begin with:\n\n" + VIEW_TEMPLATE.format(path=rel))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
