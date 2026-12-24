"""Requirements Discovery: roles, the actions they can take, and the role-by-action permission matrix.

Pure functions over the classified inventory. Nothing is invented and nothing is specific to one document or domain:
  * roles come from the document's own words (an actors table, "Set your role to NAME (ROLE)", "As a ROLE, ...", sentences "<ROLE> can ...") and, only as a labelled assumption, from a document
    written for one role (see `understanding.role_scopes`);
  * actions come from what the document tells the reader to click, select or press, and from the verbs of its "<subject> can / may / must / only <subject> can ..." sentences;
  * a matrix cell is Allowed, Prohibited, Conditional, Conflicting or Unknown, keeps the sentences that support it, and says whether the evidence is `explicit` (a sentence names the role) or
    `derived` (a step of a document written for that role: an unconfirmed assumption). An Unknown cell is never turned into text.

Evidence is read only from real constructions, never from a verb that merely occurs in a sentence: "ROLE can/must/cannot VERB", "only ROLE can VERB", "you can VERB" (in a role-scoped document),
a click step naming the action's label, and "can only be VERBED when ..." (a condition on the action, not on a role).

  build(model, inventory, questions, scopes) -> {roleMatrix, ...}     apply_to_model(model, built) fills `actors` of the features and of the model.

Questions are asked per ACTION, not per cell, only for actions that change something (approve, cancel, edit, reopen ...) where at least one role is known to be able to act and another is
unknown, or where sources disagree; at most MAX_PER_FEATURE per feature and MAX_QUESTIONS per run. The rest is counted, not asked.
"""
import re

from .features import NOT_SPECIFIED, _is_ui, _labelled, _ref_of

_ALLOW_MARK = re.compile(r"[✓✔✅]|^yes\b", re.I)
_DENY_MARK = re.compile(r"[✗✘❌]|^no\b", re.I)
_ACTION_COLUMN = ("action", "operation", "activity", "permission", "capability")
_CONDITION_COLUMN = ("condition", "conditions", "when", "rule", "notes", "note")


def _row_key(label):
    """The identity of an action written as a table row: its label without a bracket ("Edit own comment (BR-17)" and "Edit own comment" are one)."""
    return "row:" + " ".join(re.sub(r"\([^)]*\)", " ", str(label)).lower().split())


def _matrix_row(text):
    """(action, {role column: cell}, condition column) of a row written as a role-by-action table ("Action: Approve | Manager: ✓ | Clerk: ✗ | Condition: ..."), else None. A cell is a mark, optionally
    followed by words or an asterisk that qualify it."""
    cols = _labelled(text)
    action = next((v for k, v in cols.items() if k in _ACTION_COLUMN), None)
    cells = {k: v for k, v in cols.items() if k not in _ACTION_COLUMN + _CONDITION_COLUMN and (_ALLOW_MARK.search(v) or _DENY_MARK.search(v))}
    if not action or not cells:
        return None
    return action, cells, next((v for k, v in cols.items() if k in _CONDITION_COLUMN), None)

MAX_QUESTIONS = 15
MAX_PER_FEATURE = 3
MAX_ACTIONS = 60
MAX_EVIDENCE = 6

_ROLE_GENERIC = {"reviewer", "role", "user", "users", "or", "and", "the", "a", "an", "of", "for"}
_NOT_ROLE = {"you", "your", "system", "application", "app", "item", "finding", "findings", "review", "status", "stage", "request", "work", "all", "each", "any", "reviewers", "users", "it", "this"}
_CLAUSE = {"is", "are", "was", "were", "be", "been", "only", "not", "if", "when", "then", "all", "each", "every", "any", "can", "must", "may", "will", "shall", "should", "has", "have", "who", "that", "which"}
_PREPOSITIONS = {"at", "in", "on", "after", "before", "during", "upon", "once", "when", "while", "until", "for", "from", "with", "without", "by", "within"}
_AS_A = re.compile(r"(?i)^as an?\s+(?P<role>[A-Za-z][A-Za-z /&+-]{1,40}?)\s*[,:]")
_AS_A_LABELLED = re.compile(r"(?i)(?:^|[:\-–—]\s*|\buser stor(?:y|ies)\s+)as an?\s+(?P<role>[A-Za-z][A-Za-z /&+-]{1,40}?)\s*,\s*(?:I|we|you|your|my)\b")      # a story after a label or an id: "US-01: As a developer, I want ..."
_ROLE_FIELD = re.compile(r"(?i)(?:^|[|;])[ 	]*(?:user[ ]+)?(?P<lab>roles?|actors?|personas?)[ 	]*:[ 	]*(?P<v>[^|;]+)")      # a labelled field of a row or form: "Roles: A, B" is the document stating who is involved
_ROLE_CLAUSE = re.compile(r"(?i)(?:^|[ ])(?:with|who|that|having|where|when|without|which)(?:$|[ ])")
_ROLE_FIELD_NONE = {"all", "any", "everyone", "everybody", "anyone", "none", "n/a", "na", "tbd", "tba", "-", "all roles", "any role", "not applicable", "unknown", "system", "all users"}
_SET_ROLE = re.compile(r"(?i)set your role to\s+[^()]{1,60}?\((?P<role>[^)]{2,50})\)")
_CAN = re.compile(r"(?i)^(?:the\s+|an?\s+)?(?P<role>[A-Za-z][A-Za-z /&+-]{1,40}?)\s+(?:can|may|must|shall|should|cannot|can not)\s+")
_CLICK = re.compile(r"(?:[Cc]lick|[Ss]elect|[Pp]ress|[Cc]hoose|[Tt]ap)(?:s|ed)?\s+(?:the\s+)?(?P<rest>.+)$")
_MENU = re.compile(r"(?:→|->|>)\s*(?P<rest>[+⋮]?\s*[A-Z].+)$")
_STEP = re.compile(r"^(?:[Cc]lick|[Ss]elect|[Pp]ress|[Cc]hoose|[Tt]ap|[Oo]pen)")
_MODS = ("is not allowed to", "are not allowed to", "is allowed to", "are allowed to", "is able to", "are able to", "cannot", "can not", "may not", "must not", "shall not", "should not",
         "can", "may", "must", "shall", "should")
_MOD_RX = "|".join(re.escape(m) for m in _MODS)
_SV = re.compile(r"(?P<subj>[^.;:]{2,80}?)\s+(?P<mod>" + _MOD_RX + r")\s+(?:only\s+)?(?P<verb>[A-Za-z]{3,})(?P<rest>[^.;]*)", re.I)
_PASSIVE = re.compile(r"(?P<subj>[^.;:]{2,80}?)\s+(?P<mod>can|may|must|shall)\s+(?P<only>only\s+)?be\s+(?P<verb>[A-Za-z]{3,})(?P<rest>[^.;]*)", re.I)
_COND = re.compile(r"(?i)(?:^|\s)(?P<c>(?:only\s+)?(?:when|if|while|unless|after|before|once)\s+[^.;]{3,90})")
_SKIP_HEAD = ("click", "open", "view", "read", "check", "set", "find", "navig", "type", "paste", "fill", "repeat", "enter", "look", "scroll", "see", "use", "have", "do", "tak", "mak", "get",
              "giv", "need", "want", "work", "show", "provid", "includ", "keep", "let", "be", "go", "receiv", "appear", "becom", "remain", "move", "come")
# General software vocabulary: an action that changes something is worth a permission question; a view is not.
_CRITICAL = {"approv": 3, "reject": 3, "cancel": 3, "delet": 3, "remov": 3, "reopen": 3, "edit": 3, "overrid": 3, "publish": 3, "assign": 2, "reassign": 2, "initiat": 2, "submit": 2,
             "resubmit": 2, "verify": 2, "creat": 2, "updat": 2, "modify": 2, "chang": 2, "clos": 2, "request": 2, "add": 1, "save": 1, "respond": 1, "begin": 1, "start": 1, "record": 1}


def _vstem(word):
    """A verb stem that is the same for 'cancel', 'cancels', 'cancelled' and 'cancelling', for 'approve' and 'approved', and for 'verify' and 'verified'."""
    w = str(word).lower()
    if w.endswith("ied") and len(w) > 5:
        return w[:-3] + "y"
    if w.endswith("ies") and len(w) > 5:
        return w[:-3] + "y"
    for suf in ("ing", "ed", "es", "s", "e"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and not (suf == "s" and w[-2] in "su"):
            w = w[:-len(suf)]
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] in "lnprt":
        w = w[:-1]
    return w


def _base_verb(surface):
    """'closed' -> 'close', 'initiated' -> 'initiate', 'cancelled' -> 'cancel', 'verified' -> 'verify', 'edit' -> 'edit' (enough for a readable question)."""
    w = str(surface).lower()
    base = w
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and not (suf == "s" and w[-2] in "su"):
            base = w[:-len(suf)]
            if base.endswith("i") and suf in ("ed", "es"):
                return base[:-1] + "y"
            if len(base) > 3 and base[-1] == base[-2] and base[-1] in "lnprt":
                base = base[:-1]
            elif base.endswith(("at", "iv", "ov", "os", "ut", "iz", "ud", "ng", "ak", "ur")) or (base.endswith("et") and len(base) >= 5):
                base += "e"
            break
    return base


def _norm_words(role):
    return {w for w in re.findall(r"[a-z]{2,}", str(role).lower()) if w not in _ROLE_GENERIC}


def _clean_role(r):
    r = re.sub(r"(?i)^(?:the|a|an)\s+", "", " ".join(str(r).split()).strip(" /&+-"))
    toks = re.findall(r"[A-Za-z]+", r.lower())
    if not r or not toks or r.lower() in _NOT_ROLE or len(toks) > 5 or not r[:1].isalpha():
        return ""
    if toks[0] in _PREPOSITIONS:                                  # "At initiation the developer" is a moment, not a role
        return ""
    if any(t in _CLAUSE for t in toks) or toks[-1] in ("and", "or") or toks[0] in ("and", "or"):
        return ""
    return r


def _pretty(name):
    return name if any(c.isupper() for c in name) else name.title()


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Is a noun that does something a person or role? A noun is never a role merely because it is the doer of an action ("The popup shall close", "The banner can wrap"). The judgement uses
# three independent kinds of evidence, so no single word list decides it:
#   1. the construction: "Only the X can ..." is an explicit role construct; "the X must ..." is only a doer;
#   2. the shape of the noun: a person or role noun ends like an agent noun (reviewer, approver, auditor, specialist, technician, assignee) or is one of a few generic person nouns (lead, admin,
#      user ...); a status or adjective ("New", "Full", "Active", "Code") is not shaped like one;
#   3. the action: a person does something a person does (approve, reject, submit, assign, review, click ...); the engine's own action vocabulary (`_CRITICAL`) is reused for this.
# A closed class of interface-component and system nouns is a safety net (a "banner" or "folder" ends like an agent noun), not the decision: it can only reject, never accept.
# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
_UI_COMPONENT = {"popup", "toolbar", "banner", "dialog", "dialogue", "modal", "menu", "sidebar", "navbar", "button", "dropdown", "tab", "panel", "field", "form", "page", "screen", "grid", "table", "list",
                 "card", "icon", "link", "tooltip", "header", "footer", "widget", "window", "drawer", "checkbox", "textbox", "input", "label", "badge", "bell", "carousel", "accordion", "slider", "toggle",
                 "snackbar", "toast", "overlay", "spinner", "scrollbar", "breadcrumb", "tile", "pane", "popover", "picker", "selector", "filter", "control", "element", "layout", "view"}
_PERSON_SHAPE = re.compile(r"(?:er|or|ist|ian|ant|ee|eer|ier|man|woman)$")
_PERSON_NOUN = {"lead", "admin", "user", "client", "customer", "member", "staff", "agent", "guest", "visitor", "clerk", "chief", "head", "officer", "pm", "qa", "po", "ba",
                "team", "department", "group", "committee", "board", "council", "unit"}                 # generic person and organisational-actor nouns that do not end like an agent noun
_PERSON_ACTION = set(_CRITICAL) | {"click", "select", "press", "choos", "enter", "tap", "review", "respond", "receiv", "notif", "notify", "sign", "confirm", "decid", "escalat", "upload", "log", "view",
                                   "search", "comment", "authoris", "authoriz", "resubmit", "reassign"}


_NOT_A_NOUN = {"earlier", "later", "prior", "former", "latter", "other", "another", "further", "outer", "inner", "upper", "lower", "major", "minor", "after", "before", "under", "over", "either", "neither", "rather"}      # comparatives and relational words end like agent nouns but are never a person or role
_GENERIC_USER = {"user", "users", "end", "person", "people", "someone", "anyone", "everyone", "individual", "individuals", "party", "parties"}


def _singular(tok):
    return tok[:-1] if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss") else tok


def _judge_doer(name, hits):
    """(verdict, reason) for a noun the sources use as a doer: `explicit` (a role construct names it), `assumed` (plausibly a person or role, but only as a doer) or `rejected`."""
    from . import storyctx
    toks = re.findall(r"[a-z]+", str(name).lower())
    if not toks:
        return "rejected", "it has no words"
    flat = str(name).lower().replace("-", "").replace(" ", "")
    head = toks[-1]                                          # the noun that does the action: "request approver" is an approver, "toolbar button" is a button
    if flat in _UI_COMPONENT or _singular(head) in _UI_COMPONENT or head in storyctx._NOT_AGENT or _singular(head) in storyctx._NOT_AGENT:
        return "rejected", "it names an interface component, a data object or a system, not a person or role"
    if head in _NOT_A_NOUN:
        return "rejected", "it is a comparative or relational word, not a noun"
    if set(toks) <= _GENERIC_USER:
        return "rejected", "it is the generic end user, not a specific role"
    if any(h["kind"] == "only" for h in hits):
        return "explicit", 'stated by the construction "Only the X can ..."'
    human = any(h.get("human") for h in hits)                   # grammar that only a person satisfies: "the X who ...", "the system lets an X ..."
    statements = {id(h.get("entry")) for h in hits if h["kind"] == "agent"}
    verbs = {_vstem(h["verb"]) for h in hits if h.get("verb")}
    corroborated = len(statements) >= 2 and len(verbs) >= 2     # the same noun acts in several statements, each time with a different action
    shaped = bool(_PERSON_SHAPE.search(head)) or head in _PERSON_NOUN
    acts = bool(verbs & _PERSON_ACTION) and not _ABSTRACT_SHAPE.search(head) and _written_as_common_noun(name, hits)   # "the nurse must confirm": a person's action by a common noun, whatever its ending
    if not (human or corroborated or shaped or acts):
        return "rejected", "it is not shaped like a person or role noun and no sentence shows it acting like one (a status, an adjective or an object)"
    if not (human or corroborated or any(h["kind"] == "recipient" or h.get("ability") for h in hits) or acts or (shaped and (verbs & _PERSON_ACTION or _acts_on_object(hits)))):
        return "rejected", "the action it does is not one a person does"
    if not shaped and not (human or corroborated):
        return "assumed", "it does something a person does, but its name is not shaped like a role noun and no source states it as a role"
    return "assumed", "it is shaped like a person or role noun and acts on something, but no source states it as a role"


_ABSTRACT_SHAPE = re.compile(r"(?:tion|sion|ment|ness|ity|ance|ence|ing|ure|ism|flow|ware)$")      # process, state and software nouns ("validation", "workflow", "middleware"): never a person
_OBJECT_START = re.compile(r"(?i)^\s*(?:the|a|an|each|every|all|any|this|that|these|those|its|their|his|her|one|both)\b")


def _written_as_common_noun(name, hits):
    """Whether a hit's own sentence uses the name as the SUBJECT of its action: a common noun after a determiner, followed by a modal or by the action in the present tense
    ("the nurse must confirm", "a patient may cancel", "the nurse confirms"). A status, label or adjective ("New", "Active") is not written that way, and an adjective before a
    noun ("an active review") is not followed by a modal or a verb. Without the sentence there is no such evidence."""
    n = re.escape(str(name).lower())
    verbs = "|".join(re.escape(_vstem(h["verb"])) for h in hits if h.get("verb"))
    after = r"(?i:must|shall|should|will|can|may|might|could|cannot|needs?\s+to|has\s+to|is\s+(?:able|required|allowed)\s+to)\b" + (rf"|(?i:{verbs})\w*s\b" if verbs else "")
    pat = re.compile(rf"\b(?i:the|a|an|each|every|any|no)\s+{n}\s+(?:not\s+)?(?:{after})")      # the determiner and modal in any case, the name in lower case
    return any(pat.search(" ".join(str((h.get("entry") or {}).get("originalText") or "").split())) for h in hits)


def _acts_on_object(hits):
    """Whether one of the hits' verbs is followed by its object ("the cashier shall scan each item"): an agent-shaped noun doing something TO something, which a person-shaped noun
    acting alone ("the timer shall expire") does not show. Evidence for an assumed, unconfirmed doer only; it never confirms a role."""
    for h in hits:
        v = h.get("verb") or ""
        t = " ".join(str((h.get("entry") or {}).get("originalText") or "").split())
        m = re.search(rf"(?i)\b{re.escape(v)}\w*", t) if v else None
        if m and _OBJECT_START.match(t[m.end():]):
            return True
    return False


def _role_words(name):
    return frozenset(_singular(w) for w in re.findall(r"[a-z]+", str(name or "").lower()))


def is_explicit_actor(a):
    """Whether one `actors[]` entry is a CONFIRMED role. The list also carries a role derived from a document's title (basis `derived`, status `unconfirmed`), so the entry's own basis and
    status decide: no basis at all is a row of the document's actors table, which is explicit."""
    return str(a.get("basis") or "explicit") == "explicit" and str(a.get("status") or "explicit") in ("explicit", "confirmed")


def classify_role(name, disc, text="", atom=None, verb=""):
    """The shared role-evidence classifier: {class, rule, source, questionId, ...} with class `explicit` | `derived` | `assumed` | `suggested` | `rejected`, for a role name met in a requirement.
    The evidence Requirements Discovery already recorded is authoritative (the same name never gets a second answer downstream); only a name Discovery never saw is judged here, by the
    same `_judge_doer` that Discovery uses, from the sentence (`text`) and the verb it does. A name matches an entry only when its distinguishing words are the same: roles sharing a word stay distinct."""
    key = _role_words(name)
    if not key:
        return {"class": "rejected", "rule": "it has no words"}
    disc = disc or {}
    scope_q = next((x.get("questionId") for x in disc.get("derivedAssumptions") or [] if x.get("kind") == "role-scope" and x.get("questionId")), None)
    for a in disc.get("actors") or []:
        if any(_role_words(n) == key for n in str(a.get("name") or "").split(" / ") + list(a.get("aliases") or [])):
            if is_explicit_actor(a):
                return {"class": "explicit", "rule": "a role the sources name", "source": a.get("source"), "actorId": a.get("id")}
            return {"class": "derived" if a.get("basis") == "derived" else "assumed", "rule": "a role derived from the document's title and wording, not stated as a role", "source": a.get("source"),
                    "actorId": a.get("id"), "questionId": scope_q}
    for a in disc.get("assumedActors") or []:
        if _role_words(a.get("name")) == key:
            return {"class": "assumed", "rule": a.get("rule"), "source": ((a.get("evidence") or [{}])[0] or {}).get("ref"), "questionId": a.get("questionId"), "assumedActorId": a.get("id")}
    for x in [(atom or {}).get("assumedActor"), (atom or {}).get("derivedActor")]:
        if isinstance(x, dict) and _role_words(x.get("role")) == key:
            return {"class": "derived" if x.get("basis") == "derived" else "assumed", "rule": x.get("rule"), "source": x.get("source"), "questionId": x.get("questionId") or (scope_q if x.get("basis") == "derived" else None)}
    for f in disc.get("features") or []:
        for s in f.get("suggestedActors") or []:
            if _role_words(s.get("role")) == key:
                return {"class": "suggested", "rule": s.get("rule"), "questionId": s.get("questionId"), "featureId": f.get("id")}
    from . import storyctx
    hits = [h for h in storyctx.doer_candidates([{"originalText": text}]) if _role_words(h["name"]) == key] if text else []
    if not hits and verb:
        hits = [{"kind": "agent", "verb": verb}]
    verdict, why = _judge_doer(name, hits)
    return {"class": verdict, "rule": why}


def _alternatives(name):
    """The alternatives one spelling lists ("A / B Reviewer" -> {a}, {b}): a source that writes them as ONE role is the evidence that they are one identity."""
    return [frozenset(_norm_words(p)) for p in re.split(r"\s*[/&,]\s*|\s+or\s+", str(name)) if _norm_words(p)]


class Roles:
    """The role registry: one entry per role, its spellings merged by shared distinguishing words ("Lead / PM Reviewer", "Lead or PM Reviewer" and "Lead/PM" are one role)."""

    def __init__(self):
        self.items = []
        self.assumed = []                                   # plausible roles the sources only use as a doer: unconfirmed suggestions, never registry entries and never matrix roles
        self.dropped = []                                   # names the sources use as a doer that are not roles (an interface component, a status, an object) or not among the roles the document defines

    def add(self, name, basis, ref=None, status="explicit", allow_generic=False):
        name = _clean_role(name)
        words = _norm_words(name) or ({w for w in re.findall(r"[a-z]{2,}", name.lower()) if w not in {"the", "a", "an", "of", "for", "or", "and"}} if allow_generic else set())     # "Only the Reviewer can ..." names a role by a generic word
        if not name or not words:
            return None
        for r in self.items:
            if self._same(r, frozenset(words), name):
                if name not in r["aliases"]:
                    r["aliases"].append(name)
                ident = frozenset(r["words"]) - frozenset(r.get("aliasWords", ())) or frozenset(r["words"])
                if words == ident:
                    fuller = any(c.isupper() for c in name) and any(c.isupper() for c in r["name"]) and len(name) > len(r["name"])      # the same distinguishing words: keep the fuller spelling ("Lead or PM Reviewer" over "Lead/PM")
                    if (any(c.isupper() for c in name) and not any(c.isupper() for c in r["name"])) or fuller:
                        r["words"], r["name"] = words, name
                elif len(_alternatives(name)) > 1:                                   # the spelling that lists the alternatives is the role's fuller identity
                    r["words"], r["name"] = words, name
                if basis == "explicit" and r["basis"] != "explicit":
                    r["basis"], r["status"] = "explicit", "explicit"
                if ref and ref not in r["refs"] and len(r["refs"]) < 6:
                    r["refs"].append(ref)
                return r
        r = {"id": f"R-{len(self.items) + 1:02d}", "name": name, "words": words, "aliases": [name], "basis": basis, "status": status, "refs": [ref] if ref else []}
        self.items.append(r)
        return r

    def _same(self, r, words, name):
        """One identity only on evidence: the same distinguishing words (spelling, case, punctuation), a short form the source gives for the role, or an alternative the source lists inside one spelling.
        A shared word is NOT evidence: "Approving Manager" and "Manager" stay two roles."""
        aliasw = frozenset(r.get("aliasWords", ()))
        ident = frozenset(r["words"]) - aliasw or frozenset(r["words"])
        if words == ident or (words and words <= aliasw):
            return True
        mine = {w for a in r["aliases"] for w in _alternatives(a)}
        theirs = set(_alternatives(name))
        return (len(mine) > 1 and words in mine) or (len(theirs) > 1 and ident in theirs)

    def holds(self, name):
        """Whether the registry already holds this name as an identity (any spelling the evidence allows)."""
        words = frozenset(_norm_words(name))
        low = " ".join(re.findall(r"[a-z]+", str(name).lower()))
        return any((words and self._same(r, words, name)) or any(" ".join(re.findall(r"[a-z]+", a.lower())) == low for a in r["aliases"]) for r in self.items)

    def display(self, r):
        return _pretty(r["name"])

    def mentioned(self, text):
        """Roles whose spelling (or one side of 'Lead / PM Reviewer') appears in the text."""
        low = " " + re.sub(r"\s+", " ", str(text).lower()) + " "
        found = []
        for r in self.items:
            names = set()
            for a in r["aliases"]:
                names.add(a.lower())
                names.update(p.strip() for p in re.split(r"\s*[/&]\s*|\s+or\s+", a.lower()) if _norm_words(p))
            if any(re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", low) for n in names if len(n) >= 3):
                found.append(r)
        return found

    def matches(self, role, who):
        w = _norm_words(who)
        if not w:
            return False
        alts = _alternatives(who) or [frozenset(w)]
        exact = [r for r in self.items if any(self._same(r, a, "") for a in alts)]
        if exact:                                            # a phrase that names a role by its identity grants THAT role only, never another that shares a word
            return role in exact
        return bool(w & (role["words"] | role.get("aliasWords", set())))        # no identity matches: the nearest role by shared words, as before


_COMMENT_HEAD = re.compile(r"^\[Document comment[^\]]*\]\s*")


def _clean_text(e):
    """The statement without a review-comment wrapper ('[Document comment by X, date, on "..."] text' -> 'text')."""
    return _COMMENT_HEAD.sub("", " ".join(e["originalText"].split()))


def _entries(inventory):
    return [e for e in inventory if not _is_ui(e) and isinstance(e.get("originalText"), str) and e["originalText"].strip()]


def build_roles(model, inventory, scopes):
    roles = Roles()
    es = _entries(inventory)
    defined = []
    for e in es:                                            # a table of actors: the document's own role list
        if e.get("rowKind") == "actor":
            head = str(e["originalText"]).split(":", 1)[0]
            for part in head.split(","):
                r = roles.add(re.sub(r"\(.*?\)", "", part), "explicit", _ref_of(e))
                short = re.search(r"\(([^()]{1,20})\)", part)
                if r is not None:
                    defined.append(r)
                    if short and short.group(1).strip():                       # "Developer (dev)": the short form is the same role
                        s = short.group(1).strip()
                        if s not in r["aliases"]:
                            r["aliases"].append(s)
                        r["words"] = set(r["words"]) | _norm_words(s)
                        r.setdefault("aliasWords", set()).update(_norm_words(s))          # kept apart: a later merge may shrink "words", but the short form stays this role
    spoken = [x["ref"] for s_ in scopes for x in s_.get("evidence", []) if x.get("what") == "overview" and x.get("ref")]       # the overview line of a role-named document ("As a Dispatcher, ..."): document-level, so derived
    for e in es:
        t = " ".join(e["originalText"].split())
        m = _SET_ROLE.search(t)
        if m:
            roles.add(m.group("role"), "explicit", _ref_of(e))
        m = _AS_A.match(t) or _AS_A_LABELLED.search(t)
        if m and _ref_of(e) not in spoken:
            roles.add(m.group("role"), "explicit", _ref_of(e))
    for e in es:                                            # a labelled role field ("Roles: A, B"): the document's own statement of who is involved, so explicit; a quantifier or a placeholder names nobody
        for m in _ROLE_FIELD.finditer(" ".join(e["originalText"].split())):
            for part in re.split(r"\s*,\s*|\s+and\s+|\s+&\s+", m.group("v").strip().rstrip(".")):
                part = part.strip()
                if not part or "(" in part or part.lower() in _ROLE_FIELD_NONE or _ROLE_CLAUSE.search(part) or re.search(r"[0-9]", part):
                    continue                                    # a quantifier, a placeholder, or a description of a group of users ("users with ...") is not a role name
                last = (re.findall(r"[a-z]+", part.lower()) or [""])[-1]
                if m.group("lab").lower().startswith("role") or _PERSON_SHAPE.search(last) or last in _PERSON_NOUN:
                    roles.add(part, "explicit", _ref_of(e))        # a field labelled "Roles" is about people; an "Actor" field may also name a component, so its value must look like a person
    try:                                                    # nouns the sources use as the doer of an action or the recipient of a hand-over ("the developer is notified", "Only the lead can ..."): judged, never accepted on grammar alone
        from . import storyctx
        groups = {}
        for h in storyctx.doer_candidates(es):
            groups.setdefault(h["key"], []).append(h)
        held = [set(re.findall(r"[a-z]+", " ".join([r["name"]] + r["aliases"]).lower())) for r in roles.items]
        for key, hits in groups.items():
            name = hits[0]["name"]
            if roles.holds(name):
                continue                                    # a role the registry already holds, in any spelling the evidence allows
            verdict, why = _judge_doer(name, hits)
            ref = _ref_of(hits[0]["entry"])
            if verdict == "explicit":
                if roles.add(name, "explicit", ref, allow_generic=True) is None:
                    roles.dropped.append(name)
            elif verdict == "assumed":
                roles.assumed.append({"name": _pretty(name), "key": key, "basis": "assumed", "status": "unconfirmed", "rule": why, "entryIds": sorted({h["entry"]["id"] for h in hits if h["entry"].get("id")}),
                                      "evidence": [{"text": " ".join(_clean_text(h["entry"]).split())[:240], "ref": _ref_of(h["entry"])} for h in hits[:3]],
                                      "verbs": sorted({_base_verb(h["verb"]) for h in hits if h.get("verb")}),
                                      "permissions": [{"state": h["perm"], "action": h.get("phrase") or _base_verb(h["verb"]), "text": " ".join(_clean_text(h["entry"]).split())[:240], "ref": _ref_of(h["entry"])}
                                                      for h in hits if h.get("perm")][:6]})
            else:
                roles.dropped.append(name)
    except Exception:                                       # noqa: BLE001
        pass
    known = {w for r in roles.items for w in r["words"]}
    said = {}
    for e in es:                                            # how the overview spells the role it speaks as
        m = _AS_A.match(" ".join(e["originalText"].split()))
        if m and _ref_of(e) in spoken:
            said[_ref_of(e)["source"]] = m.group("role").strip()
    for s in scopes:                                        # derived from a role-named document: labelled, unconfirmed
        name = said.get(s["source"]) if said.get(s["source"]) and _norm_words(said[s["source"]]) == _norm_words(s["role"]) else s["role"]
        roles.add(name, "derived", {"id": s["title"], "source": s["source"], "where": "document title"}, "unconfirmed")
    for e in es:                                            # "<Role> can ..." only for a role the registry already knows (never a guess from grammar)
        m = _CAN.match(" ".join(e["originalText"].split()))
        if m and roles.items:
            cand = _clean_role(m.group("role"))
            if cand and (_norm_words(cand) & known):
                roles.add(cand, "explicit", _ref_of(e))
    if defined:                                             # the document defines its roles: a word used as a doer elsewhere ("past", "comment", "active") is not a role of the system
        keep = [r for r in roles.items if r in defined or r["status"] != "named-as-agent"]
        roles.dropped = sorted(set(roles.dropped) | {r["name"] for r in roles.items if r not in keep})
        roles.items = keep
        for n, r in enumerate(roles.items, 1):
            r["id"] = f"R-{n:02d}"
    return roles


def _label_words(rest):
    toks, out = rest.replace("⋮", " ").split(), []
    plus = False
    for i, tok in enumerate(toks):
        if tok.startswith("("):
            break
        w = tok.strip(".,;:()✓→")
        if not w:
            if out:
                break
            continue
        if w == "+" and not out:
            plus = True
            continue
        if w.startswith("+") and not out:
            plus, w = True, w[1:]
        if w[:1].isupper() or (w in ("&", "of", "for", "and", "to", "a") and out and i + 1 < len(toks) and toks[i + 1][:1].isupper()):
            out.append(w)
            if tok[-1:] in ".,;:)✓":
                break
        else:
            break
        if len(out) >= 5:
            break
    label = " ".join(out).strip()
    if plus and label and not label.lower().startswith(("add", "new", "create")):
        label = "Add " + label
    return label


def _verb_score(head):
    return max([v for k, v in _CRITICAL.items() if head.startswith(k)] or [0])


def find_actions(inventory, roles=None):
    """[{id, name, head, labels, refs, kinds}]: the actions the sources name, grouped by verb stem. 'Cancel Review Request' (a click) and 'can only be cancelled' (a rule) are ONE action."""
    by_head, order = {}, []

    def add(label, e, kind, surface=None, phrase=None, key=None, forced=False):
        words = label.split()
        if not words:
            return
        stem = _vstem(words[0])
        head = key or stem                                                # a role-by-action table row is its own action: "Create comment" is not "Create a Review Request record"
        if not forced and (stem.startswith(_SKIP_HEAD) or len(words[0]) < 3 or _verb_score(stem) == 0):
            return
        a = by_head.get(head)
        if a is None:
            if len(by_head) >= MAX_ACTIONS:
                return
            a = by_head[head] = {"head": head, "stem": stem, "labels": [], "refs": [], "kinds": set(), "surface": [], "phrases": []}
            order.append(head)
        if kind == "ui" and label not in a["labels"]:
            a["labels"].append(label)
        if surface and surface not in a["surface"]:
            a["surface"].append(surface)
        if phrase and phrase not in a["phrases"]:
            a["phrases"].append(phrase)
        a["kinds"].add(kind)
        ref = _ref_of(e)
        if ref not in a["refs"] and len(a["refs"]) < 8:
            a["refs"].append(ref)
    for e in _entries(inventory):
        t = _clean_text(e)
        row = _matrix_row(" ".join(e["originalText"].split()))
        if row:                                                           # a role-by-action table row names its action in its own words
            words = row[0].split()
            add(row[0], e, "rule", words[0].lower(), re.sub(r"\s*\([^)]*\)", "", row[0]).strip(), key=_row_key(row[0]))
            continue
        for rx in (_CLICK, _MENU):
            m = rx.search(t)
            if m:
                add(_label_words(m.group("rest")), e, "ui")
        mp = _PASSIVE.search(t)
        if mp and mp.group("only"):                                       # "can only be cancelled when ...": the action, with its condition
            add(mp.group("verb").capitalize(), e, "rule", mp.group("verb").lower())
        elif not mp:
            ms = _SV.search(t)
            if ms:
                named = roles is not None and not re.match(r"(?i)^only\s", ms.group("subj").strip()) and bool(roles.mentioned(ms.group("subj")))       # a permission stated about a role the sources name is part of the matrix, whatever the verb
                add(ms.group("verb").capitalize(), e, "rule", ms.group("verb").lower(), _phrase(ms), forced=named and len(ms.group("verb")) >= 3)
    out = []
    for n, head in enumerate(order, 1):
        a = by_head[head]
        label = a["labels"][0] if a["labels"] else ""
        phrase = (a["phrases"] or [None])[0]
        name = label if len(label.split()) > 1 else (phrase or label or _base_verb(a["surface"][0] if a["surface"] else head))
        name = name[:1].upper() + name[1:]
        out.append({"id": f"ACT-{n:02d}", "name": name, "head": head, "stem": a["stem"], "labels": a["labels"][:4], "refs": a["refs"], "kinds": sorted(a["kinds"]), "phrase": (a["phrases"] or [None])[0]})
    return out


def _phrase(m):
    """'edit or correct any existing peer finding' from 'can edit or correct any existing peer finding under policy BR-17': the verb and its object, cut at the first condition word."""
    rest = re.split(r"(?i)\s+(?:under|for|with|when|if|while|unless|before|after|so that|to the|at this|at the|in the|on the)\s+|[:,(]", m.group("rest"), maxsplit=1)[0]
    words = (m.group("verb") + rest).split()[:8]
    return " ".join(words).strip(" ,") if len(words) >= 2 else None


def _lower(text):
    return " ".join(w if (w.isupper() and len(w) > 1) else w.lower() for w in str(text).split())


def _human(a):
    """The action as a reader would say it ('Cancel Review Request' -> 'cancel review request'; acronyms keep their case)."""
    return _lower(a["name"])


def _cond(text):
    m = _COND.search(text)
    return " ".join(m.group("c").split()) if m else None


def _evidence(inventory, roles, actions, scopes, sect_feature=None):
    """({(role id, action id): [evidence]}, {action id: [exclusive owner statements]}, {action id: condition of the action})."""
    sect_feature = sect_feature or {}
    scope_role = {}
    for s in scopes:
        r = roles.add(s["role"], "derived", None, "unconfirmed")
        if r:
            scope_role[s["source"]] = r
    by_head = {a["head"]: a for a in actions}
    ev, owners, action_cond = {}, {}, {}

    def put(role, a, item):
        ev.setdefault((role["id"], a["id"]), []).append(item)
    for e in _entries(inventory):
        t = _clean_text(e)
        if e.get("rowKind") == "actor":
            continue
        full = " ".join(e["originalText"].split())
        base = {"text": full if len(full) <= 300 else full[:300].rsplit(" ", 1)[0] + " ...", "ref": _ref_of(e), "feature": e.get("featureId") or sect_feature.get((e["source"], str((e.get("ref") or {}).get("section") or "")))}
        scoped = scope_role.get(e["source"])
        # 0. a role-by-action table row: each role column holds a mark (allowed / not allowed), optionally with the words that qualify it
        row = _matrix_row(full)
        if row:
            a = by_head.get(_row_key(row[0]))
            if a is not None:
                for label, cell in row[1].items():
                    for r in roles.mentioned(label):
                        note = re.sub(r"[✓✔✅✗✘❌*]|^(?:yes|no)\b", "", cell, flags=re.I).strip(" ;,.-")
                        deny = bool(_DENY_MARK.search(cell)) and not _ALLOW_MARK.search(cell)
                        qualified = bool(note) or "*" in cell or (bool(row[2]) and not deny)          # a mark with words, an asterisk, or an allowed cell in a row that states a condition
                        pol = "Conditional" if qualified else ("Prohibited" if deny else "Allowed")
                        why = note or (row[2] if pol == "Conditional" else None)
                        put(r, a, {**base, "polarity": pol, "how": "role-by-action table", "basis": "explicit", "condition": why})
            continue
        # 1. a click step that names the action's own label
        if _STEP.match(t) or _MENU.search(t):
            low = t.lower()
            for a in actions:
                if any(lbl.lower() in low for lbl in a["labels"]):
                    named = roles.mentioned(t)
                    subjects, basis = (named, "explicit") if named else (([scoped], "derived") if scoped else ([], ""))
                    c = _cond(t)
                    for r in subjects:
                        put(r, a, {**base, "polarity": "Conditional" if c else "Allowed", "how": "a step the document tells this role to take" if basis == "derived" else "role named in the step",
                                   "basis": basis, "condition": c})
        # 2. "can only be VERBED when ..." : a condition on the action, never on a role
        m = _PASSIVE.search(t)
        if m:
            a = by_head.get(_vstem(m.group("verb")))
            c = _cond(m.group("rest"))
            if a is not None and (c or m.group("only")):
                action_cond.setdefault(a["id"], {"condition": c or "only as stated", "text": base["text"], "ref": base["ref"]})
            continue
        # 3. "SUBJECT can / must / cannot VERB", "only SUBJECT can VERB", "you can VERB" (in a document written for one role)
        m = _SV.search(t)
        if not m:
            continue
        a = by_head.get(_vstem(m.group("verb")))
        if a is None:
            continue
        subj, mod = " ".join(m.group("subj").split()), m.group("mod").lower()
        neg = "not" in mod or mod == "cannot"
        c = _cond(m.group("rest"))
        ex = re.match(r"(?i)^only\s+(?:the\s+)?(?P<who>.+)$", subj)
        if ex:
            who = " ".join(ex.group("who").split())
            owners.setdefault(a["id"], []).append({"who": who, "words": _norm_words(who) - {"original"}, "roleIds": frozenset(r["id"] for r in roles.items if roles.matches(r, who)), **base})
            for r in roles.items:
                allowed = roles.matches(r, who)
                put(r, a, {**base, "polarity": "Allowed" if allowed else "Prohibited", "how": "only " + who + " can", "basis": "explicit", "condition": c if allowed else None})
            continue
        named = roles.mentioned(subj)
        if named:
            for r in named:
                put(r, a, {**base, "polarity": "Prohibited" if neg else ("Conditional" if c else "Allowed"), "how": "role named in the sentence", "basis": "explicit", "condition": c})
        elif scoped is not None and re.fullmatch(r"(?i)(?:and |then |if )?you", subj.strip()):
            put(scoped, a, {**base, "polarity": "Prohibited" if neg else ("Conditional" if c else "Allowed"), "how": "'you' in a document written for this role", "basis": "derived", "condition": c})
    return ev, owners, action_cond


def _resolve(items, action_cond=None):
    if not items:
        return "Unknown", None, "unknown"
    pols = {i["polarity"] for i in items}
    cond = next((i["condition"] for i in items if i.get("condition")), None)
    basis = "explicit" if any(i.get("basis") == "explicit" for i in items) else "derived"
    if "Prohibited" in pols and pols & {"Allowed", "Conditional"}:
        return "Conflicting", cond, basis
    if "Prohibited" in pols:
        return "Prohibited", None, basis
    if "Conditional" in pols:
        return "Conditional", cond, basis
    if action_cond:
        return "Conditional", action_cond["condition"], basis
    return "Allowed", None, basis


_STATE_LABEL = {
    ("Allowed", "explicit"): "Explicitly allowed", ("Prohibited", "explicit"): "Explicitly prohibited", ("Conditional", "explicit"): "Conditional",
    ("Allowed", "derived"): "Allowed per document scope (assumption)", ("Prohibited", "derived"): "Prohibited per document scope (assumption)",
    ("Conditional", "derived"): "Conditional per document scope (assumption)",
}


def state_label(state, basis):
    """The wording a reader sees: Explicitly allowed, Explicitly prohibited, Conditional, Not specified, Conflicting evidence. A cell whose only evidence is that the document is written for
    one role says so: document-level role scope is an extraction assumption, never proof of system-wide authorisation."""
    if state == "Unknown":
        return "Not specified"
    if state == "Conflicting":
        return "Conflicting evidence"
    return _STATE_LABEL.get((state, basis), state)


def _relation(owners):
    """None when the statements name one owner (two spellings of one registered role are one owner); 'narrower' when each named owner contains the other's words (one statement is merely less
    specific); else 'different'."""
    distinct = list({frozenset(o["words"]) for o in owners})
    if len(distinct) < 2:
        return None
    if all(a <= b or b <= a for a in distinct for b in distinct):
        return "narrower"
    role_sets = {o["roleIds"] for o in owners}
    if len(role_sets) == 1 and next(iter(role_sets)):
        return None
    return "different"


def _question(n, kind, text, why, decision, actions, roles_involved, refs, feature, priority, extra=None):
    action_ids = [a["id"] for a in actions]
    return {"id": f"CQ-{n:02d}", "kind": "client-clarification", "questionType": "conflict" if kind == "permission-conflict" else "missing-decision", "gapKind": kind, "question": text,
            "source": ", ".join(sorted({r.get("source", "") for r in refs if r.get("source")})) or "the supplied sources", "askWho": "Product Owner / business analyst", "status": "open",
            "about": {"id": actions[0]["name"], "source": (refs[0].get("source") if refs else ""), "ref": {}}, "decisionId": action_ids[0],
            "relatedIds": action_ids + [r.get("id") for r in refs if r.get("id")][:6], "whyNeeded": why, "decisionNeeded": decision, "options": [], "freeText": True, "answer": None,
            "priority": priority, "role": [r["name"] for r in roles_involved], "action": [a["name"] for a in actions] if len(actions) > 1 else actions[0]["name"], "featureId": feature,
            "evidence": refs[:6], "originSkill": "requirements-discovery", **(extra or {})}


def build(model, inventory, questions, scopes):
    roles = build_roles(model, inventory, scopes)
    actions = find_actions(inventory, roles)
    ev, owners, action_cond = _evidence(inventory, roles, actions, scopes, model.get("_sectionFeature"))
    cells, counts = [], {}
    for a in actions:
        for r in roles.items:
            items = ev.get((r["id"], a["id"]), [])
            state, cond, basis = _resolve(items, action_cond.get(a["id"]) if items else None)
            counts[state] = counts.get(state, 0) + 1
            fid = next((i["feature"] for i in items if i.get("feature")), None)
            cells.append({"role": r["id"], "action": a["id"], "state": state, "stateLabel": state_label(state, basis), "condition": cond, "basis": basis, "featureId": fid,
                          "evidence": [{k: i[k] for k in ("text", "ref", "polarity", "how") if k in i} for i in items[:MAX_EVIDENCE]]})
    conflicts = []
    for aid, os_ in owners.items():
        rel = _relation(os_)
        if rel:
            conflicts.append({"action": aid, "kind": "exclusive owner differs" if rel == "different" else "less specific statement", "relation": rel,
                              "statements": [{"who": o["who"], "text": o["text"], "ref": o["ref"]} for o in os_][:6]})
    created, skipped = [], {"cap reached": 0}
    cell_of = {(c["role"], c["action"]): c for c in cells}
    rid = {r["id"]: r for r in roles.items}
    fname = {f["id"]: f["name"] for f in model.get("features") or []}
    where = lambda fid: f'"{fname[fid]}"' if fid in fname else "the documents"
    singles, unknown_groups, denied_groups = [], {}, {}
    for a in actions:
        score = _verb_score(a.get("stem") or a["head"])
        row = [cell_of[(r["id"], a["id"])] for r in roles.items]
        able = [c for c in row if c["state"] in ("Allowed", "Conditional")]
        unknown = [c for c in row if c["state"] == "Unknown" and rid[c["role"]].get("status") != "named-as-agent"]      # a role the sources only name as a doer is in the matrix; its unknown cells are covered by the scope question
        conflicting = [c for c in row if c["state"] == "Conflicting"]
        excl = [c for c in row if c["state"] == "Prohibited"]
        con = [x for x in conflicts if x["action"] == a["id"]]
        refs = [x["ref"] for c in (able + conflicting) for x in c["evidence"]][:6] or a["refs"]
        fid = next((c["featureId"] for c in (able + conflicting + excl) if c.get("featureId")), None)
        real = [x for x in con if x["relation"] == "different"]
        narrower = [x for x in con if x["relation"] == "narrower"]
        # a cell is "Conflicting" when an "only X can ..." statement denies a role that another statement allows. When the exclusive-owner statements stand in the 'narrower' relation (one names a more
        # specific group than the other) that is a question of scope, not a contradiction: a conflict is genuine only when some denial comes from evidence other than those owner statements.
        genuine = [c for c in conflicting
                   if not (narrower and all(str(i.get("how", "")).startswith("only ") for i in ev.get((c["role"], a["id"]), []) if i.get("polarity") == "Prohibited"))]
        if genuine or real:
            who = "; ".join(f'{s["ref"].get("source", "")}: "{s["who"]}"' for s in (real[0]["statements"] if real else []))
            singles.append((score + 3, "permission-conflict", a, [rid[c["role"]] for c in conflicting] or [rid[c["role"]] for c in able][:1], refs, fid,
                            f'The sources contradict each other about who can {_human(a)}' + (f" ({who})" if who else "") + f'. Which statement is correct, and can any other role also {_human(a)}?',
                            "Two statements about the same action name different roles, so the permission, its security check and its tests cannot be written until one is chosen.",
                            f"Decide which statement about who can {_human(a)} is correct, and whether any other role may also do it."))
        elif narrower:
            stm = sorted(narrower[0]["statements"], key=lambda s: len(_norm_words(s["who"])))
            broad, narrow = stm[0]["who"], stm[-1]["who"]
            srcs = "; ".join(f'{s["ref"].get("source", "")}: "{s["who"]}"' for s in stm)
            singles.append((score + 1, "permission-scope-ambiguity", a, [rid[c["role"]] for c in able][:1], refs, fid,
                            f'The sources describe the restriction on {_human(a)} at different levels of detail ({srcs}); they do not contradict each other, but one is less specific. Is it restricted to the {narrow}, or may any {broad} {_human(a)}?',
                            "One statement names a narrower group than the other. Which group is meant decides the permission check and its tests.",
                            f"Decide whether {_human(a)} is limited to the {narrow} or open to any {broad}."))
        elif able and unknown and score >= 2:
            unknown_groups.setdefault(fid, []).append((score + 1, a, able, refs, [rid[c["role"]] for c in unknown]))
        if excl and score >= 3:
            denied_groups.setdefault(fid, []).append((score, a, excl, refs))
    cand = list(singles)
    for fid, items in unknown_groups.items():
        items.sort(key=lambda x: (-x[0], x[1]["id"]))
        unk = []
        for it in items:
            unk += [u for u in it[4] if u not in unk]
        stated = "; ".join(f'{_human(a)}: stated for {" and ".join(roles.display(rid[c["role"]]) for c in able)}, not stated for {" or ".join(roles.display(u) for u in us)}' for _, a, able, _, us in items)
        acts = [it[1] for it in items]
        refs = [r for it in items for r in it[3]][:6]
        cand.append((max(it[0] for it in items), "permission-unknown", acts[0], unk, refs, fid,
                     f'In {where(fid)}, the sources do not say whether some roles may perform these actions ({stated}). For each action and role in doubt, is it allowed, not allowed, or allowed only under a condition?',
                     "The sources state who can do these actions but not whether the other roles can, so the permissions and their tests are incomplete.",
                     "For each listed action, decide for each role in doubt: allowed, not allowed, or allowed only under a stated condition.", acts))
    for fid, items in denied_groups.items():
        items.sort(key=lambda x: (-x[0], x[1]["id"]))
        acts = [a for _, a, _, _ in items]
        refs = [r for _, _, _, rr in items for r in rr][:6]
        blocked = []
        for _, _, ex, _ in items:
            blocked += [rid[c["role"]] for c in ex if rid[c["role"]] not in blocked]
        rules = []
        for a_ in acts:
            for o_ in owners.get(a_["id"], []):
                if o_.get("text") and o_["text"] not in [x["text"] for x in rules]:
                    rules.append({"text": " ".join(str(o_["text"]).split()), "ref": o_.get("ref")})
        for _, _, ex, _ in items:
            for c_ in ex:
                for e_ in c_.get("evidence", []):
                    if e_.get("text") and e_["text"] not in [x["text"] for x in rules]:
                        rules.append({"text": " ".join(str(e_["text"]).split()), "ref": e_.get("ref")})
        rules = rules[:3]
        quoted = "; ".join(f'"{x["text"][:140]}"' + (f' ({(x["ref"] or {}).get("id")})' if (x["ref"] or {}).get("id") else "") for x in rules)
        cand.append((max(s for s, _, _, _ in items), "permission-denied-behaviour", acts[0], blocked, refs, fid,
                     (f'The sources say {quoted}. ' if quoted else "") + f'What should happen when someone who is not allowed to {" or ".join(_human(a) for a in acts)} tries to do it (for example a message, or the control being disabled)?',
                     "The sources restrict the action but do not say how an attempt by another role is handled, which affects security behaviour and its tests.",
                     "Decide how an attempt by a role that is not allowed is handled: the message shown and whether the control is disabled or hidden.", acts,
                     {"evidence": rules or refs[:6], "whatIsKnown": [f'{x["text"]}' for x in rules], "whatIsUnknown": ["the message shown to the person who is not allowed", "whether the control is disabled or hidden"],
                      "relatedRequirementIds": [x["ref"]["id"] for x in rules if (x.get("ref") or {}).get("id")], "options": []}))
    cand.sort(key=lambda c: (-c[0], c[2]["id"]))
    per_feature = {}
    for item in cand:
        score, kind, a, rs, refs, fid, text, why, decision = item[:9]
        acts = item[9] if len(item) > 9 else [a]
        if len(created) >= MAX_QUESTIONS or per_feature.get(fid or "-", 0) >= MAX_PER_FEATURE:
            skipped["cap reached"] += 1
            continue
        per_feature[fid or "-"] = per_feature.get(fid or "-", 0) + 1
        created.append(_question(len(questions) + len(created) + 1, kind, text, why, decision, acts, rs, refs, fid, "Low" if kind == "permission-unknown" else ("High" if score >= 5 else "Medium"),
                                 {**(item[10] if len(item) > 10 and item[10] else {}), **({"blocking": False} if kind == "permission-unknown" else {})}))
    if created:
        from . import qpriority
        qpriority.enrich(created)
        questions.extend(created)
    for a in actions:
        a["featureIds"] = sorted({c["featureId"] for c in cells if c["action"] == a["id"] and c.get("featureId")})
    out_roles = [{"id": r["id"], "name": roles.display(r), "aliases": r["aliases"], "basis": r["basis"], "status": r["status"], "sources": sorted({x.get("source", "") for x in r["refs"] if x.get("source")}),
                  "refs": r["refs"][:4]} for r in roles.items]
    matrix = {"roles": out_roles, "actions": [{k: a[k] for k in ("id", "name", "labels", "kinds", "featureIds")} for a in actions], "cells": cells, "conflicts": conflicts,
              "actionConditions": [{"action": aid, **c} for aid, c in action_cond.items()],
              "summary": {"roles": len(out_roles), "actions": len(actions), "cells": len(cells), "byState": counts, "questionsAsked": len(created), "questionsNotAsked": skipped},
              "states": {"Allowed": "Explicitly allowed: a sentence names the role and says it can", "Prohibited": "Explicitly prohibited: a sentence says the role cannot, or that only another role can",
                        "Conditional": "Conditional: allowed only under a stated condition", "Conflicting": "Conflicting evidence: sources say opposite things about this role",
                        "Unknown": "Not specified: no sentence says. Never read as prohibited."},
              "note": "A cell is explicit when a sentence names the role. A cell marked 'per document scope' rests only on the document being written for that role: that is an extraction assumption, not proof of "
                      "system-wide authorisation. Absence from a role's document never makes an action prohibited; it stays Not specified."}
    said = [{"role": a["name"], "state": p["state"], "action": p["action"], "text": p["text"], "ref": p["ref"], "basis": "assumed"} for a in roles.assumed for p in a.get("permissions") or []]
    if said:                                                # a permission or prohibition stated about a role the sources only use as a doer: recorded as stated, the role stays an assumption
        matrix["assumedRoleStatements"] = said
        matrix["assumedRoleNote"] = "Allowed or prohibited as the sentence says, for a role no source defines. The role itself is an unconfirmed assumption (see assumedActors); nothing here makes it a confirmed role."
    if roles.dropped:
        matrix["otherRoleCandidates"] = {"names": sorted(set(roles.dropped)), "note": "Words the sources use as the doer of an action that are not roles: not among the roles the document defines, or not a person or role (an interface component, "
                                                                                      "a data object, a status or a system). They are not matrix roles."}
    return {"roleMatrix": matrix, "_roles": roles, "_cells": cells, "_actions": actions}


def apply_to_model(model, built, scope_question_id=None, assumed_question_id=None):
    """Features get the roles that act in them; the model gets an actors list when the document has no actors table.

    A role is CONFIRMED (`actors`) only when a sentence names it. What is only suggested stays apart, with its basis, its status (`unconfirmed`) and the question that asks it:
      * `features[].suggestedActors`: a role that acts in the feature only through the steps of a document written for it (`derived`), or a doer noun of one of its requirements (`assumed`);
      * `assumedActors` and `requirements[].assumedActor`: a noun that does something a person does, but that no source states as a role.
    Nothing here promotes a suggestion to an actor."""
    roles = built["_roles"]
    matrix = built["roleMatrix"]
    by_feature = {}
    for c in built["_cells"]:
        if c["state"] in ("Allowed", "Conditional") and c.get("featureId"):
            by_feature.setdefault(c["featureId"], {}).setdefault(c["role"], c["basis"])
    rname = {r["id"]: roles.display(r) for r in roles.items}
    assumed = list(getattr(roles, "assumed", []))
    reqs = model.get("requirements") or []
    by_entry = {}
    for a in assumed:
        for eid in a.get("entryIds") or []:
            by_entry.setdefault(eid, []).append(a)
    a_feats = {}
    for r in reqs:                                          # a doer noun of a requirement: the requirement carries it as an unconfirmed assumption (its own `actor` is never changed)
        for a in by_entry.get(r.get("entryId"), [])[:1]:
            for fid in (r.get("strongFeatureIds") or ([r["featureId"]] if r.get("featureId") else [])):
                a_feats.setdefault(fid, {}).setdefault(a["name"], a)
            if str(r.get("actor") or "").startswith("Not specified"):
                r["assumedActor"] = {"role": a["name"], "basis": "assumed", "status": "unconfirmed", "rule": a["rule"], "source": (a["evidence"][0]["ref"] if a.get("evidence") else None),
                                     "questionId": assumed_question_id}
    for f in model.get("features") or []:
        got = by_feature.get(f["id"], {})
        explicit = sorted(rname[r] for r, b in got.items() if b == "explicit")
        if explicit and not f.get("actors"):
            f["actors"] = explicit
            f["actorsBasis"] = "explicit"
        sug = [{"role": rname[r], "basis": "derived", "status": "unconfirmed", "rule": "a step of a document written for this role (an assumption from its title and wording)", "questionId": scope_question_id}
               for r, b in sorted(got.items(), key=lambda kv: rname[kv[0]]) if b != "explicit" and rname[r] not in (f.get("actors") or [])]
        sug += [{"role": n, "basis": "assumed", "status": "unconfirmed", "rule": a["rule"], "questionId": assumed_question_id} for n, a in sorted(a_feats.get(f["id"], {}).items())]
        if sug:
            f["suggestedActors"] = sug
    feat_of = {}
    for f in model.get("features") or []:
        for n in (f.get("actors") or []) + [x["role"] for x in f.get("suggestedActors") or []]:
            feat_of.setdefault(n, set()).add(f["id"])
    if assumed:
        model["assumedActors"] = [{"id": a.get("id") or f"AA-{i:02d}", "name": a["name"], "basis": "assumed", "status": "unconfirmed", "rule": a["rule"], "evidence": a["evidence"], "verbs": a["verbs"],
                                   "requirementIds": [r["id"] for r in reqs if r.get("entryId") in a["entryIds"]], "featureIds": sorted(feat_of.get(a["name"], [])), "questionId": assumed_question_id,
                                   **({"permissions": a["permissions"]} if a.get("permissions") else {})}
                                  for i, a in enumerate(assumed, 1)]
    if not model.get("actors"):
        model["actors"] = [{"id": f"A-{i:02d}", "name": r["name"], "aliases": r["aliases"], "responsibilities": NOT_SPECIFIED, "source": (r["refs"][0] if r["refs"] else None), "basis": r["basis"],
                            "status": r["status"], "featureIds": sorted(feat_of.get(r["name"], [])), "requirementIds": []}
                           for i, r in enumerate(matrix["roles"], 1)]
