"""Normalized artifact model shared by the resolver, adapters and every engine.

An artifact is a plain dict (JSON-serializable):
{
  "id": "ART-001", "name": "...", "origin": {"kind": "file|url|text", "path"|"url": "..."},
  "format": "xlsx", "artifactType": "requirements|user-stories|test-cases|test-data|ui-design|architecture|...",
  "status": {"stage": "...", "ok": bool, "limitations": [..], "alternatives": [..]},
  "units":  [ {"ref": {"sheet": "S", "row": 3}, "kind": "text|row|element|component|connection", "text": "...", "data": {...}} ],
  "tables": [ {"ref": {"sheet": "S"}, "headers": [...], "rows": [[...]]} ],
  "meta": {...}
}
Nothing here invents content: an adapter that cannot read a source says so in status.limitations.
"""
import hashlib
import re

STATUS_EXTRACTED = "EXTRACTED"          # file/text content was read and normalized
STATUS_NEEDS_VISUAL = "NEEDS_VISUAL_ANALYSIS"  # content is pixels: Claude must look at it; nothing was extracted
STATUS_UNSUPPORTED = "UNSUPPORTED"      # cannot be parsed here; alternatives are listed
STATUS_BROWSER = "BROWSER_REQUIRED"     # URL: only Claude-in-Chrome can open it
STATUS_ERROR = "ERROR"
# Remote retrieval outcomes. 401 (no/invalid/expired credential) and 403 (credential accepted, not allowed) are different failures and stay different.
STATUS_AUTH = "AUTH_REQUIRED"           # 401, or no credential configured for a source that needs one
STATUS_FORBIDDEN = "PERMISSION_DENIED"  # 403: the credential works but may not read this source
STATUS_METADATA = "METADATA_ONLY"       # only names/identifiers were obtained: never counted as read content
STATUS_INACCESSIBLE = "INACCESSIBLE"    # not found, unreachable, blocked or too large

# status.retrieval (optional, additive): how much of the source was actually obtained.
RETRIEVAL = ("COMPLETE", "PARTIAL", "METADATA_ONLY", "INACCESSIBLE", "UNSUPPORTED", "AUTH_REQUIRED", "PERMISSION_DENIED")

_counter = {"n": 0}


def next_id(prefix="ART"):
    _counter["n"] += 1
    return f"{prefix}-{_counter['n']:03d}"


def reset_ids():
    _counter["n"] = 0


def new_artifact(name, origin, fmt, artifact_type="unknown", assign_id=True):
    """assign_id=False leaves the id empty: used when the caller already holds the id allocated for this input (a cache hit or a fetched source)."""
    return {"id": next_id() if assign_id else "", "name": name, "origin": origin, "format": fmt, "artifactType": artifact_type,
            "status": {"stage": STATUS_EXTRACTED, "ok": True, "limitations": [], "alternatives": []},
            "units": [], "tables": [], "meta": {}}


def limit(art, message, alternatives=(), stage=None, ok=None):
    art["status"]["limitations"].append(message)
    for alt in alternatives:
        if alt not in art["status"]["alternatives"]:
            art["status"]["alternatives"].append(alt)
    if stage:
        art["status"]["stage"] = stage
    if ok is not None:
        art["status"]["ok"] = ok
    return art


def retrieval_of(art):
    """How much of the source was really obtained. Explicit `status.retrieval` wins; otherwise it is derived from the stage, so every
    artifact (local files included) answers the same question without any adapter having to be changed."""
    st = art["status"]
    if st.get("retrieval"):
        return st["retrieval"]
    stage = st["stage"]
    if stage == STATUS_EXTRACTED:
        return "PARTIAL" if st["limitations"] else "COMPLETE"
    # a link that was only classified, or an image that was only registered (size, hash), delivered no content: never COMPLETE or PARTIAL
    return {STATUS_BROWSER: "METADATA_ONLY", STATUS_NEEDS_VISUAL: "METADATA_ONLY", STATUS_UNSUPPORTED: "UNSUPPORTED", STATUS_AUTH: "AUTH_REQUIRED", STATUS_FORBIDDEN: "PERMISSION_DENIED", STATUS_METADATA: "METADATA_ONLY",
            STATUS_INACCESSIBLE: "INACCESSIBLE", STATUS_ERROR: "INACCESSIBLE"}.get(stage, "INACCESSIBLE" if not st["ok"] else "PARTIAL")


def add_unit(art, text, ref=None, kind="text", /, **data):   # positional-only: a data column called "kind"/"text"/"ref" must not collide
    text = (text or "").strip()
    if not text and not data:
        return None
    unit = {"ref": ref or {}, "kind": kind, "text": text}
    if data:
        unit["data"] = data
    art["units"].append(unit)
    return unit


# ---- unreadable characters (U+FFFD, shown as a question mark in a diamond): the source was saved or converted with the wrong encoding, so the real character is gone ----
_LOST = "\ufffd+"                                                  # one lost character often leaves several marks in a row
_REPAIRS = (                                                       # in order; each names what the lost character can only have been from where it stands
    (re.compile(r"(?<=[A-Za-z])" + _LOST + r"(?=(?:s|t|re|ll|ve|d|m)\b)"), "'"),                            # customer?s, don?t
    (re.compile(r"(?<!\w)" + _LOST + r"(?=[A-Za-z])([^\ufffd\n]{1,120}?)(?<=[\w.,!?)])" + _LOST + r"(?!\w)"), r'"\1"'),       # ?Return approved?
    (re.compile(r"(?<=s)" + _LOST + r"(?=\s+[a-z])"), "'"),                                                # customers? returns
    (re.compile(r"(?<=\d)(\s?)" + _LOST + r"(?=[CF]\b)"), "\\1\u00b0"),                                     # 25?C
    (re.compile(r"^\s*" + _LOST + r"\s+(?=\S)"), ""),                                                     # a bullet mark before the text
)
_LOST_AMOUNT = re.compile(r"(?<![\w\ufffd])" + _LOST + r"(?=\d)|(?<=\d)" + _LOST + r"(?![\w\ufffd]|\s+\d)")    # ?50: a currency or unit sign; never a minus
_LOST_LETTER = re.compile(r"(?<=[A-Za-z])" + _LOST + r"(?=[A-Za-z])")                                       # caf?s, work?item: a letter or a dash, nobody can tell
_LOST_ANY = re.compile(_LOST)


def repair_text(text, doubtful=None):
    """`text` without U+FFFD marks: an apostrophe, quotation mark, degree sign or bullet where only that fits, otherwise a dash. A sign lost next to an amount is dropped, never turned into a minus.
    Each place whose real character cannot be told is added to the `doubtful` list, so the reader can be told to check the source."""
    if not isinstance(text, str) or "\ufffd" not in text:
        return text
    for rx, to in _REPAIRS:
        text = rx.sub(to, text)
    for rx, to in ((_LOST_AMOUNT, ""), (_LOST_LETTER, "-")):
        if doubtful is not None:
            doubtful += [text[max(0, m.start() - 20):m.end() + 20].replace("\ufffd", "_").strip() for m in rx.finditer(text)]
        text = rx.sub(to, text)
    return _LOST_ANY.sub("-", text)


def repair_artifact(art):
    """Every text of an extracted artifact (units, their references and data, tables) without unreadable characters. Done once, where content enters, so no engine or report has to."""
    doubtful = []

    def walk(o):
        if isinstance(o, str):
            return repair_text(o, doubtful)
        if isinstance(o, dict):
            return {repair_text(k): walk(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return type(o)(walk(v) for v in o)
        return o
    for key in ("units", "tables"):
        art[key] = walk(art.get(key) or [])
    places = list(dict.fromkeys(doubtful))
    if places:
        limit(art, f"{len(places)} place(s) hold a character that was already unreadable in the source and could not be worked out (for example \"{places[0]}\"): check them in the original document",
              ["export the document again as UTF-8, DOCX or PDF"])
    return art


def decode_bytes(raw):
    """Text of a file whose encoding is not declared: UTF-16 only when the file shows it (a byte-order mark, or every other byte zero; most even-length Windows text would otherwise
    decode as UTF-16 nonsense), else UTF-8, then Windows-1252."""
    encodings = ["utf-8-sig", "cp1252"]
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings.insert(0, "utf-16")
    elif raw.count(b"\x00") * 4 > len(raw):
        encodings.insert(0, "utf-16-be" if raw[::2].count(b"\x00") > raw[1::2].count(b"\x00") else "utf-16-le")
    for enc in encodings:
        try:
            return raw.decode(enc)
        except UnicodeError:
            continue
    return raw.decode("cp1252", "replace")


def sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def norm(text):
    """Lower-case, punctuation-free token string used by all similarity checks."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())).strip()
