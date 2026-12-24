#!/usr/bin/env python3
"""
PreToolUse hook — Write / create_file only (new or fully rewritten files).

Enforces the Cognine Blazor file-header rule: every component file begins with a header block.

  .razor     — must start with a @* ... *@ block containing File, Layer, Author ... Created and
               Summary lines; routable pages (with an @page directive) must also have a Route line.
  .razor.cs  — must start with // header lines containing File, Layer, Author ... Created, Summary.

Exempt: _Imports.razor, anything under obj/ or bin/, and Edit/str_replace calls.
Exit 0 -> allow. Exit 2 -> block with the template to paste.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import read_payload, file_change, block, run  # noqa: E402

FIELDS = {
    "File": r"^\s*(//\s*)?File\s*:",
    "Layer": r"^\s*(//\s*)?Layer\s*:",
    "Author/Created": r"^\s*(//\s*)?Author\s*:.*Created\s*:",
    "Summary": r"^\s*(//\s*)?Summary\s*:",
}
RAZOR_TEMPLATE = """@*
============================================================================
File    : {name}
Layer   : Presentation — <Pages|Components|Layout>/<Feature>
{route}Author  : [Author Name]  │  Created: <YYYY-MM-DD>
============================================================================
Summary : <what this component does; services it depends on>
============================================================================
*@"""
CS_TEMPLATE = """// ============================================================================
// File    : {name}
// Layer   : Presentation — <Pages|Components|Layout>/<Feature>
// Author  : [Author Name]  │  Created: <YYYY-MM-DD>
// ============================================================================
// Summary : <what this code-behind does>
// ============================================================================"""


def main():
    payload = read_payload()
    path, text, full_write = file_change(payload)
    if not path or not full_write or text is None:
        sys.exit(0)
    low = "/" + path.lower()
    name = os.path.basename(path)
    if "/obj/" in low or "/bin/" in low or name.lower() == "_imports.razor":
        sys.exit(0)

    if low.endswith(".razor"):
        m = re.match(r"\s*@\*(.*?)\*@", text, re.S)
        head = m.group(1) if m else ""
        missing = [k for k, rx in FIELDS.items() if not re.search(rx, head, re.M)]
        is_page = bool(re.search(r"^\s*@page\s", text, re.M))
        if is_page and not re.search(r"^\s*Route\s*:", head, re.M):
            missing.append("Route (routable page)")
        if missing:
            block(f'Cognine Blazor Coding Standards (File Header) blocked creating "{path}":',
                  [f"component header missing or incomplete: {', '.join(missing)}"],
                  "Every component file must begin with:\n\n" + RAZOR_TEMPLATE.format(
                      name=name, route="Route   : <the @page route(s)>\n" if is_page else "")
                  + "\n\nUse [Author Name] if you don't know the author and tell the user — never invent a name.")
    elif low.endswith(".razor.cs"):
        head = "\n".join(text.splitlines()[:20])
        missing = [k for k, rx in FIELDS.items() if not re.search(rx.replace(r"(//\s*)?", r"//\s*"), head, re.M)]
        if missing:
            block(f'Cognine Blazor Coding Standards (File Header) blocked creating "{path}":',
                  [f"code-behind header missing: {', '.join(missing)}"],
                  "Every component code-behind must begin with:\n\n" + CS_TEMPLATE.format(name=name))
    sys.exit(0)


if __name__ == "__main__":
    run(main)
