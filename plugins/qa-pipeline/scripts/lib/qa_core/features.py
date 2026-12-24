"""Requirements Discovery: the canonical model of what is being built.

Pure functions over the classified inventory (and the UI and diagram records). Nothing is invented and nothing is specific to one document: a feature is a group the document itself
makes (the family of numbered sections that holds most of its requirements, a screen, a titled entry of a change list), roles are the ones the document's own actors table names, the
vocabulary used to classify a statement is general software vocabulary, and every text shown is the source's own wording. Everything added is an extra field, so an output without it
(an older file) stays valid.

  build(inventory, questions, contradictions, ui_limitations, recs, arch)
      -> {features, businessContext, sources, requirements, actors, uiScreens, uiControls, integrations, exceptionHandling, workflows, limitations}
      and, in place, adds to each requirement-like inventory entry: featureId, featureBasis, reqCategory, secondaryCategories, evidenceClass, verificationStatus, confidence;
      and to each question: featureId, relatedFeatureIds.
  finalize(model, questions, inventory)
      -> adds the questions an integration without failure handling calls for, completes every question's record, and returns coverage and traceability.
"""
import re
from collections import Counter

from .classify import section_family
from .records import unlabel, IMPERATIVE, MODAL, _USER_STEP, _SYSTEM_RESPONSE, _OUTCOME_LINE, _DOES

GENERAL = "F-GEN"
REQUIREMENTS = ("Functional Requirement", "Business Rule", "Non-Functional Requirement")
REQ_LIKE = REQUIREMENTS + ("Acceptance Criterion", "Proposed Decision", "Unresolved Business Decision", "Dependency")
STOP = set("the a an and or of to is be for in on by with that this are can must only user users not may will shall from as at it its their there should have has been into also each every any all new "
           "existing than then when who which what how per via".split())
GENERIC = {"review", "reviewer", "item", "work", "data", "status", "require", "system", "application", "project"}      # words too common to tell one feature from another
LINK_MIN = 3                                                        # a title word counts 2, a body word 1: one shared word is never enough
PURPOSE_CUE = re.compile(r"\b(?:so that|in order to|to enable|to allow|to ensure|purpose|goal|objective)\b", re.I)
_CELL_LABEL = re.compile(r"^\s*([^:|]{1,40}):\s*(.*)$", re.S)


def states_purpose_of(text, name):
    """True when `text` can state the purpose of the feature called `name` (F129). A sentence with a purpose cue can. A labelled table row ("File: x.ts | Purpose: ...") states the
    purpose of the thing its FIRST cell names, so it is the feature's purpose only when that cell names the feature; otherwise its "Purpose" is a column label about something else."""
    t = str(text or "")
    if not PURPOSE_CUE.search(t):
        return False
    from .classify import structural_line
    if structural_line(t):
        return False                                                     # a heading ("1 Master Tables - Purpose & Usage") names a topic; it states no purpose
    cells = [c for c in (x.strip() for x in t.split("|")) if c]
    labelled = [m for m in (_CELL_LABEL.match(c) for c in cells) if m]
    if len(cells) < 2 or len(labelled) < 2:
        return True
    subject = _CELL_LABEL.match(cells[0])
    words = lambda s: {w for w in re.findall(r"[a-z]{3,}", str(s).lower()) if w not in STOP}
    named, own = words(subject.group(2) if subject else cells[0]), words(name)
    return bool(own) and len(named & own) * 2 >= len(own)


_SUMMARY = re.compile(r"(?:\d+[.)]?\s*)?(?:(?:executive |project |business |document )?(?:summary|overview)|introduction|vision|purpose(?: of (?:this|the) document)?|about(?: this document)?|business context)", re.I)
_SECTION_ROLES = (("summary", _SUMMARY), ("problem", re.compile(r"problem|background|challenge", re.I)), ("outcomes", re.compile(r"outcome|objective|goal|benefit", re.I)))
_IN_OUT = re.compile(r"in scope[^:]*:\s*(.*?)(?:\n|\s)*out of scope[^:]*:\s*(.*)$", re.I | re.S)

NOT_SPECIFIED = "Not specified in the supplied sources."
UI, BACKEND, INTEGRATION, EXCEPTION, RULE, DATA, WORKFLOW, SECURITY, NFR_CLASS, REPORTING, INFRA, CONSTRAINT, UNCLASSIFIED = (
    "UI / Frontend", "Backend", "Integration", "Exception Handling", "Business Rule", "Data", "Workflow", "Security", "Non-Functional", "Reporting and Analytics",
    "Infrastructure and Deployment", "Dependency / Constraint", "Unclassified")
# General vocabulary of software requirements (not of any one project). A statement may match several classes: the first match is its primary class, the others are secondary.
_CLASS_RULES = tuple((name, re.compile(rx, re.I)) for name, rx in (
    (EXCEPTION, r"\b(invalid|error\w*|declin\w*|fail\w*|time-?outs?|unavailab\w*|unauthori[sz]ed|forbidden|reject\w*|denied|duplicate\w*|conflict\w*|retr(?:y|ies)|recover\w*|rollback|unsupported|exception\w*)\b"),
    (INTEGRATION, r"\b(integrations?|publish(?:es|ed)?\s+an?\s+\w+\s+(?:event|message)|consum(?:es|ed)\s+\w+\s+(?:events?|messages?)|subscrib\w+|message (?:queue|broker|bus)|event (?:bus|stream)|over (?:REST|HTTPS?|gRPC|SOAP)|integrat(?:e|es|ed|ing)\s+(?:with|to|into)\s+(?:the\s+|an?\s+)?(?-i:[A-Z][A-Za-z0-9]+)|endpoints?|webhooks?|payloads?|protocols?|third[- ]party|upstream|downstream|(?:external|configured)\s+(?:\w+\s+)?(?:systems?|services?|applications?|tools?|sources?)|(?:internal|existing)\s+(?:\w+\s+)?(?:systems?|services?|applications?)|(?!and\b|the\b|an?\b|of\b|in\b|to\b|via\b)[A-Za-z]+\s+APIs?|REST|SOAP|gRPC)\b"),
    (SECURITY, r"\b(authori[sz]ation|authori[sz]e[sd]?\s+(?:to|access|by)\b|authori[sz]ing|authenticat\w*|permission\w*|access control|restrict\w*|(?:grant|limit|provide)\w*\s+access|access\s+(?:to|is|will)|encrypt\w*|credential\w*|confidential\w*|sensitive)\b"),
    (UI, r"\b(screens?|pages?|buttons?|dropdowns?|drop-down|filters?|tabs?|menu|forms?|labels?|display\w*|show\w*|columns?|grid|panel|links?|click\w*|field visibility|renam\w*|footers?|headers?|visib\w*|prominent|banner|tooltips?|icons?|checkbox\w*|toggles?|options?\s+in|using\s+\+|rows?|select\w*|choos\w*|from the (?:\w+ )?list)\b"),
    (REPORTING, r"\b(reports?|reporting|analytics|dashboards?|export\w*|charts?|metrics?|kpis?)\b"),
    (INFRA, r"\b(deploy\w*|environments?|servers?|hosting|infrastructure|backups?|monitor\w*|scal\w*|availability|uptime)\b"),
    (DATA, r"\b(fields?|entity|entities|schema|attributes?|timestamps?|retention|data model|stor\w*|records?|captur\w*|retain\w*|preserv\w*|histor\w*|track\w*|maintain\w*)\b"),
    (WORKFLOW, r"\b(workflow\w*|flows?|transition\w*|sequence\w*|stages?|steps?|then|next|approv\w*|re-?submit\w*|state|initiat\w*|reopen\w*|verif\w*|request(?:s|ed)?\s+changes|raise\w*|hand-?off)\b"),
    (BACKEND, r"\b(validat\w*|persist\w*|calculat\w*|notif\w*|audit\w*|assign\w*|cancel\w*|activate\w*|process\w*|creat\w*|updat\w*|sav\w*|submit\w*|draft\w*|disabl\w*|exclud\w*)\b"),
    (RULE, r"\b(only|must not|cannot|can not|not allowed|eligib\w*|unless|at least|at most|no more than|maximum|minimum|mandatory|required|remains?\s+separate|independent of)\b")))
_ACTOR = re.compile(r"^(?:the |an? |each |every |any )?([A-Za-z][A-Za-z /'-]{1,50}?)\s+(?:shall|must|should|will|can|may|is able to|are able to|needs? to|has to)\s+(?:not\s+)?(?:be able to\s+)?(.+)$", re.I | re.S)
_TRIGGER = re.compile(r"\b(?:when|whenever|once|after|before|upon|if|unless|while)\b\s+(.{3,120}?)(?:[,;.]|\bthen\b|$)", re.I)
_OUTCOME = re.compile(r"\b(?:so that|in order to|resulting in|which results in|then)\b\s+(.{3,160}?)(?:[;.]|$)", re.I)
_PRECOND = re.compile(r"\b(?:given|provided that|only if|only when|only after|only while|assuming)\b\s+(.{3,120}?)(?:[,;.]|\bthen\b|$)", re.I)
_PRIORITY = re.compile(r"\bpriority\s*[:=]?\s*(P[0-3]|critical|high|medium|low|must|should|could)\b", re.I)
_RECOMMEND = re.compile(r"\b(?:recommend\w*|suggest\w*|it would be better|consider\s+\w+ing)\b", re.I)
_BULLET = re.compile(r"\s*[\u2022\u25aa\u25e6\u25cf]\s*|\n+\s*[-*]\s+|\n+\s*\d+[.)]\s+")


def _stem(word):
    for suf in ("ations", "ation", "ings", "ing", "ions", "ion", "ments", "ment", "ed", "es", "s"):
        if word.endswith(suf) and len(word) - len(suf) >= 4 and not (suf == "s" and word[-2] in "su"):
            return word[:-len(suf)]
    return word


def _stems(text):
    return {_stem(w) for w in re.findall(r"[a-z]{3,}", str(text).lower()) if w not in STOP}


def _section(e):
    return str((e.get("ref") or {}).get("section") or "").strip()


def _top_section(e):
    path = str((e.get("ref") or {}).get("path") or "")
    return path.split(" > ")[0].strip() if path else _section(e)


def document_title(entries, source=""):
    """A document's own title: the first top-level heading of its entries that is not a numbered section ("Milestone Status Updates", "Business Requirements
    Document (BRD)"), else the file name without its extension. A numbered section ("2. Key terms") is a part of the document, never its title (issue 9)."""
    for e in entries:
        t = _top_section(e)
        if t and t.lower() not in ("none", "") and not re.match(r"^\d+(?:\.\d+)*[.)]?\s", t):
            return t
    import os
    return os.path.splitext(os.path.basename(str(source)))[0] if source else ""


def _title(section):
    """'XX-02  Review initiation' -> 'Review initiation'; '13. Notification catalogue and templates' -> 'Notification catalogue and templates'."""
    t = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", section)
    t = re.sub(r"^[A-Za-z]{1,8}[-_ ]?\d+\s*[—–:-]?\s*", "", t)
    return " ".join(t.split()) or section


_family = section_family


def _ref_of(e):
    ref = e.get("ref") or {}
    where = ref.get("section") or ref.get("screen") or (f"line {ref['line']}" if ref.get("line") else "") or (f"row {ref['row']}" if ref.get("row") else "")
    return {"id": e.get("bizId") or e["id"], "source": e["source"], "where": where}


def _is_ui(e):
    return e.get("origin") == "ui mockup to be built" or bool((e.get("ref") or {}).get("screen"))


def _is_context(e):
    """An actors-table row or a requirement of a summary section: business context, shown as such and not as a feature."""
    if e.get("rowKind") == "actor":
        return True
    sec = _section(e)
    return bool(sec) and bool(_SUMMARY.search(sec)) and e.get("category") in REQUIREMENTS and _family(sec) is None


# Concerns a statement can carry besides its primary class. They are tags (secondary classes), so the registers keyed on the primary class are unchanged.
_STATE_CHANGE = re.compile(r"(?i)\b(?:status|state|stage)\b.{0,40}\b(?:moves?|changes?|becomes?|goes|returns?|transitions?|unlocks?)\b|\b(?:moves?|goes|returns?|changes?)\s+(?:back\s+)?to\s+[A-Z][A-Z _-]{2,}")
_TAG_AUTH = re.compile(r"(?i)(?:\bonly\s+(?:the\s+|an?\s+)?[A-Za-z/ -]{2,40}?\s+(?:can|may|is allowed to|are allowed to)\b|\b(?:can|may|must|shall)\s+not\s+(?:be\s+able\s+to\s+)?(?:edit|delete|approve|cancel|view|change|access)\b"
                       r"|\b(?:is|are)\s+(?:not\s+)?(?:allowed|permitted|authori[sz]ed)\s+to\b|\bpermissions?\b|\baccess\s+(?:is\s+)?(?:restricted|limited)\b|\b(?:can|may)\s+(?:edit|delete|approve|cancel|override|amend|reassign|waive|adjust|grant|revoke|reset|unlock|issue|refund|void)\b)")
_TAG_VALID = re.compile(r"(?i)(?:\b(?:must|has to|have to)\s+be\s+(?:closed|completed|resolved|provided|entered|filled|selected|unique|valid)\b|\bmandatory\b|\brequired\b|\bblocked\s+(?:while|until|when)\b"
                        r"|\bat\s+least\b|\bat\s+most\b|\bno\s+more\s+than\b|\bmaximum\b|\bminimum\b|\bvalidat\w*|\bformat\b|\bcannot\s+be\s+(?:empty|blank)\b|\bbefore\s+(?:a|an|the)\s+[A-Za-z ]{2,40}\s+can\b)")
_TAG_NOTIFY = re.compile(r"(?i)\b(?:notif\w*|e-?mails?|alerts?|reminders?|sms|messages?\s+(?:is|are)\s+sent|is\s+informed|are\s+informed)\b")
_SECTION_CUE = ((SECURITY, re.compile(r"(?i)security|access|permission|authori[sz]ation")), (RULE, re.compile(r"(?i)business rules?|policies|policy")),
                (DATA, re.compile(r"(?i)(?<![A-Za-z0-9])data(?![A-Za-z0-9])|fields?")), (WORKFLOW, re.compile(r"(?i)workflow|process|status|lifecycle")))


def classification_tags(e, text=None):
    """The extra concerns a statement carries (Authorization, Validation, Notification), each with the wording that shows it. Read from the sentence's form, not from one keyword."""
    text = " ".join(str(text if text is not None else (e.get("originalText") or "")).split())
    out = {}
    for tag, rx in (("Authorization", _TAG_AUTH), ("Validation", _TAG_VALID), ("Notification", _TAG_NOTIFY)):
        m = rx.search(text)
        if m:
            out[tag] = m.group(0).strip()
    return out


def classify_responsibility(e, text=None):
    """(primary class, secondary classes): the projection of the classification dimensions (see `classification`). If the dimensions cannot be computed the keyword reading below is used."""
    text = text if text is not None else (e.get("originalText") or "")
    try:
        from . import classification
        dim = classification.dimensions(e, text)
        primary, secondary = classification.legacy(dim, e)
        if _is_ui(e):
            secondary = [x for x in ([primary] if primary != UI else []) + list(secondary) if x != UI]
            primary = UI
        return primary, secondary
    except Exception:                                    # noqa: BLE001
        return _classify_keywords(e, text)


def _classify_keywords(e, text=None):
    """(primary class, secondary classes) of a requirement-like entry or of one statement of it (`text`). Several signals vote, not one keyword: the source's own category, how many distinct
    words of a class the sentence uses, the heading it sits under, and the sentence's form (who may do what, what must hold before, who is told). Authorization, Validation and Notification are
    added as secondary tags. UNCLASSIFIED when nothing in the wording says."""
    text = text if text is not None else (e.get("originalText") or "")
    tags = classification_tags(e, text)
    primary, secondary = _classify_base(e, text)
    if primary == UNCLASSIFIED and tags:
        primary = SECURITY if "Authorization" in tags else BACKEND
    if "Authorization" in tags and primary in (RULE, UNCLASSIFIED, WORKFLOW, DATA) and not _is_ui(e):        # who may do something is an access decision wherever it is stated
        secondary = [x for x in [primary] + list(secondary) if x != SECURITY]
        primary = SECURITY
    extra = [t for t in tags if t not in secondary and t != primary]
    return primary, [x for x in list(secondary) + extra if x != primary]


def classification_basis(e, text=None):
    """Why a statement has its classes: the source category, the heading cue, the words, and the form-based tags."""
    text = text if text is not None else (e.get("originalText") or "")
    why = []
    if e.get("category"):
        why.append(f'source category "{e["category"]}"')
    sec = _section(e)
    for cls, rx in _SECTION_CUE:
        if sec and rx.search(sec):
            why.append(f'heading "{sec}" ({cls})')
            break
    names = [name for name, rx in _CLASS_RULES if rx.search(text)]
    if names:
        why.append("wording: " + ", ".join(names[:4]))
    why += [f'{t}: "{w}"' for t, w in classification_tags(e, text).items()]
    return "; ".join(why) or "no wording or structure says"


_NUMBER_LIMIT = re.compile(r"(?i)\b(?:after|more than|fewer than|exceed\w*|at least|at most|up to|within|under|over|every|per)\b.{0,30}\b\d+(?:\.\d+)?\b|\b\d+(?:\.\d+)?\s*(?:%|percent|ms|milliseconds?|seconds?|minutes?|hours?|days?|months?|characters?|books?|points?|times)\b")
_PERFORMANCE = re.compile(r"(?i)\b\d+(?:\.\d+)?\s*(?:%|percent|ms|milliseconds?|seconds?)\b.{0,40}\b(?:requests?|time|uptime|response|respond|available|availability|load|users)\b|\b(?:respond|response|available|availability|uptime|latency|throughput)\b.{0,60}\b\d")
_CALCULATION = re.compile(r"(?i)\b(?:for (?:every|each)|per (?:unit|day|item|pound|hour|month)|\d+(?:\.\d+)?\s+per\b|exchange\w*\s+\d|up to \d+|at most \d+|no more than \d+|maximum of \d+)\b")


def _classify_base(e, text):
    hits = [name for name, rx in _CLASS_RULES if rx.search(text)]
    if hits and hits[0] == EXCEPTION and _NUMBER_LIMIT.search(text) and not re.search(r"(?i)\b(?:error|message|retry|try again|unavailable|time-?out)\b", text):
        hits = [RULE] + [h for h in hits if h != RULE]                  # a failure COUNTED against a threshold ("locked after 3 failed attempts") is a rule; only a response to failure is exception handling
    if hits and _STATE_CHANGE.search(text) and hits[0] != WORKFLOW:
        hits = [WORKFLOW] + [h for h in hits if h != WORKFLOW]          # a change of status is the main behaviour of a sentence that also notifies, rejects or records
    sec = _section(e)
    if len(hits) > 1 and sec:                                           # the heading the statement sits under breaks a tie between classes its wording fits
        for cls, rx in _SECTION_CUE:
            if cls in hits and rx.search(sec):
                hits = [cls] + [h for h in hits if h != cls]
                break
    if _is_ui(e):
        return UI, [h for h in hits if h != UI]
    cat = e.get("category")
    if cat == "Non-Functional Requirement":
        return NFR_CLASS, hits
    if cat == "Dependency":
        return CONSTRAINT, hits
    if cat == "Business Rule":                      # a rule is enforced somewhere: that place is its primary class, "Business Rule" stays as a secondary one
        others = [h for h in hits if h != RULE]
        return (others[0], others[1:] + [RULE]) if others else (RULE, [])
    if hits:
        return hits[0], hits[1:]
    form = " ".join(str(text).split())                                  # the words say nothing: the form of the sentence still tells what kind of behaviour it is
    if _PERFORMANCE.search(form):
        return NFR_CLASS, []
    if _CALCULATION.search(form) or (_NUMBER_LIMIT.search(form) and _DOES.search(form)):
        return RULE, []
    if _STATE_CHANGE.search(form) or _OUTCOME_LINE.match(form):
        return WORKFLOW, []
    if _USER_STEP.match(form):
        return UI, []
    if _SYSTEM_RESPONSE.search(form):
        return BACKEND, []
    return UNCLASSIFIED, []


def evidence_class(e, corroborated=False):
    """Explicit, Visual, Corroborated, Derived, Inferred or Recommended. Confidence, verification and authority are separate fields."""
    if _is_ui(e):
        return "Inferred" if "infer" in str(e.get("evidenceClass") or "").lower() else "Visual"
    if _RECOMMEND.search(e.get("originalText") or ""):
        return "Recommended"
    status = e.get("evidenceStatus")
    if status == "Assumption":
        return "Inferred"
    if status == "Analysis-derived":
        return "Derived"
    return "Corroborated" if corroborated else "Explicit"


def verification_status(e, conflicting):
    if {e.get("id"), e.get("bizId")} & conflicting:
        return "Conflicting"
    if _is_ui(e):
        return "Observed in the application"
    if e.get("category") in ("Unresolved Business Decision",) or e.get("evidenceStatus") == "Pending clarification":
        return "Pending decision"
    if e.get("category") == "Proposed Decision" or e.get("evidenceStatus") == "Proposed":
        return "Proposed, not approved"
    return "Stated in the source"


def confidence(e):
    ev, ver = e.get("evidenceClass"), e.get("verificationStatus")
    if ver == "Conflicting" or ev in ("Inferred", "Recommended"):
        return "Low"
    return "High" if ev in ("Explicit", "Corroborated") and ver == "Stated in the source" else "Medium"


def _corroborated(inventory):
    """ids of the entries a second source states in nearly the same words (shared wording of at least 60 percent)."""
    items = [(id(e), e["source"], _stems(e["originalText"]) - GENERIC) for e in inventory if e.get("category") in REQ_LIKE and not _is_ui(e)]
    out = set()
    for i, (a, sa, ta) in enumerate(items):
        for b, sb, tb in items[i + 1:]:
            if sa != sb and ta and tb and len(ta & tb) / len(ta | tb) >= 0.6:
                out.update((a, b))
    return out


def _conflicting_ids(contradictions):
    return {s.get("id") for c in contradictions or [] for s in ((c or {}).get("left") or {}, (c or {}).get("right") or {}) if s.get("id")}


def _feature_family(inventory):
    """The family of numbered sections that holds the most requirement statements (at least two sections), or None. The document names it; nothing is assumed about the letters."""
    held = {}
    for e in inventory:
        if e.get("category") in REQUIREMENTS and not _is_ui(e) and not _is_context(e):
            fam = _family(_section(e))
            if fam:
                held.setdefault(fam, []).append(_section(e))
    best = max(held.items(), key=lambda kv: len(kv[1]), default=None)
    return best[0] if best and len(set(best[1])) >= 2 else None


def _document_titles(inventory):
    """{source: title} of a source whose statements all sit under ONE top-level heading: that heading is the document's title, not a feature of the product."""
    tops = {}
    for e in inventory:
        if e.get("origin") == "ui mockup to be built" or (e.get("ref") or {}).get("screen"):
            continue
        top = _top_section(e)
        if top:
            tops.setdefault(e["source"], Counter())[top] += 1
    return {src: c.most_common(1)[0][0] for src, c in tops.items() if len(c) == 1 or c.most_common(1)[0][1] / sum(c.values()) >= 0.9}


def _group_key(e, family, titles=None):
    """(key, name, kind) of the group the document itself puts an entry in, or None when it sits in a general section."""
    if _is_ui(e):
        scr = str((e.get("ref") or {}).get("screen") or "").strip()
        return (f"screen:{e['source']}:{scr}", scr, "screen") if scr else None
    sec = _section(e)
    if family and _family(sec) != family:                                  # a sub-heading ("Adding Findings") belongs to the numbered section above it in the heading path
        for part in reversed(str((e.get("ref") or {}).get("path") or "").split(" > ")[:-1]):
            if _family(part.strip()) == family:
                sec = part.strip()
                break
    if family and _family(sec) == family:
        return (f"sec::{' '.join(re.sub(r'[^a-z0-9 ]+', ' ', _title(sec).lower()).split())}", _title(sec), "feature")      # one feature per step TITLE: the same step in two documents is one feature
    if not family and e.get("category") in REQUIREMENTS + ("Proposed Decision",) and _top_section(e) and not (e.get("ref") or {}).get("line") and _top_section(e) != (titles or {}).get(e["source"]):
        top = _top_section(e)
        return (f"sec:{e['source']}:{top}", _title(top), "feature")
    return None


def _roles(inventory):
    """Role names the document's own actors table gives (capitalised, short): no built-in list of roles."""
    out = []
    for e in inventory:
        if e.get("rowKind") == "actor":
            head = str(e["originalText"]).split(":", 1)[0]
            out += [r for r in (re.sub(r"\(.*?\)", "", x).strip() for x in re.split(r"[/,]", head)) if r[:1].isupper() and 2 < len(r) < 40]
    return out


def _actors(texts, role_names):
    blob = " ".join(texts)
    found = {r for r in set(role_names) if re.search(r"\b" + re.escape(r) + r"\b", blob, re.I)}
    return sorted(r for r in found if not any(r != o and r.lower() in o.lower() for o in found))      # keep the most specific names


def build(inventory, questions=(), contradictions=(), ui_limitations=(), recs=(), arch=None):
    """Group the requirement-like inventory entries into features and describe the business context, the sources and the canonical registers. See the module docstring."""
    conflicting = _conflicting_ids(contradictions)
    family = _feature_family(inventory)
    titles = _document_titles(inventory)
    groups, order, current = {}, [], {}          # key -> {"name", "kind", "entries"}; current: source -> key of the open titled group (a change-list heading)
    for e in inventory:
        if (e.get("category") not in REQ_LIKE and not e.get("isTitle")) or _is_context(e):
            continue
        key = _group_key(e, family, titles)
        if e.get("isTitle"):
            key = (f"title:{e['source']}:{e['id']}", " ".join(str(e["originalText"]).split()), "change")
            current[e["source"]] = key
        elif key is None and (e.get("ref") or {}).get("line") and e["source"] in current:
            key = current[e["source"]]
        if key is None:
            continue
        g = groups.get(key[0])
        if g is None:
            g = groups[key[0]] = {"name": key[1], "kind": key[2], "entries": []}
            order.append(key[0])
        if not e.get("isTitle"):
            g["entries"].append((e, "screen" if key[2] == "screen" else "section"))

    # entries of general sections (rules, acceptance criteria, proposals) join the one feature their section title or wording points to, or stay general
    profile = {}
    for k in order:
        body = set()
        for e, _ in groups[k]["entries"]:
            body |= _stems(e["originalText"])
        profile[k] = (_stems(groups[k]["name"]) - GENERIC, body - GENERIC)
    owned = {id(e) for g in groups.values() for e, _ in g["entries"]}
    general = []
    for e in inventory:
        if e.get("category") not in REQ_LIKE or id(e) in owned or e.get("isTitle") or _is_context(e):
            continue
        same_doc = [k for k in order if groups[k]["kind"] in ("feature", "change") and any(x["source"] == e["source"] for x, _ in groups[k]["entries"])]
        heading = _stems(_title(_top_section(e))) - GENERIC               # the section the entry sits in may itself name a feature
        by_heading = sorted(((len(heading & profile[k][0]), k) for k in same_doc), reverse=True)
        if by_heading and by_heading[0][0] >= 1 and (len(by_heading) == 1 or by_heading[0][0] > by_heading[1][0]):
            groups[by_heading[0][1]]["entries"].append((e, "section title"))
            continue
        words = _stems(e["originalText"]) - GENERIC
        scores = sorted(((2 * len(words & profile[k][0]) + len(words & profile[k][1]), k) for k in same_doc), reverse=True)
        if scores and scores[0][0] >= LINK_MIN and (len(scores) == 1 or scores[0][0] > scores[1][0]):
            groups[scores[0][1]]["entries"].append((e, "wording"))
        else:
            general.append(e)
    if general:
        groups[GENERAL] = {"name": "General rules and constraints (not tied to one feature)", "kind": "general", "entries": [(e, "none") for e in general]}
        order.append(GENERAL)

    order = [k for k in order if groups[k]["entries"]]
    ids = {k: f"F-{i:02d}" for i, k in enumerate([k for k in order if k != GENERAL], 1)}
    ids[GENERAL] = GENERAL
    role_names = _roles(inventory)
    features, by_entry = [], {}
    for k in order:
        g, fid = groups[k], ids[k]
        texts = [e["originalText"] for e, _ in g["entries"]]
        # The purpose comes only from the feature's OWN section or screen: an entry attached by matching wording or a section title elsewhere (another module's
        # "Business Objective") never states this feature's purpose (17 Dec 2026: four features showed the Reviews Queue objective).
        purpose = next(({"text": e["originalText"], "ref": _ref_of(e)} for e, basis in g["entries"] if basis in ("section", "screen") and states_purpose_of(e["originalText"], g["name"])), None)
        for e, basis in g["entries"]:
            by_entry[id(e)] = (fid, basis)
        mentions = {i for e, _ in g["entries"] for i in re.findall(r"\b[A-Za-z]{1,8}-\d+\b", e["originalText"])}
        features.append({"id": fid, "name": g["name"], "kind": {"change": "change request"}.get(g["kind"], g["kind"]), "purpose": purpose, "actors": _actors(texts, role_names),
                         "requirementIds": [e.get("bizId") or e["id"] for e, _ in g["entries"] if e.get("category") in REQUIREMENTS],
                         "otherItemIds": [e.get("bizId") or e["id"] for e, _ in g["entries"] if e.get("category") not in REQUIREMENTS],
                         "sources": sorted({e["source"] for e, _ in g["entries"]}), "mentions": mentions, "questionIds": [], "relatedFeatureIds": []})
    owner = {rid: f["id"] for f in features for rid in f["requirementIds"] + f["otherItemIds"]}
    for f in features:                          # a feature that cites an item of another feature depends on it
        f["relatedFeatureIds"] = sorted({owner[m] for m in f.pop("mentions") if m in owner and owner[m] != f["id"]})
        if f["kind"] == "screen":               # a screen relates to the document feature whose name it shares a word with
            mine = _stems(f["name"]) - GENERIC
            f["relatedFeatureIds"] = sorted(o["id"] for o in features if o["kind"] == "feature" and mine & (_stems(o["name"]) - GENERIC))

    feature_of = {}
    for e in inventory:
        hit = by_entry.get(id(e))
        if hit:
            e["featureId"], e["featureBasis"] = hit
            feature_of[e["id"]] = feature_of[e.get("bizId") or e["id"]] = hit[0]
    corroborated = _corroborated(inventory)
    for e in inventory:
        if e.get("category") in REQUIREMENTS:
            e["reqCategory"], e["secondaryCategories"] = classify_responsibility(e)
        if e.get("category") in REQ_LIKE:
            e["evidenceClass"] = evidence_class(e, id(e) in corroborated)
            e["verificationStatus"] = verification_status(e, conflicting)
            e["confidence"] = confidence(e)
    by_feature = {f["id"]: f for f in features}
    _link(questions, feature_of, by_feature)
    requirements = _requirements(inventory, _roles(inventory))
    screens, controls = _ui_model(recs, features)
    _ui_statements(requirements, screens, controls)
    context = _business_context(inventory)
    srcs = _sources(inventory, ui_limitations)
    return {"features": features, "businessContext": context, "sources": srcs, "requirements": requirements, "actors": _actors_model(inventory, features, requirements),
            "uiScreens": screens, "uiControls": controls, "integrations": _integrations(requirements, arch, recs), "exceptionHandling": _exceptions(requirements),
            "workflows": _workflows(inventory, recs), "limitations": _limitations(srcs, ui_limitations, bool(screens)), "_featureOf": feature_of}


def _link(questions, feature_of, by_feature):
    """Tie each question to the feature of the record it is about (the one that appears most often among the records it names)."""
    for q in questions or []:
        if q.get("featureId"):
            continue
        ids = [str((q.get("about") or {}).get("id") or "")] if isinstance(q.get("about"), dict) else []
        ids += [str(i) for i in (q.get("relatedIds") or [])]
        found = [feature_of[i] for i in ids if i in feature_of]
        if found:
            q["featureId"] = Counter(found).most_common(1)[0][0]
            q["relatedFeatureIds"] = sorted(set(found) - {q["featureId"]})
            by_feature[q["featureId"]]["questionIds"].append(q.get("id"))


def _sentence(t):
    t = " ".join(str(t).split()).strip(" -;:*\u2022")
    return (t[:1].upper() + t[1:] + ("" if t[-1:] in ".!?" else ".")) if t else ""


_CONTINUES = re.compile(r"(?i)^(?:until then|until that happens|otherwise|both|also|additionally|in addition|however|this|these|those|it|they|such|that|then|in that case|in this case|if so|as a result|the same)\b")


def _atoms(e):
    """The independent statements inside one source statement (bullets, lines, semicolons, sentences); a labelled table row stays whole."""
    text = str(e.get("originalText") or "")
    if e.get("rowKind") or " | " in text or _is_ui(e):
        return [text]
    parts = []
    for block in _BULLET.split(text):
        for part in re.split(r";\s+(?=[A-Za-z])|(?<=[.!?])\s+(?=[A-Z])", block):
            words = len(part.split())
            if words < 4 and parts:                                      # a short tail ("None is removed.") is not a requirement of its own: it stays with the sentence it belongs to
                prev = parts[-1].rstrip()
                parts[-1] = prev + ("" if prev[-1:] in ".!?;" else ";") + " " + part.strip()      # keeps the semicolon the source had
            elif words >= 3 and parts and _CONTINUES.match(part.strip()):      # "Until then, ...", "Both fire ...", "This applies ...": it continues the sentence before and means nothing alone
                parts[-1] = parts[-1].rstrip() + " " + part.strip()
            elif words >= 3:
                parts.append(part)
    return _carry_subject(parts) if parts else [text]


def _carry_subject(parts):
    """A statement cut at a semicolon or a full stop may lose its subject ("Reviews shall show A; display B; C"): the later parts start with a bare verb. Each such part takes the subject and
    modal verb of the first part, so it reads as a sentence of its own. Nothing is added when the first part names no subject, and a part that has its own subject is left alone."""
    first = _ACTOR.match(" ".join(parts[0].split())) if parts else None
    if not first or len(parts) < 2:
        return parts
    modal = re.search(r"\b(shall|must|should|will|can|may)\b", parts[0], re.I)
    subject = " ".join(first.group(1).split())
    if not modal or len(subject.split()) > 6:
        return parts
    out = [parts[0]]
    for p in parts[1:]:
        bare = IMPERATIVE.match(p) and not _ACTOR.match(" ".join(p.split()))
        out.append(f"{subject} {modal.group(1).lower()} {p[:1].lower() + p[1:]}" if bare else p)
    return out


def _role_aliases(inventory):
    """{short form: role name} from the document's own actors table ("Owner (own): ..." -> own = Owner), so "a user with the own role" is the Owner."""
    out = {}
    for e in inventory:
        if e.get("rowKind") == "actor":
            m = re.match(r"^\s*(.+?)\s*\(([^()]{1,30})\)\s*:", str(e["originalText"]))
            if m:
                out[m.group(2).strip().lower()] = m.group(1).strip()
    return out


def _labelled(text):
    """{lower label: value} of a row written "Label: value | Label: value" (a table row kept in its own words)."""
    out = {}
    for seg in str(text).split(" | "):
        m = re.match(r"\s*([A-Za-z][A-Za-z /&-]{1,40}):\s*(.+)$", seg, re.S)
        if m:
            out[m.group(1).strip().lower()] = " ".join(m.group(2).split()).rstrip(".")
    return out


def _row_fields(f, text):
    """Trigger, actor and outcome of a labelled table row, from the row's own columns (an event's Trigger and Target Role, a status's Meaning); only columns the row has."""
    lab = _labelled(text)
    if len(lab) < 2:
        return f
    pick = lambda rx: next((v for k, v in lab.items() if re.fullmatch(rx, k)), "")
    trig, who = pick(r"trigger|event|when|condition"), pick(r"target role|recipient|actor|role|who reviews|who|owner")
    out = pick(r"title|meaning|outcome|result|description|notes?|responsibilit\w*")
    if trig:
        f["trigger"] = trig
    if who:
        f["actor"] = who                                           # the row's own role column beats a role merely mentioned in the trigger
    f["expectedOutcome"] = out or NOT_SPECIFIED                    # the row's own result column, not the label soup of the whole row
    return f


_NOT_ACTOR_START = re.compile(r"(?i)^(?:if |when |then |and |so )?(?:you|your|we|they|he|she|it|this|that|these|those|all|each|every|any|some|no|both|one|two|three|four|five)(?![a-z])")
_NOT_ACTOR_CLAUSE = re.compile(r"(?i)(?:^|[^a-z])(?:is|are|was|were|be|been|if|when|then|not|only|that|which|who|has|have|will)(?:[^a-z]|$)")
_NOT_ACTOR_THINGS = {"finding", "item", "review", "status", "stage", "request", "work", "system", "application", "app", "data", "record", "comment", "response", "notification", "approval", "assignment",
                     "field", "page", "screen", "report", "result", "change", "step", "flow", "rule", "tab", "button", "archive", "database", "repository", "queue", "cache", "module", "component", "scheduler",
                     "server", "engine", "gateway", "service", "platform", "interface", "api", "job", "process", "log"}


def plausible_actor(who, text=""):
    """True when `who` can be a role (a kind of person). A pronoun, a quantified thing ("All open findings", "Each finding"), a bare thing noun ("finding", "item") and a clause ("developer is
    notified and") are not roles: the requirement then has no actor stated, which is asked about instead of guessed."""
    w = " ".join(str(who).split()).lower()
    if not w or _NOT_ACTOR_START.match(w) or _NOT_ACTOR_CLAUSE.search(w):
        return False
    last = w.split()[-1].rstrip("s") if w.split() else ""
    if w in _NOT_ACTOR_THINGS or w.rstrip("s") in _NOT_ACTOR_THINGS or (len(w.split()) <= 2 and last in _NOT_ACTOR_THINGS):
        return False
    if re.match(r"(?i)^(?:each|every|any|all|no|some)\s", " ".join(str(text).split())):          # "Each finding must ..." names a thing, not a role
        return False
    return True


def _fields(text, e, roles=(), aliases=None):
    """Who, when, under which condition and with which result, taken from the sentence itself; what the sentence does not say is NOT_SPECIFIED. When the document names its roles, only one of them is an actor."""
    actor = _ACTOR.match(" ".join(text.split()))
    who = " ".join(actor.group(1).split()) if actor and not _is_ui(e) and len(actor.group(1).split()) <= 6 else NOT_SPECIFIED
    if who != NOT_SPECIFIED and not plausible_actor(who, text):
        who = NOT_SPECIFIED
    if roles and who != NOT_SPECIFIED and not any(r.lower() in who.lower() or who.lower() in r.lower() for r in roles):
        who = NOT_SPECIFIED
    if who == NOT_SPECIFIED and not _is_ui(e):                                  # "As a Lead/PM, you can edit ...": the sentence names its own role
        m_as = re.match(r"(?i)^as an?\s+([A-Za-z][A-Za-z /&+-]{1,40}?)\s*[,:]", " ".join(text.split()))
        if m_as and plausible_actor(m_as.group(1), text):
            who = " ".join(m_as.group(1).split())
    if who == NOT_SPECIFIED and roles and not _is_ui(e):                      # no "X shall" subject: a role the document's own actors table names, mentioned as the doer, is the actor
        named = [r for r in roles if (m_ := re.search(r"(?<![A-Za-z])" + re.escape(r) + r"s?(?![A-Za-z])", text, re.I)) and m_.start() < 60]      # the doer is named early in the sentence
        if len(named) == 1:
            who = named[0]
    if who == NOT_SPECIFIED and aliases and not _is_ui(e):                      # "a user with the dev role": the short form the actors table gives
        short = {aliases[a] for a in aliases if re.search(r"(?<![A-Za-z])" + re.escape(a) + r"(?:\s+role)?(?![A-Za-z])", text, re.I) and re.search(re.escape(a) + r"\s+role|role\s+" + re.escape(a), text, re.I)}
        if len(short) == 1:
            who = short.pop()
    trig, out, pre, pri = _TRIGGER.search(text), _OUTCOME.search(text), _PRECOND.search(text), _PRIORITY.search(text)
    behaviour = " ".join(actor.group(2).split()).rstrip(".") if actor else _sentence(text)
    # The outcome is the clause the sentence marks as the result ("so that ...", "then ..."); a sentence that states what the system does or allows (shall / must / may ...) is its own outcome.
    outcome = out.group(1).strip() if out else (behaviour if (MODAL.search(text) or IMPERATIVE.match(text)) and len(behaviour.split()) >= 3 and not _is_ui(e) else NOT_SPECIFIED)
    return {"actor": who, "trigger": trig.group(1).strip() if trig else NOT_SPECIFIED, "preconditions": pre.group(1).strip() if pre else NOT_SPECIFIED,
            "expectedBehaviour": behaviour, "expectedOutcome": outcome,
            "priority": pri.group(1) if pri else NOT_SPECIFIED}


_TRANSITION = re.compile(r"^(?P<a>[^→]{2,80}?)\s*→\s*(?P<b>[^→]{2,80}?)\s+[-–—]\s+(?P<c>.{3,})$", re.S)


def _transition_sentence(text):
    """A row of a state model ("A -> B - the rule") as a sentence: the workflow allows the move from A to B under the condition the row gives. Nothing is added to the row's own words."""
    m = _TRANSITION.match(" ".join(str(text).split()))
    if not m:
        return ""
    return f'The workflow shall allow the transition from "{m.group("a").strip()}" to "{m.group("b").strip()}": {m.group("c").strip().rstrip(".")}.'


def _requirements(inventory, roles=()):
    """The atomic requirements: one record per independent statement, with the original wording kept apart from the cleaned statement. Nothing is rewritten."""
    out, seen = [], {}
    aliases = _role_aliases(inventory)
    for e in inventory:
        if e.get("category") not in REQUIREMENTS:
            continue
        atoms = _atoms(e)
        base = e.get("bizId") or e["id"]
        seen[base] = seen.get(base, 0) + 1
        if seen[base] > 1:
            base = f"{base}-D{seen[base]}"                                      # the document uses one id twice: each requirement still gets its own unique id
        for n, text in enumerate(atoms, 1):
            f = _row_fields(_fields(text, e, roles, aliases), text) if not _is_ui(e) else _fields(text, e, roles, aliases)
            if e.get("rowKind") == "actor" and ":" in text:                    # the row of the actors table is about the actor it names
                f["actor"] = " ".join(text.split(":", 1)[0].split())
            statement = _transition_sentence(text) or _sentence(unlabel(text))
            primary, secondary = classify_responsibility(e, text)
            says_who_or_what = f["actor"] != NOT_SPECIFIED or _is_ui(e) or bool(IMPERATIVE.match(text)) or bool(MODAL.search(text))
            quality = "Fragment" if len(statement.split()) < 3 else ("Clear" if says_who_or_what and len(statement.split()) >= 4 else "No actor stated")
            out.append({"id": base if len(atoms) == 1 else f"{base}.{n}", "parentId": None if len(atoms) == 1 else base, "featureId": e.get("featureId"), "title": " ".join(statement.split()[:8]).rstrip(".,;:"),
                        "statement": statement, "originalText": e["originalText"], "normalized": False, "statementQuality": quality, "primaryClass": primary,
                        "secondaryClasses": secondary, "classificationBasis": classification_basis(e, text), **f, "evidenceClass": e.get("evidenceClass"), "confidence": e.get("confidence"),
                        "verificationStatus": e.get("verificationStatus"), "sources": [_ref_of(e)], "relatedQuestionIds": [], "entryId": e["id"],
                        **({"rowKind": e["rowKind"]} if e.get("rowKind") else {})})
    return out


_UI_KIND = {"combobox": "selector (dropdown)", "select": "selector (dropdown)", "button": "button", "tab": "tab", "link": "link", "textbox": "input field", "searchbox": "search field",
            "checkbox": "checkbox", "radio": "radio option", "switch": "switch", "menuitem": "menu item", "table": "table", "grid": "table", "datepicker": "date picker"}
_UI_ITEM = re.compile(r"^(?P<screen>[^:]{1,80}): (?P<role>[A-Za-z]+) '(?P<label>[^']*)'")


def ui_sentence(screen, c):
    """One complete sentence for a control, built ONLY from what the evidence recorded (kind, label, listed options, default, state, what was seen when it was used). The purpose of the control and
    what it does when used are never guessed: where the evidence has no observation, the question register asks."""
    kind = _UI_KIND.get(str(c["type"]).lower(), str(c["type"]))
    s = f'The {screen} screen shall provide the "{c["label"]}" {kind}.'
    if c["options"]:
        s += " The options listed are: " + ", ".join(str(o) for o in c["options"][:20]) + (f" and {len(c['options']) - 20} more" if len(c["options"]) > 20 else "") + "."
    if c["default"] != NOT_SPECIFIED:
        s += f' Its selection when the screen opens is "{c["default"]}".'
    if c["state"] not in (NOT_SPECIFIED, "enabled"):
        s += f' It was shown as {c["state"]}.'
    if c["mandatory"] != NOT_SPECIFIED:
        s += " It is marked as mandatory."
    if c["interaction"] != NOT_SPECIFIED:
        s += f' When it was used, the application showed: {c["interaction"]}'.rstrip(".") + "."
    return s


def _ui_statements(requirements, screens, controls):
    """Replace the label-only text of a screen requirement ("Dashboard: combobox 'Client'.") by the sentence of ui_sentence; the original text stays in `originalText`."""
    by = {}
    for c in controls:
        scr = next((x["name"] for x in screens if x["id"] == c["screenId"]), "")
        by.setdefault((scr.lower(), str(c["label"]).lower()), (scr, c))
    for r in requirements:
        m = _UI_ITEM.match(str(r.get("originalText") or ""))
        hit = by.get((m.group("screen").strip().lower(), m.group("label").strip().lower())) if m else None
        if hit:
            r["statement"] = ui_sentence(*hit)
            r["title"] = f'{hit[0]}: {hit[1]["label"]}'
            r["expectedBehaviour"] = r["statement"]
            r["controlId"], r["screenId"] = hit[1]["id"], hit[1]["screenId"]
            r["statementQuality"] = "Clear"
            r["secondaryClasses"] = []                                    # a control's label is not evidence of a second responsibility (a "Dashboard" tab is not a report)


def _actors_model(inventory, features, requirements):
    """Each role the document's actors table names (with its responsibilities, quoted) and the features and requirements that name it."""
    out = []
    for e in inventory:
        if e.get("rowKind") != "actor":
            continue
        head, _, tail = str(e["originalText"]).partition(":")
        names = [r for r in (re.sub(r"\(.*?\)", "", x).strip() for x in re.split(r"[/,]", head)) if r[:1].isupper() and 2 < len(r) < 40] or [head.strip()]
        out.append({"id": f"A-{len(out) + 1:02d}", "name": " / ".join(names), "responsibilities": " ".join(tail.split()) or NOT_SPECIFIED, "source": _ref_of(e),
                    "featureIds": sorted({f["id"] for f in features if any(n in f["actors"] for n in names)}),
                    "requirementIds": [r["id"] for r in requirements if any(re.search(r"\b" + re.escape(n) + r"\b", r["actor"], re.I) for n in names)]})
    return out


def _ui_model(recs, features):
    """Screens and controls exactly as the evidence recorded them (label, type, default, options, state, required, what was observed when the control was used)."""
    from . import uigaps
    screens, controls, by_name = [], [], {}
    for r in recs or []:
        if r.get("type") not in uigaps.UI_TYPES:
            continue
        name = uigaps._screen(r)
        scr = by_name.get(name)
        if scr is None:
            fid = next((f["id"] for f in features if f["kind"] == "screen" and f["name"] == name), None)
            scr = by_name[name] = {"id": f"S-{len(screens) + 1:02d}", "name": name, "baseName": str((r.get("fields") or {}).get("baseScreen") or name), "featureId": fid, "purpose": NOT_SPECIFIED,
                                   "navigation": [], "displays": [], "actions": [], "controlIds": [], "source": r.get("source"), "sourceLabel": str((r.get("fields") or {}).get("sourceLabel") or r.get("source") or ""),
                                   "observedInteractions": []}
            screens.append(scr)
        f = r.get("fields") or {}
        if r["type"] == "ui-navigation":
            scr["navigation"].append(uigaps._label(r))
        elif r["type"] == "ui-interaction":
            scr["observedInteractions"].append(str(r.get("text") or r.get("title") or ""))
        elif r["type"] == "ui-element":
            role, label = str(f.get("role") or "element"), uigaps._label(r)
            c = {"id": f"C-{len(controls) + 1:03d}", "screenId": scr["id"], "type": role, "label": label, "placeholder": f.get("placeholder") or NOT_SPECIFIED, "default": f.get("value") or NOT_SPECIFIED,
                 "options": list(f.get("options") or []), "mandatory": "Mandatory" if f.get("required") else NOT_SPECIFIED, "state": f.get("state") or NOT_SPECIFIED,
                 "selectionMode": NOT_SPECIFIED, "validation": NOT_SPECIFIED, "interaction": NOT_SPECIFIED, "detail": f.get("detail") or "", "tags": list(f.get("tags") or []), "source": {"source": r.get("source"), "screen": name, "label": scr["sourceLabel"]}}
            controls.append(c)
            scr["controlIds"].append(c["id"])
            (scr["actions"] if role in uigaps.SWITCH_ROLES else scr["displays"]).append(label)
    for scr in screens:                                                       # what was actually observed when a control of the screen was used
        for c in controls:
            if c["screenId"] == scr["id"]:
                seen = [o for o in scr["observedInteractions"] if c["label"] and c["label"].lower() in o.lower()]
                if seen:
                    c["interaction"] = "; ".join(seen[:3])
    return screens, controls


def is_integration(q):
    """A requirement that evidences an integration: its classification names an interface, a system outside the product, an endpoint, a webhook, a protocol or a third party. Wording that only
    mentions integration in general ("When integrated with a backend ...") or a business context ("existing internal tools remain authoritative") is not classified as one (see _CLASS_RULES)."""
    return INTEGRATION == q["primaryClass"] or INTEGRATION in q["secondaryClasses"]


_INTEGRATION_NAME = re.compile(r"\b(?:integrat\w+\s+(?:with|to|into)\s+(?:the\s+|an?\s+)?(?-i:[A-Z][A-Za-z0-9]+)|(?:[A-Za-z][\w-]*\s+){0,2}(?:APIs?|webhooks?|endpoints?)\b)")


def _integration_name(statement):
    """The interface the statement names ("payment gateway API", "Payroll API", "integrate with Workday"), or '' when it names none: a sentence fragment is never used as a system's name."""
    m = _INTEGRATION_NAME.search(str(statement or ""))
    return " ".join(m.group(0).split()) if m else ""


def _integrations(requirements, arch, recs):
    """Integrations the sources evidence: the flows of a diagram, the operations of an API description, and the requirements classified as integration. No endpoint, method, payload or protocol is invented."""
    out = []

    def add(name, **kw):
        out.append({"id": f"I-{len(out) + 1:02d}", "name": name, "purpose": kw.get("purpose", NOT_SPECIFIED), "from": kw.get("src", NOT_SPECIFIED), "to": kw.get("dst", NOT_SPECIFIED),
                    "trigger": kw.get("trigger", NOT_SPECIFIED), "protocol": kw.get("protocol", NOT_SPECIFIED), "request": NOT_SPECIFIED, "response": NOT_SPECIFIED, "errors": NOT_SPECIFIED,
                    "requirementIds": kw.get("req", []), "sources": kw.get("sources", []), "evidenceClass": kw.get("ev")})
    for fl in (arch or {}).get("dataFlows") or []:
        add(fl.get("label") or f"{fl.get('from', '')} to {fl.get('to', '')}".strip(), src=fl.get("from") or NOT_SPECIFIED, dst=fl.get("to") or NOT_SPECIFIED, protocol=fl.get("protocol") or NOT_SPECIFIED,
            purpose=fl.get("detail") or NOT_SPECIFIED, sources=[fl.get("source")], ev="Visual")
    for r in recs or []:
        if r.get("type") == "api-operation":
            add(str(r.get("title") or r.get("text") or "")[:80], purpose=str(r.get("text") or NOT_SPECIFIED)[:200], sources=[r.get("source")], ev="Explicit")
    for q in requirements:
        if q.get("rowKind") == "actor":                                        # a role named in the actors table is an actor, whatever its wording
            continue
        if is_integration(q):
            add(_integration_name(q["statement"]) or q["title"], purpose=q["statement"], trigger=q["trigger"], req=[q["id"]], sources=[q["sources"][0]["source"]], ev=q["evidenceClass"])
    return out


def _exceptions(requirements):
    """Requirements that state what happens when something goes wrong, split into trigger, response, what the user sees, recovery and logging; what the sentence does not say is flagged."""
    out = []
    for q in requirements:
        if EXCEPTION != q["primaryClass"] and EXCEPTION not in q["secondaryClasses"]:
            continue
        t = q["statement"]
        out.append({"id": f"EX-{len(out) + 1:02d}", "requirementId": q["id"], "featureId": q["featureId"], "condition": q["trigger"] if len(q["trigger"].split()) >= 3 and q["trigger"] != NOT_SPECIFIED else t,
                    "expectedResponse": q["expectedBehaviour"],
                    "userVisible": "Stated" if re.search(r"\b(message|display\w*|show\w*|notif\w*|inform\w*)\b", t, re.I) else NOT_SPECIFIED,
                    "recovery": "Stated" if re.search(r"\b(retry|retries|recover\w*|rollback|resubmi\w*|manual)\b", t, re.I) else NOT_SPECIFIED,
                    "logging": "Stated" if re.search(r"\b(log\w*|audit\w*|record\w*)\b", t, re.I) else NOT_SPECIFIED, "sources": q["sources"]})
    return out


_GWT = re.compile(r"^\W*given\b(?P<g>.*?)[,;]?\s*\bwhen\b(?P<w>.*?)[,;]?\s*\bthen\b(?P<t>.*)$", re.I | re.S)


def _workflows(inventory, recs):
    """Workflows the sources evidence: each acceptance scenario (condition, action, response), the rows of a state-transition table, and the order in which screens were actually used."""
    out = []
    states = [e for e in inventory if e.get("rowKind") == "state-transition"]
    if states:
        out.append({"id": f"WF-{len(out) + 1:02d}", "name": _title(_section(states[0])) or "State transitions", "featureId": None, "source": states[0]["source"],
                    "steps": [{"n": i, "kind": "transition", "text": " ".join(str(e["originalText"]).split()), "ref": _ref_of(e)} for i, e in enumerate(states, 1)]})
    for e in inventory:
        m = _GWT.match(str(e.get("originalText") or "")) if e.get("category") == "Acceptance Criterion" else None
        if m:
            steps = [("Starting condition", m.group("g")), ("User action", m.group("w")), ("System response", m.group("t"))]
            out.append({"id": f"WF-{len(out) + 1:02d}", "name": "When " + " ".join(m.group("w").split()).strip(" ,.;")[:70], "featureId": e.get("featureId"), "source": e["source"],
                        "steps": [{"n": i, "kind": k, "text": " ".join(t.split()).strip(" ,.;"), "ref": _ref_of(e)} for i, (k, t) in enumerate(steps, 1)]})
    seen = [r for r in recs or [] if r.get("type") == "ui-interaction"]
    if seen:
        out.append({"id": f"WF-{len(out) + 1:02d}", "name": "Observed use of the application", "featureId": None, "source": seen[0].get("source"),
                    "steps": [{"n": i, "kind": "observed", "text": str(r.get("text") or r.get("title") or ""), "ref": {"screen": (r.get("ref") or {}).get("screen")}} for i, r in enumerate(seen, 1)]})
    return out


def _limitations(sources, ui_limitations, has_ui):
    out = list(ui_limitations or [])
    if not has_ui:
        out.append("No application screen or mockup was supplied, so screens, controls and their states could not be assessed.")
    for s in sources:
        if s["statements"] == 0:
            out.append(f"{s['name']} yielded no statements.")
    return out


_DEFERRED = re.compile(r"(?i)\bto be (?:specified|defined|decided|determined|confirmed|agreed|detailed)\b|\bTBD\b|\bTBC\b|\bnot yet (?:defined|decided|specified)\b")


def finalize(model, questions, inventory):
    """Raise the questions the model calls for, complete every question's record and return coverage and traceability."""
    from . import qpriority
    by_feature = {f["id"]: f for f in model["features"]}
    feature_of = model.pop("_featureOf", {})
    created = []
    for f in model["features"]:                          # an integration is described but nothing says what happens when it fails
        reqs_f = [r for r in model["requirements"] if r["featureId"] == f["id"]]
        integ = next((r for r in reqs_f if is_integration(r) and not _DEFERRED.search(r["statement"])), None)      # a statement that defers its own detail asks nothing yet
        if integ and not any(EXCEPTION == r["primaryClass"] or EXCEPTION in r["secondaryClasses"] for r in reqs_f):
            created.append({"id": f"CQ-{len(questions) + len(created) + 1:02d}", "kind": "client-clarification", "questionType": "missing-decision", "gapKind": "missing-exception",
                            "question": f'What should happen when the integration in {integ["id"]} ({f["name"]}) fails or does not respond?', "source": f'{integ["sources"][0]["source"]}, {integ["sources"][0]["where"]}',
                            "askWho": "Product Owner / business analyst", "status": "open", "about": {"id": integ["entryId"], "source": integ["sources"][0]["source"], "ref": {}}, "decisionId": integ["id"],
                            "relatedIds": [integ["id"]], "whyNeeded": "The feature relies on an integration but its failure behaviour is not stated, so error handling, recovery and its tests cannot be defined.",
                            "options": [], "freeText": True, "answer": None})
    qpriority.enrich(created)
    questions.extend(created)
    _link(created, feature_of, by_feature)
    entry_text = {e["id"]: e["originalText"] for e in inventory}
    for q in questions:
        ui = q.get("uiGap") if isinstance(q.get("uiGap"), dict) else {}
        rules = [r.get("text", "") for r in (q.get("relatedRules") or []) if isinstance(r, dict)]
        about = (q.get("about") or {}).get("id") if isinstance(q.get("about"), dict) else None
        q.setdefault("classification", _question_class(q))
        q.setdefault("existingInformation", ui.get("known") or " ".join(rules)[:600] or entry_text.get(about) or NOT_SPECIFIED)
        q.setdefault("gap", ui.get("unknown") or q.get("aspect") or q.get("whyNeeded") or NOT_SPECIFIED)
        for r in model["requirements"]:
            if q.get("id") not in r["relatedQuestionIds"] and (r["entryId"] == about or r["id"] in (q.get("relatedIds") or [])):
                r["relatedQuestionIds"].append(q.get("id"))
    model.update(_class_registers(model["requirements"]))
    return {"coverage": _coverage(model, questions), "traceability": _traceability(model, questions)}


_REGISTERS = (("businessRules", (RULE,)), ("dataRequirements", (DATA,)), ("backendRules", (BACKEND,)), ("workflowRequirements", (WORKFLOW,)), ("securityRequirements", (SECURITY,)),
              ("reports", (REPORTING,)), ("nfrs", (NFR_CLASS,)), ("infrastructure", (INFRA,)), ("dependencies", (CONSTRAINT,)))


def _class_registers(requirements):
    """One list per kind of requirement, each entry a reference to the requirement (id, statement, feature, confirmation basis), so a reader of the JSON finds all business rules, all data
    requirements and so on in one place without filtering. A requirement appears in the list of its primary class only; `recommendations` holds what the sources only recommend."""
    ref = lambda r: {"requirementId": r["id"], "featureId": r["featureId"], "statement": r["statement"], "evidenceClass": r["evidenceClass"], "verificationStatus": r["verificationStatus"]}
    out = {key: [ref(r) for r in requirements if r["primaryClass"] in classes] for key, classes in _REGISTERS}
    out["recommendations"] = [ref(r) for r in requirements if r["evidenceClass"] == "Recommended"]
    return out


_Q_CLASS = {"approval-request": "Pending Decision", "partially-resolved": "Pending Decision", "scope-confirmation": "Pending Decision", "conflict": "Contradictory", "missing-decision": "Missing"}
_GAP_CLASS = {"self-contradiction": "Contradictory", "vague": "Ambiguous", "rename": "Missing", "scope-screen": "Pending Decision", "viewpoint": "Pending Decision", "missing-exception": "Missing", "duplicate-id": "Contradictory", "id-gap": "Missing"}


def _question_class(q):
    kind = str(q.get("gapKind") or "")
    return _GAP_CLASS.get(kind) or ("Pending Decision" if kind.startswith("pending") else _Q_CLASS.get(q.get("questionType"), "Missing"))


def _coverage(model, questions):
    """Per area: Covered, Partially Covered (an open Critical or High question touches it), Not Specified, or Unable to Assess (no source of that kind was supplied). Counts are what the sources
    contain, not a share of what a complete specification would."""
    reqs = model["requirements"]
    blocking = {q["id"] for q in questions if str(q.get("status", "")).startswith("open") and q.get("priority") in ("Critical", "High")}
    cls = lambda *names: [r for r in reqs if r["primaryClass"] in names or set(names) & set(r["secondaryClasses"])]
    has_ui = bool(model["uiScreens"])
    areas = [("Input sources", model["sources"], True), ("Business context", [x for x in model["businessContext"] if x != "missing" and model["businessContext"][x]], True),
             ("Actors", model["actors"], True), ("Features", model["features"], True), ("Requirements", reqs, True), ("UI screens", model["uiScreens"], has_ui), ("UI controls", model["uiControls"], has_ui),
             ("Business rules", cls(RULE), True), ("Backend behaviour", cls(BACKEND), True), ("Integrations", model["integrations"], True), ("Exception handling", model["exceptionHandling"], True),
             ("Data requirements", cls(DATA), True), ("Workflows", model["workflows"], True), ("Security", cls(SECURITY), True), ("Non-functional requirements", cls(NFR_CLASS), True),
             ("Reports and analytics", cls(REPORTING), True)]
    rows = []
    for name, items, assessable in areas:
        n = len(items)
        touched = sum(1 for r in items if isinstance(r, dict) and blocking & set(r.get("relatedQuestionIds") or []))
        unspecified = sum(1 for r in items if isinstance(r, dict) and name == "Integrations" and r.get("errors") == NOT_SPECIFIED)     # an integration whose failure behaviour is not stated is found, not covered
        status = ("Unable to Assess" if not assessable else "Not Specified") if n == 0 else ("Partially Covered" if touched or unspecified else "Covered")
        if name == "Business context":                  # judged by what a reader needs (purpose, problem, users, outcome, scope), not by how many keys the record has
            bc = model["businessContext"]
            n = sum(1 for k in ("summary", "problem", "outcomes", "actors") if bc.get(k)) + (1 if (bc.get("scope") or {}).get("inScope") or (bc.get("scope") or {}).get("outOfScope") else 0)
            status = "Not Specified" if n == 0 else ("Partially Covered" if bc.get("missing") else "Covered")
        rows.append({"area": name, "found": n, "withOpenBlockingQuestions": touched, **({"withUnspecifiedDetail": unspecified} if name == "Integrations" else {}), "status": status})
    rows.append({"area": "Questions", "found": len(questions), "withOpenBlockingQuestions": len(blocking), "status": "Covered" if questions else "Not Specified"})
    return {"areas": rows, "denominator": "Items found in the supplied sources, counted per area. This is not a percentage of what a complete specification would contain."}


def _traceability(model, questions):
    """Source -> feature -> requirement -> question, one row per requirement and one per question with no requirement."""
    name = {f["id"]: f["name"] for f in model["features"]}
    rows = [{"source": r["sources"][0]["source"], "where": r["sources"][0]["where"], "featureId": r["featureId"], "feature": name.get(r["featureId"], ""), "requirementId": r["id"],
             "questionIds": list(r["relatedQuestionIds"])} for r in model["requirements"]]
    linked = {i for r in model["requirements"] for i in r["relatedQuestionIds"]}
    rows += [{"source": str(q.get("source") or ""), "where": "", "featureId": q.get("featureId"), "feature": name.get(q.get("featureId"), ""), "requirementId": "", "questionIds": [q.get("id")]}
             for q in questions if q.get("id") not in linked]
    return rows


def _business_context(inventory):
    """What the sources say about why and for whom, quoted with their references. A part with no statement is listed under `missing`, never filled in."""
    ctx = {"summary": [], "problem": [], "outcomes": [], "actors": [], "scope": {"inScope": [], "outOfScope": []}}
    for e in inventory:
        if _is_ui(e):
            continue
        item = {"text": e["originalText"], "ref": _ref_of(e)}
        sec, cat = _section(e), e.get("category")
        if e.get("rowKind") == "actor":
            ctx["actors"].append(item)
        elif cat == "Scope / Exclusion":
            m = _IN_OUT.search(e["originalText"])
            if m:
                ctx["scope"]["inScope"].append({**item, "text": " ".join(m.group(1).split())})
                ctx["scope"]["outOfScope"].append({**item, "text": " ".join(m.group(2).split())})
        elif cat == "Background / Context" and re.match(r"target outcomes?\b", e["originalText"], re.I):
            ctx["outcomes"].append(item)
        elif cat in ("Background / Context", "Functional Requirement", "Business Rule") and sec and _family(sec) is None:
            for name, rx in _SECTION_ROLES:
                if (rx.fullmatch(sec.strip().rstrip(":")) if name == "summary" else rx.search(sec)) and (cat == "Background / Context" or name == "summary"):
                    ctx[name].append(item)
                    break
    ctx["missing"] = [label for label, part in (("business purpose", ctx["summary"]), ("business problem", ctx["problem"]), ("intended users", ctx["actors"]), ("business outcome", ctx["outcomes"]),
                                                ("scope", ctx["scope"]["inScope"] + ctx["scope"]["outOfScope"])) if not part]
    return ctx


def _sources(inventory, ui_limitations):
    out, seen = [], {}
    for e in inventory:
        s = seen.get(e["source"])
        if s is None:
            ui = str(e["source"]).lower().startswith("ui-evidence") or _is_ui(e)
            s = seen[e["source"]] = {"name": e["source"], "kind": "ui-evidence" if ui else "document", "statements": 0, "sections": [], "status": "Read", "limitations": list(ui_limitations or []) if ui else []}
            out.append(s)
        s["statements"] += 1
        where = _top_section(e) or str((e.get("ref") or {}).get("screen") or "")
        if where and where not in s["sections"] and len(s["sections"]) < 40:
            s["sections"].append(where)
    return out
