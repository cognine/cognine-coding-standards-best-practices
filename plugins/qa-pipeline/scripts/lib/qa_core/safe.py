"""Practical read limits for untrusted input documents (stdlib only).

Office/draw.io files are zip + XML. A hostile file can expand a lot (zip bomb, XML entity expansion), so every read goes
through these helpers: a size cap per part, no DTD/entity declarations, and a bounded zlib inflate."""
import os
import re as _re
import zlib
from xml.etree import ElementTree as ET

MAX_PART = 100 * 1024 * 1024   # largest single zip member / inflated stream we read
MAX_XML = 50 * 1024 * 1024


class UnsafeInput(ValueError):
    """The file is too large or contains constructs this plugin refuses to read."""


def zread(z, name, limit=MAX_PART):
    if z.getinfo(name).file_size > limit:
        raise UnsafeInput("zip member '%s' is too large to read" % name)
    return z.read(name)


def fromstring(data):
    raw = data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8", "ignore")
    if len(raw) > MAX_XML:
        raise UnsafeInput("xml part is too large to read")
    flat = raw.replace(b"\x00", b"").lower()   # UTF-16/32 text carries NUL bytes between letters
    if b"<!doctype" in flat or b"<!entity" in flat:             # anywhere in the part, not only in its first bytes (a hostile file can pad the head)
        raise UnsafeInput("xml with DOCTYPE/ENTITY declarations is not read")
    return ET.fromstring(raw)


def decompress(data, wbits=zlib.MAX_WBITS, limit=MAX_PART):
    d = zlib.decompressobj(wbits)
    out = d.decompress(data, limit + 1)
    if len(out) > limit:
        raise UnsafeInput("compressed stream expands beyond the allowed size")
    return out


_ASSISTANT_FILE = _re.compile(r"(?i)^(?:claude(?:\.local)?\.md|\.mcp\.json|\.claudeignore)$")
_ASSISTANT_DIR = _re.compile(r"(?i)^\.claude(?:-plugin)?$")


def is_assistant_config(name, is_dir=False):
    """Claude Code's own configuration (CLAUDE.md, CLAUDE.local.md, .mcp.json, .claudeignore, the .claude and .claude-plugin folders): instructions for the assistant, never
    project content, so it is never offered or read as an input when a project folder is scanned or expanded. A file the user names explicitly is not filtered here."""
    base = os.path.basename(str(name).rstrip("\\/"))
    return bool(_ASSISTANT_DIR.match(base) if is_dir else _ASSISTANT_FILE.match(base))


def is_excel_lock_file(name):
    """Excel's temporary owner file (`~$requirements.xlsx`, created while a workbook is open). Not a workbook: never listed or parsed. Deliberately narrow:
    only the `~$` prefix on an Excel extension, so no other file is excluded because of how its name starts."""
    base = os.path.basename(str(name))
    return base.startswith("~$") and os.path.splitext(base)[1].lower() in (".xlsx", ".xlsm", ".xlsb", ".xls")


# ---- literal secrets in free text (one definition for the data engine's redaction and the guardrail's detection) ------------------------------------------------
import re as _re                                              # noqa: E402

_SECRET_ASSIGN = _re.compile(
    r"(?P<k>\b[A-Za-z]*(?:pass(?:word|code|phrase)?|secret|token|api[ _-]?key|private[ _-]?key|ssn|credential|otp|pin)\b)"
    r"(?P<sep>\s*(?:[:=]|\bis\b|\bof\b)\s*|\s+(?=[\"']))(?P<v>\"[^\"]*\"|'[^']*'|[^\s,;]+)", _re.I)
_NOT_SECRET_VALUE = {"", "none", "null", "nil", "n/a", "na", "blank", "empty", "-", "--", "undefined", "not selected", "select",
                     "valid", "invalid", "correct", "incorrect", "wrong", "required", "set", "stored", "known", "available", "provided", "entered", "expired", "locked",
                     "missing", "wrapped", "hashed", "encrypted", "masked", "not", "the", "a", "an", "to", "and", "or"}


def _is_secret_match(m):
    v = m.group("v")
    bare = v.strip("'\"").rstrip(".")
    quoted = v[:1] in "'\""
    if "<env:" in v:                                           # already an environment reference
        return False
    if not quoted and (bare.lower() in _NOT_SECRET_VALUE or (_re.search(r"\b(?:is|of)\b", m.group("sep"), _re.I) and bare.isalpha() and bare.islower())):
        return False                                           # a word that only states a condition ("password is valid")
    return True


def redact_secrets(text):
    """Free text with every literal secret (`password is 'x'`, `token = abc`) replaced by an environment reference such as <env:PASSWORD>."""
    def sub(m):
        if not _is_secret_match(m):
            return m.group(0)
        v = m.group("v")
        quoted = v[:1] in "'\""
        return m.group("k") + m.group("sep") + "<env:" + _re.sub(r"[^A-Z0-9]+", "_", m.group("k").upper()).strip("_") + ">" + ("." if not quoted and v.endswith(".") else "")
    return _SECRET_ASSIGN.sub(sub, text or "")


def find_secrets(text):
    """The keys (`password`, `token`...) whose literal value appears in the text; empty when there is none."""
    return [m.group("k") for m in _SECRET_ASSIGN.finditer(text or "") if _is_secret_match(m)]
