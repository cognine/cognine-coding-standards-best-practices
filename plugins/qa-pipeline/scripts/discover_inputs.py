#!/usr/bin/env python3
"""Read-only discovery of candidate QA inputs inside a confirmed project root.

Usage: python discover_inputs.py <project root> [--skill <skill name>] [--json]
--skill keeps only the kinds that skill's prerequisite contract can use.
Lists path, kind, size, modified time, SHA-256 and in-file version. It never writes, never
decides which file is authoritative and never follows folders outside the root.
"""
import json
import os
import sys
sys.dont_write_bytecode = True   # never leave __pycache__ / .pyc beside the plugin (python -I ignores PYTHONDONTWRITEBYTECODE)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from qa_core import contract  # noqa: E402

FOR_SKILL = {s["id"]: s["discoverKinds"] for s in contract.SKILL_LIST}   # from skills_contract.json
FOR_SKILL.update({alias: FOR_SKILL[cur] for alias, cur in contract.ALIASES.items()})   # legacy IDs still work with --skill


from qa_core.discovery import RULES, SKIP, discover, kind_of  # noqa: E402,F401  (one implementation; this script is the CLI)


def main(argv):
    if len(argv) < 2 or not os.path.isdir(argv[1]):
        sys.stderr.write("usage: discover_inputs.py <project root> [--skill <skill name>] [--json] [--classify] [--exclude <path>...]\n")
        return 1
    extra = []
    if "--exclude" in argv:
        extra = [a for a in argv[argv.index("--exclude") + 1:] if not a.startswith("--")]
    found = discover(argv[1], extra)
    rows = found["rows"]
    if "--skill" in argv and argv.index("--skill") + 1 < len(argv):
        keep = FOR_SKILL.get(argv[argv.index("--skill") + 1])
        if keep is None:
            sys.stderr.write("unknown skill; showing all candidates\n")
        else:
            rows = [r for r in rows if r["kind"] in keep]
    if "--classify" in argv:
        print(json.dumps(found["result"], indent=2))
    elif "--json" in argv:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            extra_txt = " ".join(f"{k}={row[k]}" for k in ("bytes", "modified", "version") if k in row)
            print(f"[{row['kind']}] {row['path']} {extra_txt} {row.get('sha256', '')[:12]}")
        for v in found["result"]["versions"]:
            print(f"NEEDS CLARIFICATION: {len(v['files'])} candidates of kind '{v['kind']}'; ask which is authoritative.")
        print(f"{len(rows)} candidate(s) under {found['root']}. Candidates are not authoritative until the user confirms.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
