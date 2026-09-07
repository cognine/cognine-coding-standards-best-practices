#!/usr/bin/env python3
"""FastAPI security checks for PostToolUse hooks."""

from __future__ import annotations

import ast
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Violation:
  rule: str
  detail: str
  standard: str


SKIP_PATH_PARTS = {".venv", "venv", "env", "__pycache__"}
SECRET_HINT = re.compile(r"(api[_-]?key|password|secret|token)\s*=", re.IGNORECASE)


def _payload() -> dict:
  raw = sys.stdin.read()
  if not raw.strip():
    return {}
  try:
    return json.loads(raw)
  except Exception:
    return {}


def _paths(payload: dict) -> List[str]:
  ti = payload.get("tool_input", {})
  result = []
  for key in ("file_path", "path"):
    if isinstance((p := ti.get(key)), str):
      result.append(p)

  files = ti.get("files", [])
  if isinstance(files, list):
    for item in files:
      if isinstance(item, str):
        result.append(item)
      elif isinstance(item, dict):
        p = item.get("file_path") or item.get("path")
        if isinstance(p, str):
          result.append(p)

  seen = set()
  ordered = []
  for p in result:
    if p not in seen:
      seen.add(p)
      ordered.append(p)
  return ordered


def _read_text(path: Path, ti: dict) -> str:
  if isinstance(ti.get("content"), str):
    return ti["content"]
  try:
    return path.read_text(encoding="utf-8")
  except Exception:
    return ""


def _call_name(node: ast.AST) -> str:
  if isinstance(node, ast.Name):
    return node.id
  if isinstance(node, ast.Attribute):
    return node.attr
  return ""


def _is_target(path: Path) -> bool:
  if path.suffix != ".py":
    return False
  if any(part in SKIP_PATH_PARTS for part in path.parts):
    return False
  return True


def _checks(path: Path, content: str) -> List[Violation]:
  found: List[Violation] = []
  if SECRET_HINT.search(content):
    found.append(Violation("Secrets", "Possible hardcoded secret value assignment detected", "Secret handling"))

  try:
    tree = ast.parse(content)
  except Exception:
    return found

  for node in ast.walk(tree):
    if isinstance(node, ast.Call):
      fn = _call_name(node.func)
      if fn in {"eval", "exec"}:
        found.append(Violation("Runtime Injection", f"{fn}() used", "Execution safety"))
      if fn == "system":
        found.append(Violation("Command Injection", "os.system() usage detected", "Command isolation"))
      if fn in {"run", "Popen", "popen"}:
        for kw in node.keywords:
          if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
            found.append(Violation("Command Injection", "subprocess shell=True", "Command isolation"))

    if isinstance(node, ast.Call) and _call_name(node.func) == "add_middleware":
      for keyword in node.keywords:
        if keyword.arg == "allow_origins":
          if isinstance(keyword.value, ast.List):
            values = [elt for elt in keyword.value.elts if isinstance(elt, ast.Constant)]
            if values and any(isinstance(v.value, str) and v.value == "*" for v in values):
              found.append(Violation(
                "CORS Security",
                "CORS allow_origins uses wildcard '*'",
                "Access control",
              ))
        if keyword.arg == "allow_headers":
          if isinstance(keyword.value, ast.List):
            allow = [elt for elt in keyword.value.elts if isinstance(elt, ast.Constant)]
            if allow and any(isinstance(v.value, str) and v.value == "*" for v in allow):
              found.append(Violation(
                "CORS Security",
                "CORS allow_headers uses wildcard '*'.",
                "Access control",
              ))

  # Quick string pattern fallback for request calls with verify=False
  if "verify=False" in content:
    found.append(Violation("TLS Security", "verify=False found in request call; avoid disabling TLS verification", "TLS policy"))

  return found


def main() -> int:
  payload = _payload()
  ti = payload.get("tool_input", {})
  paths = _paths(payload)
  if not paths:
    return 0

  entries: List[str] = []
  for p in paths:
    path = Path(p)
    if not _is_target(path):
      continue
    content = _read_text(path, ti)
    for v in _checks(path, content):
      entries.append(f"{path}: {v.rule} -> {v.detail} ({v.standard})")

  if not entries:
    return 0

  output = "\n".join(["", "FastAPI security hook detected issues:", ""] + entries + [""])
  print(output)
  print(output, file=sys.stderr)
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
