"""Typed records extracted from normalized artifacts, used by dedup, traceability and test-data engines.

A record: {"id", "type", "title", "text", "fields": {...}, "ref": {...}, "artifact": "ART-001", "source": "<file>"}.
Types: requirement, user-story, acceptance-criterion, specification, test-scenario, test-case, test-data,
playwright-test, ui-element, component, connection, execution-result, statement, and (single-column fallback only) metadata and unclassified:
those two are kept as evidence with the reason in fields["interpretation"] and are never counted as requirement statements.
Column mapping is by header synonyms, never by fixed file names, so any Excel/CSV/JSON/DOCX table works.
"""
import json
import re

from . import casesteps
from .model import norm

SYN = {
    "id": ["id", "requirement id", "req id", "story id", "test case id", "testcase id", "tc id", "scenario id", "case id",
           "feature id", "pbi id", "work item id", "dataset id", "data id", "key", "ref",
           "rule id", "business rule id", "br id", "rule no", "rule number", "requirement no", "requirement number", "req no", "req #", "outcome id", "flow id"],
    "title": ["title", "name", "summary", "test case title", "test case name", "scenario", "scenario title", "feature", "story title", "test name"],
    "text": ["description", "requirement", "requirement text", "user story", "story", "statement", "details", "detail", "objective", "text", "content", "business rule", "rule", "rule text", "rule description"],
    "steps": ["step action", "steps", "test steps", "procedure", "actions", "step", "test step"],
    "expected": ["step expected", "expected result", "expected results", "expected", "expected outcome", "outcome", "then"],
    "pre": ["preconditions", "precondition", "pre-requisites", "prerequisites", "given"],
    "data": ["test data", "testdata", "data", "input", "inputs", "input data", "value", "values"],
    "ac": ["acceptance criteria", "acceptance criterion", "ac", "criteria"],
    "priority": ["priority", "severity"],
    "links": ["requirement", "linked requirement", "linked requirements", "requirement ids", "req ids", "source reqs", "source requirements",
              "traces to", "covers", "related requirement", "related requirements", "linked story", "story ids", "feature id", "scenario id", "test case ids", "test cases", "linked test cases", "tc ids", "parent"],
    "kind": ["type", "category", "data type", "kind", "class"],
}
# An ID is either one of the common short forms (with an optional space/underscore, any case) or ANY upper-case prefix joined to a number by a hyphen (LN-01, CB-REQ-001, SMS-2, DEC-1):
# a document's own ID scheme is never a fixed list. Well-known non-ID tokens (UTF-8, ISO-8601, HTTP-2 ...) are excluded.
_ID_COMMON = r"(?:REQ|FR|NFR|BR|US|PBI|AC|FEAT|TS|SC|TC|TD|DS|OQ|DB)[-_ ]?\d+(?:[-_.]\d+)*"
_ID_ANY = (r"(?-i:(?!(?:UTF|ISO|HTTPS?|SHA|TLS|SSL|RFC|IEEE|WCAG|COVID|AES|RSA|MD|IPV|ASCII|GDPR|HIPAA|PCI|SOC|OWASP|NIST|ECMA|IEC)-)"
           r"[A-Z][A-Z0-9]{1,7}(?:-[A-Z][A-Z0-9]{0,7})*-\d+(?:[-_.]\d+)*)")
REQ_ID = re.compile(rf"\b(?:{_ID_COMMON}|{_ID_ANY})\b", re.I)
GEN_ID = re.compile(r"^ART-\d+", re.I)      # an ID the plugin generated for a row that carries no business ID of its own


def is_generated_id(i):
    """True for plugin-generated IDs (ART-001-<tag>-R2). They identify a row inside one document only and must never be used to link records of different documents."""
    return bool(GEN_ID.match(str(i or "").strip()))


def gen_id(art, suffix):
    """A generated ID that cannot collide across documents: the run's artifact id plus a short tag from the document's own name and checksum."""
    import hashlib
    tag = hashlib.sha1(f"{art.get('name', '')}|{art.get('sha256', '')}|{art.get('id', '')}".encode("utf-8", "ignore")).hexdigest()[:4]
    return f"{art['id']}-{tag}-{suffix}"


MODAL = re.compile(r"\b(shall|must|should|will|needs? to|has to|required to|can|may)\b", re.I)
# A requirement written as an instruction ("Capture the start time", "Add Client Review to the dropdown", "Allow multiple requests") states an obligation without a modal verb.
IMPERATIVE = re.compile(r"^\W*(?:(?:also|please)\s+)?(?:capture|add|provide|allow|enable|rename|improve|assign|show|display|record|track|log|store|send|notify|support|include|create|remove|restrict|prevent|validate|change|update|replace|ensure|make|permit|prompt|require|apply|highlight|hide|sort|filter|export|import|calculate|generate|attach|upload|persist|trigger|delete|merge|group|limit|block|disable|reuse|expose|maintain|retain|preserve)\b", re.I)


def states_obligation(text):
    """True when the text states what the system must do: a modal verb (shall, must, should ...) or an instruction-style sentence (Capture ..., Add ..., Allow ...). A question never does."""
    t = str(text or "").strip()
    if not t or t.endswith("?"):
        return False
    return bool(MODAL.search(t) or any(IMPERATIVE.match(p) for p in re.split(r"(?<=[.;:])\s+|\s+\|\s+", t)))


# Behaviour that is described rather than demanded: a step the person performs ("Click Save", "Select a category", "Enter the amount") or what the system does in response ("Status moves to X",
# "the form appears", "the next stage unlocks automatically", "you receive a message"). It has no modal verb, so `states_obligation` misses it, yet a tester needs it. Read from the form of
# the sentence (an interaction verb opening it, or a subject that is a thing of the system followed by a verb of change), never from one document's words.
_USER_STEP = re.compile(r"^\W*(?:(?:then|next|finally|also|now)\s+)?(?:click|tap|press|select|choose|pick|enter|type|fill in|fill out|set|open|close|check|tick|untick|read|review|verify|confirm|"
                        r"submit|save|upload|download|attach|drag|drop|scroll|navigate|go to|switch|sign in|log in|log out|search|filter|sort|expand|collapse|repeat|find|locate|start|begin|"
                        r"resubmit|reopen|approve|reject|cancel|assign|reassign|apply|run|launch|copy|paste|export|import|print)\b", re.I)
_SYSTEM_RESPONSE = re.compile(r"(?:\b(?:moves?|changes?|goes back|returns?|becomes?|turns?|switches|transitions?|unlocks?|locks?|clears?|appears?|opens?|shows?|displays?|disappears?|updates?|refreshes|"
                              r"redirects?|navigates?)\b(?!\s+(?:to\s+)?you\b.*\bwhen\b)|\bis\s+(?:now\s+)?(?:sealed|blocked|locked|unlocked|notified|created|updated|saved|sent|disabled|enabled|shown|hidden|"
                              r"closed|opened|assigned|recorded|logged|tagged|greyed out)\b|\bare\s+(?:now\s+)?(?:sealed|blocked|locked|unlocked|notified|created|updated|saved|sent|disabled|enabled|closed|tagged)\b|"
                              r"\byou\s+(?:will\s+)?(?:receive|get|see)\b|\bautomatically\b|\bis\s+notified\b)", re.I)
# Verbs of what a business or system DOES (present tense or passive), used together with a subject: "Shoppers earn points", "Points expire after a year", "The gateway authorises the card".
# General English behaviour verbs, not any one domain's words; a sentence that has one and sits outside a background section is behaviour to build.
_DOES = re.compile(r"\b(?:earns?|expires?|expired|exchanges?|exchanged|adjusts?|adjusted|adds?|added|receives?|received|calculates?|calculated|sends?|sent|deducts?|deducted|charges?|charged|"
                   r"applies|applied|awards?|awarded|redeems?|redeemed|issues?|issued|generates?|generated|creates?|created|deletes?|deleted|removes?|removed|assigns?|assigned|approves?|approved|"
                   r"rejects?|rejected|publishes|published|consumes?|consumed|reserves?|reserved|calls?|called|validates?|validated|records?|recorded|logs?|logged|stores?|stored|cancels?|cancelled|"
                   r"canceled|confirms?|confirmed|authori[sz]es?|authori[sz]ed|encrypts?|encrypted|responds?|delivers?|delivered|dispatch(?:es|ed)|routes?|routed|forwards?|forwarded|"
                   r"releases?|released|sync(?:s|ed)|synchroni[sz]es?|retries|retried|rejects?|declines?|declined|notif(?:y|ies|ied)|informs?|informed|requires?|required|expects?|accepts?|accepted|"
                   r"allows?|allowed|prevents?|prevented|blocks?|blocked|triggers?|triggered|starts?|stops?|completes?|completed|processes|processed|pays?|paid|refunds?|refunded)\b", re.I)
_CONDITIONAL = re.compile(r"^\W*(?:once|when|whenever|if|after|before|until|unless|while)\b[^,]{2,120},\s*(?P<rest>.+)$", re.I)
_YOU = re.compile(r"^(?:you|they|the user|the developer|the reviewer)\s+(?:will\s+|can\s+|may\s+|should\s+)?", re.I)
_REMAINS = re.compile(r"\b(?:remains?|stays?|is kept|are kept)\s+(?:at|in|as|on|unchanged|locked|blocked|disabled)\b", re.I)        # a state the item keeps ("the item remains at NOT STARTED")
_GOES_TO = re.compile(r"\b(?:goes|go|is sent|are sent|is routed|is forwarded|is passed|is escalated|is handed over)\s+(?:back\s+)?to\b", re.I)
_FIELD_DEF = re.compile(r"^\W*[A-Z][\w /&()'-]{1,40}?\s+[-\u2013\u2014:]\s+.*\b(?:field|dropdown|drop-down|checkbox|radio|toggle|input|text|date|number|select|choose|write|enter|type|provide|specify|mandatory|optional|required|maximum|minimum|characters?|digits?|format|allowed values?)\b", re.I)
_OUTCOME_LINE = re.compile(r"^\W*(?:outcome|result|expected result|response)\s*:", re.I)
_NOT_BEHAVIOUR = re.compile(r"(?i)^\W*(?:where|applicable flows?|source|footer)\s*:|^\(\s*(?:footer|\d+ comments?)|^```|^[\u2191\u2193\u2190\u2192\s|/\\-]+$|^\[?document comment\b|[\u2500-\u257f\u2580-\u259f]")
DIAGRAM_LINE = re.compile(r"[\u2500-\u257f\u2580-\u259f]")      # box-drawing and block characters appear only in text diagrams
# A label in front of a sentence ("Note:", "Important:", "Example:") says how the author presents it, not whether it is a requirement. The label is set aside and the content is judged on its own.
# An example only illustrates behaviour the source states elsewhere, so it never establishes a requirement by itself.
_LABEL = re.compile(r"^\W*(?P<label>where|note|important|warning|caution|reminder|tip|remember|constraint|outcome|result|rule|example|e\.g|for example|illustration)\s*\W?\s*:\s*\W*(?P<body>.+)$", re.I | re.S)
ILLUSTRATIVE = {"example", "e.g", "for example", "illustration"}


def unlabel(text):
    """The statement a labelled line makes: the label is dropped; a location line with behaviour after its dash reads "<location> <behaviour>"."""
    label, body = split_label(text)
    if label == "where":
        m = re.match(r"^(?P<loc>[^\u2014\u2013]{2,120}?)\s[\u2014\u2013-]\s+(?P<rest>.+)$", body)
        return f'{m.group("loc").strip()} {m.group("rest").strip()}' if m else body
    return body if label not in (None, "example", "e.g", "for example", "illustration") else " ".join(str(text or "").split())


def split_label(text):
    """(label, body) when the text opens with an author label such as "Note:" (markdown emphasis around it is ignored), else (None, text)."""
    t = " ".join(str(text or "").split())
    m = _LABEL.match(t)
    return (m.group("label").lower(), m.group("body").strip()) if m else (None, t)


def describes_behaviour(text):
    """True when a sentence describes an action the person takes or a response the system gives, whether or not it says 'must'. A label that introduces a list ("For each card:"), a location line,
    a footer, a diagram fragment or a review comment is not behaviour. Never reads a particular document's vocabulary."""
    label, t = split_label(text)
    if label in ILLUSTRATIVE:
        return False                                                    # an example illustrates; it does not establish a requirement
    if label == "where":                                                # a location line says where; only what follows its dash ("... \u2014 opens automatically on Begin Review") can be behaviour
        m = re.match(r"^[^\u2014\u2013]{2,120}?\s[\u2014\u2013-]\s+(?P<rest>.+)$", t)
        return bool(m) and len(m.group("rest").split()) >= 3 and bool(_SYSTEM_RESPONSE.search(m.group("rest")) or _USER_STEP.match(m.group("rest")))
    if t.endswith(":") and len(t.split()) >= 5 and _SYSTEM_RESPONSE.search(t) and not re.match(r"(?i)^(?:once|when|if|after|before|for|while|until|click|select)\b", t):
        return True                                                     # "An inline form appears below the tab bar:" introduces a list but states a response of its own
    if len(t.split()) < 3 or t.endswith("?") or t.endswith(":") or _NOT_BEHAVIOUR.search(t):
        return False
    if _OUTCOME_LINE.match(t) or _USER_STEP.match(t) or _SYSTEM_RESPONSE.search(t) or _GOES_TO.search(t) or _FIELD_DEF.match(t):
        return True
    m = _CONDITIONAL.match(t)                                           # "Once X is done, click Y." / "If X, you repeat Step 4.": the condition leads, the step or response follows
    if m:
        rest = _YOU.sub("", m.group("rest").strip())
        return bool(len(rest.split()) >= 2 and (_USER_STEP.match(rest) or _SYSTEM_RESPONSE.search(rest) or _REMAINS.search(rest)))
    return bool(_REMAINS.search(t))


def states_what_happens(text):
    """True when at least one SENTENCE of the text says what the business or system does (a subject and a verb of doing, "Shoppers earn one point for every pound spent"). Used only for text that
    sits outside background sections, where such a sentence is behaviour to build and test, never mere context. Questions and list-introducing labels never count."""
    for part in re.split(r"(?<=[.!;])\s+", " ".join(str(text or "").split())):
        p = part.strip()
        if len(p.split()) >= 4 and not p.endswith(("?", ":")) and (describes_behaviour(p) or _DOES.search(p)):
            return True
    return False


def _canon(h):
    h = norm(h)
    for key, names in SYN.items():
        if h in [norm(n) for n in names]:
            return key
    return None


def canonical_header(h):
    return _canon(h) if str(h).strip() else None


def _prefer_fullest_text(t, m):
    """Two or more columns whose headers can each name the statement ("Rule | Description", "Requirement | Details"): the column that holds the most words is the statement
    and the shorter one becomes the title when there is none, so a business rule is read in its own words, not as its short name."""
    cand = [i for i, h in enumerate(t["headers"]) if h and _canon(h) == "text" and i != m.get("id")]
    if len(cand) < 2:
        return m
    words = {i: sum(len(_cell(row, i).split()) for row in t["rows"]) for i in cand}
    best = max(cand, key=lambda i: (words[i], -i))
    if best == m.get("text"):
        return m
    out = {**m, "text": best}
    if "title" not in m:
        out["title"] = m.get("text")
    return out


def _control_table(t):
    """A small key/value table of document-control fields ("Version | 1.0", "Prepared By | Business Analysis Team") wherever it sits: document metadata, never a requirement."""
    rows = [r for r in t["rows"] if any(str(c).strip() for c in r)]
    if len(t["headers"]) > 3 or len(rows) < 2:
        return False
    hits = sum(1 for r in rows if METADATA_ROW.match(f"{_cell(r, 0)}: {_cell(r, 1) or 'x'}"))
    return hits * 10 >= len(rows) * 6


def map_headers(headers):
    """header list -> {canonical: index or [indices]}; first exact synonym wins, 'links' may repeat."""
    out = {}
    for i, h in enumerate(headers):
        c = _canon(h)
        if c == "id" and "id" in out and _canon(h) == "id":
            continue
        if c and c not in out:
            out[c] = i
    return out


def _headers_text(art):
    return " ".join(norm(h) for t in art["tables"] for h in t["headers"])


def _one_table_has(art, *patterns):
    """True when the tables whose OWN header row matches every pattern hold the majority of the document's table rows. Words pooled from the headers of many unrelated tables, or a few tables that
    only look like test cases inside a requirements document ("Scenario | Expected behaviour"), must never type the whole document; a file that really is a test-case or data table is mostly such tables."""
    hit = total = 0
    for t in art["tables"]:
        n = max(len(t.get("rows") or []), 1)
        total += n
        if all(re.search(p, " ".join(norm(h) for h in t["headers"])) for p in patterns):
            hit += n
    return hit > 0 and hit * 2 > total


def detect_artifact_type(art):
    """Heuristic artifact type from headers/content. Wrong guesses are correctable: the user can state the type."""
    rep = art["meta"].get("representation")             # a readable copy written by this plugin states the type of the output it was made from; heuristics only for anything else
    if isinstance(rep, dict) and isinstance(rep.get("artifactType"), str) and re.fullmatch(r"[a-z][a-z-]{1,40}", rep["artifactType"]):
        return rep["artifactType"]
    name = art["name"].lower()
    h = _headers_text(art)
    kinds = {u["kind"] for u in art["units"]}
    meta_json = art["meta"].get("json")
    if art["meta"].get("api") is not None:
        return "api-spec"
    if art["meta"].get("junit"):
        return "execution-results"
    if isinstance(meta_json, dict):
        if isinstance(meta_json.get("inventory"), list) and "clarification" in meta_json:
            return "requirements"                    # Requirements Discovery's own output
        if isinstance(meta_json.get("specification"), dict) and isinstance(meta_json["specification"].get("requirements"), list):
            return "specification"                   # Specification Analysis's own output
        if "features" in meta_json and "requirements" in meta_json:
            return "specification"
        if "stories" in meta_json:
            return "user-stories"
        if "testCases" in meta_json or "scenarios" in meta_json:
            return "test-cases"
        if "datasets" in meta_json:
            return "test-data"
    if art.get("format") in ("ts", "js") and art["meta"].get("isPlaywright"):
        return "playwright-tests"
    if "test" in kinds and art.get("format") in ("ts", "js"):
        return "playwright-tests"
    if "component" in kinds or "connection" in kinds:
        return "architecture"
    if "element" in kinds and art.get("format") in ("html", "htm"):
        return "ui-design"
    if _one_table_has(art, r"expected|test steps|steps", r"test case|testcase|tc id|scenario|title|summary"):
        return "test-cases"
    # Whole words only: "Validation and error message" or "Field details" in a requirements sheet must not read as a test-data table (the old substring match typed a
    # whole requirements workbook as test data, so none of its rows reached Discovery).
    if _one_table_has(art, r"\b(?:datasets?|test data|invalid|boundary|valid)\b", r"\b(?:fields?|values?|data)\b"):
        return "test-data"
    if re.search(r"user story|as a|story id|story", h):
        return "user-stories"
    if re.search(r"requirement|req id|business rule", h):
        return "requirements"
    if _one_table_has(art, r"status|result|duration|error", r"test|case"):
        return "execution-results"
    if "image" in kinds:
        return "ui-design"
    if art["meta"].get("embeddedImages") and sum(len(u["text"]) for u in art["units"]) < 500:
        return "ui-design"   # a Word file that is mostly screenshots: its content is the pictures
    if re.search(r"test[-_ ]?cases?|tc[-_]", name):
        return "test-cases"
    if re.search(r"test[-_ ]?data", name):
        return "test-data"
    if re.search(r"stor(y|ies)", name):
        return "user-stories"
    prose = art.get("format") in ("md", "markdown", "txt", "docx", "doc", "pdf", "rtf", "html", "htm", "odt") and sum(len(u["text"]) for u in art["units"]) >= 200      # a written document: its name never says it is a drawing
    if re.search(r"wireframe|mockup|mock-up|screen", name) and not prose:
        return "ui-design"
    if re.search(r"architecture|diagram|visio", name) and not prose:
        return "architecture"
    if re.search(r"brd|frd|srs|prd|requirement|spec", name):
        return "requirements"
    return "document" if art["units"] else "unknown"


# Single-column worksheet whose header is not a requirement header (typically a project title such as "Project: Employee Management System").
METADATA_ROW = re.compile(r"^\s*(?:project(?:\s+(?:name|title))?|product(?:\s+name)?|sponsor|executive\s+sponsor|approval(?:\s+status)?|approved\s+by|approver|"
                          r"department|team|contact|prepared\s+for|classification|confidentiality|doc(?:ument)?\s*(?:no|number|control)|title|document(?:\s+(?:name|title|id))?|application|system|module|version|release|author|prepared\s+by|owner|client|"
                          r"date|created(?:\s+(?:on|by))?|status|revision)\s*[:\-\u2013]\s*\S", re.I)
VERSION_LINE = re.compile(r"^\s*version\s*v?\d+(?:\.\d+)*\b", re.I)      # "Version 1.1 · 03 November 2026 Status: ..." under the title
META_SECTION = re.compile(r"^\s*(?:\d+(?:\.\d+)*[.)]?\s*)?(?:document\s+(?:control|history|information|details|approval)|revision\s+history|version\s+history|change\s+log|"
                          r"approvals?|sign[- ]?off|distribution(?:\s+list)?|glossary|references|table\s+of\s+contents|stakeholders?|contacts?)\s*:?\s*$", re.I)
SECTION_ROW = re.compile(r"^\s*(?:\d+(?:\.\d+)*[.)]?\s*)?(?:(?:non[- ]?)?functional\s+requirements?|requirements?|business\s+rules?|scope|overview|introduction|assumptions?|notes?)\s*:?\s*$", re.I)


def _interpret(value):
    """(kind, reason) for one cell of a single-column worksheet. Conservative: only obvious metadata, section headings, bare numbers/dates and one-word fragments are
    not statements; everything else is a candidate, with its wording kept exactly."""
    v = value.strip()
    if METADATA_ROW.match(v):
        return "metadata", "project or document metadata row: not counted as a requirement"
    if SECTION_ROW.match(v) or (v.isupper() and len(v.split()) <= 6 and not REQ_ID.search(v)):
        return "unclassified", "looks like a section heading, not a statement: not counted; confirm"
    if re.fullmatch(r"[\d\s.,/:\-]+", v):
        return "unclassified", "a bare number or date: not counted; confirm"
    if len(v.split()) < 2 and not REQ_ID.search(v):
        return "unclassified", "a single word is too short to interpret as a statement: not counted; confirm"
    return "candidate", ""


EXCEL_FORMATS = ("xlsx", "xlsm", "xls")      # the Excel formats the plugin reads (adapters.REGISTRY); no other format takes the single-column fallback


def _excel_single_column(art, t, rtype, mapped):
    """The fallback applies only when ALL hold: an Excel source, a worksheet (not a CSV/DOCX/JSON table), exactly one column, no recognized text/title header
    (so recognized headers and multi-column worksheets keep their existing handling), a requirement-like artifact, and at least one non-empty value."""
    if art.get("format") not in EXCEL_FORMATS or "sheet" not in t["ref"] or len(t["headers"]) != 1:
        return False
    if rtype not in ("requirement", "statement") or "text" in mapped or "title" in mapped:
        return False
    return any(str(x).strip() for x in [t["headers"][0]] + [_cell(r, 0) for r in t["rows"]])


def _single_column(art, t):
    """Records of a worksheet/table with ONE column and no recognized requirement header. The header is itself a row: a project title is metadata, a
    statement is the first candidate. Each non-empty value keeps its original row number and sheet; nothing is reworded or dropped silently."""
    head = str(t["headers"][0]).strip()
    nums = t.get("rowNums")
    rows = [(t.get("headerRow") or 1, head)] + [((nums[i] if nums and i < len(nums) else i + 2), _cell(r, 0)) for i, r in enumerate(t["rows"])]
    out = []
    for k, (no, value) in enumerate(rows):
        if not value:
            continue
        kind, why = _interpret(value)
        if k == 0 and kind == "candidate" and not (REQ_ID.match(value) or states_obligation(value)):
            kind, why = "unclassified", "header cell that reads like a title, not a statement: not counted; confirm"
        body = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", value)
        idm = REQ_ID.match(body)
        note = {"interpretation": why or f"single-column worksheet: header '{head}' is not a recognized requirement header; the row value is used as a candidate statement"}
        rtype = "metadata" if kind == "metadata" else "unclassified" if kind == "unclassified" else ("requirement" if (idm or states_obligation(body)) else "statement")
        out.append({"id": idm.group(0).upper() if idm else gen_id(art, f"R{no}"), "type": rtype, "title": body[:80], "text": body, "fields": note, "ref": {**t["ref"], "row": no},
                    "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
    return out

# A table that names no ID column in a known way ("Code | Trigger | Target Role | Title", "Flow Code | Name | Stages") is still a table of identified items when its first column holds the
# document's own IDs (AB-01, F-03, XY-12). The ID is recognised by its shape, never by the header's wording or a fixed list of prefixes.
_LEAD_ID = re.compile(r"(?-i:[A-Z][A-Z0-9]{0,7}(?:-[A-Z0-9]{1,8})*-\d+(?:[-_.]\d+)*)")
_ORDINAL_HEADER = re.compile(r"^\s*(?:#|no\.?|sr\.?(?:\s*no\.?)?|sl\.?(?:\s*no\.?)?|s\.?\s*no\.?|sno|number|item)\s*$", re.I)


def _lead_id_col(t, single_ok=False):
    """Index of the first column when at least 60 percent of its filled cells are IDs of the document's own scheme (and that column has no known header meaning), else None."""
    if str(t["headers"][0] if t["headers"] else "").strip().lower() in ("item", "items", "decision", "question", "topic", "area"):
        return None                                     # a column the engine reads by name (a backlog "Item", a decision's "Question") keeps its own handling
    vals = [_cell(r, 0) for r in t["rows"] if _cell(r, 0)]
    if (len(vals) >= 2 or (single_ok and len(vals) == 1)) and sum(1 for v in vals if _LEAD_ID.fullmatch(v)) / len(vals) >= 0.6:
        return 0
    return None


def _ordinal_cols(t, m):
    """Columns that only number the rows ("#", "No.", "Sr"): their values are not content and never become part of a statement's text."""
    return {i for i, h in enumerate(t["headers"]) if _ORDINAL_HEADER.match(str(h)) and i != m.get("id")
            and all(re.fullmatch(r"\d{1,4}[.)]?", _cell(r, i)) for r in t["rows"] if _cell(r, i))}


def _cell(row, idx):
    return str(row[idx]).strip() if idx is not None and idx < len(row) and row[idx] is not None else ""


def _links(text):
    return sorted({m.group(0).upper().replace("_", "-").replace(" ", "-") for m in REQ_ID.finditer(text or "")})


_TYPE_FOR = {"requirements": "requirement", "user-stories": "user-story", "test-cases": "test-case", "test-data": "test-data",
             "specification": "specification", "execution-results": "execution-result", "playwright-tests": "playwright-test"}


def records(art, as_type=None):
    """All typed records of an artifact (each tagged with the run input id when the artifact came from a run input). as_type overrides the detected artifact type."""
    out = _records(art, as_type)
    # Every record gets a unique key of the plugin's own (`uid`: run artifact id + a tag from the document's name and checksum + its position), never taken from the
    # document: a repeated or missing ID (R2 used in two tables, a row with no ID) cannot collide or merge records. The document's own ID stays as `id` /
    # `sourceId` for display and for citations between documents; it is never the key of a record.
    import hashlib
    tag = hashlib.sha1(f"{art.get('name', '')}|{art.get('sha256', '')}|{art.get('id', '')}".encode("utf-8", "ignore")).hexdigest()[:4]
    for n, r in enumerate(out, 1):
        r["uid"] = f"{art['id']}-{tag}-N{n}"
        r["sourceId"] = "" if is_generated_id(r.get("id")) else str(r.get("id") or "")
    if art.get("inputId"):
        for r in out:
            r["inputId"] = art["inputId"]
    return out


def _records(art, as_type=None):
    atype = as_type or art["artifactType"]
    rtype = _TYPE_FOR.get(atype, atype if atype in ("test-scenario",) else "statement")
    out = []
    if art["meta"].get("api") is not None:
        return _api_records(art)
    j = art["meta"].get("json")
    if isinstance(j, dict) and (atype in ("specification", "user-stories", "test-cases", "test-data") or isinstance(j.get("inventory"), list) or isinstance(j.get("specification"), dict)):
        out = _from_json(art, j)
        if out:
            return out
    for t in art["tables"]:
        m = map_headers(t["headers"])
        lead = None
        if "id" not in m and rtype in ("requirement", "statement", "user-story", "specification") and not _excel_single_column(art, t, rtype, m):
            lead = _lead_id_col(t, single_ok=(m.get("text") == 0))          # a one-row table headed "Rule | Description" is read like a longer one
            if lead is not None:
                m = {**m, "id": lead}          # the first column holds the document's own IDs: they identify the rows
            if m.get("text") == lead:          # a header such as "Rule" names the id column itself: the row's wording is in the OTHER columns (for example "Description"), never just the id
                m = {k: v for k, v in m.items() if k != "text"}
        ordinals = _ordinal_cols(t, m)
        if _excel_single_column(art, t, rtype, m):
            out.extend(_single_column(art, t))      # an Excel worksheet whose only column is headed by a project title (or other free text): use the real row values
            continue
        m = _prefer_fullest_text(t, m)
        req_like = rtype in ("requirement", "statement", "user-story", "specification")
        meta_table = req_like and (bool(META_SECTION.match(str(t["ref"].get("section", "")))) or _control_table(t))      # only a document-control / history / approval table is metadata
        free_table = req_like and not meta_table and not (m.keys() & {"id", "text", "title", "steps", "ac", "expected"})   # scope, actors, state-model tables: content rows with no recognised header
        for n, row in enumerate(t["rows"], start=2):
            if not any(str(c).strip() for c in row):
                continue
            fields = {h: _cell(row, i) for i, h in enumerate(t["headers"]) if h and _cell(row, i)}
            ref = {**t["ref"], "row": n}
            if meta_table:       # a Document control / revision / approval table: kept as evidence, never counted as a requirement
                txt = " | ".join(f"{h}: {v}" for h, v in fields.items())
                out.append({"id": gen_id(art, f"M{n}"), "type": "metadata", "title": txt[:80], "text": txt, "fields": {**fields, "interpretation": "document metadata table row: not a requirement"},
                            "ref": ref, "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
                continue
            text = _cell(row, m.get("text")) or _cell(row, m.get("title"))
            if lead is not None and req_like and "text" not in m and _cell(row, lead):
                text = ""                       # an identified row of a table with no recognised text column: every content column is part of the statement (below)
            if free_table and not text:
                content = [(h, _cell(row, i)) for i, h in enumerate(t["headers"]) if h and i not in ordinals and _cell(row, i)]
                # keep the row's own wording, header by header, so it is analysed instead of silently dropped; a table with one content column is just that column
                text = content[0][1] if len(content) == 1 else " | ".join(f"{h}: {v}" for h, v in content)
            if not text and req_like and m.get("id") is not None:
                # An ID column plus a column whose header is not a known synonym ("Decision / enforceable business rule"): the row is the statement, in its own words.
                rest = [(h, _cell(row, i)) for i, h in enumerate(t["headers"]) if h and i != m.get("id") and i not in ordinals and _cell(row, i)]
                text = rest[0][1] if len(rest) == 1 else " | ".join(f"{h}: {v}" for h, v in rest)
            if req_like:
                ds = decision_status(t["ref"].get("path") or t["ref"].get("section"))
                if ds:
                    fields = {**fields, "decisionStatus": ds}
            rid = _cell(row, m.get("id")) or _short(art, ref, n)
            rec_type = rtype
            if atype == "test-cases" and "scenario" in norm(" ".join(t["headers"])) and "steps" not in m:
                rec_type = "test-scenario"
            if rec_type == "test-case" and not _cell(row, m.get("id")) and not _cell(row, m.get("title")) and out and out[-1]["ref"].get("sheet") == ref.get("sheet")                     and (_cell(row, m.get("steps")) or _cell(row, m.get("expected"))):
                prev = out[-1]       # Azure-style export: later rows with no ID are further steps of the previous case
                prev["steps"] = "\n".join(x for x in (prev["steps"], _cell(row, m.get("steps"))) if x)
                prev["expected"] = "\n".join(x for x in (prev["expected"], _cell(row, m.get("expected"))) if x)
                continue
            link_cells = " ".join(_cell(row, i) for i, h in enumerate(t["headers"]) if _canon(h) == "links")
            out.append({"id": rid, "type": rec_type, "title": _cell(row, m.get("title")) or text[:80], "text": text,
                        "fields": fields, "ref": ref, "artifact": art["id"], "source": art["name"],
                        "links": _links(link_cells), "steps": _cell(row, m.get("steps")), "expected": _cell(row, m.get("expected")),
                        "data": _cell(row, m.get("data")), "pre": _cell(row, m.get("pre")), "ac": _cell(row, m.get("ac")),
                        "priority": _cell(row, m.get("priority")), "kind": _cell(row, m.get("kind"))})
    if out:
        # A document that has tables AND prose (for example a DOCX with a Document control table followed by FR-01..FR-16 paragraphs):
        # the prose is requirement text too. Table rows were already read above (their units are kind "row"), so only "text" units are added.
        if atype in ("requirements", "document", "specification", "user-stories") and art.get("format") in PROSE_FORMATS:
            out.extend(_prose_records(art, atype, only_kinds=("text", "diagram")))
        return out
    return _prose_records(art, atype)


CRITERIA_LABEL = re.compile(r"(?i)^\s*(?:acceptance criteri(?:a|on)|criteria|conditions? of satisfaction|definition of done|acceptance tests?)\s*:?\s*$")
TRACE_LINE = re.compile(r"(?i)^\s*[\w .|/-]{0,40}?\b(?:trace(?:s| to)?|traceability|refs?|references?|derived from|covers|implements|satisfies|related requirements?)\b[^.]{0,120}$")
STORY_META = re.compile(r"^\s*E\d+\s*\|\s*P\d", re.I)                      # the "E1 | P0 | BRD trace: FR-02" line under a story heading
STORY_LINE = re.compile(r"(?:user story\s+)?(?:as an?|given|when|then)\b", re.I)   # a story or one of its Given/When/Then criteria
PROSE_FORMATS = ("docx", "html", "htm", "pptx", "txt", "md", "markdown", "xml", "rtf")
# The document says what a section is: an acceptance / UAT / scenario section holds acceptance criteria, and a heading says whether its decisions are confirmed, proposed or open.
ACCEPT_SECTION = re.compile(r"(?i)\b(acceptance|uat|acceptance scenarios?|test scenarios?|acceptance criteria|business acceptance)\b")
DECISION_CONFIRMED = re.compile(r"(?i)\b(confirmed|approved|agreed|final|signed[- ]off|baselined)\b")
DECISION_PROPOSED = re.compile(r"(?i)\b(proposed|proposal|draft|recommended|suggested|candidate|under review)\b")
DECISION_OPEN = re.compile(r"(?i)\b(open|unresolved|pending|to be decided|tbd|blocked|questions?|clarifications?)\b")


_NOT_CONFIRMED = re.compile(r"(?i)\b(?:not|never|yet to be|to be)\s+(?:yet\s+)?(?:been\s+)?(?:confirmed|approved|agreed|final(?:i[sz]ed)?|signed[- ]off|baselined)\b")
_STATUS_MARK = re.compile(r"(?i)\([^)]*\)|\bstatus\s*[:\-]\s*\w+(?:\s\w+)?|(?:^|>|:|[-–—])\s*(?:confirmed|approved|agreed|final|signed[- ]off|baselined|proposed|draft|recommended|open|unresolved|pending|tbd|blocked)\b[^>]*$")


def decision_status(section):
    """confirmed / proposed / unresolved, read from the heading the statement sits under (its own words, no fixed list of document titles); '' when it says nothing."""
    s = str(section or "")
    s = _NOT_CONFIRMED.sub(" ", s)                      # "(This is not final and may change)" says nothing is confirmed: no status, never "confirmed"
    if not re.search(r"(?i)decision|rule|question|backlog|dependenc|assumption|constraint", s):
        # outside a decision heading a status word counts only as the heading's own status ("Login (Draft)", "Status: Approved", "Approved scope"), never as part of
        # a feature or state name it contains ("Feature: Cancel / Reset to Pending")
        s = " ".join(_STATUS_MARK.findall(s))
        if not s:
            return ""
    if DECISION_OPEN.search(s) and not DECISION_CONFIRMED.search(s):
        return "unresolved"
    if DECISION_CONFIRMED.search(s):
        return "confirmed"
    if DECISION_PROPOSED.search(s):
        return "proposed"
    return ""


def _ui_origin(art):
    """Where a UI record was observed: the live application (real browser evidence), a mock fixture, or a design file (mockup, screenshot, export). Kept on every UI record so a
    mockup is never read as proof of live behaviour."""
    be = (art.get("meta") or {}).get("browserEvidence") or {}
    mocked = bool((art.get("meta") or {}).get("mocked"))
    origin = "mock-evidence" if mocked else "live-application" if be.get("source") in ("claude-in-chrome", "playwright-mcp") else "design-file"      # browser.REAL_SOURCES (F-03)
    out = {"uiOrigin": origin, "observedAt": be.get("openedAt") or "", "evidenceFile": art.get("name", ""),
           "sourceLabel": str(be.get("label") or be.get("title") or ((art.get("meta") or {}).get("htmlMockup") or {}).get("title") or art.get("name", ""))}
    note = ((art.get("meta") or {}).get("htmlMockup") or {}).get("scriptsNote")
    if note:
        out["scriptsNote"] = note                                  # the mockup's scripts build part of the screens: said once in the limitations
    return out


def _prose_records(art, atype, only_kinds=None):
    """Unstructured text: one statement per unit; requirement statements carry an ID or a modal verb."""
    out = []
    seq = {}        # statements seen so far under each section whose heading starts with a requirement or story ID (FR-01, US-02 ...)
    in_criteria = {}    # section -> True after an "Acceptance criteria" label: the plain-language items that follow are that story's criteria, whatever their wording
    trace = {}          # section -> requirement IDs cited on the story's reference line ("E1 | P0 | Trace: AB-02, CD-17"): kept as the story's links, not as a statement
    for n, u in enumerate(art["units"], start=1):
        if only_kinds and u["kind"] not in only_kinds:
            continue
        if u["kind"] in ("heading", "image") or not u["text"]:
            continue
        sec0 = str(u["ref"].get("section", ""))
        if u["kind"] == "diagram":                        # a drawn flow or code block: evidence whose statuses and transitions are read separately, never a requirement line by line
            out.append({"id": gen_id(art, f"D{n}"), "type": "diagram", "title": " ".join(u["text"].split())[:80], "text": u["text"], "fields": {"interpretation": "a text diagram, drawn flow or code block: kept as evidence (its statuses and transitions are read from it), not a requirement statement"},
                        "ref": u["ref"], "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
            continue
        if CRITERIA_LABEL.match(u["text"]):
            in_criteria[sec0] = True                      # the label itself is structure
            continue
        if atype == "user-stories" and (STORY_META.match(u["text"]) or TRACE_LINE.match(u["text"]) or u["text"].strip().lower() == "user story"):
            trace.setdefault(sec0, []).extend(m.group(0).upper().replace("_", "-").replace(" ", "-") for m in REQ_ID.finditer(u["text"]))
            in_criteria[sec0] = False
            continue    # "E1 | P0 | Trace: FR-02" and the bare labels are structure, not statements
        if u["kind"] in ("navigation", "interaction", "pagetext", "screen") and art.get("artifactType") == "ui-design":
            ut = {"navigation": "ui-navigation", "interaction": "ui-interaction", "pagetext": "ui-pagetext", "screen": "ui-screen"}[u["kind"]]
            out.append({"id": gen_id(art, f"U{n}"), "type": ut, "title": u["text"][:80], "text": u["text"], "fields": {**u.get("data", {}), **_ui_origin(art)},
                        "ref": u["ref"], "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
            continue
        if u["kind"] in ("component", "connection", "element", "label", "test"):
            ut = {"component": "component", "connection": "connection", "element": "ui-element", "label": "ui-element", "test": "playwright-test"}[u["kind"]]
            fields = {**u.get("data", {}), **_ui_origin(art)} if ut == "ui-element" and art.get("artifactType") == "ui-design" else u.get("data", {})
            out.append({"id": gen_id(art, f"U{n}"), "type": ut, "title": u["text"][:80], "text": u["text"], "fields": fields,
                        "ref": u["ref"], "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
            continue
        if DIAGRAM_LINE.search(u["text"]):
            # A text diagram its adapter did not mark as one (box-drawing / block characters in plain text): one piece of evidence, never requirement statements.
            out.append({"id": gen_id(art, f"D{n}"), "type": "diagram", "title": " ".join(u["text"].split())[:80], "text": u["text"], "fields": {"interpretation": "a text diagram, drawn flow or code block: kept as evidence (its statuses and transitions are read from it), not a requirement statement"},
                        "ref": u["ref"], "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
            continue
        t = u["text"]
        body = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", t)   # strip a list marker BEFORE looking for a leading requirement ID
        idm = REQ_ID.match(body)
        sec_title = str(u["ref"].get("section", ""))
        sec_path = str(u["ref"].get("path") or sec_title)         # the heading AND its parents: a child inherits "Acceptance criteria" / "Confirmed decisions" from the section above it
        if not idm and atype in ("requirements", "document", "specification", "user-stories") and (METADATA_ROW.match(body) or VERSION_LINE.match(body) or META_SECTION.match(sec_title)):
            out.append({"id": gen_id(art, f"M{n}"), "type": "metadata", "title": body[:80], "text": body, "fields": {"interpretation": "document metadata (product, sponsor, approval status, history): not a requirement"},
                        "ref": u["ref"], "artifact": art["id"], "source": art["name"], "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
            continue
        story_shape = bool(re.match(r"(?i)^(?:user story\s+)?as an? [^.;|]{1,140}?,?\s+i (?:want|need|would like)\b", body))      # a story is recognised by its shape, in any kind of document
        story = (atype == "user-stories" and bool(STORY_LINE.match(body))) or story_shape
        if story and re.match(r"(?i)^(?:user story\s+)?as an?\b", body):
            in_criteria[sec0] = False                                 # a new story statement ends the previous criteria list
        listed_criterion = bool(in_criteria.get(sec0)) and not idm    # an item under an "Acceptance criteria" label, in plain wording
        oblig = bool(MODAL.search(t)) if atype == "user-stories" else states_obligation(t)      # a story document's own instruction lines (governance, record keeping) are not requirements
        if idm or oblig or story or listed_criterion or atype in ("requirements", "document") or art["meta"].get("embeddedImages"):   # a Word file of screenshots is typed ui-design, but its own text lines are still statements
            by_heading = False
            if idm:
                rid = idm.group(0).upper()
            else:
                sec = REQ_ID.match(str(u["ref"].get("section", "")).strip())      # a statement with no ID of its own takes the ID of the section it sits in: FR-01, FR-01-02 ...
                if sec:
                    key = sec.group(0).upper()
                    seq[key] = seq.get(key, 0) + 1
                    rid = key if seq[key] == 1 else f"{key}-{seq[key]:02d}"
                    by_heading = seq[key] > 1          # the number after the heading's id is the plugin's, not the document's
                else:
                    rid = gen_id(art, f"S{n}")
            rtype = "requirement" if (idm or oblig) else "statement"
            if not idm and atype in ("requirements", "document", "specification") and ACCEPT_SECTION.search(sec_path):
                rtype = "acceptance-criterion"           # a bullet under "Business acceptance and UAT gates" is an existing acceptance scenario
            if story:
                rtype = "user-story" if re.match(r"(?i)^(?:user story\s+)?as an?\b", body) else "acceptance-criterion"
            if listed_criterion and rtype != "user-story":
                rtype = "acceptance-criterion"
            ds = decision_status(sec_path)
            out.append({"id": rid, "type": rtype, "title": body[:80], "text": body,
                        "fields": {"decisionStatus": ds} if ds else {}, "ref": u["ref"], "artifact": art["id"], "source": art["name"],
                        "links": list(dict.fromkeys(trace.get(sec0, []))) if rtype == "user-story" else [], "steps": "", "expected": "",
                        "data": "", "pre": "", "ac": "", "priority": "", "kind": "", **({"idFrom": "section"} if by_heading else {})})
    if art.get("artifactType") == "ui-design":                  # evidence records that failed the schema check are reported (never silently dropped, never used as evidence)
        for k, m in enumerate((art.get("meta") or {}).get("malformed") or [], start=1):
            out.append({"id": gen_id(art, f"X{k}"), "type": "ui-malformed", "title": str(m.get("reason", ""))[:80], "text": f"{m.get('where', '')}: {m.get('reason', '')}",
                        "fields": {**m, **_ui_origin(art)}, "ref": {"where": m.get("where", "")}, "artifact": art["id"], "source": art["name"], "links": [], "steps": "",
                        "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""})
    return out


def _api_records(art):
    """One record per API operation, exactly as the document states it (parameters, request fields with stated constraints, responses)."""
    out = []
    for u in art["units"]:
        if u["kind"] != "api-operation":
            continue
        d = u.get("data", {})
        fields = {f["name"]: ("required" if f["required"] else "optional") for f in d.get("requestFields", [])}
        fields.update({f"{p['name']} ({p['in']})": ("required" if p["required"] else "optional") for p in d.get("parameters", [])})
        resp = "; ".join(f"{c}: {t}".strip() for c, t in d.get("responses", {}).items())
        out.append({"id": d.get("id", ""), "type": "api-operation", "title": u["text"][:80], "text": u["text"], "fields": fields, "ref": u["ref"],
                    "artifact": art["id"], "source": art["name"], "links": _links(" ".join([d.get("summary", ""), d.get("description", "")])),
                    "steps": "", "expected": resp, "data": "", "pre": "", "ac": "", "priority": "", "kind": "api",
                    "apiFields": list(d.get("requestFields", [])) + [{"name": p["name"], "required": p["required"], "constraints": p["constraints"]} for p in d.get("parameters", [])]})
    return out


def _short(art, ref, n):
    return gen_id(art, f"R{n}")


def _from_json(art, j):
    out = []

    def rec(i, typ, title, text, ref, **kw):
        base = {"id": i, "type": typ, "title": title, "text": text, "fields": {}, "ref": ref, "artifact": art["id"], "source": art["name"],
                "links": [], "steps": "", "expected": "", "data": "", "pre": "", "ac": "", "priority": "", "kind": ""}
        base.update(kw)
        return base
    # Requirements Discovery's output: its inventory entries are the statements (original wording, original source and reference kept); its questions are not statements.
    for r in j.get("inventory", []) or []:
        if not isinstance(r, dict) or not str(r.get("originalText", "")).strip():
            continue
        typ = r.get("type") if r.get("type") in ("requirement", "user-story", "acceptance-criterion", "specification") else "statement"
        out.append(rec(r.get("id", ""), typ, str(r["originalText"])[:80], str(r["originalText"]), r.get("ref") or {}, source=r.get("source") or art["name"],
                       fields={"evidenceClass": r.get("evidenceClass", ""), "from": "requirements-discovery", **({"origin": r["origin"]} if r.get("origin") else {})}))
    # Specification Analysis's output: its requirements (with the acceptance criteria it found) are the statements.
    spec = j.get("specification")
    if isinstance(spec, dict):
        for r in spec.get("requirements", []) or []:
            if not isinstance(r, dict) or not str(r.get("text", "")).strip():
                continue
            out.append(rec(r.get("id", ""), "requirement", str(r["text"])[:80], str(r["text"]), r.get("ref") or {}, source=r.get("source") or art["name"],
                           ac=str(r.get("acceptanceCriteria") or ""), fields={"from": "specification-analysis"}))
    for r in j.get("requirements", []) or []:
        out.append(rec(r.get("id", ""), "requirement", r.get("text", "")[:80], r.get("text", ""), {"jsonPath": "requirements", "location": r.get("location", "")}))
    for f in j.get("features", []) or []:
        out.append(rec(f.get("id", ""), "specification", f.get("title", ""), f.get("description", ""), {"jsonPath": "features"}, links=f.get("sourceReqs", []), priority=str(f.get("priority", ""))))
        for ac in f.get("acceptanceCriteria", []) or []:
            out.append(rec(ac.get("id", ""), "acceptance-criterion", ac.get("then", "")[:80],
                           f"Given {ac.get('given', '')} When {ac.get('when', '')} Then {ac.get('then', '')}", {"jsonPath": "features.acceptanceCriteria"}, links=[f.get("id", "")]))
    for s in j.get("stories", []) or []:
        out.append(rec(s.get("id", ""), "user-story", s.get("title", ""), s.get("story", ""), {"jsonPath": "stories"}, links=_flat(s.get("sourceReqs")) + _flat(s.get("forRequirement")), priority=str(s.get("priority", ""))))
        acs = s.get("acceptanceCriteria", []) or []
        for ac in (acs if isinstance(acs, list) else []):      # a draft story may hold a "[MISSING: acceptance criteria]" string instead of a list of criteria
            if not isinstance(ac, dict):
                continue
            out.append(rec(ac.get("id", ""), "acceptance-criterion", ac.get("then", "")[:80],
                           f"Given {ac.get('given', '')} When {ac.get('when', '')} Then {ac.get('then', '')}", {"jsonPath": "stories.acceptanceCriteria"}, links=[s.get("id", "")]))
    for s in j.get("scenarios", []) or []:
        out.append(rec(s.get("id", ""), "test-scenario", s.get("title", ""), s.get("description", s.get("title", "")), {"jsonPath": "scenarios"},
                       links=_flat(s.get("acIds") or s.get("acs") or s.get("sourceReqs") or s.get("featureId")) + _flat(s.get("acId")) + _flat(s.get("requirementIds")) + _flat(s.get("requirementId")) + _flat(s.get("storyId")) + _flat(s.get("links"))))
    for c in j.get("testCases", []) or []:
        steps = casesteps.steps_text(c)                                   # one reader for every step shape (text, list, step objects)
        out.append(rec(c.get("id", ""), "test-case", c.get("title", ""), c.get("description", c.get("title", "")), {"jsonPath": "testCases"},
                       fields={k: c[k] for k in ("status", "approvalStatus", "reviewStatus", "automationCandidate", "automation", "automatable") if k in c},   # kept, so only approved automatable cases are carried into a suite
                       steps=steps, expected=casesteps.expected_text(c), data=json.dumps(c.get("testData", ""), ensure_ascii=False) if not isinstance(c.get("testData"), str) else c.get("testData", ""),
                       pre=str(c.get("preconditions", "")), links=_flat(c.get("scenarioId")) + _flat(c.get("acIds")) + _flat(c.get("acId")) + _flat(c.get("featureId")) + _flat(c.get("sourceReqs")) + _flat(c.get("requirementIds")) + _flat(c.get("requirementId")) + _flat(c.get("storyId")) + _flat(c.get("links")), priority=str(c.get("priority", ""))))
    for d in j.get("datasets", []) or []:
        title = d.get("name") or d.get("title") or " ".join(str(x) for x in (d.get("field", ""), d.get("category", "")) if x)
        out.append(rec(d.get("id", ""), "test-data", title, json.dumps(d.get("values", d.get("value", d.get("data", ""))), ensure_ascii=False),
                       {"jsonPath": "datasets"}, links=_flat(d.get("testCaseId")) + _flat(d.get("testCaseIds")) + _flat(d.get("testCases")) + _flat(d.get("testCase")) + _flat(d.get("links")),
                       kind=str(d.get("type", d.get("category", "")))))
    return out


def _flat(v):
    if v is None or v == "":
        return []
    return [str(x.get("id") if isinstance(x, dict) else x) for x in v if (x.get("id") if isinstance(x, dict) else x) not in (None, "")] if isinstance(v, (list, tuple)) else [str(v)]
