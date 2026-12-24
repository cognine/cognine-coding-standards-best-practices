"""Question register fields: the priority, topic, impact and related requirements of a clarification question.

A neutral helper for the skills that raise client questions (Requirements Discovery, User Story Generation) and for the run report. It only reads a question and returns facts about it;
nothing is invented: the priority comes from a stated rule, the topic from the question's own wording (or the screen-gap category it carries), the impact from what the question
itself says. Every field is OPTIONAL and additive: a question without them is still a valid question, and an existing value is never overwritten.
"""
import re

PRIORITIES = ("Critical", "High", "Medium", "Low")
SECURITY_RX = re.compile(r"\b(secur\w*|authenticat\w*|authori[sz]\w*|permission\w*|access control|encrypt\w*|credential\w*|privacy|personal data)\b", re.I)

# The topics a question can be about, in the order a rule is tried. (pattern, topic)
_TOPICS = [
    (r"\b(roles?|permission\w*|who may|who can|access control|authori[sz]\w*|entitle\w*)\b", "User roles and permissions"),
    (r"\b(secur\w*|authenticat\w*|encrypt\w*|credential\w*|privacy|sensitive|personal data|session)\b", "Security"),
    (r"\b(filters?|search\w*|sort\w*|paginat\w*|default selection)\b", "Search and filtering"),
    (r"\b(retry|retries|recover\w*|idempoten\w*|time-?out|resubmi\w*)\b", "Retry and recovery"),
    (r"\b(integrat\w*|api|interface|external system|data flow|protocol|upstream|downstream|tracker)\b", "Integrations"),
    (r"\b(notif\w*|alert\w*|e-?mail)\b", "Notifications"),
    (r"\b(audit\w*|history|report\w*|log(?:ging)?)\b", "Audit and reporting"),
    (r"\b(status|transition\w*|workflow|stage\w*|lifecycle|state)\b", "Workflow and status transitions"),
    (r"\b(minimum|maximum|at least|at most|no more than|exceed\w*|limit\w*|boundar\w*)\b", "Boundary conditions"),
    (r"\b(validat\w*|mandatory|required|format|length|category)\b", "Validations"),
    (r"\b(error|exception|invalid|duplicate|fail\w*|reject\w*|cancel\w*)\b", "Exceptions"),
    (r"\b(performance|availability|scalab\w*|monitor\w*|response time|retention)\b", "Performance and operations"),
    (r"\b(depend\w*|prerequisite\w*)\b", "Dependencies"),
    (r"\b(out of scope|excluded?|exclusion\w*|not in scope)\b", "Exclusions"),
    (r"\b(screens?|navigat\w*|pages?|menu|tabs?)\b", "Screen and navigation"),
    (r"\b(buttons?|click\w*|actions?|controls?)\b", "User interactions"),
    (r"\b(fields?|attributes?|data|values?|default\w*)\b", "Field definitions and data"),
    (r"\b(scope|purpose|objective\w*)\b", "Business purpose and scope"),
]
_TOPICS = [(re.compile(rx, re.I), name) for rx, name in _TOPICS]
_GAP_TOPIC = {"roles": "User roles and permissions", "filters": "Search and filtering", "status": "Workflow and status transitions", "notifications": "Notifications", "controls": "User interactions"}


_GAP_PRIORITY = {
    "self-contradiction": ("High", "the document contradicts itself, so the rule, its validation and its tests cannot be written"),
    "pending-blocked": ("High", "the document says this flow is blocked until a business decision is made"),
    "scope-screen": ("High", "whether a whole screen is in the release decides what is built and tested"),
    "viewpoint": ("High", "who uses this viewpoint and what it may do is undecided, and the documents point in different directions"),
    "pending-followup": ("Medium", "the notes say someone will come back with the decision; the work that depends on it cannot be finished until then"),
    "duplicate-id": ("High", "one id names two different items, so every reference to it (a story, a test, a trace) can point at the wrong one"),
    "id-gap": ("Medium", "a break in the document's own numbering may be a lost requirement; it is a check for the author, nothing is built wrongly because of it"),
    "pending-signoff": ("Medium", "a control the document calls proposed waits for sign-off; the flow works without it"),
    "pending-agreed": ("Medium", "the document leaves a detail to be agreed before build; it does not block the main behaviour"),
    "rename": ("Medium", "the change cannot be built until the new name is known; nothing else depends on it"),
    "vague": ("Low", "the wording is not concrete but the change is small and nothing else depends on it"),
    "scope-confirmation": ("Low", "the document already states the exclusion; this only confirms it or brings it into the release"),
}


def priority(q, text, qtype, story=None):
    """(level, basis). Rules, in order: security/permission decisions; diagram findings; unresolved decisions and conflicts; proposals awaiting sign-off; incomplete stories; the rest."""
    kind = q.get("gapKind")
    if kind in _GAP_PRIORITY:                                  # questions the Discovery cross-checks raise carry what they are, so their priority follows what they block
        return _GAP_PRIORITY[kind]
    if str((q.get("uiGap") or {}).get("category", "")).lower() in ("roles", "role", "permissions"):
        return "Critical", "which roles may see or do what is not stated: a permission decision that role-based tests and access checks depend on"
    diag = q.get("diagramQuestion")
    own = str(q.get("aspect") or "") or re.sub(r'\([^)]*\)|"[^"]*"', " ", text)          # the question's OWN wording: a rule quoted from the source must not make it a security question
    hit = SECURITY_RX.search(own)
    if hit:
        return "Critical", "it concerns " + hit.group(0).lower() + ", which affects who may do what and is a security or business risk if left open"
    if diag == "schedule-conflict":
        return "High", "two parts of the source state different values, so the design and its tests cannot both be right"
    if diag in ("not-built", "diagram-question"):
        return "High", "the source itself marks this as undecided or not yet built"
    if diag == "flow-protocol":
        return "High", "how data is transported and secured is not stated for these flows"
    if diag in ("step-order", "incomplete-item"):
        return "Medium", "the source is ambiguous or incomplete but the overall design is not blocked"
    if qtype == "approval-request":
        return "Medium", "a proposal waits for sign-off; it does not block other work"
    if story is not None or q.get("missing"):
        miss = [str(m).lower() for m in (q.get("missing") or (story or {}).get("missing") or [])]
        if any(m == "acceptance criteria" for m in miss):
            return "High", "without acceptance criteria the story cannot be tested"
        if any("acceptance" in m for m in miss):                # draft criteria exist: the Product Owner confirms the checkable result; the story stays not development-ready meanwhile
            return "Medium", "draft acceptance criteria exist; the checkable result needs confirming before the story is development-ready"
        return "Medium", "the story is incomplete but its behaviour is stated"
    if qtype == "partially-resolved":
        return "High", "a related rule exists but leaves part of the decision open"
    if q.get("uiGap"):
        cat = str((q["uiGap"] or {}).get("category", "")).lower()
        if re.search(r"role|permission|access", cat + " " + text, re.I):
            return "High", "which roles may see or do what is not stated"
        return "Medium", "the behaviour of what the screens show is not stated in the sources"
    if qtype == "missing-decision":
        return "High", "a business decision the sources do not state"
    return "Medium", "clarification needed; no blocking impact is evidenced"


def topic(q, text, qtype=""):
    """The topic a question is about, from the screen-gap category it carries or from its own wording. Defaults: a rule-related question is about business rules, anything else about behaviour."""
    gap = str((q.get("uiGap") or {}).get("category", "")).lower()
    if gap in _GAP_TOPIC:
        return _GAP_TOPIC[gap]
    own = str(q.get("aspect") or "") or re.sub(r'\([^)]*\)|"[^"]*"', " ", text)
    for rx, name in _TOPICS:
        if rx.search(own):
            return name
    quoted = re.search(r'"([^"]+)"', text)                       # an open decision names its own subject in quotes ("... is still an open decision"): the wording is the question itself
    if quoted and not q.get("aspect") and not q.get("relatedRules"):
        for rx, name in _TOPICS:
            if rx.search(quoted.group(1)):
                return name
    return "Business rules" if (qtype in ("partially-resolved", "approval-request") or q.get("relatedRules")) else "Functional behaviour"


def impact(q, level):
    """What stays undecided if the question is not answered, in the question's own terms (its stated impact when it has one)."""
    stated = str((q.get("uiGap") or {}).get("impact") or "").strip()
    if stated:
        return stated
    if level == "Critical":
        return "A permission or security decision stays open: the stories and tests that depend on it cannot be treated as ready."
    if level == "High":
        return "A decision the implementation depends on stays open: affected stories stay pending clarification."
    return "The detail stays open; unrelated work can continue and the point is tracked."


def answer_type(qtype):
    return "approve or change" if qtype == "approval-request" else "business decision"


def enrich(questions, stories=None):
    """Add the register fields to every client question that lacks them (in place; an existing value is never overwritten). Returns the same list."""
    by_id = {str(s.get("id")): s for s in (stories or []) if isinstance(s, dict)}
    for q in questions or []:
        if not isinstance(q, dict) or q.get("kind") != "client-clarification":
            continue
        text = re.sub(r"\s+", " ", str(q.get("question") or "")).strip()
        qtype = q.get("questionType") or ""
        about = q.get("about")
        about_id = str(about.get("id")) if isinstance(about, dict) else (str(about) if isinstance(about, (str, int)) else None)
        story = by_id.get(about_id) if about_id else None
        view = {**q, "uiGap": q.get("uiGap") or {}, "missing": q.get("missing") or [], "relatedIds": q.get("relatedIds") or [], "relatedRules": q.get("relatedRules") or []}
        level, basis = priority(view, text, qtype, story)
        q.setdefault("priority", level)
        q.setdefault("priorityBasis", basis)
        q.setdefault("category", topic(view, text, qtype))
        q.setdefault("impactIfUnresolved", impact(view, q["priority"]))
        q.setdefault("relatedRequirements", [str(x) for x in view["relatedIds"] if x])
        q.setdefault("suggestedAnswerType", answer_type(qtype))
    return questions
