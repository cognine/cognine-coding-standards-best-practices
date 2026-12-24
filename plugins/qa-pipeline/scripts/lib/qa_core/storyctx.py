"""What a story can be built from before anybody is asked anything.

A story needs a role, a capability, a benefit and acceptance criteria. The sources and the upstream outputs (Requirements Discovery) usually already carry most of them, so a story is built from that
evidence first and only what the evidence does not support stays unresolved (and becomes a question). Everything here is read from the wording and the structure of the sources; nothing is invented:
every derived part says which kind of evidence it rests on.

  role        stated in the requirement ("Only the developer can ...", "The developer is notified ..."), else the role the document is written for (an assumption, marked unconfirmed)
  capability  the ability the sentence gives, else the requirement's own wording
  criteria    a testable restatement of the explicit behaviour (a condition and its outcome, a restriction and who it restricts, a step and what it produces), each tied to its source requirement
  benefit     only a benefit the source itself states ("so that ...") or a document-level objective it states; never made up
Every part has a basis: stated (in the source), derived (computed from stated facts), assumed (needs confirmation) or unresolved. Never raises."""
import re

_ONLY = re.compile(r"(?i)^\W*only\s+(?:the\s+|an?\s+)?(?P<who>[A-Za-z][A-Za-z /-]{1,40}?)\s+(?:can|may|is allowed to|are allowed to)\s+(?P<v>[^.;]+)")
_AGENT = re.compile(r"(?i)\b(?:the|an?)\s+(?P<x>[a-z][a-z-]{2,24}(?:\s[a-z][a-z-]{2,24})?)\s+(?:is notified|are notified|(?:must|can|may|shall|should|will)\s+(?!be\b|not\b|have\b|include\b|contain\b|show\b|display\b)|resubmits?|responds?|reviews?|approves?|rejects?|cancels?|receives?|submits?)\b")
_NOT_AGENT = {"archive", "database", "repository", "queue", "cache", "module", "component", "scheduler", "server", "engine", "gateway", "service", "platform", "interface", "api", "process", "log", "order", "parcel", "box", "claim", "ticket", "invoice", "record", "file", "report", "account", "batch", "label", "package", "entry", "task", "job", "system", "application", "app", "item", "status", "stage", "page", "form", "screen", "tab", "button", "bell", "icon", "approval gate", "gate", "workspace", "finding", "findings", "request",
              "reviewer assignment", "assignment", "review", "work item", "work", "field", "list", "table", "menu", "alert", "bar", "notification", "message", "diagram", "document"}
_GATE = re.compile(r"(?is)^(?P<subj>.+?)\s+(?:is|are)\s+(?:blocked|disabled|prevented|not allowed)\s+(?:if|while|when|until)\s+(?P<cond>.+)$")
_IF = re.compile(r"(?is)^(?:if|when|once|after|whenever)\s+(?P<cond>[^,]+?),\s*(?P<res>.+)$")
_BEFORE = re.compile(r"(?is)^(?P<a>.+?)\s+must\s+(?:be\s+)?(?P<v>[a-z]+(?:ed|en)?)\s+before\s+(?P<b>.+)$")
_PURPOSE = re.compile(r"(?is)^(?P<verb>click|select|choose|enter|type|press|tap|open|set|save|submit)\s+(?P<obj>.+?)\s+to\s+(?P<purpose>[^.]+)")
_STEP = re.compile(r"(?i)^(?:click|select|choose|enter|type|press|tap|open|set|save|submit|check|read|repeat|begin|start|reopen|verify|approve|reject|request|cancel|resubmit|review|add|edit|delete|assign|confirm|close)\b")
_SYSTEM = re.compile(r"(?is)^(?:the\s+)?(?P<who>system|application|app|platform|service|software)\s+(?:shall|must|should|will|can|may)\s+(?:be able to\s+)?(?P<v>.+)$")
_TRAIL = re.compile(r"(?is)^(?P<res>.+?)\s+(?:when|whenever|if|once|after)\s+(?P<cond>.+)$")
_MODAL = re.compile(r"(?i)\b(?:shall|should|will)\b")
_MUSTHAVE = re.compile(r"(?is)^(?P<s>.+?)\s+must\s+(?P<v>have|include|contain|provide|specify)\s+(?P<o>.+)$")
_DASH = re.compile(r"(?is)^(?P<v>[A-Za-z&' ]{3,40}?)\s*[\u2014\u2013-]\s*(?P<cond>.+)$")
_MARK = re.compile(r"\s*\((?:[^)]*)\)\s*|\*+|\b(?:note|important):\s*", re.I)
# A sentence that opens with a pronoun or a discourse connector cannot stand alone: it continues the sentence before it ("Until then, ...", "Otherwise ...", "This staged action ...").
CONTINUATION = re.compile(r"(?i)^\W*(?:this|these|those|it|its|they|their|such|that|both|either|neither|otherwise|until then|till then|in that case|in this case|in which case|"
                          r"if so|if not|as a result|consequently|therefore|thus|hence|however|instead|meanwhile|likewise|similarly|in addition|additionally|also|furthermore|moreover|"
                          r"after that|afterwards|thereafter|from then on|then)\b")


def _clean(t):
    t = re.sub(r"(?i)^\W*(?:note|important|reminder|tip)\s*\W?\s*:\s*\W*", "", str(t or ""))
    t = re.sub(r"\*+", "", t)
    return " ".join(t.split()).strip(" .")


def _plain(t):
    """The statement without its parenthetical remarks and emphasis marks, for use inside a derived sentence."""
    return " ".join(_MARK.sub(" ", _clean(t)).split()).strip(" .")


_FOR_ROLE = re.compile(r"(?i)\b(?:unlock(?:s|ed)?|assign(?:s|ed)?|sent|routed|escalated|forwarded|handed over|available|visible)\b[^.;]{0,40}?\b(?:for|to)\s+the\s+(?P<x>[A-Za-z][A-Za-z/ -]{2,40}?)(?=\s*[.,;)]|\s*$)")


def actor_vocabulary(disc):
    """Roles the document itself names as agents: its actors, the roles of its matrix, and any noun it uses as the doer of an action ("the developer is notified", "Only the developer can ...")
    at least once. Things (an item, a status, a gate) are never roles."""
    names = {}
    for a in disc.get("actors") or []:
        for n in str(a.get("name") or "").split(" / "):
            if n.strip():
                names[n.strip().lower()] = n.strip()
    for r in (disc.get("roleMatrix") or {}).get("roles") or []:
        if r.get("name"):
            names.setdefault(str(r["name"]).lower(), str(r["name"]))
    for e in disc.get("inventory") or []:
        t = _clean(e.get("originalText"))
        m = _ONLY.match(t)
        if m:
            w = m.group("who").strip().lower()
            if w not in _NOT_AGENT:
                names.setdefault(w, m.group("who").strip())
        fm = _FOR_ROLE.search(t)
        if fm:
            w = fm.group("x").strip().lower()
            if w not in _NOT_AGENT and not any(x in _NOT_AGENT for x in w.split()):
                names.setdefault(w, fm.group("x").strip())
        for m in _AGENT.finditer(t):
            w = m.group("x").strip().lower()
            if w not in _NOT_AGENT and not any(x in _NOT_AGENT for x in w.split()) and not (len(w.split()) > 1 and re.search(r"(?:s|ed|ing)$", w.split()[-1])):      # "submitter clicks" is a doer and its verb
                names.setdefault(w, m.group("x").strip())
    return names


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Doer candidates for Requirements Discovery. `actor_vocabulary` above is the user-story path and stays exactly as it was; Discovery reads the same three constructions but keeps WHAT each hit
# was (the construction, the verb, the statement) so that permissions.py can judge whether the noun is a person or role. Two defects of the pattern above are fixed here only:
#   * its optional second word swallowed the modal ("the Supervisor can cancel" gave the name "Supervisor can", which the role cleaner then discarded);
#   * `_ONLY` is anchored at the start of the line, so "FR-03 Only the Supervisor can cancel ..." (an id before the sentence) never matched.
# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
_ID_CORE = r"(?:(?:requirement|req|story|rule)[\s_-]*\d+[a-z]?(?:[.-]\d+)*|[a-z]{1,8}[-_]\d+[a-z]?(?:[.-]\d+)*|\d+(?:\.\d+)+)"      # an identifier before a statement: REQ-001, FR-2.1, Requirement 12, 1.2.3
_ID_LEAD = r"(?:" + _ID_CORE + r"\s*[.:)\-–—]*\s+)?"
_ID_PREFIX = re.compile(r"(?i)^\W*" + _ID_CORE + r"\s*[.:)\-–—]*\s+(?=\S)")


def strip_id_lead(t):
    """The statement without the identifier or number that labels it ("REQ-001: The reviewer must ..." -> "The reviewer must ...")."""
    return _ID_PREFIX.sub("", str(t or ""), count=1)


_ONLY_ANY = re.compile(r"(?i)(?:^|(?<=[.;!?])\s+)\W*" + _ID_LEAD + r"only\s+(?:the\s+|an?\s+)?(?P<who>[A-Za-z][A-Za-z /-]{1,40}?)\s+(?:can|may|is allowed to|are allowed to)\s+(?P<v>[a-z]+)")
_X_STOP = r"(?:must|can|may|shall|should|will|would|could|cannot|is|are|was|were|has|have|had|also|only|always|never|then|not|resubmits?|responds?|reviews?|approves?|rejects?|cancels?|receives?|submits?)"
_DOER = re.compile(r"(?i)\b(?:the|an?)\s+(?P<x>[a-z][a-z-]{2,24}(?:\s(?!" + _X_STOP + r"\b)[a-z][a-z-]{2,24})?)\s+"
                   r"(?:(?P<phrase>is notified|are notified|resubmits?|responds?|reviews?|approves?|rejects?|cancels?|receives?|submits?)"
                   r"|(?:must|can|may|shall|should|will)\s+(?:not\s+)?(?!be\b|have\b|include\b|contain\b|show\b|display\b)(?P<verb>[a-z]+))\b")

# Three more constructions that name a doer by grammar, not by vocabulary: an ability ("the X must be able to save ..."), a person the system lets act ("the system allows an X to ...") and the agent of a
# passive ("... is approved by the X"). Each is evidence that a person (not a thing) acts, so the verb does not have to be one from a list.
_NOUN = r"[a-z][a-z-]{2,24}(?:\s(?!" + _X_STOP + r"\b)[a-z][a-z-]{2,24})?"
# An ability or permission expression names a doer only when the doer ACTS ON something: a determiner and an object follow the verb ("must be able to save a draft", "is allowed to edit the record"). An
# object that merely has a capability ("the scroller must be able to expand") has no object of its own, so it is no evidence that the noun is a person.
_ABLE = re.compile(r"(?i)\b(?:the|an?)\s+(?P<x>" + _NOUN + r")\s+(?:(?:must|can|may|shall|should|will)\s+(?:also\s+)?be able to|(?:is|are)\s+(?:able|allowed|permitted|entitled|authori[sz]ed|required|expected)\s+to"
                   r"|(?:has|have)\s+the\s+(?:ability|right|authority)\s+to)\s+(?P<verb>[a-z]+)(?=\s+(?:the|an?|any|each|every|all|its|their|his|her|this|these|that|those|own)\s+[a-z])")
# A permission stated about a doer, allowed or prohibited ("the X can ...", "the X cannot ...", "the X is not allowed to ..."): the sentence's own subject, sentence-anchored. Whether the noun is a
# person or role is still judged only by permissions._judge_doer; a permission statement is evidence that a role is the one being allowed or denied, so the hit carries `ability`.
_PERM = re.compile(r"(?i)(?:^|(?<=[.;!?])\s+)\W*" + _ID_LEAD + r"(?:the|an?)\s+(?P<x>" + _NOUN + r")\s+(?P<mod>can\s+not|cannot|can|may\s+not|may|must\s+not|shall\s+not|(?:is|are)\s+not\s+(?:allowed|permitted|able)\s+to|(?:is|are)\s+(?:allowed|permitted)\s+to)"
                   r"\s+(?P<verb>[a-z]{3,})(?P<rest>[^.;]*)")
# "the X who ..." : the relative pronoun for people is itself evidence that the noun is a person.
_WHO = re.compile(r"(?i)\b(?:the|an?)\s+(?P<x>" + _NOUN + r")\s+who\s+(?:(?:must|can|may|shall|should|will|has|have|is|are)\s+)?(?P<verb>[a-z]+)\b")
_PASSIVE = re.compile(r"(?i)\b(?:is|are|was|were|be|been)\s+(?P<verb>[a-z]{3,}(?:ed|en))\s+by\s+(?:the|an?)\s+(?P<x>[a-z][a-z-]{2,24}(?:\s(?!" + _X_STOP + r"\b)[a-z][a-z-]{2,24})?)"
                      r"(?=\s*[.,;)]|\s*$|\s+(?:before|after|when|if|and|or|within|on|for|to|so|while|until|once)\b)")


def doer_candidates(inventory):
    """[{key, name, kind, verb, entry}] for every noun the statements use as the doer of an action: kind `only` ("Only the X can ..."), `recipient` ("... assigned to the X") or `agent` ("the X must ...").
    Nothing is judged here: whether a candidate is a person or role is decided once, by `permissions._judge_doer`, with the evidence kept on each hit."""
    hits = []
    for e in inventory or []:
        t = _clean(e.get("originalText"))
        if not t:
            continue
        for m in _ONLY_ANY.finditer(t):
            who = m.group("who").strip()
            if who.lower() not in _NOT_AGENT:
                hits.append({"key": who.lower(), "name": who, "kind": "only", "verb": m.group("v").lower(), "entry": e})
        fm = _FOR_ROLE.search(t)
        if fm:
            who = fm.group("x").strip()
            if who.lower() not in _NOT_AGENT and not any(x in _NOT_AGENT for x in who.lower().split()):
                hits.append({"key": who.lower(), "name": who, "kind": "recipient", "verb": "", "entry": e})
        for m in _ABLE.finditer(t):
            hits.append({"key": m.group("x").strip().lower(), "name": m.group("x").strip(), "kind": "agent", "verb": m.group("verb").lower(), "ability": True, "entry": e})
        for m in _WHO.finditer(t):
            hits.append({"key": m.group("x").strip().lower(), "name": m.group("x").strip(), "kind": "agent", "verb": m.group("verb").lower(), "human": True, "entry": e})
        for m in _PERM.finditer(t):
            who = m.group("x").strip()
            if who.lower() in _NOT_AGENT or any(x in _NOT_AGENT for x in who.lower().split()):
                continue
            neg = bool(re.search(r"(?i)not|cannot", m.group("mod")))
            phrase = " ".join((m.group("verb") + m.group("rest")).split()[:8])
            if neg:                                                           # a prohibition is evidence of its own (it names a doer the sentence says may NOT act)
                hits.append({"key": who.lower(), "name": who, "kind": "agent", "verb": m.group("verb").lower(), "ability": True, "perm": "Prohibited", "phrase": phrase, "entry": e})
                continue
            for h_ in hits:                                                   # a permission only annotates a doer the other readings already found; it never makes a new one
                if h_["entry"] is e and h_["key"] == who.lower() and "perm" not in h_:
                    h_["perm"], h_["phrase"] = "Allowed", phrase
        for m in _PASSIVE.finditer(t):
            hits.append({"key": m.group("x").strip().lower(), "name": m.group("x").strip(), "kind": "agent", "verb": m.group("verb").lower(), "entry": e})
        am = _ALLOWS.match(t)
        if am:
            hits.append({"key": am.group("who").strip().lower(), "name": am.group("who").strip(), "kind": "recipient", "verb": (am.group("what").split() or [""])[0].lower(), "human": True, "entry": e})
        for m in _DOER.finditer(t):
            if m.group("phrase") and m.group("phrase")[:1].isupper():       # "the user clicks Cancel": a capitalised verb-like word after the noun is a control label, not the verb
                continue
            who = m.group("x").strip()
            verb = (m.group("verb") or m.group("phrase") or "").split()[-1].lower()
            hits.append({"key": who.lower(), "name": who, "kind": "agent", "verb": verb, "entry": e})
    return hits


def derive_role(first, atom, vocab):
    """(role, basis) for one requirement sentence, or ("", "")."""
    t = _clean(first)
    m = _ONLY.match(t)
    if m and m.group("who").strip().lower() in vocab:
        return vocab[m.group("who").strip().lower()], "stated in the requirement (only this role may do it)"
    am = _AGENT.search(t)
    if am and am.group("x").strip().lower() in vocab and len(t[:am.start()].split()) <= 1:
        return vocab[am.group("x").strip().lower()], "stated in the requirement (the doer of the action)"
    da = (atom or {}).get("derivedActor")
    if isinstance(da, dict) and da.get("role"):
        return da["role"], "assumed: the document is written for this role (unconfirmed, see the scope question)"
    return "", ""


def _lc(t):
    t = str(t or "")
    return t if (len(t) > 1 and t[1].isupper()) else t[:1].lower() + t[1:]


# A labelled context paragraph the extraction joined to the last statement of a section ("... in sidebar navigation. Business Objective: Ensure ..."): it states
# why the section exists, never a check of the statement, so it is cut off before criteria are drawn.
CONTEXT_LABEL_TAIL = re.compile(r"(?is)(?<=[.!?])\s+(?:business\s+objectives?|objectives?|expected\s+outcomes?|business\s+value|goals?|purpose|rationale|benefits?)\s*:.*$")
CHECKBOX = re.compile(r"^\s*(?:\[\s*[xX\u2713\u2714]?\s*\]|[\u2610\u2611\u2612])\s*")


def _sentences(text):
    """Sentences of a statement; a parenthetical that says how something is shown ("shown by the amber alert bar") is returned apart as its own statement."""
    t = CONTEXT_LABEL_TAIL.sub("", str(text or ""))
    t = re.sub(r"(?i)^\W*(?:note|important|reminder|tip)\s*\W?\s*:\s*\W*", "", t)
    t = re.sub(r"\*+", "", t)
    shown = [" ".join(m.group(0).strip("() ").split()) for m in re.finditer(r"\((?:shown|displayed|indicated|signalled)\s+by[^)]*\)", t, re.I)]
    t = re.sub(r"\s*\((?:shown|displayed|indicated|signalled)\s+by[^)]*\)", "", t, flags=re.I)
    parts = []
    for x in (x.strip(" .") for x in re.split(r"(?<=[.!])\s+(?=[A-Z])", t)):
        if not x:
            continue
        if parts and CONTINUATION.match(x):
            parts[-1] = f"{parts[-1]}. {x}"                                   # one thought: a continuation is never a criterion of its own
        else:
            parts.append(x)
    return parts, shown


def _role_clause(first, role):
    """The clause that says what the ROLE does or receives, as a capability ("to be notified and to respond to each finding"), or "" when the sentence is not about this role as its subject."""
    if not role:
        return ""
    m = re.match(r"(?i)^\W*(?:the|an?|each)?\s*" + re.escape(role) + r"\s+(?P<rest>.+)$", _plain(first))
    if not m:
        return ""
    rest = re.sub(r"(?i)\s*\(NT-\d+\)|\s*\([^)]*\)", "", m.group("rest")).strip()
    rest = re.sub(r"(?i)^is\s+", "to be ", rest)
    rest = re.sub(r"(?i)^(?:must|can|may|shall|should|will)\s+(?:be able to\s+)?", "to ", rest)
    rest = re.sub(r"(?i)\s+and\s+(?:must|can|may|shall|should|will)\s+", " and to ", rest)
    return rest if rest.lower().startswith("to ") else ""


def derive_capability(first, ability, atom, role=""):
    """(capability, basis): the stated ability, else what the role does in the sentence, else a plain rewording of the rule, else the requirement's own wording."""
    if ability:
        return ability, "stated in the requirement"
    t = _clean(first)
    if not t:
        return "", ""
    c = _role_clause(first, role)
    if c:
        return c, "stated in the requirement (what the role does or receives)"
    m = _GATE.match(t)
    if m:
        return f"to have {_lc(_plain(m.group('subj')))} blocked {_kw(t)} {_plain(m.group('cond'))}", "the requirement's own wording (a restriction it states)"
    m = _BEFORE.match(t)
    if m:
        return f"to have {_lc(_plain(m.group('a')))} {m.group('v')} before {_plain(m.group('b'))}", "the requirement's own wording (a precondition it states)"
    m = _DASH.match(t)
    if m and _STEP.match(m.group("v")):
        return f"to {_lc(m.group('v').strip())} when {_plain(m.group('cond').split(';')[0])}", "the requirement's own wording (an action and the condition it states)"
    m = _IF.match(t)
    if m:
        cond, res = (re.sub(r"(?i)\byou\b", "I", _plain(m.group(g))) for g in ("cond", "res"))   # outside the f-string: a backslash inside an f-string expression is a SyntaxError before Python 3.12
        return f"that, if {cond}, {res}", "the requirement's own wording (a condition and its outcome)"
    m = _MUSTHAVE.match(t)
    if m:
        return f"to require {_lc(_plain(m.group('s')))} to {m.group('v').lower()} {_plain(m.group('o'))}", "the requirement's own wording (a rule it states)"
    m = _SYSTEM.match(t)
    if m:
        return f"to have the {m.group('who').lower()} {_plain(m.group('v'))}", "the requirement's own wording (what the system must do)"
    if _STEP.match(t):
        return "to " + _lc(_plain(t)), "the requirement's own wording (an action the person takes)"
    return "to require that " + _lc(_plain(t)), "the requirement's own wording (a rule the system must show)"


def _kw(t):
    m = re.search(r"(?i)\b(if|while|when|until)\b", t)
    return m.group(1).lower() if m else "when"


def _prev_action(atom, rels, by_id):
    """The user step that comes right before a requirement in its section (its trigger), from the source order."""
    for rr in rels or []:
        if rr.get("type") == "sequence" and atom["id"] == rr["requirementIds"][1]:
            prev = by_id.get(rr["requirementIds"][0])
            if prev and _STEP.match(_clean(prev.get("statement"))):
                return prev
    return None


# L6: four more forms a requirement states without "if" or "only", each turned into a checkable criterion from the sentence's own words (nothing invented):
_UNTIL = re.compile(r"(?is)^(?P<subj>.+?)\s+(?P<neg>cannot|can\s+not|must\s+not|may\s+not|is\s+not|are\s+not|does\s+not|do\s+not)\s+(?P<v>.+?)\s+until\s+(?P<cond>.+)$")
_RESTRICT = re.compile(r"(?is)^(?P<subj>.+?)\s+(?:cannot|can\s+not|must\s+never|must\s+not|may\s+not|shall\s+never|shall\s+not|(?:is|are)\s+never|(?:is|are)\s+not\s+(?:allowed|permitted)\s+to)\s+(?P<v>.+)$")
_ONLY_AVAIL = re.compile(r"(?is)^(?P<subj>.+?)\s+(?:is|are)\s+only\s+(?P<adj>available|allowed|possible|shown|visible|enabled|permitted)\s+(?P<cond>(?:on|for|when|while|in|to|if|after|before)\b.+)$")
_LISTED = re.compile(r"(?s)^(?P<subj>[^:]{3,80}?)\s*:\s*(?P<items>[^:;]+)$")
_RESULT_VERBS = r"(?:opens|shows|displays|sets|navigates|reverses|moves|sends|creates|closes|returns|resets|restores|triggers|starts|marks|clears|reloads|refreshes|updates|expands|collapses|redirects|transitions|enables|disables|notifies|increments|records)"
_TRIGGER = re.compile(r"(?is)^(?P<trig>(?:(?:[a-z]{3,}ing)\b.{1,80}?)|(?:.{2,40}?\b(?:click|tap|selection|toggle|submission|save)))\s+"
                      r"(?P<res>" + _RESULT_VERBS + r"\b.+)$")
# "Toggling ON when item is NOT REQUIRED reverses exemption ...": an action, the condition it applies in, then its result.
_TRIG_WHEN = re.compile(r"(?is)^(?P<trig>[a-z]{3,}ing\b.{0,60}?)\s+(?:when|while|if)\s+(?P<cond>.+?)\s+(?P<res>" + _RESULT_VERBS + r"\b.+)$")
_DISPLAY = re.compile(r"(?is)^(?P<verb>display|show|list|provide|support)s?\s+(?P<obj>.{3,})$")
_SHOWS = re.compile(r"(?is)^(?P<subj>[A-Z][^,;]{2,60}?)\s+(?:shows|displays|lists)\s+(?P<obj>.{3,})$")
_SCREEN_HEADING = re.compile(r"(?i)\b(?:module|screen|page|tab|panel|view|dashboard|workspace|workbench|queue|list|form|modal|dialog|history|inbox|portal|console)\b")
_POSITIVE = {"cannot": "can", "can not": "can", "must not": "may", "may not": "may", "is not": "is", "are not": "are", "does not": "does", "do not": "do"}


def screen_of(heading):
    """The screen a statement belongs to, from its own heading ("10.1 Module: Reviews Queue" -> "Reviews Queue"), or "" when the heading names no screen."""
    h = re.sub(r"^\W*(?:[A-Z]{1,6}-\d+(?:\.\d+)*|\d+(?:\.\d+)*\.?)\s*[-:.]?\s*", "", str(heading or "")).strip()
    if not h or not _SCREEN_HEADING.search(h):
        return ""
    return re.sub(r"(?i)^(?:module|screen|page|tab|panel|view)\s*:\s*", "", h).strip()


def _listed_check(subj, x):
    """What a listed value is checked for, read from the words that introduce the list: shown, filtered by, sorted by, searched by, else available."""
    w = subj.lower()
    if re.search(r"\bfilter", w):
        return f'the items can be filtered by "{x}"'
    if re.search(r"\bsort", w):
        return f'the items can be sorted by "{x}"'
    if re.search(r"\bsearch", w):
        return f'the items can be searched by "{x}"'
    if re.search(r"\b(?:display|show|list|view|metadata|columns?|fields?|details?)", w):
        return f'"{x}" is shown'
    return None                                                               # any other list (options, sizes, labels): "Given <the list>, Then <value> is offered"


def _more_forms(s, who, screen, add):
    """L6: True when one of the four further forms applied to the clause `s` (criteria added through `add`)."""
    m = _UNTIL.match(s)
    if m:
        subj, neg, v, cond = _plain(m.group("subj")), " ".join(m.group("neg").lower().split()), _plain(m.group("v")), _plain(m.group("cond"))
        add(f"Given it is not yet the case that {_lc(cond)}, Then {_lc(subj)} {neg} {v}.", "derived from the stated condition and its outcome")
        add(f"Given {cond}, Then {_lc(subj)} {_POSITIVE.get(neg, neg)} {v}.", "derived: the complement of the stated condition")
        return True
    m = _ONLY_AVAIL.match(s)
    if m:
        subj, adj, cond = _plain(m.group("subj")), m.group("adj").lower(), _plain(m.group("cond"))
        add(f'Given the case "{cond}", Then {_lc(subj)} is {adj}.', "stated: the only case in which it is " + adj)
        add(f'Given any case other than "{cond}", Then {_lc(subj)} is not {adj}.', "derived from \"only\": every other case is excluded")
        return True
    m = _RESTRICT.match(s)
    if m:
        subj, v = _plain(m.group("subj")), _plain(m.group("v"))
        if re.match(r"(?i)^be\s+", v):
            add(f"When an action would leave {_lc(subj)} {re.sub(r'(?i)^be[ ]+', '', v)}, Then the action is refused.", "derived from the stated restriction")
        else:
            add(f"When {_lc(subj)} tries to {v}, Then it is not permitted.", "derived from the stated restriction")
        return True
    m = _TRIGGER.match(s)
    if m:
        add(f"When {_lc(_plain(m.group('trig')))} happens, Then it {_plain(m.group('res'))}.", "derived from the stated action and its result")
        return True
    m = _LISTED.match(s)
    if m and len(m.group("subj").split()) >= 2 and not _MODAL.search(m.group("subj")):
        items = [x.strip(" .") for x in re.split(r",|\bor\b|\band\b", re.sub(r"\([^)]*\)", "", m.group("items"))) if x.strip(" .")]
        if 2 <= len(items) <= 10 and all(len(x.split()) <= 6 for x in items):
            subj = _plain(m.group("subj"))
            lead = f"Given the {screen} is open, Then " if screen else "Then "
            for x in items:
                check = _listed_check(subj, x)
                add(lead + check + "." if check else f"Given {_lc(subj)}, Then \"{x}\" is offered.", "derived: one check per value the requirement lists")
            return True
    if screen:
        m = _DISPLAY.match(s)
        if m:
            does = "displays" if m.group("verb").lower() in ("display", "show", "list") else "provides"
            add(f"Given the {screen} is open, Then it {does} {_lc(_plain(m.group('obj')))}.", "derived: the screen the requirement belongs to and what it states there")
            return True
        m = _SHOWS.match(s)
        if m:
            add(f"Given the {_lc(_plain(m.group('subj')))} of the {screen} is open, Then it shows {_plain(m.group('obj'))}.", "derived: the screen element and what the requirement says it shows")
            return True
    return False


def derive_criteria(statement, atom, role, rels=None, by_id=None, screen=""):
    """[{text, basis}]: testable Given / When / Then restatements of what the requirement explicitly says, one or more per sentence, each saying what it rests on. A sentence whose wording gives no
    condition or outcome to restate becomes one criterion that restates it as the expected outcome."""
    parts, shown = _sentences(statement)
    who = role or "the user"
    out = []

    def add(text, basis):
        if text not in [o["text"] for o in out]:
            out.append({"text": text, "basis": basis})
    for s in parts or [_clean(statement)]:
        m = _GATE.match(s)
        if m:
            subj, cond = _lc(_plain(m.group("subj"))), _plain(m.group("cond"))
            add(f"Given {cond}, Then {subj} is blocked.", "derived from the stated condition and its outcome")
            add(f"Given it is not true that {cond}, Then {subj} is not blocked by this rule.", "derived: the complement of the stated condition")
            continue
        m = _IF.match(s)
        if m:
            add(f"Given/When {_plain(m.group('cond'))}, Then {_plain(m.group('res'))}.", "derived from the stated condition and its outcome")
            continue
        m = _ONLY.match(s)
        if m:
            v = _plain(m.group("v"))
            add(f"Given a user who is {m.group('who').strip()}, When they {v}, Then it is permitted.", "stated: only this role may do it")
            add(f"Given a user who is not {m.group('who').strip()}, When they try to {v}, Then it is not permitted.", "derived from \"only\": every other role is excluded")
            continue
        m = _BEFORE.match(s)
        if m:
            a_, v_, b_ = _plain(m.group("a")), m.group("v"), _plain(m.group("b"))
            add(f'Given the precondition "{a_} must be {v_}" is not met, Then it must not be possible that {b_}.', "derived from the stated precondition")
            add(f'Given the precondition "{a_} must be {v_}" is met, Then it is possible that {b_}.', "derived: the precondition's positive case")
            continue
        m = _DASH.match(s)
        if m and _STEP.match(m.group("v")):
            rest = [x.strip() for x in re.split(r";", m.group("cond")) if x.strip()]
            cond = rest[0]
            then = "; ".join(rest[1:])
            add(f"Given {cond}, When {who} {_lc(_plain(m.group('v')))}s, Then the finding is reopened." if False else f"Given {cond}, When {who} does: {_plain(m.group('v'))}, Then the action takes effect.", "derived from the action and the condition it states")
            if then:
                add(f"Then {_lc(_plain(then))}.", "stated: the outcome that follows")
            continue
        m = _PURPOSE.match(s)
        if m:
            add(f"When {who} {m.group('verb').lower()}s {_plain(m.group('obj'))}, Then {_plain(m.group('purpose'))}.", "derived from the step and the purpose it states")
            continue
        if _STEP.match(s):
            prev = None
            add(f"When {who} does: {_plain(s)}, Then the step completes as the source describes.", "restated from the source (the step states no separate outcome)")
            continue
        m = _TRIG_WHEN.match(s)
        if m:
            add(f"Given {_plain(m.group('cond'))}, When {_lc(_plain(m.group('trig')))}, Then it {_plain(m.group('res'))}.", "derived from the stated action, its condition and its result")
            continue
        m = _TRAIL.match(s)
        if m and not _STEP.match(s):
            add(f"Given {_plain(m.group('cond'))}, Then {_lc(_plain(_MODAL.sub('must', m.group('res'))))}.", "derived from the stated condition and its outcome")
            continue
        if any([_more_forms(c_.strip(), who, screen, add) for c_ in s.split(";") if c_.strip()]):      # each clause of a sentence is checked ("...; cannot be applied to ...")
            continue
        prev = _prev_action(atom, rels, by_id or {}) if atom else None
        if prev:
            add(f"When {who} does: {_plain(prev.get('statement'))}, Then {_lc(_plain(_MODAL.sub('must', s)))}.", "derived from the step that precedes it in the source")
            continue
        add(f"Then {_lc(_plain(_MODAL.sub('must', s)))}.", "restated from the source")
    for x in shown:
        add(f"Then it {x if x.lower().startswith(('shown', 'displayed', 'indicated', 'signalled')) else 'is ' + x}.".replace("it shown", "it is shown").replace("it displayed", "it is displayed").replace("it indicated", "it is indicated"), "stated: how the source says it is shown")
    return out


_STOP = set("the a an and or of to is are was were be been for in on by with that this it its as at from into not no can may must shall should will would also each every any all new their there which who what how per via than then when user system application".split())


def _stems(text):
    return {w[:6] for w in re.findall(r"[a-z]{4,}", str(text or "").lower()) if w not in _STOP}


def outcome_clause(text):
    """The outcome without its title: 'Auditable review completion - every review cycle is traceable ...' -> 'every review cycle is traceable ...'."""
    t = " ".join(str(text or "").split())
    parts = re.split(r"\s+[—–-]\s+", t, maxsplit=1)
    body = (parts[1] if len(parts) == 2 else t).strip().rstrip(".")
    return body[:1].lower() + body[1:] if body[1:2].islower() else body


def common_stems(texts, share=0.10):
    """The word stems that occur in more than `share` of the statements: the vocabulary of the whole document ("review", "comment", "status"), which says nothing about WHICH outcome a statement serves."""
    texts = [t for t in texts if t]
    if len(texts) < 10:
        return None                                              # too few statements to tell the document's everyday vocabulary from a distinguishing word: nothing is derived
    n = {}
    for t in texts:
        for s in _stems(t):
            n[s] = n.get(s, 0) + 1
    return {s for s, c in n.items() if c / len(texts) > share}


def pick_outcome(outcomes, context, common=frozenset()):
    """The business outcome (one of the document's own) that shares the most distinguishing words with a story's topic, as {id, benefit, why}; None when no outcome shares one. A word the whole document
    uses everywhere does not count. The benefit is the outcome's own wording."""
    ctx = _stems(context) - set(common)
    best = None
    for o in outcomes or []:
        shared = ctx & (_stems(o.get("text")) - set(common))
        if len(shared) >= 2 and (best is None or len(shared) > len(best[1])):          # one shared word is a coincidence; two distinguishing words are a match
            best = (o, shared)
    if not best:
        return None
    o, shared = best
    return {"id": o.get("id"), "benefit": outcome_clause(o.get("text")), "why": "shares: " + ", ".join(sorted(shared)[:4])}


_LIST_LABEL = re.compile(r"^\s*[^:]{2,40}:\s*")                 # "Target outcomes: a, b and c" -> "a, b and c"


def outcome_items(disc):
    """Every business outcome or objective the sources state, each with the id of the statement it comes from: [{id, text, clause}]. A statement that lists several outcomes
    ("auditable completion, traceable comments and timely notification") gives one item per listed outcome, so a story can be tied to the one it serves. Nothing is cut or invented."""
    out = []
    for o in ((disc.get("businessContext") or {}).get("outcomes") or []):
        if isinstance(o, dict):
            text = str(o.get("text") or o.get("statement") or "").strip()
            oid = o.get("id") or (o.get("ref") or {}).get("id")
        else:
            text, oid = str(o).strip(), None
        if not text:
            continue
        body = _LIST_LABEL.sub("", text).rstrip(" .")
        parts = [p.strip(" .") for p in re.split(r"\s*(?:,|;)\s*(?:and\s+)?|\s+and\s+(?=[a-z])", body) if len(p.strip(" .").split()) >= 2]
        for p in parts or [body]:
            out.append({"id": oid, "text": text, "clause": p})
    return out


_USER_FACING = re.compile(r"(?i)\b(?:display|show|list|provide|support|allow|enable|open|sort|filter|search|view|navigate|reset|select|paginate)s?\b")
_RESTRICTION = re.compile(r"(?i)\b(?:not|never|only|blocked|disabled|prevent\w*|cannot|read-only|hidden)\b")


_ALLOWS = re.compile(r"(?i)^\W*(?:the\s+)?(?:system|application|app|platform|site|website|portal|service|software)\s+(?:shall|must|should|will|can|may)\s+(?:be able to\s+)?(?:allow|let|enable|permit)s?\s+"
                     r"(?:an?|the|each|every)\s+(?P<who>[a-z][a-z-]*(?:\s+[a-z][a-z-]*){0,2}?)\s+to\s+(?P<what>[^.;]+?)\W*$")


def allowed_actor(first):
    """(role, capability) when the sentence says whom the system lets act ("The system shall allow a shopper to place an order ...": the shopper is the actor), else ("", "").
    DS-006: the doer the sentence names comes before any assumed role."""
    m = _ALLOWS.match(_clean(first))
    if not m:
        return "", ""
    return m.group("who").strip(), m.group("what").strip()


def assume_role(first, feat):
    """(role, basis) when no role is named: 'user' for a behaviour the person using the application sees (display, search, filter, open ...). Both are marked as
    assumptions to confirm; a restriction ("only", "blocked", "may not") names no beneficiary, so it gets none."""
    # A feature that names only one role does NOT make that role the story's role: only an explicitly supported role relationship is used (the role is flagged as missing; the feature's role is
    # offered to the Product Owner as a hint only).
    t = _clean(first)
    if _USER_FACING.search(t) and not _RESTRICTION.search(t) and re.search(r"(?i)\b(?:shall|must|should|will|can|may)\b", t):
        return "user", "assumed: a behaviour for the people who use the application; the document names no narrower role (unconfirmed)"
    return "", ""


def document_benefit(disc):
    """A benefit the sources state at document level (an objective or outcome), as {text, ref}, else None. Never made up."""
    bc = disc.get("businessContext") or {}
    for key in ("outcomes", "problem"):
        for it in bc.get(key) or []:
            if isinstance(it, dict) and it.get("text"):
                return {"text": it["text"], "ref": it.get("ref")}
    return None
