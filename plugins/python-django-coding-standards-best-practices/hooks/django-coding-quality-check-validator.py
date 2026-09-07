#!/usr/bin/env python3
"""Quality-focused Django file checks for PostToolUse hooks."""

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
SKIP_PATH_PARTS = {".venv", "venv", "env", "migrations", "node_modules", "__pycache__"}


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
  candidates = []
  for key in ("file_path", "path"):
    value = ti.get(key)
    if isinstance(value, str):
      candidates.append(value)
  raw_files = ti.get("files", [])
  if isinstance(raw_files, list):
    for item in raw_files:
      if isinstance(item, str):
        candidates.append(item)
      elif isinstance(item, dict):
        p = item.get("file_path") or item.get("path")
        if isinstance(p, str):
          candidates.append(p)

  uniq = []
  seen = set()
  for path in candidates:
    if path not in seen:
      seen.add(path)
      uniq.append(path)
  return uniq


def _is_target(path: Path) -> bool:
  if path.suffix != ".py":
    return False
  if any(part in SKIP_PATH_PARTS for part in path.parts):
    return False
  return True


def _read_text(path: Path, ti: dict) -> str:
  provided = ti.get("content")
  if isinstance(provided, str):
    return provided
  try:
    return path.read_text(encoding="utf-8")
  except Exception:
    return ""


def _line_violations(content: str) -> List[Violation]:
  out: List[Violation] = []
  for i, line in enumerate(content.splitlines(), 1):
    if len(line) > MAX_LINE_LENGTH:
      out.append(Violation(
        "Line Length",
        f"Line {i} exceeds {MAX_LINE_LENGTH} chars.",
        "Quality section",
      ))
    if "TODO" in line.upper() or "FIXME" in line.upper():
      out.append(Violation(
        "Temporary Marker",
        f"Line {i} still has TODO/FIXME.",
        "Release quality",
      ))
    if "print(" in line and "logging" not in line:
      out.append(Violation(
        "Debug Output",
        f"Line {i}: remove print() and use a structured logger.",
        "Observability/quality",
      ))
    if "import pdb" in line or "pdb.set_trace" in line:
      out.append(Violation(
        "Debug Artifact",
        f"Line {i}: debugger artifacts found.",
        "Debug hygiene",
      ))
  return out


def _ast_violations(content: str) -> List[Violation]:
  out: List[Violation] = []
  if not content.strip():
    return out
  try:
    tree = ast.parse(content)
  except Exception:
    return out

  for node in ast.walk(tree):
    if isinstance(node, ast.ExceptHandler):
      if node.type is None:
        out.append(Violation(
          "Exception Handling",
          "Bare except detected; avoid catching all exceptions.",
          "Error handling quality",
        ))
      elif isinstance(node.type, ast.Name) and node.type.id == "Exception":
        out.append(Violation(
          "Exception Handling",
          "except Exception is too broad. Catch specific exception types.",
          "Error handling quality",
        ))
    if isinstance(node, ast.Call):
      if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
        out.append(Violation(
          "Dynamic Execution",
          f"{node.func.id}() used; avoid dynamic code execution.",
          "Security and quality boundary",
        ))

  return out


def main() -> int:
  payload = _payload()
  ti = payload.get("tool_input", {})
  paths = _paths(payload)
  if not paths:
    return 0

  issues: List[str] = []
  for path_text in paths:
    path = Path(path_text)
    if not _is_target(path):
      continue
    content = _read_text(path, ti)
    if not content:
      continue
    for v in _line_violations(content):
      issues.append(f"{path}: {v.rule} -> {v.detail} ({v.standard})")
    for v in _ast_violations(content):
      issues.append(f"{path}: {v.rule} -> {v.detail} ({v.standard})")

  if not issues:
    return 0

  message = "\n".join(["", "Django quality hook detected issues:", ""] + issues + [""])
  print(message)
  print(message, file=sys.stderr)
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
