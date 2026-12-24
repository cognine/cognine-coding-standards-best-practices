"""Requirements Discovery: understand first, classify second, ask only when a business decision is genuinely missing.

`enrich()` takes the statements the engine extracted (plus the labelled table rows it set aside) and returns
  * a classified inventory: every meaningful statement keeps its original wording and source reference, gets ONE category from CATEGORIES, a display ID
    (the document's own ID when it has one) and a parent reference (an acceptance criterion points to its story; a story keeps the BRD IDs it cites),
  * the client clarifications: a question is written only when it is a business decision, the supplied documents do not answer it, and it affects
    implementation, permissions, workflow or testability. Zero questions is a valid result,
  * the cross-source checks (backlog items that a later confirmed rule resolves) and a quality gate.

Nothing is invented: every sentence is the source's own wording, a label taken from the source, or a plain composition of source fields.
"""
import re

from . import storytrace
from .records import REQ_ID, is_generated_id, states_obligation, describes_behaviour, states_what_happens, _USER_STEP, split_label, ILLUSTRATIVE

FR, BR, NFR = "Functional Requirement", "Business Rule", "Non-Functional Requirement"
US, AC = "User Story", "Acceptance Criterion"
DEP, SCOPE, BG = "Dependency", "Scope / Exclusion", "Background / Context"
PD, UD = "Proposed Decision", "Unresolved Business Decision"
DOC, META = "Documentation / Process Guidance", "Technical Evidence / Metadata"
CATEGORIES = [FR, BR, NFR, US, AC, DEP, SCOPE, BG, PD, UD, DOC, META]
ACTOR_ROW, STATE_ROW, STATUS_ROW, DEF_ROW, EX_ROW = "ACT", "SM", "STS", "DEF", "EX"        # display-id prefixes the engine gives the rows of an actors table and of a state-model table; the rows also carry `rowKind`
_PREFIX = {FR: "REQ", BR: "BR", NFR: "NFR", US: "US", AC: "AC", DEP: "DEP", SCOPE: "SCP", BG: "BG", PD: "PD", UD: "UD", DOC: "DOC", META: "META"}

COMMENT_STMT = re.compile(r"^\s*\[(?:document\s+)?comment\b", re.I)
MODAL = re.compile(r"\b(shall|must|should|will|can|may|needs? to|has to)\b", re.I)
RATIONALE = re.compile(r"^\s*(?:this|these|it) will (?:help|enable)\b", re.I)
BOUNDARY = re.compile(r"\b(?:is|are) external to\b|\bwill not (?:directly )?(?:participate|take part)\b|\bout of scope\b|\boutside (?:of )?the (?:scope|release)\b|\bnot in scope\b", re.I)   # the statement itself puts something outside the release or the system
STRONG_MODAL = re.compile(r"\b(shall|must)\b", re.I)          # a hard obligation stays a requirement even under a background heading
STORY = re.compile(r"\bas an? [^.;|]{1,140}?,?\s+i (?:want|need|would like)\b", re.I)
CRITERION = re.compile(r"^(?:[^|]*\|)*\s*(?:given|when|if)\b.*?\bthen\b", re.I | re.S)
GUIDANCE = re.compile(r"^\s*(priority p\d|record keeping\b|stories below|this (document|brd|section)|legend)\b|must not be treated as approved", re.I)
NFR_WORDS = re.compile(r"\b(performance|latency|availability|security|authoriz\w*|authenticat\w*|audit\w*|accessib\w+|usability|reliab\w+|isolation|concurrent|retention|compliance)\b", re.I)
OPEN_POINT = re.compile(r"(remains? (?:to (?:be )?)?confirm\w*|to be (?:confirmed|decided|determined|defined|agreed|specified)|\bTBD\b|\bTBC\b|pending (?:validation|decision|confirmation))", re.I)
# A sentence that explains what an open-point marker means ("Items marked [TBD] require a decision before development") is a document convention, never an open decision.
MARKER_CONVENTION = re.compile(r"\b(?:marked|labell?ed|flagged|tagged|shown)\s+(?:as\s+|with\s+)?[\[(]?\s*(?:TBD|TBC)\s*[\])]?", re.I)
INTERNAL = re.compile(r"\b(technical design|engineering|QA|build sign-off|design phase|implementation detail)\b", re.I)
APPROVAL = re.compile(r"\b(?:[Aa]pproval required|[Ff]or approval|[Pp]ending approval|[Aa]waiting approval|[Ss]ubject to approval)\b")   # lower-case "approval": "Out For Approval" is a status NAME, not a cue (issue 6)
GLOSSARY_SECTION = re.compile(r"\b(glossary|key terms?|terms and definitions|definitions?|terminology|abbreviations?|acronyms?)\b", re.I)
EXAMPLE_SECTION = re.compile(r"\b(?:worked\s+)?examples?\b|\billustrations?\b|\bsample (?:data|scenarios?)\b", re.I)
COMPARISON_SECTION = re.compile(r"\bcomparisons?\b|\bcurrent\s+(?:vs\.?|versus|and)\s+proposed\b", re.I)
PROPOSED_HEADING = re.compile(r"\bproposed\b|\bproposals?\b", re.I)
REQUIREMENTS_SECTION = re.compile(r"\brequirements?\b", re.I)      # a statement under a heading that names requirements is a requirement even without a modal verb
DATA_SECTION = re.compile(r"\b(data|validation|integrations?|interfaces?|fields?|entit(?:y|ies)|schema|attributes?|data model)\b", re.I)
SECTION_FAMILY = re.compile(r"^([A-Za-z]{1,8})[-_ ]?\d+\b")             # a heading "XX-02  Title": the letters name a family of sections


def section_family(section):
    m = SECTION_FAMILY.match(str(section or "").strip())
    return m.group(1).upper() if m else None


def requirement_family(stmts, is_row):
    """The family of numbered sections that holds the most requirement statements (at least two sections), or None. The document names it; no letters are assumed."""
    held = {}
    for r in stmts:
        if not is_row(r) and _category(r) in (FR, BR, NFR) and not re.search(r"propos|for approval|approval required", _clean((r.get("ref") or {}).get("path") or _sec(r)), re.I):
            fam = section_family(_sec(r))
            if fam:
                held.setdefault(fam, set()).add(_sec(r))
    best = max(held.items(), key=lambda kv: len(kv[1]), default=None)
    return best[0] if best and len(best[1]) >= 2 else None
ANY_ID_PREFIX = re.compile(r"^[A-Z][A-Z0-9]{1,7}(?:-[A-Z][A-Z0-9]{0,7})*-\d+(?:-\d+)?\s*[-:—]?\s*")
DECISION_ROW = re.compile(r"\b(blocked|open|pending|unresolved|tbd|tbc|dependency|to be decided|undecided)\b", re.I)
BACKGROUND_SECTION = re.compile(r"\b(executive summary|business problem|background|desired outcomes?|overview|purpose|introduction|objectives?|goals?|context|vision|summary|problem statement)\b", re.I)
CONFIRMED_RULES_SECTION = re.compile(r"\b(?:confirmed|agreed|approved|signed[- ]off)\b.*\b(?:decisions?|rules?)\b|\b(?:decisions?|rules?)\b.*\b(?:confirmed|agreed)\b|\bdecision rules\b|\bbusiness rules?\b|\bstate model\b", re.I)
DEP_WORDS = re.compile(r"\b(owned by|depend\w*|upstream|existing internal|external to|consum\w+)\b", re.I)
# A heading (or a row label) that says its content is context about the project rather than behaviour of the system: the problems it solves, its risks, the
# assumptions it rests on, work planned for later, and what it depends on. What sits under such a heading is kept as evidence in that category, never as a
# requirement, whatever verb it uses ("Risk: the schema may not match ..."). Only a short heading counts: a long feature title that merely contains one of the words is not one.
CONTEXT_HEADINGS = (
    (re.compile(r"\b(?:challenges?|pain points?|problems?|issues today)\b", re.I), "Background / Context", "a problem the project addresses (context)"),
    (re.compile(r"\brisks?\b", re.I), "Background / Context", "a project risk (context)"),
    (re.compile(r"\bassumptions?\b", re.I), "Background / Context", "a project assumption (context)"),
    (re.compile(r"^future\b|\bfuture (?:enhancements?|scope|phases?|releases?|work|features?|considerations?|roadmap)\b|\broadmap\b|\bnice[- ]to[- ]have\b|\blater (?:phases?|releases?)\b", re.I), "Scope / Exclusion", "work planned for later (outside the current scope)"),
    (re.compile(r"\bdependenc(?:y|ies)\b", re.I), "Dependency", "a dependency of the project"),
)
_HEADING_NUMBER = re.compile(r"^\W*(?:[A-Z]\.)?\d+(?:\.\d+)*\.?\s*|^\W*appendix\s+[A-Z0-9]+\W*", re.I)
# A heading that names something the system has (a module, screen, feature, form, register, report, rules or requirements) is a feature heading even when the product is ABOUT
# risks or problems ("Module: Risk Register", "Assumption Tracking Screen"): it is never read as project context.
_FEATURE_HEADING = re.compile(r"\b(?:module|screen|page|feature|form|register|log|tracker|tracking|dashboard|report(?:ing)? screen|workflow|api|requirements?|rules?|validations?|management|modal|dialog)\b", re.I)


def context_heading(section, label=""):
    """(category, reason) when a statement's own section heading, or its row label ("Risk: ...", "Challenge | Business Impact"), says it is project context; None otherwise."""
    head = _HEADING_NUMBER.sub("", str(section or "")).strip()
    heads = [head] if head and len(head.split()) <= 5 and not _FEATURE_HEADING.search(head) else []
    for text in heads + ([str(label)] if label and not _FEATURE_HEADING.search(head) else []):
        for rx, cat, why in CONTEXT_HEADINGS:
            if rx.search(text):
                return cat, why
    return None


def _row_label(t):
    """The label of a 'Label: value | Label: value' row, e.g. 'Challenge' or 'Risk' ('' when the row has none)."""
    m = re.match(r"\s*([A-Za-z][A-Za-z /&-]{1,30}):", str(t or ""))
    return m.group(1) if m and "|" in str(t) else ""
REF_ID = REQ_ID                                                  # any id the document uses; no list of id prefixes
STOP = set("the a an and or of to is be for in on by with that this are can must only user users not may will shall from as at it its their there".split())


def _clean(s):
    return " ".join(str(s or "").replace("�", "-").split())


def _sec(r):
    ref = r.get("ref") or {}
    return _clean(ref.get("section") or ref.get("screen") or "")


def _text(r):
    return _clean(r.get("text") or r.get("title") or "")


def _toks(s):
    return {w.rstrip("s")[:6] for w in re.findall(r"[a-z]{3,}", str(s).lower()) if w not in STOP}


def _fields(text):
    out = {}
    for seg in str(text).split("|"):
        m = re.match(r"\s*([A-Za-z][A-Za-z /&-]{1,40}):\s*(.*)$", seg, re.S)
        if m:
            out[m.group(1).strip().lower()] = _clean(m.group(2))
    return out


def _bid(r):
    """The document's own id of a record ('' when it has none). `sourceId` (kept by records() and by discover()'s id-uniqueness pass) wins over `id`, which discover() may have made unique."""
    i = str(r["sourceId"] if "sourceId" in r else (r.get("id") or ""))
    return "" if (not i or is_generated_id(i)) else i


def _row_entry(r):
    """A labelled table row that states real business content: (category, readable text, display id) or None when it is document metadata."""
    sl, f = _sec(r).lower(), _fields(_text(r))
    who = next((v for k, v in f.items() if k in ("actor", "role", "persona", "stakeholder")), "")
    code = ""
    if not who:                                                                                         # "Role Code | Display Title | Responsibilities": the title names the role, the code is its short form
        who = next((v for k, v in f.items() if re.fullmatch(r"(?:(?:role|actor|persona|stakeholder)\s+)?(?:display\s+)?(?:title|name)|(?:display\s+)?(?:role|actor|persona|stakeholder)(?:\s+name)?", k)), "")
        code = next((v for k, v in f.items() if re.fullmatch(r"(?:role|actor|persona|stakeholder)\s+(?:code|key|id)|code", k)), "")
    if re.search(r"\b(?:actors?|roles?|personas?|stakeholders?)\b", sl) and who:                       # an actors/roles table: who may do what
        does = next((v for k, v in f.items() if re.search(r"responsib|permission|access|can |does|duties", k)), "")
        who = f"{who} ({code})" if code and code.lower() != who.lower() else who
        return BR, f"{who}: {does}".rstrip(": "), ACTOR_ROW
    first = next((v for k, v in f.items() if re.search(r"state|event|transition|^from\b", k)), "")
    if re.search(r"state model|state machine|lifecycle|transitions?", sl) and first:                     # a state/transition table
        expect = next((v for k, v in f.items() if re.search(r"expect|result|outcome|behav|rule", k)), "")
        return BR, f"{first} - {expect}".rstrip(" -"), STATE_ROW
    # A table of decisions put to the business with a proposed default ("Decision ID | Question | Proposed default"): every row is an open decision. The default is the document's own
    # suggestion, kept in the text so the question can quote it; nothing here treats the default as agreed.
    dq = next((k for k in f if re.match(r"^(?:decision\s+)?questions?$", k)), None)
    pdk = next((k for k in f if re.match(r"^proposed\s+(?:default|answer|resolution|decision|recommendation)$", k)), None)
    if dq and pdk and len(f[dq].split()) >= 4:
        ident = f.get("decision id") or f.get("id") or f.get("no") or f.get("#") or _bid(r)
        proposed = f[pdk].rstrip(". ")
        return UD, f"{f[dq].rstrip('? ')} - Open. Required resolution: {f[dq].rstrip('? ')} (the document proposes: {proposed})", ident
    # A table of questions the business still has to answer: a column headed "open/outstanding/unresolved/client/business questions" (or a plain "Question" column under a section
    # about open questions or clarifications). A row that lists its own options or choices is a designed prompt, not an open question.
    qkey = next((k for k in f if re.match(r"^(?:open|outstanding|unresolved|client|business)\s+questions?$|^clarifications?(?:\s+needed)?$", k)), None)
    if qkey is None and re.search(r"open questions?|clarifications?|unresolved|outstanding", _sec(r), re.I):
        qkey = next((k for k in f if re.match(r"^questions?$", k)), None)
    if qkey and not any(re.match(r"^(options?|choices?|answers? options?)$", k) for k in f) and len(f[qkey].split()) >= 4 and not re.match(r"^\[.*\]$", f[qkey]):
        ident = f.get("id") or f.get("no") or f.get("#") or _bid(r)
        own_id = bool(ident) and "-" in ident and bool(re.search(r"\d", ident))      # "OQ-01": the document's own id, kept as it is (the quality gate reconciles it)
        topic = next((v for k, v in f.items() if k in ("area", "topic", "subject", "title", "item", "name", "theme", "category", "requirement") and v), "") or (ident if own_id else "") or f.get("id", "") or "Open question"
        topic = topic.replace(" - ", " / ")
        return UD, f"{topic} - Open. Required resolution: {f[qkey]}", (ident if own_id else f"Q-{ident}" if ident else "")
    state = f.get("classification") or f.get("status") or f.get("state") or ""
    if "item" in f and DECISION_ROW.search(state):               # a decision/dependency table: "Item | Status (blocked, open, dependency ...) | what must be resolved"
        item, cl = f["item"], state.upper()
        m = re.match(r"([A-Z][A-Z0-9]{1,7}(?:-[A-Z0-9]{1,8})*-[A-Z0-9]+)\b\s*(.*)", item)
        need = next((v for k, v in f.items() if re.search(r"resolution|needed|question|action|decision", k)), "")
        text = f"{item} - {cl.capitalize()}. Required resolution: {need}".rstrip(". ") + "."
        return (DEP if re.search(r"DEPENDENC", cl) else UD), text, (m.group(1) if m else "")
    return _content_row(r, sl, f)


def _structure_kind(r, f=None):
    """What a section's place in the document says about its content, read from the heading and its parents (the same for every row and sentence of it, so
    the rows of one table never get different categories from their wording; issues 5, 6, 7, 16 Dec 2026):
    'example' (a worked example illustrates rules stated elsewhere), 'definition' (a glossary: what a term means), 'comparison' (restates other sections),
    'proposed' (under a heading that puts it forward), or ''."""
    sec = _sec(r)
    path = _clean((r.get("ref") or {}).get("path") or sec)
    f = f if f is not None else _fields(_text(r))
    keys = list(f)
    if EXAMPLE_SECTION.search(path):
        return "example"
    if GLOSSARY_SECTION.search(sec) or (keys and re.fullmatch(r"(?:term|word|acronym|abbreviation|glossary term)s?", keys[0]) and any(re.search(r"meaning|definition|description|stands for", k) for k in keys[1:])):
        return "definition"
    if COMPARISON_SECTION.search(path):
        return "comparison"
    if any(PROPOSED_HEADING.search(part) for part in path.split(" > ")):
        return "proposed"
    return ""


def _content_row(r, sl, f):
    """A labelled table row that is neither a role, a state transition nor a decision row but carries business content (a status and its meaning, an event and its trigger, a flow and who
    reviews it, a role-by-action matrix): it is kept, in the row's own wording, instead of being set aside as a record row. Only a row that carries no content (control-field style: short values
    only, no id of its own) is set aside. -> (category, text, id) or None."""
    bid = _bid(r)
    if "control field" in f:
        return None                                                                      # a sign-off / document-control line ("Control field: QA reviewer | Record: [Name, date]")
    longest = max((len(v.split()) for v in f.values() if not re.fullmatch(r"\[.*\]", v)), default=0)       # a "[Name, date]" template placeholder holds no content
    if not bid and longest < 4:
        return None                                                                      # control fields such as "Owner: Jane Roe | Version: 2": metadata, not a statement
    keys = list(f)
    kind = _structure_kind(r, f)
    if kind == "example":
        return DOC, _text(r), (bid or EX_ROW)                                            # a worked example illustrates rules stated elsewhere: evidence and test data, never a requirement
    if kind == "definition":
        return BG, _text(r), (bid or DEF_ROW)                                            # a glossary row: what a term means, the same category for every row of the table
    if kind == "comparison":
        return BG, _text(r), bid                                                         # a comparison table restates the sections it compares
    status_table = bool(keys) and (re.fullmatch(r"(?:status|state)(?: (?:code|name|value))?", keys[0]) or any(re.search(r"\b(?:status|state)\b", k) for k in keys[1:])) and len(keys) >= 2
    if status_table and not bid:
        if kind == "proposed":
            return PD, _text(r), ""                                                      # a status rule the document puts forward: one category for every row of the table
        if re.search(r"\bstatus(?:es)?\b|\bstates?\b|lifecycle", sl) or re.fullmatch(r"(?:status|state)(?: (?:code|name|value))?", keys[0]) or any(re.search(r"condition|rule|meaning|contains|when", k) for k in keys):
            return BR, _text(r), STATUS_ROW                                              # one value of a status list and the rule that gives it
    cat = _category(r)
    if bid and cat in (BG, DOC) and not BACKGROUND_SECTION.search(sl) and not context_heading(_sec(r), _row_label(_text(r))):
        cat = FR                                                                         # an item the document itself identifies (a flow, an event) is a requirement of the system
    return cat, _text(r), bid


def _category(r):
    t, sec = _text(r), _sec(r)
    sl, _i = sec.lower(), _bid(r)
    f = r.get("fields") or {}
    if r.get("uiDerived"):
        return FR
    if "jsonPath" in (r.get("ref") or {}) or str(r.get("source", "")).lower().startswith("ui-evidence"):
        return META                                                  # a property of a browser-evidence file (path, size, tab id ...): evidence, never a requirement
    if r.get("type") == "user-story" or STORY.search(t):
        return US
    if r.get("type") == "acceptance-criterion" or CRITERION.match(t):
        return AC
    if GUIDANCE.search(t) or re.match(r"^(backlog )?governance\b|^document control\b|^how to read\b", sl):
        return DOC
    lab, body = split_label(t)
    if lab in ILLUSTRATIVE:
        return DOC                                                       # an example illustrates behaviour stated elsewhere
    kind = _structure_kind(r)
    if kind == "example":
        return DOC                                                       # under a worked-example heading: an illustration and test data, never a requirement (issue 7)
    if kind == "definition":
        return BG                                                        # a glossary entry: what a term means (issue 5)
    if lab and not (states_obligation(body) or describes_behaviour(body) or states_what_happens(body)):
        return DOC                                                       # a note that only explains: context, kept as evidence
    if COMMENT_STMT.match(t):                                        # a reviewer's comment on the document: a change someone asks for or a remark, never a confirmed requirement
        return DOC                                                    # kept in the inventory with its wording and anchor, and listed in `reviewComments`
    if kind == "comparison":
        return BG                                                        # a comparison restates the sections it compares
    if f.get("decisionStatus") == "proposed" or kind == "proposed" or (APPROVAL.search(t) and not _USER_STEP.match(t)):      # the heading, a status or an approval cue says so; the word "proposed" inside a requirement sentence does not
        return PD
    ctx = context_heading(sec, _row_label(t))
    if ctx:
        return ctx[0]                                                    # problems, risks, assumptions, later work and dependencies: context kept as evidence, never a requirement
    if "scope" in sl or re.match(r"^in scope\b", t, re.I):
        return SCOPE
    if "exclusion" in sl:
        return DEP if DEP_WORDS.search(t) else SCOPE
    if BOUNDARY.search(t):
        return SCOPE
    pl = _clean((r.get("ref") or {}).get("path") or sec).lower()      # the heading and its parents: a child inherits what the section above it says
    if RATIONALE.match(t):
        return BG                                                    # "This will help track ...": why the requirement matters, not a requirement itself
    if (BACKGROUND_SECTION.search(sl) and not STRONG_MODAL.search(t)) or (BACKGROUND_SECTION.search(pl) and not states_obligation(t) and not re.search(r"requirement|rule|decision", sl)):
        return BG
    if re.search(r"non-?functional|quality attributes?", pl):
        return NFR
    if CONFIRMED_RULES_SECTION.search(pl):
        return BR
    if re.search(r"\b(?:actors?|roles?|personas?|stakeholders?)\b", sl):
        return NFR if NFR_WORDS.search(t) else BR
    if "row" not in (r.get("ref") or {}) and structural_line(t):
        return DOC                                                       # a lead-in label, a document marker or a heading that lost its section: structure, never a requirement (F21)
    if states_obligation(t) or DATA_SECTION.search(pl) or REQUIREMENTS_SECTION.search(pl):                         # an obligation, or a section that defines data, validation, integration or interfaces
        return FR
    if describes_behaviour(t) or states_what_happens(t):                                                # a step the person takes, a response the system gives or what the business does: behaviour to build and test
        return FR
    if re.search(r"(?i)(?:^|[^a-z])(?:is|are)\s+(?:mandatory|required|optional|prohibited|forbidden|compulsory|not permitted|not allowed)(?:[^a-z]|$)", t):
        return FR                                                                                       # a stated constraint ("X and Y are mandatory") is a requirement even without a modal verb
    return BG if (re.match(r"^\d|^[A-Z]{2,4}-\d", sec) or "row" in (r.get("ref") or {})) else DOC


_DOC_MARKER = re.compile(r"^\W*(?:end of (?:the )?(?:document|file|report|section|appendix)|document (?:control|history|information)|revision history|version history|change log|table of contents|contents)\W*$", re.I)
_NUMBERED_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*)\.?\s+[A-Za-z_]")


def structural_line(text):
    """True when a line is document structure rather than content (F21): a lead-in label that introduces what follows ("End-User Benefits:", "Add Comment (Reviewer):"), a marker of the
    document's own furniture ("End of Document", "Document Control", "Revision History") or a short numbered heading that lost its section ("3 Recommended Indexes"). A line that states an
    obligation (a modal verb), a described behaviour or a stated response is never structure; an action word alone ("Add Comment (Reviewer):") does not make a title a requirement. Table rows are not judged here: a short cell is real data."""
    t = " ".join(str(text or "").split())
    if not t:
        return False
    words = [w for w in t.split() if re.search(r"\w", w)]                # a dash or an ampersand is not a word
    if t.endswith(":") and len(words) <= 8 and not MODAL.search(t) and not describes_behaviour(t) and not states_what_happens(t):
        return True                                                      # a title that introduces its steps ("Add Comment (Reviewer):"): the steps below it are the content;
                                                                         # a lead-in that itself states a response ("An inline form appears below the toolbar:") stays a requirement
    if states_obligation(t) or describes_behaviour(t) or states_what_happens(t):
        return False
    if _DOC_MARKER.match(t):
        return True
    return bool(_NUMBERED_HEADING.match(t)) and len(words) <= 8 and not t.endswith((".", "?", "!"))


def _title_of(sec):
    s = ANY_ID_PREFIX.sub("", sec)
    return re.sub(r"^\d+(?:\.\d+)+\.?\s+|^\d+\.\s*", "", s).strip(" -") or sec            # the whole section number ("3.1 "), never half of it ("1 Assembly")


_PAGE_NO = re.compile(r"^\W*(?:page\s*)?\d{1,4}\s*(?:of|/)\s*\d{1,4}\W*$|^\W*page\s+\d{1,4}\W*$|^\W*[-–—]?\s*\d{1,4}\s*[-–—]?\W*$", re.I)
_FOOTER = re.compile(r"^\W*(?:confidential|internal use only|all rights reserved|copyright\b|©|draft\b|printed on|document id\b)[^.!?]{0,80}$", re.I)


def _is_screen_record(r):
    """A record of a screen, control or diagram: the same label may legitimately repeat, so it is never page furniture."""
    return str(r.get("type") or "").startswith("ui-") or r.get("type") in ("component", "ui-element") or bool(r.get("uiDerived")) or bool((r.get("ref") or {}).get("screen"))


def _repeated_lines(all_stmts, is_row):
    """Short lines that recur many times in one source (a running header, footer or logo caption): {(source, text)}. A line with an obligation word is never one of them."""
    counts = {}
    for r in all_stmts:
        if is_row(r) or _is_screen_record(r):
            continue
        t = _clean(_text(r))
        if t and len(t) <= 80:
            counts[(r["source"], t.lower())] = counts.get((r["source"], t.lower()), 0) + 1
    return {k for k, n in counts.items() if n >= 3 and not states_obligation(k[1])}


def _noise_reason(text, repeats, source=""):
    """Why a line is page furniture (page number, confidentiality or copyright footer, running header), or ''. Nothing with an obligation word is noise."""
    t = _clean(text)
    if not t or states_obligation(t):
        return ""
    if _PAGE_NO.match(t):
        return "page number"
    if _FOOTER.match(t) or (source, t.lower()) in repeats:
        return "header or footer text"
    return ""


def enrich(all_stmts, is_row, ui_derived_ids=(), ui_gaps=(), reserved=(), defined_ids=()):
    """all_stmts: every statement record in document order (record rows included; `is_row(r)` tells them). `reserved` is every id token the sources use anywhere: a display id the engine
    generates never takes one of them (a footnote can never become BR-01). `defined_ids` is the ids the sources define (a row or paragraph that carries its own id), reconciled against the
    inventory by the quality gate. Returns (inventory, excluded_rows, questions, checks)."""
    reserved = {str(x).upper() for x in reserved}
    inv, excluded, counters = [], [], {}
    req_family = requirement_family(all_stmts, is_row)
    repeats = _repeated_lines(all_stmts, is_row)
    nt_groups = {}                       # one record per ID-headed sub-section inside a proposal (e.g. each proposed template) instead of one per line
    proposal, prop_sec, prop_path = None, None, None      # the section whose text says "proposed / for approval": its sub-sections are proposals too
    for r in all_stmts:
        text = _text(r)
        if is_row(r):
            row = _row_entry(r)
            if row is None:
                excluded.append(r)
                continue
            cat, shown, pre = row
            counters[pre or cat] = counters.get(pre or cat, 0) + 1
            disp = pre if pre and ("-" in pre or re.search(r"\d", pre)) else f"{pre or _PREFIX[cat]}-{counters[pre or cat]:02d}"
            while disp.upper() in reserved and not (pre and ("-" in pre or re.search(r"\d", pre))):      # a generated display id never takes an id the sources use
                counters[pre or cat] += 1
                disp = f"{pre or _PREFIX[cat]}-{counters[pre or cat]:02d}"
            inv.append({"id": r["id"], "uid": r.get("uid") or r["id"], "bizId": disp, "category": cat, "originalText": shown, "rawText": text, "type": "statement", "source": r["source"], "ref": r["ref"], "status": "unreviewed", "_rec": r,
                        **({"rowKind": {ACTOR_ROW: "actor", STATE_ROW: "state-transition", STATUS_ROW: "state-definition", DEF_ROW: "definition", EX_ROW: "example"}[pre]}
                           if pre in (ACTOR_ROW, STATE_ROW, STATUS_ROW, DEF_ROW, EX_ROW) else {})})
            continue
        sec0, path0 = _sec(r), _clean((r.get("ref") or {}).get("path") or "")
        in_tree = False
        if proposal is not None and sec0 != prop_sec:
            in_tree = bool(path0 and prop_path and (path0 == prop_path or path0.startswith(prop_path + " > ")))      # a descendant of the section that holds the proposal cue
            flat_sibling = bool(ANY_ID_PREFIX.match(sec0)) and not re.match(r"^\d+(?:\.\d+)*\.?\s", sec0) and not in_tree   # flat document: an ID-headed sub-section right after the cue
            if not in_tree and not flat_sibling:
                proposal, prop_sec, prop_path = None, None, None       # a different section ends the proposal context
        elif proposal is not None:
            in_tree = True
        cat = _category(r)
        noise = "" if _is_screen_record(r) else _noise_reason(text, repeats, r["source"])
        if noise:                                                              # page furniture is evidence about the file, never a requirement
            cat = META
        if cat == PD and proposal is None:
            proposal, prop_sec, prop_path = _title_of(sec0), sec0, path0
        elif (proposal and cat in (FR, BG, DOC) and not (req_family and section_family(sec0) == req_family) and r.get("type") not in ("user-story", "acceptance-criterion")
              and (in_tree or not states_obligation(text))):
            cat = PD                                                   # content under a section that says "proposed ... for approval" (its own sub-headings and IDs included)
        entry = {"id": r["id"], "uid": r.get("uid") or r["id"], "bizId": _bid(r), "category": cat, "originalText": text, "type": r["type"], "source": r["source"], "ref": r["ref"], "status": "unreviewed", "_rec": r}
        if noise and cat == META:
            entry["noise"] = noise
        if cat == PD:
            entry["_proposal"] = proposal or _sec(r)
        if (r.get("fields") or {}).get("decisionStatus"):
            entry["decisionStatus"] = r["fields"]["decisionStatus"]
        if r.get("uiDerived"):
            entry["evidenceClass"] = (r.get("fields") or {}).get("evidenceClass", "")
            entry["origin"] = "ui mockup to be built"
        m = re.match(r"^([A-Z][A-Z0-9]{1,7}(?:-[A-Z0-9]{1,8})*-\d+)\b", sec0) if cat == PD and proposal and not (req_family and section_family(sec0) == req_family) else None
        if m:                                                          # one record per ID-headed proposed item
            g = nt_groups.get(m.group(1).upper())
            if g is None:
                g = nt_groups[m.group(1).upper()] = {**entry, "bizId": m.group(1).upper(), "originalText": "", "members": [], "type": "statement"}
                g["_title"] = _title_of(_sec(r))
                inv.append(g)
            g["members"].append(r["id"])
            g["originalText"] = (g["originalText"] + " | " if g["originalText"] else "") + text
            continue
        inv.append(entry)
    for g in nt_groups.values():
        g["originalText"] = f"{g.pop('_title')}. {g['originalText']}"
    # display ids: the document's own id when it has one, otherwise a stable running number per category
    used = {e["bizId"] for e in inv if e["bizId"]} | reserved
    for e in inv:
        if e["bizId"]:
            continue
        pre = _PREFIX[e["category"]]
        counters[pre] = counters.get(pre, 0) + 1
        cand = f"{pre}-{counters[pre]:02d}"
        while cand in used:
            counters[pre] += 1
            cand = f"{pre}-{counters[pre]:02d}"
        e["bizId"] = cand
        used.add(cand)
    for e in inv:                                                             # a number the plugin gave never passes for an id of the document
        e["idOrigin"] = storytrace.id_origin(e["bizId"], e["_rec"])
    # parent links: a criterion belongs to its story (by id, else by position in the same section); a story keeps the BRD ids it cites
    by_id = {e["bizId"]: e for e in inv}
    last_story = {}
    for e in inv:
        sec = _sec(e["_rec"])
        if e["category"] == US:
            last_story[(e["source"], sec)] = e["bizId"]
            refs = sorted(set(REF_ID.findall(e["originalText"])))
            e["parentRef"] = ", ".join(refs)
        elif e["category"] == AC:
            m = re.match(r"^(.+-\d+)-\d+$", e["bizId"])
            parent = m.group(1) if m and m.group(1) in by_id and by_id[m.group(1)]["category"] == US else last_story.get((e["source"], sec), "")
            e["parentRef"] = parent or (f"Section: {_title_of(sec)}" if sec else "")
    qs, resolved, partial, states = _questions(inv, ui_gaps)
    ac_in = sum(1 for r in all_stmts if not is_row(r) and (r.get("type") == "acceptance-criterion" or CRITERION.match(_text(r))))
    checks = _gate(inv, qs, ac_in, defined_ids)
    for e in inv:
        e["rec"] = e.pop("_rec")
        e.pop("_proposal", None)
    checks["resolvedBacklogItems"] = resolved
    checks["partiallyResolvedItems"] = partial
    checks["decisionStates"] = states
    return inv, excluded, qs, checks


# ----------------------------------------------------------------------------------------------------------------------------------------------------------
PENDING = re.compile(r"(remains?\s+(?:to\s+be\s+)?(?:blocked|open|confirm\w*|undecided)|\bblocked\b|\bpending\b|\bproposed\b|not\s+(?:yet\s+)?(?:approved|confirmed|decided)|"
                     r"subject to (?:approval|confirmation|sign-?off)|\bawaiting\b|to be (?:confirmed|decided|determined|defined|agreed|specified)|\bTBD\b|\bTBC\b)", re.I)
_STOP_STEMS = {w.rstrip("s")[:6] for w in STOP}


def _seq(s):
    return [w.rstrip("s")[:6] for w in re.findall(r"[a-z]{2,}", str(s).lower())]


def _ngrams(s, lo=2, hi=4):
    """Contiguous word groups (stemmed, stop words kept in place) that hold at least two content words: the evidence that two texts name the same subject."""
    q, out = _seq(s), set()
    for n in range(lo, hi + 1):
        for i in range(len(q) - n + 1):
            g = tuple(q[i:i + n])
            if sum(1 for w in g if w not in _STOP_STEMS) >= 2:
                out.add(g)
    return out


def _span(stems, text):
    """Length of the shortest run of words in `text` that holds every stem in `stems` (a large number when they are not all there)."""
    q = _seq(text)
    pos = {s: [i for i, w in enumerate(q) if w == s] for s in stems}
    if not stems or any(not v for v in pos.values()):
        return 10 ** 6
    best = 10 ** 6
    for start in pos[next(iter(stems))]:
        lo = hi = start
        for s in stems:
            near = min(pos[s], key=lambda i: abs(i - start))
            lo, hi = min(lo, near), max(hi, near)
        best = min(best, hi - lo + 1)
    return best


def _facets(need):
    """The separate things a required resolution asks for ("A and B, C" -> three facets), each as a set of content stems."""
    parts = re.split(r"\band\b|[,;/]", str(need or ""), flags=re.I)
    return [(t, " ".join(p.split())) for p, t in ((p, _toks(p)) for p in parts) if t]


# A facet is also covered when the rule states the same thing in other words (a rule that records the editing actor, timestamp and prior and new values states the audit data).
# The table is deliberately small: a concept applies only when the facet names it AND the rule text carries one of its signs.
_CONCEPTS = (
    (re.compile(r"\b(audit\w*|history|trail|log(?:ged|ging)?)\b", re.I),
     re.compile(r"\b(audit\w*|history|trail|logged|timestamp\w*|time stamp|(?:prior|previous|old|before)\s+(?:and\s+(?:new|after)\s+)?(?:value|state)s?|(?:editing|acting|changing)\s+(?:actor|user)|changed by|who (?:changed|edited))\b", re.I)),
    (re.compile(r"\b(reason|justification|rationale)\b", re.I),
     re.compile(r"\b(reason|justification|rationale|why)\b", re.I)),
)


def _concept_covered(label, rule_text):
    return any(f.search(label) and r.search(rule_text) for f, r in _CONCEPTS)


def _eligible_rule(rule):
    """A rule that may answer an open item: a business rule the documents themselves mark confirmed (decisionStatus or a "confirmed ..." section). Proposed or unmarked text never answers anything."""
    return rule["category"] == BR and rule.get("decisionStatus") != "proposed" and (rule.get("decisionStatus") == "confirmed" or "confirmed" in _sec(rule["_rec"]).lower())


def _citable_statement(rule):
    """Any requirement-like statement of the documents (confirmed or not, not read from a screen): it may be QUOTED next to a question, never used to answer one."""
    return rule["category"] in (FR, BR, NFR) and not rule.get("origin") and rule.get("decisionStatus") != "proposed"


def _assess(title, need, inv, skip=None, eligible=None):
    """Compare one open item with the confirmed rules of every supplied document. Returns (state, best, related):
       'resolved' only when ONE confirmed rule names the same subject by a shared phrase (or a strong token match of three or more words), is not itself pending/blocked, and covers every facet
       of what the item asks for; 'partial' when a rule is related but leaves a facet uncovered, is itself pending, or the match is ambiguous; otherwise 'open'. Keyword overlap alone never resolves."""
    tt, facets, tg = _toks(title), _facets(need), _ngrams(title)
    cands = []
    for rule in inv:
        if rule is skip or not (eligible or _eligible_rule)(rule):
            continue
        rtext = rule["originalText"]
        rt = _toks(rtext)
        phrase = bool(tg & _ngrams(rtext))
        common = tt & rt
        shared = len(common)
        ratio = shared / len(tt) if tt else 0.0
        strong = phrase or (shared >= 2 and ratio >= 0.6 and _span(common, rtext) <= shared * 2)    # shared words that sit together in the rule, not scattered through it
        if not strong:
            continue                                                                                # a weak keyword overlap is never cited and never resolves
        unc = [label for f, label in facets if len(f & rt) / len(f) < 0.5 and not _concept_covered(label, rtext)]
        cands.append({"rule": rule, "key": (phrase, ratio, shared), "strong": strong, "uncovered": unc, "pending": bool(PENDING.search(rtext))})
    if not cands:
        return "open", None, []
    cands.sort(key=lambda c: c["key"], reverse=True)
    cands = [c for c in cands if c["key"][0] == cands[0]["key"][0]]          # a rule related only by word overlap is not cited next to one that names the subject by phrase
    best = cands[0]
    ambiguous = len(cands) > 1 and cands[1]["strong"] and cands[1]["key"] == best["key"]
    if best["strong"] and not best["pending"] and not best["uncovered"] and not ambiguous:
        return "resolved", best, cands[1:3]
    return "partial", best, cands[:3]


def _src(e):
    sec = _sec(e["_rec"])
    return f"{e['source']}, {e['bizId']}" + (f" ({_title_of(sec)})" if sec and not sec.upper().startswith(e["bizId"].upper()) else "")


def _rule_ref(c):
    r = c["rule"]
    return {"id": r["bizId"], "source": r["source"], "text": r["originalText"], "pending": c["pending"], "uncovered": list(c["uncovered"])}


_WHY = {"approval-request": "The document proposes this for sign-off; only the business can approve it, and nothing is treated as approved until then.",
        "missing-decision": "The supplied sources do not state this decision, so it cannot be treated as a requirement.",
        "partially-resolved": "A related rule exists but does not cover this part, so the remainder is still undecided."}
_OPTIONS = {"approval-request": ["Approve as written", "Changes needed", "Keep it open"]}


def _questions(inv, ui_gaps=()):
    """Returns (questions, resolved, partial, states). Every question has a questionType:
       approval-request  - the document itself proposes something for sign-off; the answer is an answer, never an approval
       missing-decision  - a decision the supplied documents do not answer
       partially-resolved- a confirmed rule answers part of it; only the remainder is asked, with the rule quoted"""
    out, seen, subjects = [], set(), []

    def add(text, e, qtype, who="Product Owner / business analyst", subject=None, **extra):
        key = re.sub(r"\W+", " ", text.lower()).strip()
        if key in seen:
            return
        seen.add(key)
        if subject and qtype != "approval-request" and not extra.get("aspect") and not extra.get("uiGap"):      # a UI gap is already ONE decision per screen and label set: another screen's gap is never folded into it      # a split-out aspect is its own decision: never merged into a sibling                  # the same subject raised twice (a decision table and a requirement sentence): one question, both sources kept
            toks = _toks(ANY_ID_PREFIX.sub("", subject))
            for qi, qtoks, qtype0 in subjects:
                if qtype0 != "approval-request" and len(toks) >= 2 and len(toks & qtoks) / min(len(toks), len(qtoks)) >= 0.8:
                    out[qi].setdefault("alsoRaisedAt", []).append(_src(e))
                    return
            subjects.append((len(out), toks, qtype))
        rules_ = [r["id"] for r in (extra.get("relatedRules") or []) if isinstance(r, dict)]
        decision = e.get("bizId") or ""
        out.append({"id": f"CQ-{len(out) + 1:02d}", "kind": "client-clarification", "questionType": qtype, "question": text, "source": _src(e), "askWho": who, "status": "open",
                    "about": {"id": e["id"], "source": e["source"], "ref": e["ref"]}, "decisionId": decision, "relatedIds": [x for x in dict.fromkeys([decision] + rules_ + list(extra.get("items") or [])) if x],
                    "whyNeeded": _WHY[qtype], "options": list(_OPTIONS.get(qtype, [])), "freeText": True, "answer": None, **extra})

    def ask_open(e, title, need, label, show_need=True, subject=None):
        state, best, related = _assess(subject or title, need, inv, skip=e)
        item = {"item": e["bizId"], "source": e["source"]}
        if state == "resolved":
            resolved.append({**item, "resolvedBy": best["rule"]["bizId"], "itemSource": e["source"], "resolvedBySource": best["rule"]["source"],
                             "note": "a confirmed rule names the same subject, is not itself pending, and covers every part of what was asked; the source documents are not changed"})
            states.append({**item, "state": "resolved", "rules": [best["rule"]["bizId"]]})
            return
        if state == "open":
            states.append({**item, "state": "open", "rules": []})
            if need and show_need and e["bizId"] and title.strip().upper() == e["bizId"].upper():      # the row has no subject of its own: its question is the subject
                q = need.strip().rstrip(".")
                add(f'{e["bizId"]} {label} in the document: {q}{"" if q.endswith("?") else "."} What has the business decided?', e, "missing-decision", subject=need)
                return
            add(f'"{title}" {label}' + (f" ({need})" if need and show_need else "") + ". What has the business decided?", e, "missing-decision", subject=f"{title} {need}")
            return
        rules = [_rule_ref(c) for c in related]
        cited = "; ".join(f'{r["id"]} ("{r["text"]}")' for r in rules[:2])
        left = [u for r in rules[:1] for u in r["uncovered"]]
        why = (" That rule is itself marked pending or blocked." if best["pending"] else "") + (f" Not covered by it: {', '.join(left)}." if left else "")
        partial.append({**item, "relatedRules": [r["id"] for r in rules], "uncovered": left, "pending": best["pending"]})
        states.append({**item, "state": "partially-resolved", "rules": [r["id"] for r in rules]})
        for asp in (left if len(left) > 1 else [None]):                  # each part the rule does not cover is its own decision: one question each
            rest = f" Not covered by it: {asp}." if asp else why
            if asp:
                rest = (" That rule is itself marked pending or blocked." if best["pending"] else "") + rest
            add(f'"{title}" {label} and is only partly answered by {cited}.{rest} What has the business decided' + (f" about {asp}?" if asp else " for the remainder?"), e, "partially-resolved",
                subject=f"{title} {need} {asp or ''}".strip(), relatedRules=rules, aspect=asp or "")

    def ask_ui(g):
        """One UI gap = one decision. A confirmed rule that names the same subject and covers every facet RESOLVES it (not asked again, the rule is referenced); one that covers part of it
        narrows the question to the remainder (partially-resolved, rule quoted); otherwise it is a missing-decision. The UI evidence travels with the question."""
        first = g["observations"][0] if g["observations"] else {}
        e = {"id": first.get("id", g["id"]), "bizId": g["id"], "source": first.get("evidenceFile") or "UI evidence", "ref": {"screen": ", ".join(g["screens"])},
             "_rec": {"ref": {"screen": ", ".join(g["screens"])}, "source": first.get("evidenceFile") or "UI evidence"}}
        src = f"{e['source']}, {', '.join(g['screens'])} screen" + ("s" if len(g["screens"]) > 1 else "")
        tried = [_assess(t, g["need"], inv) for t in ([g["title"]] + list(g.get("alts") or []))]
        state, best, related = next((x for x in tried if x[0] == "resolved"), None) or next((x for x in tried if x[0] == "partial"), None) or tried[0]
        if state == "open":
            # No confirmed rule answers it, but the documents may still SAY something about the subject (a draft BRD has no confirmed rules at all): quote it and ask to confirm,
            # instead of claiming that no source says anything. A statement that is not marked confirmed never resolves the gap.
            seen_ = [_assess(t, g["need"], inv, eligible=_citable_statement) for t in ([g["title"]] + list(g.get("alts") or []))]
            cand = next((x for x in seen_ if x[0] in ("resolved", "partial")), None)
            if cand:
                state, best, related = "partial", cand[1], (cand[2] if cand[0] == "partial" else [cand[1]] + list(cand[2]))
        prov = {"evidenceFiles": sorted({o.get("evidenceFile", "") for o in g["observations"] if o.get("evidenceFile")}), "origins": sorted({o.get("origin", "") for o in g["observations"] if o.get("origin")}),
                "evidenceClasses": sorted({o.get("evidenceClass", "") for o in g["observations"] if o.get("evidenceClass")}), "evidenceRefs": sorted({o.get("evidenceRef", "") for o in g["observations"] if o.get("evidenceRef")})}
        gap = {"category": g["category"], "screens": g["screens"], "relatedObservations": [{"id": o["id"], "label": o["label"], "role": o["role"], "screen": o["screen"]} for o in g["observations"]],
               "controlIds": g["controlIds"], "known": g["known"][:1].upper() + g["known"][1:], "unknown": g["unknown"], "whyClarificationNeeded": g["why"], "impact": g["impact"], "provenance": prov}
        item = {"item": g["id"], "source": src}
        if state == "resolved":
            resolved.append({**item, "resolvedBy": best["rule"]["bizId"], "itemSource": src, "resolvedBySource": best["rule"]["source"], "uiGap": g["category"],
                             "note": "a confirmed rule names the same subject, is not itself pending, and covers every part of what the UI leaves open; not asked again"})
            states.append({**item, "state": "resolved", "rules": [best["rule"]["bizId"]]})
            return
        if state == "open":
            states.append({**item, "state": "open", "rules": []})
            add(g["question"], e, "missing-decision", subject=f"{g['title']} {g['need']}", source=src, uiGap=gap, relatedRules=[])
            return
        rules = [_rule_ref(c) for c in related]
        cited = "; ".join(f'{r["id"]} ("{r["text"]}")' for r in rules[:2])
        left = [u for r in rules[:1] for u in r["uncovered"]]
        why = (" That rule is itself marked pending or blocked." if best["pending"] else "") + (f" Not covered by it: {', '.join(left)}." if left else "")
        partial.append({**item, "relatedRules": [r["id"] for r in rules], "uncovered": left, "pending": best["pending"], "uiGap": g["category"]})
        states.append({**item, "state": "partially-resolved", "rules": [r["id"] for r in rules]})
        add(f"{g['known'][:1].upper() + g['known'][1:]} This is only partly answered by {cited}.{why} What has the business decided for the remainder ({g['unknown']})?", e, "partially-resolved",
            subject=f"{g['title']} {g['need']}", source=src, uiGap=gap, relatedRules=rules)     # one UI gap = one decision: its facets are listed, not split

    resolved, partial, states = [], [], []
    # 1. blocked/open decisions (decision backlogs, decision tables)
    for e in inv:
        if e["category"] == UD:
            title = e["originalText"].split(" - ")[0].strip()
            if e["bizId"] and title.upper().startswith(e["bizId"].upper()):
                title = title[len(e["bizId"]):].strip() or title                 # the item's own ID is a reference, not part of its subject
            need = re.search(r"Required resolution:\s*(.+?)\.?$", e["originalText"])
            ask_open(e, title, need.group(1) if need else "", "is still an open decision")
    # 2. proposals the document itself puts forward for approval, one question per proposed subject (section), never mixed with missing-information questions
    groups = {}
    for e in inv:
        by_heading = e["category"] == PD and _structure_kind(e["_rec"]) == "proposed"
        if e["category"] == PD and (APPROVAL.search(e["originalText"]) or APPROVAL.search(_sec(e["_rec"])) or e.get("_proposal") or e.get("decisionStatus") == "proposed" or by_heading):
            heading = next((p.strip() for p in _clean((e["_rec"].get("ref") or {}).get("path") or "").split(" > ") if PROPOSED_HEADING.search(p)), None) if by_heading else None
            groups.setdefault(e.get("_proposal") or heading or _sec(e["_rec"]), []).append(e)      # every part of one proposing section is ONE approval question (issue 8)
    def _same(k):                                          # "4. Proposed milestone logic" and "milestone logic" name one subject
        return " ".join(re.sub(r"(?i)\bproposed\b|^\s*\d+(?:\.\d+)*\.?", " ", re.sub(r"\s*[-—].*$", "", ANY_ID_PREFIX.sub("", k))).lower().split())
    merged = {}
    for key, items in groups.items():
        first = next((k for k in merged if _same(k) == _same(key)), None)
        if first is None:
            merged[key] = list(items)
        else:
            merged[first] += [e for e in items if e not in merged[first]]
            if re.match(r"^\d", key) and not re.match(r"^\d", first):          # keep the numbered heading: it is the one the reader can find
                merged = {(key if k == first else k): v for k, v in merged.items()}
    groups = merged
    for key, items in groups.items():
        topic = re.sub(r"\s*[-—].*$", "", ANY_ID_PREFIX.sub("", key)).strip() or key      # the section as the document numbers it ("3.1 Assembly"): findable and never ambiguous
        topic = re.sub(r"(?i)^proposed\s+", "", topic)
        ids = [e["bizId"] for e in items if e["bizId"]]
        states.append({"item": ids[0] if ids else key, "state": "proposed", "rules": []})
        add(f'The document proposes "{topic}" for approval. Do you approve it as written, or what should change?', items[0], "approval-request", items=ids, recordsApproval=False)       # the ids of the parts stay in `items`, never in the question text
    # 3. open points inside requirements that the business (not engineering) must settle
    for e in inv:
        if e["category"] in (UD, PD, DOC, META, AC):
            continue
        for sent in re.split(r"(?<=[.;])\s+", e["originalText"]):
            if not OPEN_POINT.search(sent) or INTERNAL.search(sent) or MARKER_CONVENTION.search(sent):
                continue
            phrase = re.sub(r"\s+", " ", OPEN_POINT.sub("", sent)).strip(" .;,")      # the subject without the marker: used to match rules and repeats only
            quoted = re.sub(r"\s+", " ", sent).strip(" .;,")                           # the question quotes the document word for word, marker included (17 Dec 2026: "[TBD]" was quoted as "[]")
            title = _title_of(_sec(e["_rec"]))
            ask_open(e, title, phrase, f'({e["bizId"]}): the document says "{quoted}", which is still to be confirmed', show_need=False, subject=f"{title} {phrase}")
    # 4. missing decisions the observed UI leaves open (uigaps): resolved against the confirmed rules of the other sources like every other open item
    for g in ui_gaps:
        ask_ui(g)
    return out, resolved, partial, states

def _gate(inv, qs, ac_in, defined_ids=()):
    """The checks run before the output is finalised; each is a recorded fact, not a claim. Source-id reconciliation: every id the sources DEFINE (a table row or a paragraph that carries
    its own id) must be an inventory entry; an id that never reached the inventory fails the gate and is listed."""
    in_inv = {str(e["bizId"]).upper() for e in inv if e.get("bizId")}
    defined = sorted({str(i).upper() for i in defined_ids})
    lost = [i for i in defined if i not in in_inv]
    ac_entries = [e for e in inv if e["category"] == AC]
    guidance_as_req = [e["bizId"] for e in inv if e["category"] in (FR, BR, NFR) and GUIDANCE.search(e["originalText"])]
    ui_ok = all(e["category"] == FR for e in inv if e.get("origin") == "ui mockup to be built")
    orphan = [e["bizId"] for e in ac_entries if not e.get("parentRef")]
    retained = len(ac_entries) == ac_in
    return {"acceptanceCriteriaInSource": ac_in, "acceptanceCriteriaRetained": len(ac_entries), "acceptanceCriteriaWithoutParent": orphan,
            "guidanceClassifiedAsRequirement": guidance_as_req, "everyQuestionHasSource": all(q["source"] for q in qs), "duplicateQuestions": len(qs) - len({q["question"] for q in qs}),
            "sourceIdsDefined": len(defined), "sourceIdsInInventory": len(defined) - len(lost), "sourceIdsMissing": lost,
            "passed": retained and not guidance_as_req and ui_ok and all(q["source"] for q in qs) and not lost}


# --- evidence status (REQ-COM-003) --------------------------------------------------------------------------------------------------------------------------------------
EVIDENCE_STATUSES = ("Source-confirmed", "User-confirmed", "Analysis-derived", "Proposed", "Assumption", "Pending clarification", "Not applicable")


def evidence_status(entry):
    """(status, basis) for one inventory entry, from what the entry itself records. "User-confirmed" is never assigned here: it needs a recorded answer (see the answer register).
    The status says how well the SOURCE supports the item; it never turns a proposal or an assumption into an approved requirement."""
    cat = entry.get("category")
    if entry.get("origin") == "ui mockup to be built":
        return "Proposed", "read from a screen the person said is to be built; a candidate, not a confirmed requirement"
    if entry.get("evidenceClass") in ("inferred-behavior", "unconfirmed-assumption"):
        return "Assumption", "inferred from appearance or a placeholder; not a rule"
    ds = entry.get("decisionStatus")
    if cat == PD or ds == "proposed":
        return "Proposed", "the document puts this forward for sign-off; nothing is approved until the business says so"
    if cat == UD or ds == "unresolved":
        return "Pending clarification", "the document marks this decision as open or blocked"
    if cat in (BG, DOC):
        return "Not applicable", "background or guidance text, not a requirement"
    if ds == "confirmed":
        return "Source-confirmed", "the document marks this decision as confirmed"
    return "Source-confirmed", "stated in the supplied source"

