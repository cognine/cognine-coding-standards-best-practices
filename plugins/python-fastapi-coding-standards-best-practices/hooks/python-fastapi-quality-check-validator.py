#!/usr/bin/env python3
"""FastAPI quality checks for PostToolUse hooks."""

from __future__ import annotations

import ast
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Violation:
  rule: str
  detail: str
  standard: str


MAX_LINE_LENGTH = 120
SKIP_PATH_PARTS = {".venv", "venv", "env", "node_modules", "__pycache__"}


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
  values = []
  for key in ("file_path", "path"):
    if isinstance((p := ti.get(key)), str):
      values.append(p)
  for item in ti.get("files", []) if isinstance(ti.get("files"), list) else []:
    if isinstance(item, str):
      values.append(item)
    elif isinstance(item, dict):
      p = item.get("file_path") or item.get("path")
      if isinstance(p, str):
        values.append(p)
  seen = set()
  out = []
  for x in values:
    if x not in seen:
      seen.add(x)
      out.append(x)
  return out


def _content(path: Path, ti: dict) -> str:
  if isinstance(ti.get("content"), str):
    return ti["content"]
  try:
    return path.read_text(encoding="utf-8")
  except Exception:
    return ""


def _is_target(path: Path) -> bool:
  if path.suffix != ".py":
    return False
  if any(part in SKIP_PATH_PARTS for part in path.parts):
    return False
  return True


def _line_checks(path: Path, content: str) -> List[Violation]:
  out = []
  for idx, line in enumerate(content.splitlines(), 1):
    if len(line) > MAX_LINE_LENGTH:
      out.append(Violation("Line Length", f"Line {idx} > {MAX_LINE_LENGTH} chars", "Readability"))
    if "TODO" in line.upper() or "FIXME" in line.upper():
      out.append(Violation("Work Notes", f"Line {idx} contains TODO/FIXME", "Maintainability"))
    if "print(" in line and "logger" not in line:
      out.append(Violation("Debug Logging", f"Line {idx} uses print() in runtime path", "Observability"))
    if "pdb.set_trace" in line or "breakpoint()" in line:
      out.append(Violation("Debug Artifact", f"Line {idx} contains debugger call", "Debug hygiene"))
  return out


def _ast_checks(path: Path, content: str) -> List[Violation]:
  out = []
  if not content.strip():
    return out
  try:
    tree = ast.parse(content)
  except Exception:
    return out

  for node in ast.walk(tree):
    if isinstance(node, ast.ExceptHandler):
      if node.type is None:
        out.append(Violation("Error Handling", "Bare except detected", "Robustness"))
      elif getattr(node.type, "id", None) == "Exception":
        out.append(Violation("Error Handling", "except Exception is overly broad", "Robustness"))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
      out.append(Violation("Code Security", "eval/exec used", "Runtime safety"))
  return out


def main() -> int:
  payload = _payload()
  ti = payload.get("tool_input", {})
  paths = _paths(payload)
  if not paths:
    return 0

  findings = []
  for p in paths:
    path = Path(p)
    if not _is_target(path):
      continue
    content = _content(path, ti)
    if not content:
      continue
    for v in _line_checks(path, content):
      findings.append(f"{path}: {v.rule} -> {v.detail} ({v.standard})")
    for v in _ast_checks(path, content):
      findings.append(f"{path}: {v.rule} -> {v.detail} ({v.standard})")

  if not findings:
    return 0

  body = "\n".join(["", "FastAPI quality hook detected issues:", ""] + findings + [""])
  print(body)
  print(body, file=sys.stderr)
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
