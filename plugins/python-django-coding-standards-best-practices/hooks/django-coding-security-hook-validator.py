#!/usr/bin/env python3
"""Security-focused Django/PostToolUse checks."""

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


SKIP_PATH_PARTS = {".venv", "venv", "env", "migrations", "__pycache__"}
SECRET_HINTS = re.compile(r"(api[_-]?key|secret|password|token)\s*=", re.IGNORECASE)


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
    value = ti.get(key)
    if isinstance(value, str):
      values.append(value)
  raw_files = ti.get("files", [])
  if isinstance(raw_files, list):
    for item in raw_files:
      if isinstance(item, str):
        values.append(item)
      elif isinstance(item, dict):
        p = item.get("file_path") or item.get("path")
        if isinstance(p, str):
          values.append(p)
  uniq = []
  seen = set()
  for p in values:
    if p not in seen:
      seen.add(p)
      uniq.append(p)
  return uniq


def _skip(path: Path) -> bool:
  if path.suffix != ".py":
    return True
  if any(part in SKIP_PATH_PARTS for part in path.parts):
    return True
  return False


def _read_content(path: Path, ti: dict) -> str:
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


def _security_checks(path: Path, content: str) -> List[Violation]:
  out: List[Violation] = []
  if not content.strip():
    return out

  if SECRET_HINTS.search(content):
    out.append(Violation(
      "Secrets in Source",
      "Potential hardcoded secret-like assignment detected.",
      "Secret management",
    ))

  try:
    tree = ast.parse(content)
  except Exception:
    return out

  for node in ast.walk(tree):
    if isinstance(node, ast.Call):
      # os.system("...") / subprocess.*(..., shell=True)
      fn = _call_name(node.func)
      if fn in {"system", "popen", "run", "Popen"}:
        for kw in node.keywords:
          if kw.arg == "shell":
            literal = kw.value
            if isinstance(literal, ast.Constant) and literal.value is True:
              out.append(Violation(
                "Command Injection",
                "subprocess with shell=True increases injection risk.",
                "Secure subprocess usage",
              ))
      if fn in {"eval", "exec"}:
        out.append(Violation(
          "Command Injection Risk",
          f"{fn}() used. Avoid dynamic execution.",
          "Input execution safety",
        ))

      if fn == "loads" and getattr(getattr(node.func, "value", None), "id", None) == "pickle":
        out.append(Violation(
          "Deserialization Risk",
          "pickle.loads used; avoid untrusted pickles.",
          "Data safety",
        ))

      if fn == "load" and getattr(getattr(node.func, "value", None), "id", None) == "yaml":
        out.append(Violation(
          "Deserialization Risk",
          "yaml.load without safe loader can execute arbitrary objects.",
          "Deserialization safety",
        ))

  for i, line in enumerate(content.splitlines(), 1):
    low = line.lower()
    if "select " in low and "execute(" in low and ("%" in line or "f'" in line or 'f"' in line):
      out.append(Violation(
        "SQL Injection",
        f"Line {i}: SQL built by interpolation in DB execute path.",
        "Parameterized queries",
      ))
    if "csrf_exempt" in low:
      out.append(Violation(
        "Security Bypass",
        f"Line {i}: csrf_exempt present; use only for intentionally public endpoints with documented reason.",
        "CSRF controls",
      ))

  return out


def main() -> int:
  payload = _payload()
  ti = payload.get("tool_input", {})
  paths = _paths(payload)
  if not paths:
    return 0

  findings = []
  for path_text in paths:
    path = Path(path_text)
    if _skip(path):
      continue
    content = _read_content(path, ti)
    for v in _security_checks(path, content):
      findings.append(f"{path}: {v.rule} -> {v.detail} ({v.standard})")

  if not findings:
    return 0

  text = "\n".join(["", "Django security hook detected issues:", ""] + findings + [""])
  print(text)
  print(text, file=sys.stderr)
  return 2


if __name__ == "__main__":
  raise SystemExit(main())
