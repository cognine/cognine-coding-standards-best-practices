#!/usr/bin/env python3
"""Django coding standards auto-checker for PostToolUse."""

from __future__ import annotations

import ast
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List


@dataclass
class Violation:
  rule: str
  detail: str
  standard: str


SKIP_PATH_PARTS = {
  ".venv",
  "venv",
  "env",
  "migrations",
  "node_modules",
  "build",
  "dist",
  "__pycache__",
}

SKIP_FILES = {
  "manage.py",
  "__init__.py",
  "settings.py",
  "asgi.py",
  "wsgi.py",
  "apps.py",
  "admin.py",
}

MANDATORY_DOCS = {"models", "serializers", "views", "services", "tasks"}


def _json_payload() -> dict:
  raw = sys.stdin.read()
  if not raw.strip():
    return {}
  try:
    return json.loads(raw)
  except Exception:
    return {}


def _paths(payload: dict) -> List[str]:
  ti = payload.get("tool_input", {})
  candidates: List[str] = []
  for key in ("file_path", "path"):
    value = ti.get(key)
    if isinstance(value, str) and value.strip():
      candidates.append(value.strip())

  value = ti.get("files")
  if isinstance(value, list):
    for item in value:
      if isinstance(item, str):
        candidates.append(item)
      elif isinstance(item, dict):
        p = item.get("file_path") or item.get("path")
        if isinstance(p, str):
          candidates.append(p)

  # Keep order, remove duplicates.
  seen = set()
  out: List[str] = []
  for item in candidates:
    if item not in seen:
      seen.add(item)
      out.append(item)
  return out


def _read_content(path: Path, ti: dict) -> str:
  content = ti.get("content")
  if isinstance(content, str):
    return content
  try:
    return path.read_text(encoding="utf-8")
  except Exception:
    return ""


def _is_relevant(path: Path) -> bool:
  if path.suffix != ".py":
    return False
  if path.name in SKIP_FILES:
    return False
  if any(part in SKIP_PATH_PARTS for part in path.parts):
    return False
  return True


def _snake_case(name: str) -> bool:
  return bool(re.fullmatch(r"[a-z][a-z0-9_]*", name))


def _validate_naming(path: Path) -> List[Violation]:
  violations: List[Violation] = []
  stem = path.stem
  if not _snake_case(stem):
    violations.append(Violation(
      "File Naming",
      f'"{path.name}" should follow snake_case for Django/Python modules.',
      "Naming & structure section",
    ))
  return violations


def _validate_structure(path: Path, content: str) -> List[Violation]:
  violations: List[Violation] = []
  parts = set(path.parts)
  in_mandatory = bool(parts.intersection(MANDATORY_DOCS))
  if not in_mandatory:
    return violations

  if not content.strip():
    return violations
  try:
    tree = ast.parse(content)
  except Exception:
    return violations

  for node in tree.body:
    if not isinstance(node, (ast.ClassDef, ast.AsyncFunctionDef, ast.FunctionDef)):
      continue

    name = node.name
    if name.startswith("_"):
      continue
    if not ast.get_docstring(node):
      violations.append(Violation(
        "Public API Documentation",
        f'{node.__class__.__name__} "{name}" should include a docstring.',
        "API contracts section",
      ))
      continue

    # Minimal convention checks for classes commonly used in Django directories.
    if "models" in parts and isinstance(node, ast.ClassDef) and not name.endswith("Model"):
      violations.append(Violation(
        "Model Naming",
        f'Class "{name}" in models/ should use PascalCase and end with "Model".',
        "Naming standards",
      ))
    if "serializers" in parts and isinstance(node, ast.ClassDef) and not name.endswith("Serializer"):
      violations.append(Violation(
        "Serializer Naming",
        f'Class "{name}" in serializers/ should end with "Serializer".',
        "Naming standards",
      ))
    if "views" in parts and isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) and not name.startswith("get_") and not name.startswith("post_") and not name.startswith("put_") and not name.startswith("patch_") and not name.startswith("delete_") and not name.startswith("create_"):
      violations.append(Violation(
        "View Handler Naming",
        f'View/handler function "{name}" should use REST verb prefixes where practical (get_, post_, ...).',
        "API naming",
      ))
    if "tasks" in parts and isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) and node.name.startswith("task_") is False:
      violations.append(Violation(
        "Task Naming",
        f'Task function "{name}" should be prefixed with "task_" for async/background jobs.',
        "Process standards",
      ))

  return violations


def _validate_headers(path: Path, content: str) -> List[Violation]:
  violations: List[Violation] = []
  if not content.strip():
    return violations
  if "TODO" in content.upper() and "# noqa: E266" not in content:
    for i, line in enumerate(content.splitlines(), 1):
      if "TODO" in line.upper():
        violations.append(Violation(
          "Work-In-Progress Marker",
          f"Line {i}: Remove TODO markers before finalizing this file.",
          "Quality gate",
        ))
        break
  return violations


def _run_checks(path: Path, content: str) -> List[Violation]:
  return _validate_naming(path) + _validate_structure(path, content) + _validate_headers(path, content)


def main() -> int:
  payload = _json_payload()
  ti = payload.get("tool_input", {})
  paths = _paths(payload)
  if not paths:
    return 0

  all_violations: List[tuple[Path, Violation]] = []
  for path_text in paths:
    path = Path(path_text)
    if not _is_relevant(path):
      continue
    content = _read_content(path, ti)
    if not content:
      continue
    for violation in _run_checks(path, content):
      all_violations.append((path, violation))

  if not all_violations:
    return 0

  message_lines = [
    "",
    "Django Coding Standards auto-check failed",
    "Please fix the following violations:",
    "",
  ]
  for idx, (path, violation) in enumerate(all_violations, 1):
    message_lines.append(f"[{idx}] {path}")
    message_lines.append(f"    rule: {violation.rule}")
    message_lines.append(f"    standard: {violation.standard}")
    message_lines.append(f"    detail: {violation.detail}")
    message_lines.append("")

  message = "\n".join(message_lines)
  print(message)
  print(message, file=sys.stderr)
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
