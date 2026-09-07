#!/usr/bin/env python3
"""FastAPI/Python standards validator for PostToolUse hooks."""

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
  items = []
  for key in ("file_path", "path"):
    if isinstance((p := ti.get(key)), str):
      items.append(p)

  raw_files = ti.get("files", [])
  if isinstance(raw_files, list):
    for item in raw_files:
      if isinstance(item, str):
        items.append(item)
      elif isinstance(item, dict):
        p = item.get("file_path") or item.get("path")
        if isinstance(p, str):
          items.append(p)

  seen = set()
  out = []
  for path in items:
    if path not in seen:
      seen.add(path)
      out.append(path)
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


def _looks_snake_case(value: str) -> bool:
  return bool(re.fullmatch(r"[a-z][a-z0-9_]*", value))


def _collect_violations(path: Path, content: str) -> List[Violation]:
  violations: List[Violation] = []
  if not content.strip():
    return violations

  if path.name not in {"main.py", "__init__.py"} and not _looks_snake_case(path.stem):
    violations.append(Violation(
      "File Naming",
      f'"{path.name}" should use snake_case.',
      "Module naming standards",
    ))

  try:
    tree = ast.parse(content)
  except Exception:
    return violations

  has_router = any(
    isinstance(node, ast.Name) and node.id == "APIRouter"
    for node in ast.walk(tree)
  )
  has_app = any(
    isinstance(node, ast.Name) and node.id in {"FastAPI", "app"}
    for node in ast.walk(tree)
  )
  if ("routers" in path.parts or "routes" in path.parts) and not has_router and not has_app:
    violations.append(Violation(
      "FastAPI Module Setup",
      "Router or application object missing from module. Use APIRouter or FastAPI app as appropriate.",
      "Routing architecture",
    ))

  for node in tree.body:
    if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
      if node.name.startswith("_"):
        continue
      if not ast.get_docstring(node):
        violations.append(Violation(
          "API Contract Documentation",
          f'Handler "{node.name}" should have a docstring describing request/response and error cases.',
          "Doc standards",
        ))

      if isinstance(node, ast.FunctionDef) and path.parts and "routers" in path.parts and "api" in path.parts:
        violations.append(Violation(
          "Concurrency Contract",
          f'Function "{node.name}" should be async for request handlers in routers.',
          "Async execution",
        ))

  return violations


def main() -> int:
  payload = _payload()
  ti = payload.get("tool_input", {})
  paths = _paths(payload)
  if not paths:
    return 0

  all_items: List[tuple[Path, Violation]] = []
  for p in paths:
    path = Path(p)
    if not _is_target(path):
      continue
    content = _content(path, ti)
    if not content:
      continue
    for violation in _collect_violations(path, content):
      all_items.append((path, violation))

  if not all_items:
    return 0

  out = ["", "FastAPI standards hook detected issues:", ""]
  for i, (path, v) in enumerate(all_items, 1):
    out.append(f"[{i}] {path}")
    out.append(f"    rule: {v.rule}")
    out.append(f"    standard: {v.standard}")
    out.append(f"    detail: {v.detail}")
    out.append("")

  text = "\n".join(out)
  print(text)
  print(text, file=sys.stderr)
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
