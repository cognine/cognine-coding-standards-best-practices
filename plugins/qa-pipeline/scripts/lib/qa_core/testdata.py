"""Test Data Generation & Validation engine.

Works directly from supplied test cases (any format, via records) plus optional requirement/spec/story text that states
constraints. It generates positive, negative and boundary data ONLY where a constraint is stated in the supplied
material. A field with no stated constraint and no supplied value is reported as `unsupported`, never filled with a
guess. Every dataset is mapped to its test case ID.
"""
import datetime
import hashlib
import json
import re

from .model import norm

FIELD_VAL = re.compile(r"(?P<f>[A-Za-z][A-Za-z0-9 _/-]{1,30}?)\s*[:=]\s*(?P<v>[^;\n|]+)")
STEP_FIELD = re.compile(r"\b(?:enter|type|input|fill(?: in)?|provide|select|choose|upload|set)\s+(?:a |an |the |valid |invalid |new |your )*(?P<f>[A-Za-z][A-Za-z ]{1,28}?)(?:\s+(?:field|in|into|as|with|to)\b|[.,;]|$)", re.I)
RANGE = re.compile(r"between\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)(?!\d|\.\d)(?!\s*(?:characters?|chars?|digits?)\b)", re.I)   # (?!\d|\.\d): the second number may not end inside a number, or "12 characters" backtracked to "1" and passed the lookahead (8..1)
MINMAX = re.compile(r"\b(min(?:imum)?|at least|max(?:imum)?|at most|no more than|up to|not exceed(?:ing)?)\b\s*(?:of\s*)?(-?\d+)\s*(characters?|chars?|digits?|items?|years?)?", re.I)
LENGTH = re.compile(r"(\d+)\s*(?:to|-|and)\s*(\d+)\s*(?:characters?|chars?|digits?)", re.I)
FORMAT = [("email", re.compile(r"\be-?mail\b", re.I)), ("phone", re.compile(r"\bphone|mobile\b", re.I)),
          ("date", re.compile(r"\bdate\b|dd/mm|mm/dd|yyyy", re.I))]
ENUM = re.compile(r"(?:one of|either|options?|allowed values?)\s*[:(]?\s*([A-Za-z0-9 ,/|'\"-]{3,80})", re.I)


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text or "") if s.strip()]


NO_DATA = re.compile(r"^\W*(?:none|n/?a|nil|not applicable|no (?:test )?(?:data|input|values?)(?: (?:is |are )?(?:needed|required|used|stated))?)\b", re.I)
_BAD_NAME_WORD = {"is", "are", "was", "were", "when", "if", "then", "because", "the", "a", "an", "and", "or", "to", "for", "each", "that", "which", "should", "must", "will", "can"}
DESC = (r"(?:non[- ]?blank|blank|empty|missing|none|null|whitespace(?:[- ]only)?|valid|invalid|too long|too short|existing|duplicate|unselected|"
        r"special characters?|expired)")
_SEG = re.compile(r"[;\n]|\.(?:\s|$)|\s+and\s+|,\s*", re.I)
_DESC_FIRST = re.compile(rf"^(?:an?|the|one|some)?\s*(?P<d>{DESC})\s+(?:value\s+)?(?:for\s+(?:the\s+)?)?(?P<f>[a-z][a-z ]{{0,24}})$", re.I)
_DESC_LAST = re.compile(rf"^(?P<f>[a-z][a-z ]{{0,24}}?)\s+(?:is\s+|=\s*|:\s*)?(?P<d>{DESC})$", re.I)
_NOT_A_FIELD = {"user", "users", "data", "value", "values", "input", "inputs", "one", "none", "it", "them", "each", "field", "fields", "button", "link", "page", "screen", "the",
                "other", "another", "same", "such", "valid", "invalid", "blank", "empty", "item", "items", "record", "records"}
ROLE_WORDS = ("administrator", "admin", "developer", "reviewer", "lead", "manager", "owner", "approver", "customer", "guest", "member", "author", "peer", "tester", "operator", "editor", "viewer", "user")
_COUNT = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_DESC_VALUE = {"blank": "", "empty": "", "missing": "", "unselected": "", "none": "None", "null": "null", "whitespace": "   ", "whitespace only": "   ", "whitespace-only": "   ",
               "non-blank": "<non-blank>", "nonblank": "<non-blank>", "non blank": "<non-blank>", "valid": "<valid>", "invalid": "<invalid>"}
SENSITIVE = re.compile(r"(pass(?:word|code|phrase)?|secret|token|api[ _-]?key|private[ _-]?key|ssn|credential|otp|\bpin\b)", re.I)
BLANK_TOKENS = {"", "none", "null", "nil", "n/a", "na", "blank", "empty", "-", "--", "undefined", "not selected", "select"}


def _clean_field(f):
    f = re.sub(r"\s+", " ", f).strip(" .:-").strip()
    words = f.lower().split()
    while words and words[0] in ("a", "an", "the", "one", "some", "for", "of"):
        words = words[1:]
    return " ".join(words)


def _good_field(f):
    w = f.lower().split()
    return bool(w) and len(w) <= 3 and not (set(w) & _BAD_NAME_WORD) and f.lower() not in _NOT_A_FIELD and not any(x in ROLE_WORDS or x in _COUNT for x in w) and not re.search(r"\d", f)


def _described_fields(text):
    """{field: value} from a test-data DESCRIPTION such as "Blank category; non-blank text." or "Category None; non-blank text.": a field is the noun the description attaches a
    blank / none / valid / invalid descriptor to. Nothing that is only a step object or a stray word is a field."""
    out = {}
    for seg in _SEG.split(text or ""):
        seg = seg.strip()
        if not seg:
            continue
        m = _DESC_FIRST.match(seg) or _DESC_LAST.match(seg)
        if not m:
            continue
        f, d = _clean_field(m.group("f")), re.sub(r"\s+", " ", m.group("d").lower())
        if _good_field(f) and d in _DESC_VALUE:
            out.setdefault(f, _DESC_VALUE[d])
    return out


def _fields_detail(case, context=()):
    """{field: (value or None, origin)}; origin = supplied (name: value in the case), described (a descriptor in the test data), step (a field named by a step AND evidenced elsewhere)."""
    found = {}
    data_text = (case.get("data") or "") + "\n" + (case.get("pre") or "")
    for m in FIELD_VAL.finditer(data_text):
        f, v = m.group("f").strip(), m.group("v").strip()
        # a word such as "None:" / "N/A:" / "Not applicable:" introduces a sentence saying there is no data: it is prose, not a field name
        if f.lower() in ("precondition", "preconditions", "note", "given", "none", "n/a", "na", "nil", "null", "not applicable", "no data", "no") or set(f.lower().split()) & _BAD_NAME_WORD:
            continue
        found[f] = (v, "supplied")
    if not NO_DATA.match(case.get("data") or "") and ":" not in (case.get("data") or ""):
        for f, v in _described_fields(case.get("data") or "").items():
            found.setdefault(f, (v, "described"))
    evidence = " ".join(str(case.get(k) or "") for k in ("data", "pre", "expected", "ac", "title", "text")).lower() + " " + " ".join(str(c).lower() for c in context)
    for m in STEP_FIELD.finditer(case.get("steps") or ""):
        raw = m.group("f").strip()
        f = _clean_field(raw)
        if not _good_field(f) or f.lower() in BLANK_TOKENS or re.fullmatch(DESC, f, re.I) or raw[:1].isupper() and len(raw.split()) > 1:
            continue                                                    # a value ("None"), a clause ("category for each") or a Title-Case button/option label is not a field
        stated_as_field = re.search(rf"\b{re.escape(f)}\s+(?:field|dropdown|drop-down|box|input|list)\b", (case.get("steps") or "").lower())
        if stated_as_field or re.search(rf"\b{re.escape(f.lower())}\b", evidence):
            found.setdefault(f, (None, "step"))
    return found


def fields_of(case, context=()):
    """{field: supplied value or None} from the case's own data/steps text."""
    return {f: v for f, (v, _o) in _fields_detail(case, context).items()}


def actors_of(case):
    """Roles / users the case needs, named in its test data (never credentials): [(placeholder, note)]. "A reviewer and a project lead." -> reviewer, lead; "Four users." -> user-1..user-4."""
    text = (case.get("data") or "")
    if not text.strip() or NO_DATA.match(text) or ":" in text:
        return []
    low = text.lower()
    roles = []
    for w in ROLE_WORDS:
        if re.search(rf"\b{w}s?\b", low) and not (w == "user" and any(r in low for r in ROLE_WORDS if r != "user")) and w not in roles:
            roles.append(w)
    count = re.match(r"\W*(one|two|three|four|five|six|an?|\d)\b", low)
    n = _COUNT.get(count.group(1)) if count and not count.group(1).isdigit() else (int(count.group(1)) if count else 1)
    if roles == ["user"] and n and 1 < n <= 6:
        roles = [f"user-{i}" for i in range(1, n + 1)]
    return [(r, f"role/user the case needs ({r}); a named synthetic fixture: credentials come from environment references, never from this file") for r in roles]


def _state_of(case):
    """The record state a case needs before it starts (its preconditions), when that is more than being signed in."""
    pre = (case.get("pre") or "").strip()
    if not pre or NO_DATA.match(pre):
        return None
    rest = re.sub(r"\b(?:the |a |an )?(?:\w+ )?(?:user|developer|reviewer|lead|peer|manager|admin\w*)\s+(?:is|are|has)\s+(?:signed|logged)\s*(?:in|on)\b\.?", "", pre, flags=re.I).strip(" .;")
    return rest or None


_CLAUSE_STOP = {"a", "an", "the", "of", "to", "in", "on", "for", "and", "or", "with", "by", "at", "as", "is", "are", "be", "each", "every", "any", "all", "per", "this", "that", "it",
                "field", "value", "values", "text", "entry", "input"}


def _key_words(field):
    """The words that identify a field: its name without stop-words and without the generic words (text, value, field ...) that every sentence contains."""
    words = [w for w in norm(field).split() if w not in _CLAUSE_STOP]
    return set(words) or ({w for w in norm(field).split() if w not in _CLAUSE_STOP - {"text", "value", "entry", "input"}} if len(norm(field).split()) == 1 else set())


def constraints_for(field, texts):
    """Constraints stated about `field` in the supplied texts. A sentence (clause) counts only when it contains EVERY identifying word of the field's name; shared small words
    ("for", "each", "the") and value words ("None") never attach a constraint to a field. Returns {} when nothing is stated."""
    key = _key_words(field)
    c = {}
    if not key or key <= BLANK_TOKENS:
        return c
    for text in texts:
        for s in (cl for sent in _sentences(text) for cl in re.split(r"\s*;\s*", sent) if cl.strip()):
            if not key <= set(norm(s).split()):
                continue
            r = RANGE.search(s)
            if r:
                c["range"] = (float(r.group(1)), float(r.group(2)))
            ln = LENGTH.search(s)
            if ln:
                c["length"] = (int(ln.group(1)), int(ln.group(2)))
            for m in MINMAX.finditer(s):
                kind = "min" if re.match(r"(?i)min|at least", m.group(1)) else "max"
                unit = (m.group(3) or "").lower()
                c[("len_" if unit.startswith(("char", "digit")) else "num_") + kind] = int(m.group(2))
            for name, rx in FORMAT:
                if rx.search(s) and name in norm(field).replace(" ", "") + " " + s.lower() and ("format" in s.lower() or "valid" in s.lower() or name in norm(field)):
                    c["format"] = name
            if re.search(r"\b(required|mandatory|must be (?:entered|provided|filled))\b", s, re.I) or BLANK_RULE.search(s):
                c["required"] = True
            if UNIQUE_RULE.search(s):
                c["unique"] = True
            e = ENUM.search(s)
            if e:
                vals = [v.strip(" '\"") for v in re.split(r"[,/|]| or ", e.group(1)) if v.strip(" '\"")]
                if len(vals) >= 2:
                    c["enum"] = vals[:10]
    return c


UNIQUE_RULE = re.compile(r"\b(must be unique|must be unique(?:ly)? (?:identified|named)|is unique|are unique|unique constraint|no duplicates?|duplicates? (?:are |is )?(?:not allowed|rejected|blocked|prevented)|(?:prevent|block|reject)\w* (?:a )?duplicates?)", re.I)
BLANK_RULE = re.compile(r"\b(blank|empty|none|null|missing|not selected|unselected)\b[^.\n]{0,60}\b(prevent\w*|cannot|can ?not|reject\w*|not allowed|blocked|invalid|required|disabled)\b"
                        r"|\b(prevent\w*|cannot|can ?not|reject\w*|not allowed|blocked|requires?|required)\b[^.\n]{0,60}\b(blank|empty|none|null|missing)\b", re.I)


def classify_supplied(value, c):
    """Category of a value that came WITH a test case, judged against the constraints the sources state for its field.
    A blank / None / N/A value for a field the sources say must not be blank is NEGATIVE (never positive)."""
    v = str(value).strip()
    if c.get("required") and v.lower() in BLANK_TOKENS:
        return "negative", "blank or None where the sources state the field is required: invalid submitted value"
    if "enum" in c and v and v.lower() not in {x.lower() for x in c["enum"]}:
        return "negative", "value is not in the allowed list stated by the sources"
    if "range" in c:
        try:
            if not (c["range"][0] <= float(v) <= c["range"][1]):
                return "negative", "value is outside the stated range"
        except ValueError:
            return "negative", "non-numeric value for a numeric field"
    if v.lower() in BLANK_TOKENS:
        return "described", "the case describes a blank / None value; the sources state no rule that makes it invalid, so its validity is not established"
    if v.startswith("<env:"):                                    # a secret already replaced by an environment reference: its real value is not known here, so nothing can be checked
        return "positive", "value supplied with the test case"
    bad = _violated(v, c)
    if bad:
        return "negative", bad
    if c.get("format") == "phone":
        return "described", "the sources state a phone format but no pattern, so the supplied value cannot be checked: its validity is not established"
    return "positive", "value supplied with the test case"


def _violated(v, c):
    """The first stated constraint (length, number limit, format) a supplied value breaks, or None. Only constraints the sources state are applied."""
    lo, hi = c.get("length", (c.get("len_min"), c.get("len_max")))
    if lo is not None and len(v) < lo:
        return f"shorter than the stated minimum length ({lo} characters): invalid submitted value"
    if hi is not None and len(v) > hi:
        return f"longer than the stated maximum length ({hi} characters): invalid submitted value"
    for k, below in (("num_min", True), ("num_max", False)):
        if k in c:
            try:
                n = float(v)
            except ValueError:
                continue                                         # a non-numeric value says nothing about a number limit the sources attach to a count or a field name
            if (n < c[k]) if below else (n > c[k]):
                return ("below the stated minimum" if below else "above the stated maximum") + f" ({c[k]}): invalid submitted value"
    if c.get("format") == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", v):
        return "not a well-formed email address, which the sources require: invalid submitted value"
    if c.get("format") == "date" and not _is_date(v):
        return "not a valid date, which the sources require: invalid submitted value"
    return None


def _is_date(v):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            datetime.datetime.strptime(v, fmt)
            return True
        except ValueError:
            continue
    return False


def _inside(out, value, note):
    """A valid boundary neighbour (min+1, max-1), added only when no dataset of the field already holds that value (a narrow range has no separate neighbour)."""
    if all(v != value for _cat, v, _note in out):
        out.append(("boundary", value, note))


def _gen(field, c, supplied):
    """Datasets for one field from its constraints. Each: (category, value, note)."""
    out = []
    if supplied:
        cat, why = classify_supplied(supplied, c)
        out.append((cat, supplied, why if cat in ("negative", "described") else "value supplied with the test case"))
    if "range" in c:
        lo, hi = c["range"]
        step = 1 if float(lo).is_integer() and float(hi).is_integer() else 0.01
        mid = (lo + hi) // 2 if float(lo).is_integer() and float(hi).is_integer() else (lo + hi) / 2         # an integer range gets an integer value
        out += [("positive", _n(mid), "inside the stated range"), ("boundary", _n(lo), "lower bound"), ("boundary", _n(hi), "upper bound"),
                ("boundary", _n(lo - step), "just below the lower bound (invalid)"), ("boundary", _n(hi + step), "just above the upper bound (invalid)")]
        _inside(out, _n(lo + step), "just above the lower bound (valid)")          # min+1 and max-1: the valid neighbours of each bound (six-point analysis: min-1 .. max+1)
        _inside(out, _n(hi - step), "just below the upper bound (valid)")
        out.append(("negative", "abc", "non-numeric value for a numeric field"))
    for k, label in (("num_min", "minimum"), ("num_max", "maximum")):
        if k in c and "range" not in c:
            v = c[k]
            out += [("boundary", v, f"at the stated {label}"), ("boundary", v - 1 if k == "num_min" else v + 1, f"beyond the stated {label} (invalid)")]
            _inside(out, v + 1 if k == "num_min" else v - 1, f"just inside the stated {label} (valid)")
    lo, hi = c.get("length", (c.get("len_min"), c.get("len_max")))
    if lo is not None:
        out += [("boundary", _fill(lo), f"{lo} characters (minimum)")]
        if lo > 0:
            out.append(("boundary", _fill(lo - 1), f"{lo - 1} characters (below minimum, invalid)"))
        if hi is None or lo + 1 < hi:
            _inside(out, _fill(lo + 1), f"{lo + 1} characters (just above minimum, valid)")
    if hi is not None:
        out += [("boundary", _fill(hi), f"{hi} characters (maximum)"), ("boundary", _fill(hi + 1), f"{hi + 1} characters (above maximum, invalid)")]
        if hi - 1 > (lo if lo is not None else 0):
            _inside(out, _fill(hi - 1), f"{hi - 1} characters (just below maximum, valid)")
    if "enum" in c:
        out += [("positive", v, "allowed value") for v in c["enum"][:3]] + [("negative", "Not-A-Listed-Value", "value outside the allowed list")]
    if c.get("format") == "email":
        out += [("positive", "qa.user@example.com", "well-formed email"), ("negative", "user@", "malformed email"), ("negative", "user.example.com", "missing @")]
    if c.get("format") == "date":
        out += [("positive", "2026-01-15", "ISO date"), ("negative", "2026-13-45", "impossible date"), ("negative", "not a date", "non-date text")]
    if c.get("required"):
        out.append(("negative", "", "empty value for a required field"))
        out.append(("negative", "   ", "whitespace only for a required field (the sources say a blank value is invalid)"))
        if not supplied or str(supplied).strip().lower() not in BLANK_TOKENS - {""}:
            out.append(("negative", "None", "'None' selected or entered where the sources require a real value"))
    if c.get("unique"):                                  # the sources require uniqueness: re-submit a value that exists. Only a value that is already known is used; none is invented.
        known = next((v for cat, v, _ in out if cat == "positive" and str(v).strip()), None)
        if known is None and supplied and classify_supplied(supplied, c)[0] == "positive":
            known = supplied
        if known is not None:
            out.append(("negative", known, "duplicate: the same value submitted a second time (the sources require this value to be unique)"))
    return out


MAX_GENERATED_LENGTH = 256


def _fill(n):
    """A string of n characters, capped so that a huge stated maximum does not produce a huge value."""
    return "a" * min(n, MAX_GENERATED_LENGTH)


def _n(v):
    return int(v) if float(v).is_integer() else round(v, 4)


GENERIC_FILLERS = {"abc", "Not-A-Listed-Value", "user@", "user.example.com", "2026-01-15", "2026-13-45", "not a date", "qa.user@example.com"}   # technique fillers, not values the sources state


def _redact(field, supplied):
    """A secret-like field never keeps its literal value in the dataset file: it becomes an environment reference."""
    if supplied and SENSITIVE.search(field):
        return "<env:" + re.sub(r"[^A-Z0-9]+", "_", field.upper()).strip("_") + ">"
    return supplied


from .safe import redact_secrets as _redact_text   # noqa: E402 - the one definition of a literal secret lives in safe.py (the guardrail detects with the same rule)


class _Rows(list):
    """The datasets of one run. Ids are TD-nnn; a row that an earlier (existing) dataset set already has keeps that id and new rows continue above the highest existing id."""

    def __init__(self, existing=()):
        super().__init__()
        self.known = {}
        top = 0
        for d in existing or ():
            if not isinstance(d, dict) or not d.get("id"):
                continue
            self.known.setdefault(self.key(d.get("testCase"), d.get("field"), d.get("category"), d.get("value")), str(d["id"]))
            m = re.fullmatch(r"TD-(\d+)", str(d["id"]))
            top = max(top, int(m.group(1)) if m else 0)
        self.top, self.used = top, set()

    @staticmethod
    def key(case_id, field, cat, val):
        return (str(case_id), str(field).strip().lower(), str(cat), json.dumps(val, sort_keys=True, default=str))

    def new_id(self, case_id, field, cat, val):
        i = self.known.get(self.key(case_id, field, cat, val))
        if i and i not in self.used:
            self.used.add(i)
            return i
        reserved = set(self.known.values())
        while True:
            self.top += 1
            i = f"TD-{self.top:03d}"
            if i not in self.used and i not in reserved:
                self.used.add(i)
                return i


def _fingerprint(case):
    """A short hash of what a case states (title, steps, expected, preconditions, data, criteria): when it changes, the datasets made from it are stale."""
    raw = json.dumps([case.get(k) for k in ("id", "title", "steps", "expected", "pre", "data", "ac", "text")] + [case.get("apiFields")], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _row(datasets, case_id, field, cat, val, note, c, basis=None, **extra):
    new_id = datasets.new_id(case_id, field, cat, val) if isinstance(datasets, _Rows) else f"TD-{len(datasets) + 1:03d}"
    datasets.append({"id": new_id, "testCase": case_id, "field": field, "category": cat, "value": val, "note": note,
                     "constraints": {str(k): v for k, v in c.items()},
                     "basis": basis or ("generic-technique" if val in GENERIC_FILLERS else "supplied" if note.startswith("value supplied") else "stated-constraint"), **extra})


def generate(cases, context_texts=(), existing=None, source_cases=None):
    """cases: test-case records. context_texts: text of requirements/specs/stories that may state constraints.
    existing: datasets already in an approved / earlier draft: a row that is already there keeps its id, new ids continue above the highest one.
    source_cases: {file, sha256} of the test-case input, recorded on the result and on every row (staleness compares it). Records of another type are never test cases:
    when the input holds none, the result says so (`noTestCases`) and is not complete; nothing is invented from requirements."""
    cases = [c for c in cases if c.get("type", "test-case") == "test-case"]
    if not cases:
        return {"datasets": [], "unsupported": [], "noDataNeeded": [], "openQuestions": [], "noTestCases": True,
                "error": "no test cases in the input: test data is generated from test cases, not from requirements or other records", "sourceCases": source_cases,
                "validation": {"cases": 0, "casesWithData": 0, "casesNeedingNoData": 0, "casesCovered": 0, "coverage": "0/0", "casesWithoutData": [], "unexplainedGaps": [], "limited": [], "orphanDatasets": [],
                               "complete": False, "completeNote": "not complete: the input contains no test cases"}}
    datasets, unsupported, per_case, no_data = _Rows(existing), [], {}, {}
    for case in cases:
        if case.get("apiFields"):                      # API operation: fields and constraints are exactly those the document states
            _api_case(case, datasets, unsupported, per_case)
            continue
        links = list(case.get("links") or [])
        merged = {}
        for f, (v, origin) in _fields_detail(case, context_texts).items():     # the same field named twice is ONE field; a supplied value wins over None
            k = f.strip().lower()
            if k not in merged or (merged[k][1] is None and v is not None):
                merged[k] = (f, v, origin)
        texts = [case["text"], case["steps"], case["expected"], case["pre"], case["data"], case["ac"]] + list(context_texts)
        made = 0
        for f, supplied, origin in merged.values():
            c = constraints_for(f, texts)
            supplied = _redact(f, supplied)
            rows = _gen(f, c, supplied)
            if not rows:
                unsupported.append({"testCase": case["id"], "field": f, "reason": "no value and no stated constraint: data was not invented"})
            for cat, val, note in rows:
                basis = "env-reference" if str(val).startswith("<env:") else ("case-description" if origin == "described" and val == supplied else None)
                _row(datasets, case["id"], f, cat, val, note, c, basis=basis, links=links)
                made += 1
        for role, note in actors_of(case):
            _row(datasets, case["id"], "actor", "actor", role, note, {}, basis="case-description", links=links)
            made += 1
        st = _state_of(case)
        if st:
            st = _redact_text(st)
            _row(datasets, case["id"], "precondition", "state", st, "record state the case needs before it starts, as the case states it: set up as a named synthetic record", {}, basis="case-description", links=links)
            made += 1
        if not made and not merged:
            if NO_DATA.match(case.get("data") or ""):
                no_data[case["id"]] = "the case states it needs no data: \"" + (case.get("data") or "").strip()[:80] + "\""
            else:
                unsupported.append({"testCase": case["id"], "reason": "no input fields or data could be identified in the case text"})
        per_case[case["id"]] = made
    seen, uniq = set(), []
    for u in unsupported:
        k = (u.get("testCase"), str(u.get("field", "")).lower(), u.get("reason"))
        if k not in seen:
            seen.add(k)
            uniq.append(u)
    fp = {c["id"]: _fingerprint(c) for c in cases}
    for d in datasets:
        d["sourceTestData"] = fp.get(d["testCase"])
        if source_cases:
            d["sourceCases"] = dict(source_cases)
    return {"sourceCases": source_cases, "datasets": list(datasets), "unsupported": uniq, "noDataNeeded": [{"testCase": k, "reason": v} for k, v in sorted(no_data.items())],
            "openQuestions": _questions(uniq), "validation": validate(cases, datasets, uniq, no_data)}


def _questions(unsupported):
    """One open question per distinct unsupported field (or per case with no identifiable data): unsupported items reach the consolidated question list."""
    out, seen = [], set()
    for u in unsupported:
        key = str(u.get("field") or u["testCase"]).lower()
        if key in seen:
            continue
        seen.add(key)
        q = (f"Which values (or which constraint) apply to the field '{u['field']}' (test case {u['testCase']})? The sources state none, so no data was invented." if u.get("field")
             else f"Test case {u['testCase']} needs data but states no field or value. What data should it use?")
        out.append({"id": f"TDQ-{len(out) + 1:02d}", "question": q, "kind": "missing-test-data", "askWho": "Product Owner / business analyst", "status": "open", "source": u["testCase"]})
    return out


def schema_constraints(f):
    """Map a stated JSON-schema field to the engine's constraint keys. Only keys the schema actually contains are produced."""
    s, c = f.get("constraints", {}), {}
    if f.get("required"):
        c["required"] = True
    if "minLength" in s:
        c["len_min"] = int(s["minLength"])
    if "maxLength" in s:
        c["len_max"] = int(s["maxLength"])
    if "minimum" in s and "maximum" in s:
        c["range"] = (float(s["minimum"]), float(s["maximum"]))
    elif "minimum" in s:
        c["num_min"] = int(s["minimum"])
    elif "maximum" in s:
        c["num_max"] = int(s["maximum"])
    if isinstance(s.get("enum"), list) and len(s["enum"]) >= 2:
        c["enum"] = [str(v) for v in s["enum"]][:10]
    if s.get("format") in ("email", "date"):
        c["format"] = s["format"]
    return c


def _api_case(case, datasets, unsupported, per_case):
    made = 0
    for f in case["apiFields"]:
        c = schema_constraints(f)
        supplied = _redact(f["name"], None if f.get("example") in (None, "") else str(f["example"]))
        rows = _gen(f["name"], c, supplied)
        if not rows:
            unsupported.append({"testCase": case["id"], "field": f["name"], "reason": "the API description states no example and no constraint for this field: data was not invented"})
        for cat, val, note in rows:
            _row(datasets, case["id"], f["name"], cat, val, note, c, basis="env-reference" if str(val).startswith("<env:") else None, source="api-description")
            made += 1
    per_case[case["id"]] = made


def validate(cases, datasets, unsupported, no_data=None):
    """Completeness. A case is covered when it has data, or states explicitly that it needs none (`no_data`, with its own words as the reason). A case with neither is a gap:
    being listed as `unsupported` explains the gap but does not close it, so `complete` is false until every case is covered."""
    no_data = no_data or {}
    ids = {c["id"] for c in cases}
    have = {}
    for d in datasets:
        have.setdefault(d["testCase"], set()).add(d["category"])
    gaps = [{"testCase": i, "problem": "no data generated"} for i in sorted(ids) if i not in have and i not in no_data]
    missing_neg = [{"testCase": i, "problem": "only positive data (no stated constraint to derive negative data)"}
                   for i, cats in sorted(have.items()) if cats == {"positive"}]
    orphan = [d["id"] for d in datasets if d["testCase"] not in ids]
    covered = len([i for i in ids if i in have or i in no_data])
    return {"cases": len(ids), "casesWithData": len([i for i in ids if i in have]), "casesNeedingNoData": len(no_data), "casesCovered": covered,
            "coverage": f"{covered}/{len(ids)}", "casesWithoutData": gaps, "unexplainedGaps": gaps, "limited": missing_neg, "orphanDatasets": orphan,
            "complete": not gaps and not orphan and not missing_neg,
            "completeNote": "not complete: every case needs data or an explicit statement that it needs none, and a case with only positive data is limited" if gaps or missing_neg or orphan else ""}
