"""Multi-dimensional classification of a requirement.

A requirement is described along independent dimensions; none excludes another:
  nature           functional | business-rule | data-requirement | non-functional | constraint | acceptance-criterion | user-story | unknown
  behaviours       any of: ui-interaction, display, workflow, notification, authorization, validation, integration, error-handling, data, reporting, infrastructure
  responsibility   {value: frontend | backend | integration | infrastructure | unknown, basis: stated | inferred | unknown}. Authorization is never filed under backend just because it may be built there.
  verification     how it is tested: functional, security, usability, data-integrity, performance, integration, availability
  certainty        the evidence class (explicit, derived, ...) and whether the actor is only assumed
  rationale        for each choice, the wording or source fact that supports it

Every detector reads the sentence on its own (after examples in brackets are set aside, because an example value is not what the sentence says). Detectors are independent: a sentence that is
both a rule and a workflow step carries both. A failure word counts as error handling only when the sentence also says what the system does about the failure; a failure counted against a
threshold ("after 3 failed attempts") is a rule; a field value that happens to read "Error Handling" is neither.

The legacy single class (`primaryClass`, `secondaryClasses`) is a PROJECTION of these dimensions through a fixed, documented precedence (`LEGACY`), kept for readers that expect one class. The
dimensions are the classification; the projection is only a summary of them. Unknown stays unknown."""
import re

_EXAMPLE = re.compile(r"(?i)\((?:e\.g\.?|for example|such as|i\.e\.?)[^)]*\)|\b(?:e\.g\.?|for example|such as)\b[^.;]*")
_FAILURE = re.compile(r"(?i)\b(?:error|errors|fail|fails|failed|failure|invalid|declin\w+|reject\w*|time-?outs?|timed out|unavailable|denied|refus\w+|not allowed|cannot|unsuccessful)\b")
_RESPONSE = re.compile(r"(?i)\b(?:message|retry|retries|try again|shown|displayed|appears?|asked|notif\w+|logged|recorded|rolled back|rollback|recover\w*|cancel(?:led|s)?|blocked|returns?|redirect\w*|goes back)\b")
_THRESHOLD = re.compile(r"(?i)\b(?:after|more than|exceed\w*|at least|at most|up to|within)\b[^.;]{0,30}\b\d+\b")
_STORE = re.compile(r"(?i)\b(?:records?|stores?|saves?|retains?|persists?|logs?|captures?|keeps?|tagged|labelled|labeled|flagged|stamped|linked)\b")
_DISPLAY = re.compile(r"(?i)\b(?:shows?|displays?|appears?|opens?|visible|greyed|badge|banner|highlight\w*|disappears?)\b")
_PICK = re.compile(r"(?i)\b(?:from|in|using)\s+(?:the|a|an)\s+(?:[\w-]+\s+){0,2}(?:list|dropdown|drop-down|menu|picker|selector)\b")
_RULE_WORDS = re.compile(r"(?i)\b(?:only|never|always|fixed|cannot|must not|at most|at least|no more than|maximum|minimum)\b")
_GATE = re.compile(r"(?i)\b(?:is|are)\s+(?:blocked|disabled|prevented)\b|\bgreyed out\b|\bblocked (?:while|until|if|when)\b|\bmust be (?:verified|approved|reviewed|confirmed|signed off|checked)\b|\bcannot (?:proceed|continue|be (?:approved|submitted|completed))\b")
_STATE_VERB = re.compile(r"(?i)\b(?:is|are|gets?|become|becomes)\s+(?:now\s+)?(?:sealed|locked|closed|finali[sz]ed|archived|frozen|completed|approved|cancelled|canceled)\b|\brespond again\b|\bre-?submit\w*\b|\brework\b|\bre-?open\w*\b|\b(?:is|are) waiting (?:for|to)\b")
_LAYER = {"frontend": re.compile(r"(?i)\b(?:front-?end|client[- ]side|browser)\b"), "backend": re.compile(r"(?i)\b(?:back-?end|server[- ]side|database|batch job|scheduler)\b"),
          "integration": re.compile(r"(?i)\b(?:api|endpoint|webhook|message queue)\b"), "infrastructure": re.compile(r"(?i)\b(?:deploy\w*|hosting|infrastructure|container|cluster)\b")}

# precedence of the legacy single class when several behaviours are present
LEGACY = (("non-functional", "Non-Functional"), ("constraint", "Dependency / Constraint"), ("authorization", "Security"), ("integration", "Integration"), ("error-handling", "Exception Handling"),
          ("data", "Data"), ("workflow", "Workflow"), ("ui-interaction", "UI / Frontend"), ("display", "UI / Frontend"), ("validation", "Business Rule"), ("notification", "Backend"),
          ("reporting", "Reporting and Analytics"), ("infrastructure", "Infrastructure and Deployment"))
_TAGS = {"authorization": "Authorization", "validation": "Validation", "notification": "Notification"}
_VERIFY = {"ui-interaction": "usability", "display": "usability", "authorization": "security", "validation": "data-integrity", "data": "data-integrity", "integration": "integration",
           "error-handling": "functional", "workflow": "functional", "notification": "functional", "reporting": "functional", "infrastructure": "availability"}


def _clean(text):
    from .records import split_label
    label, body = split_label(text)
    return _EXAMPLE.sub(" ", body), label


def dimensions(e, text=None):
    """The classification dimensions of one requirement-like statement (`e` the inventory entry, `text` the atomic statement). Never raises."""
    from . import features as F
    from .records import (_DOES, _FIELD_DEF, _OUTCOME_LINE, _SYSTEM_RESPONSE, _USER_STEP, states_obligation)
    raw = text if text is not None else (e.get("originalText") or "")
    body, label = _clean(raw)
    body = " ".join(body.split())
    why = []
    beh = []

    def add(name, because):
        if name not in beh:
            beh.append(name)
            why.append({"dimension": "behaviour", "value": name, "because": because})
    ui_entry = F._is_ui(e)
    m = _USER_STEP.match(body)
    pick = _PICK.search(body)
    if m or ui_entry or pick:
        add("ui-interaction", f'opens with an action the person takes ("{m.group(0).strip()}")' if m else ("observed in the user interface" if ui_entry else f'the person chooses from a list ("{pick.group(0)}")'))
    m = _DISPLAY.search(body)
    if m:
        add("display", f'the system shows or reveals something ("{m.group(0)}")')
    m = F._STATE_CHANGE.search(body) or _OUTCOME_LINE.match(body) or re.search(r"→|->", body)
    if m:
        add("workflow", "a status or stage changes, or an outcome line gives a transition")
    elif re.search(r"(?i)\b(?:unlocks?|goes (?:back )?to|returns? to|is sent to|moves? to|resubmit\w*)\b", body) or _STATE_VERB.search(body):
        add("workflow", "the item moves between steps or owners, is sealed or closed, or goes back for rework")
    m = F._TAG_NOTIFY.search(body)
    if m:
        add("notification", f'someone is told ("{m.group(0)}")')
    m = F._TAG_AUTH.search(body)
    if m:
        add("authorization", f'says who may or may not do something ("{m.group(0).strip()}")')
    m = F._TAG_VALID.search(body) or _GATE.search(body)
    if m:
        add("validation", f'states a condition that must hold or blocks an action until it does ("{m.group(0).strip()}")')
    for name, rx in F._CLASS_RULES:
        if name == F.INTEGRATION and rx.search(body):
            add("integration", "names an interface, protocol or message exchange with another system")
        elif name == F.REPORTING and rx.search(body):
            add("reporting", "a report, export or metric")
        elif name == F.INFRA and rx.search(body):
            add("infrastructure", "deployment, hosting or monitoring")
    if _FAILURE.search(body) and _RESPONSE.search(body) and not (_THRESHOLD.search(body) and not re.search(r"(?i)\b(?:message|try again|retry|error)\b", body)):
        add("error-handling", "a failure is named together with what the system does about it")
    if _FIELD_DEF.match(body) or re.search(r"(?i)\bselect from \d+\b|\b(?:mandatory|optional)\b.*\b(?:field|characters?)\b", body) or (_STORE.search(body) and re.search(r"(?i)\b(?:record|data|history|timestamp|reference|stage|finding|entry|log)\b", body)):
        add("data", "defines a field, its allowed values or what is stored")
    perf = bool(F._PERFORMANCE.search(body)) or bool(re.search(r"(?i)\b(?:encrypt\w*|confidential\w*|credential\w*)\b", body))
    # nature
    cat = e.get("category")
    if cat == "Non-Functional Requirement" or perf:
        nature, nwhy = "non-functional", "a measured quality or a protection of data" if perf else "the source files it as non-functional"
    elif cat == "Dependency":
        nature, nwhy = "constraint", "the source files it as a dependency or constraint"
    elif cat == "Acceptance Criterion":
        nature, nwhy = "acceptance-criterion", "the source files it as an acceptance criterion"
    elif cat == "User Story":
        nature, nwhy = "user-story", "the source files it as a user story"
    elif cat == "Business Rule" or "validation" in beh or "authorization" in beh or F._CALCULATION.search(body) or (F._NUMBER_LIMIT.search(body) and (_DOES.search(body) or _STATE_VERB.search(body) or states_obligation(body))) \
            or (_RULE_WORDS.search(body) and (_DOES.search(body) or states_obligation(body))):
        nature, nwhy = "business-rule", "a rule, limit, calculation or permission"
    elif "data" in beh:
        nature, nwhy = "data-requirement", "defines data"
    elif beh or _SYSTEM_RESPONSE.search(body) or states_obligation(body) or _DOES.search(body):
        nature, nwhy = "functional", "describes behaviour to build"
        from .featurespec import _VAGUE
        if not beh and _VAGUE.search(body) and not _DOES.search(body):
            nature, nwhy = "non-functional", "a quality (ease, speed, reliability) described with no behaviour and no figure"
    else:
        nature, nwhy = "unknown", "the wording does not say"
    why.insert(0, {"dimension": "nature", "value": nature, "because": nwhy})
    # responsibility: stated only when the sentence names a layer; inferred only for what is plainly user-facing
    resp = {"value": "unknown", "basis": "unknown"}
    for layer, rx in _LAYER.items():
        if rx.search(body):
            resp = {"value": layer, "basis": "stated"}
            break
    if resp["basis"] == "unknown":
        if "ui-interaction" in beh or "display" in beh:
            resp = {"value": "frontend", "basis": "inferred"}
        elif "integration" in beh:
            resp = {"value": "integration", "basis": "inferred"}
    why.append({"dimension": "responsibility", "value": resp["value"], "because": "the sentence names the layer" if resp["basis"] == "stated" else ("inferred from user-facing wording" if resp["basis"] == "inferred" else "not stated, not inferred")})
    verification = []
    for b in beh:
        v = _VERIFY.get(b)
        if v and v not in verification:
            verification.append(v)
    if perf and "performance" not in verification:
        verification.append("performance" if F._PERFORMANCE.search(body) else "security")
    if not verification and nature != "unknown":
        verification.append("functional")
    return {"nature": nature, "behaviours": beh, "responsibility": resp, "verification": verification, "rationale": why, "_perf": perf}


def legacy(dim, e=None):
    """(primary class, secondary classes) projected from the dimensions. Unclassified when the dimensions say nothing."""
    from . import features as F
    present = []
    pool = list(dim["behaviours"])
    if dim["nature"] == "non-functional":
        pool.insert(0, "non-functional")
    if dim["nature"] == "constraint":
        pool.insert(0, "constraint")
    for key, cls in LEGACY:
        if key in pool and cls not in present:
            present.append(cls)
    if dim["behaviours"][:1] == ["ui-interaction"] and "authorization" not in pool and "UI / Frontend" in present:
        present.remove("UI / Frontend")
        present.insert(0, "UI / Frontend")                              # a sentence that OPENS with an action the person takes is first of all that step
    if not present:
        if dim["nature"] == "business-rule":
            present = [F.RULE]
        elif dim["nature"] == "data-requirement":
            present = [F.DATA]
        elif dim["nature"] == "functional":
            present = [F.BACKEND]
        else:
            return F.UNCLASSIFIED, []
    if dim["nature"] == "business-rule" and F.RULE not in present:
        present.append(F.RULE)
    tags = [t for k, t in _TAGS.items() if k in dim["behaviours"]]
    primary = present[0]
    secondary = [c for c in present[1:]] + [t for t in tags if t not in present]
    return primary, secondary


def coverage_from_model(result):
    """The coverage areas count what the requirement model holds per area (by classification and behaviour), so the table can never say "Not Specified" for an area the requirements fill.
    A row the engine already counted is raised to the larger figure, never lowered."""
    try:
        reqs = [r for r in result.get("requirements") or [] if isinstance(r, dict)]
        beh = lambda r: set((r.get("classification") or {}).get("behaviours") or [])
        counts = {"Workflows": sum(1 for r in reqs if r.get("primaryClass") == "Workflow" or "workflow" in beh(r)), "Security": sum(1 for r in reqs if r.get("primaryClass") == "Security" or "authorization" in beh(r)),
                  "Data requirements": sum(1 for r in reqs if r.get("primaryClass") == "Data" or "data" in beh(r)), "Exception handling": sum(1 for r in reqs if "error-handling" in beh(r)),
                  "Integrations": sum(1 for r in reqs if "integration" in beh(r)), "Notifications": sum(1 for r in reqs if "notification" in beh(r))}
        areas = (result.get("coverage") or {}).get("areas")
        if not isinstance(areas, list):
            return
        by = {a.get("area"): a for a in areas if isinstance(a, dict)}
        for name, n in counts.items():
            row = by.get(name)
            if row is None:
                row = {"area": name, "found": 0, "withOpenBlockingQuestions": 0, "status": "Not Specified"}
                areas.append(row)
            if n > (row.get("found") or 0):
                row["found"] = n
                row["status"] = "Covered" if row.get("status") in ("Not Specified", "Unable to Assess") else row.get("status")
                row["note"] = "counted from the requirement model (classification and behaviour)"
    except Exception:                                    # noqa: BLE001
        pass


def build(result):
    """Attach `classification` (the dimensions and their rationale) and `certainty` to every requirement. The legacy classes were already set by `features`; they are projections of the same
    dimensions. Never raises."""
    try:
        by_entry = {e.get("id"): e for e in result.get("inventory") or []}
        for r in result.get("requirements") or []:
            e = by_entry.get(r.get("entryId")) or {}
            dim = dimensions(e, r.get("originalText") if r.get("parentId") is None else r.get("statement"))
            dim.pop("_perf", None)
            dim["certainty"] = {"evidence": str(r.get("evidenceClass") or "").lower() or "unknown", "actorAssumed": bool(r.get("derivedActor") or r.get("assumedActor"))}
            r["classification"] = dim
        coverage_from_model(result)
    except Exception as ex:                                    # noqa: BLE001
        result.setdefault("limitations", []).append(f"The classification dimensions could not be added ({type(ex).__name__}).")
