"""Requirements Discovery: the understanding layer (document purpose, feature catalogue details, derived assumptions).

Pure functions over the classified inventory and the canonical model that `features.build` returns. Nothing is invented and nothing is specific to one document: every text shown is the
source's own wording with its reference, and anything that is not stated is left empty or listed under `missing`. What is only DERIVED (computed from stated facts by a named rule, for
example "this document is written for one role") carries `basis: "derived"`, is listed under `derivedAssumptions`, and raises a confirmation question: it is never presented as fact.

Every key added here is additive: an older reader that knows only `inventory` and `clarification` still works. `build` never raises: a failure is recorded as a limitation and the
output simply lacks the new keys.

  build(model, inventory, questions) -> {documentPurpose, derivedAssumptions}
      and, in place: adds `sequence`, `basis`, `location`, `steps`, `trigger`, `inputs`, `expectedOutcome`, `relatedRules`, `specifiedness` to every feature, adds the features the
      document's own structure holds (a numbered step or a section with content) and the confirmation question of each derived assumption to `questions`.
"""
import re

from .features import GENERAL, NOT_SPECIFIED, PURPOSE_CUE, REQUIREMENTS, document_title, states_purpose_of, _is_ui, _ref_of, _section, _title, _top_section

# Sections that hold reference material, not a feature of the product.
_NOT_FEATURE = re.compile(r"(?i)^(?:(?:key |general |business )?rules?(?: for .*)?|business rules.*|status flow.*|tab reference.*|.*tab reference|comments?|appendix.*|glossary|document control|"
                          r"revision.*|change log|references?|table of contents|sign-?off|approvals?|overview|summary|executive summary|introduction|vision|purpose.*|overview.*|about.*|scope.*|background.*|(?:worked )?examples?|key terms|terms and definitions|definitions)$")
_WHERE = re.compile(r"(?i)^where\s*:\s*(.+)$")
_OUTCOME = re.compile(r"(?i)^outcome\s*:\s*(.+)$")
_TRIGGER_CUE = re.compile(r"(?i)^(?:when|once|after|upon|whenever|if)\s+.{5,}")
_FIELD = re.compile(r"^(?P<label>[A-Z][A-Za-z0-9 &/'()+.-]{1,40}?)\s+[—–-]\s+(?P<desc>[A-Za-z].{2,})$")
_RULE_ID = re.compile(r"[A-Z]{1,8}-\d+")
_ROLE_TITLE = re.compile(r"(?i)^(?P<role>[A-Za-z][A-Za-z /&+-]{2,40}?)\s+(?:workflow|guide|process|procedure|playbook|handbook|manual|runbook)(?:\s|$|[—–:-])")
_AS_A = re.compile(r"(?i)^as an?\s+(?P<role>[A-Za-z][A-Za-z /&+-]{1,40}?)\s*[,:]")
_SECOND_PERSON = re.compile(r"(?i)(?:^|[^a-z])(?:you|your|yours)(?:[^a-z]|$)")
_ID_LIKE = re.compile(r"^[A-Z0-9 ./_-]{2,}$")
_CLAUSE_WORD = re.compile(r"(?i)(?:^|[^a-z])(?:is|are|was|were|can|must|should|will|may|you|your|if|when|then|not)(?:[^a-z]|$)")      # a label is a noun phrase, never a clause
_ROLE_STOP = {"and", "the", "for", "role", "of", "or"}


def _entries(inventory):
    return [e for e in inventory if not _is_ui(e) and isinstance(e.get("originalText"), str)]


def _key(e):
    ref = e.get("ref") or {}
    return (ref.get("line") if isinstance(ref.get("line"), int) else 10 ** 9, ref.get("row") if isinstance(ref.get("row"), int) else 10 ** 9)


def _q(text, limit=400):
    t = " ".join(str(text).split())
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + " ..."


def _item(e, basis="explicit"):
    return {"text": _q(e["originalText"]), "basis": basis, "ref": _ref_of(e)}


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Derived assumption: a document written for one role
# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def role_scopes(inventory):
    """[{source, title, role, basis, evidence}] for each document that is written for ONE role. Derived from three stated facts together: the document title names a role ("Peer Reviewer
    Workflow"), its overview speaks as that role ("As a Peer Reviewer, ...") or its steps address "you", and the title's role words appear in the overview. It is an assumption, never a fact."""
    by_source = {}
    for e in _entries(inventory):
        by_source.setdefault(e["source"], []).append(e)
    out = []
    for source, es in by_source.items():
        title = document_title(es, source)
        overview = [e for e in es if re.fullmatch(r"(?i)(?:\d+[.)]?\s*)?(?:overview|introduction|summary|about(?: this document)?)", _section(e).strip())]
        m = _ROLE_TITLE.match(title or "")
        if m:
            role = " ".join(m.group("role").split()).strip(" /&+-")
        else:
            # Whatever word follows the role in the title ("Approver Review", "Cashier Checklist", "Nurse Responsibilities"): the title names a role when the overview speaks
            # as that role ("As an Approver, ...") and every word of that role occurs in the title. Two stated facts, never a fixed list of title words.
            title_words = set(re.findall(r"[a-z]{3,}", (title or "").lower()))
            role = next((" ".join(a.group("role").split()).strip(" /&+-") for a in (_AS_A.match(e["originalText"].strip()) for e in overview)
                         if a and (rw := set(re.findall(r"[a-z]{3,}", a.group("role").lower()))) and rw <= title_words), "")
            if not role:
                continue
        words = {w for w in re.findall(r"[a-z]{3,}", role.lower())}
        if not words:
            continue
        spoken = next((e for e in overview if _AS_A.match(e["originalText"].strip()) and words & set(re.findall(r"[a-z]{3,}", e["originalText"].lower()[:200]))), None)
        steps = [e for e in es if e.get("category") != "Background / Context"]
        second = sum(1 for e in steps if _SECOND_PERSON.search(e["originalText"]))
        if not spoken and not (steps and second / len(steps) >= 0.2):
            continue
        ev = [{"what": "document title", "text": title}]
        if spoken:
            ev.append({"what": "overview", "text": _q(spoken["originalText"], 200), "ref": _ref_of(spoken)})
        if steps:
            ev.append({"what": "second-person steps", "text": f"{second} of {len(steps)} statements address 'you'"})
        out.append({"source": source, "title": title, "role": role, "basis": "derived", "rule": "a document whose title names a role and whose overview or steps speak as that role is written for that role",
                    "evidence": ev})
    return out


def _scope_question(scopes, n):
    names = ", ".join(f'"{s["title"]}"' for s in scopes)
    role_list = ", ".join(f'{s["role"]}' for s in scopes)
    one = len(scopes) == 1
    return {"id": f"CQ-{n:02d}", "kind": "client-clarification", "questionType": "scope-confirmation", "gapKind": "role-scope-assumption", "originSkill": "requirements-discovery", "blocking": False,
            "question": (f'Does {names} describe only what the {role_list} can do?' if one else f"Does each of these documents describe only what its own role can do? {names} ({role_list}).")
                        + " Yes: the abilities of other roles are treated as unknown, not assumed. No: the steps apply to every role.",
            "whatIsKnown": [f'{s["title"]} is written for the {s["role"]} ({"; ".join(e.get("what", "") + ": " + str(e.get("text", ""))[:80] for e in s["evidence"][:2])})' for s in scopes],
            "decisionNeeded": "Answer Yes or No. Until you do, the analysis assumes Yes and marks every role and permission it derives from this as unconfirmed.",
            "priority": "Low",
            "source": ", ".join(sorted({s["source"] for s in scopes})), "askWho": "Product Owner / business analyst", "status": "open",
            "about": {"id": scopes[0]["title"], "source": scopes[0]["source"], "ref": {}}, "decisionId": "role-scope", "relatedIds": ["role-scope"],
            "whyNeeded": "The documents do not say who may perform each step. Reading a role-named document as that role's own steps is only an assumption derived from its title and wording; the role and permission analysis stays marked as derived until this is confirmed.",
            "options": ["Yes, read each document as that role's own steps", "No, other roles can also do these steps", "Partly (explain which)"], "freeText": True, "answer": None}


def _assumed_role_question(assumed, n):
    """ONE grouped, non-blocking question for the roles that are only used as the doer of an action (never per role, never per sentence). It uses the same question model as every other question."""
    for i, a in enumerate(assumed, 1):
        a["id"] = f"AA-{i:02d}"                             # the id the question, the feature and the requirement all point at
    names = [a["name"] for a in assumed]
    shown = ", ".join(f'"{x}"' for x in names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
    srcs = sorted({x["ref"].get("source", "") for a in assumed for x in a["evidence"] if x.get("ref") and x["ref"].get("source")})
    first = assumed[0]["evidence"][0]["ref"] if assumed[0].get("evidence") else {}
    return {"id": f"CQ-{n:02d}", "kind": "client-clarification", "questionType": "missing-decision", "gapKind": "role-assumption", "originSkill": "requirements-discovery", "blocking": False,
            "question": (f"Is {shown} a role of the system? " if len(names) == 1 else f"Which of {shown} are roles of the system? ")
                        + ("The sources show it doing something a person does, but no source states it as a role. " if len(names) == 1 else "The sources show them doing something a person does, but no source states any of them as a role. ") + "Answer for each: a role (name it as the sources should), not a role (say what it is), or the same as an existing role (say which).",
            "whatIsKnown": [f'"{a["name"]}" ' + "; ".join(f'{x["text"][:110]} ({x["ref"].get("id", "")})' for x in a["evidence"][:2]) for a in assumed[:8]],
            "whatIsUnknown": ["whether each name is a role of the system, a different name for an existing role, or something else"],
            "decisionNeeded": "For each listed name decide: a role of the system, not a role, or the same as an existing role. Until you do, it stays an unconfirmed suggestion and no permission is derived for it.",
            "priority": "Low", "source": ", ".join(srcs) or "the supplied sources", "askWho": "Product Owner / business analyst", "status": "open",
            "about": {"id": first.get("id", names[0]), "source": first.get("source", ""), "ref": {}}, "decisionId": assumed[0]["id"],
            "relatedIds": [a["id"] for a in assumed] + [x["ref"]["id"] for a in assumed for x in a["evidence"] if (x.get("ref") or {}).get("id")][:6],
            "evidence": [x["ref"] for a in assumed for x in a["evidence"][:1]][:6], "evidenceLocations": [x["ref"] for a in assumed for x in a["evidence"][:1]][:6],
            "whyNeeded": "A noun is not a role just because it is the doer of an action: it can also be a screen element, a status or a system. Treating it as a role would add it to the permissions and stories without a source stating it.",
            "options": ["Yes, it is a role (name it)", "No, it is not a role (say what it is)", "It is the same as an existing role (say which)"], "freeText": True, "answer": None}


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Document purpose and business context
# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
_ROLE_DESC = re.compile(r"(?i)^(?:as an?\s+[A-Za-z][A-Za-z /&+-]{1,40}?\s*[,:]|you are (?:the|a|an|responsible)|your (?:role|job|responsibilit)|(?:the )?[A-Za-z /&+-]{2,40}?\s+(?:is|are) responsible for)")


def is_role_description(text):
    """A sentence that describes what a ROLE does ("As a X, your role is ...", "You are responsible for ...") says nothing about what the application is for: it is a role responsibility."""
    t = " ".join(str(text or "").split())
    return bool(_ROLE_DESC.match(t)) or (bool(_SECOND_PERSON.search(t)) and bool(re.search(r"(?i)your role|you handle|you are responsible", t)))


def document_purpose(model, inventory, scopes):
    bc = model.get("businessContext") or {}
    es = _entries(inventory)
    all_summary = [{**x, "basis": "explicit"} for x in (bc.get("summary") or [])]
    what = [x for x in all_summary if not is_role_description(x.get("text"))]
    role_desc = [x for x in all_summary if is_role_description(x.get("text"))]
    problem = [{**x, "basis": "explicit"} for x in (bc.get("problem") or [])]
    outcomes = [{**x, "basis": "explicit"} for x in (bc.get("outcomes") or [])]
    why = [_item(e) for e in es if PURPOSE_CUE.search(e["originalText"]) and re.fullmatch(r"(?i)(?:\d+[.)]?\s*)?(?:overview|introduction|summary|purpose.*|about.*|vision|background.*)", _section(e).strip() or "-")]
    users = [{"role": x["text"].split(":", 1)[0].strip(), "basis": "explicit", "ref": x["ref"]} for x in (bc.get("actors") or [])]
    spoken = [x["ref"] for s_ in scopes for x in s_.get("evidence", []) if x.get("what") == "overview" and x.get("ref")]       # the overview line of a role-named document: document-level, so it is derived below
    for e in es:                                        # "As a developer, your role ..." names the user in the overview itself
        if re.fullmatch(r"(?i)(?:\d+[.)]?\s*)?(?:overview|introduction|summary|about(?: this document)?)", _section(e).strip() or "-"):
            m = _AS_A.match(e["originalText"].strip())
            if m and _ref_of(e) not in spoken:
                users.append({"role": " ".join(m.group("role").split()), "basis": "explicit", "ref": _ref_of(e)})
    def _words(r):
        return {w for w in re.findall(r"[a-z]{2,}", str(r).lower()) if w not in _ROLE_STOP}
    known = [_words(u["role"]) for u in users]
    for s in scopes:                                    # a role-named document: derived, until confirmed (one role in two spellings is one role)
        if not any(_words(s["role"]) <= k or k <= _words(s["role"]) for k in known if k):
            users.append({"role": s["role"], "basis": "derived", "ref": {"id": s["title"], "source": s["source"], "where": "document title"}, "status": "unconfirmed"})
    scope = bc.get("scope") or {}
    deps = [_item(e) for e in es if e.get("category") == "Dependency"][:40]
    docs = []
    seen = set()
    for e in es:
        if e["source"] in seen:
            continue
        seen.add(e["source"])
        sc = next((s for s in scopes if s["source"] == e["source"]), None)
        docs.append({"source": e["source"], "title": document_title([x for x in es if x["source"] == e["source"]], e["source"]), "writtenForRole": ({"role": sc["role"], "basis": "derived", "status": "unconfirmed"} if sc else None),
                     "purpose": [x for x in what if (x.get("ref") or {}).get("source") == e["source"]]})
    parts = (("what is being built", what), ("why it is being built", why), ("business problem", problem), ("intended users", users), ("expected business outcome", outcomes),
             ("scope", (scope.get("inScope") or []) + (scope.get("outOfScope") or [])), ("dependencies", deps))
    return {"roleDescriptions": role_desc, "documents": docs, "whatIsBuilt": what, "whyBuilt": why, "problem": problem, "intendedUsers": users, "expectedOutcome": outcomes,
            "inScope": scope.get("inScope") or [], "outOfScope": scope.get("outOfScope") or [], "dependencies": deps, "missing": [label for label, part in parts if not part],
            "note": "Quoted from the sources with their references. A part the sources do not state is listed under `missing`, never filled in."}


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
# Feature catalogue: the document's own structure, and the detail of every feature
# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _sections(inventory):
    by = {}
    for e in _entries(inventory):
        sec = _section(e)
        if sec:
            by.setdefault((e["source"], sec), []).append(e)
    for k in by:
        by[k].sort(key=_key)
    return by


def _is_rule_section(es):
    """A section made only of identified rule rows (a rule table) is reference material, not a feature."""
    return bool(es) and all(e.get("rowKind") or (e.get("bizId") and e.get("category") in REQUIREMENTS and not (e.get("ref") or {}).get("line")) for e in es)


def _feature_sections(f, inventory):
    secs = set()
    for e in inventory:
        if e.get("featureId") == f["id"] and not _is_ui(e) and _section(e):
            secs.add((e["source"], _section(e)))
    return secs


def _details(entries, rule_ids):
    where = next((_WHERE.match(e["originalText"].strip()).group(1).strip() for e in entries if _WHERE.match(e["originalText"].strip())), None)
    outcomes = [_item(e) | {"text": _q(_OUTCOME.match(e["originalText"].strip()).group(1))} for e in entries if _OUTCOME.match(e["originalText"].strip())]
    trigger = next((_item(e) for e in entries if _TRIGGER_CUE.match(e["originalText"].strip())), None)
    steps = [_item(e) for e in entries if not _WHERE.match(e["originalText"].strip()) and not _OUTCOME.match(e["originalText"].strip()) and e.get("category") != "Background / Context"][:60]
    inputs = []
    for e in entries:
        m = _FIELD.match(e["originalText"].strip())
        if m and len(m.group("label").split()) <= 5 and not _ID_LIKE.match(m.group("label")) and e.get("category") != "Business Rule" and not _CLAUSE_WORD.search(m.group("label")):
            inputs.append({"label": m.group("label").strip(), "description": _q(m.group("desc"), 200), "basis": "explicit", "ref": _ref_of(e)})
    cited = {i for e in entries for i in _RULE_ID.findall(e["originalText"]) if i in rule_ids}
    return {"location": where or NOT_SPECIFIED, "steps": steps, "trigger": trigger or NOT_SPECIFIED, "firstStep": steps[0] if steps else None,
            "inputs": inputs, "expectedOutcome": outcomes or NOT_SPECIFIED, "relatedRules": sorted(cited)}


def _specifiedness(f):
    score = sum([f.get("location") != NOT_SPECIFIED, f.get("trigger") != NOT_SPECIFIED or bool(f.get("firstStep")), bool(f.get("inputs")), f.get("expectedOutcome") != NOT_SPECIFIED,
                 bool(f.get("relatedRules")), bool(f.get("requirementIds"))])
    return "Specified" if score >= 5 else ("Partially specified" if score >= 2 else "Mentioned only")


def _parent(entries):
    """(source, parent section) of a sub-section (a heading below a numbered step), or None: the path is 'document > step > sub-section'."""
    path = str((entries[0].get("ref") or {}).get("path") or "")
    parts = [p.strip() for p in path.split(" > ") if p.strip()]
    return (entries[0]["source"], parts[-2]) if len(parts) >= 3 else None


def _names_feature(section, name):
    """True when a section heading names the feature: most of the feature name's own words are in the heading's title."""
    words = lambda t: {w for w in re.findall(r"[a-z]{3,}", str(t).lower()) if w not in ("the", "and", "for", "with", "module", "feature", "section")}
    fw, sw = words(name), words(_title(section))
    return bool(fw) and len(fw & sw) >= max(1, (len(fw) + 1) // 2)


def _only_context(es):
    """A section that holds only background, scope lists, definitions and illustrations (no requirement, rule, proposal or decision) describes, it builds nothing: not a feature (issue 10)."""
    return bool(es) and all(e.get("category") in ("Background / Context", "Documentation / Process Guidance", "Scope / Exclusion") or e.get("rowKind") in ("example", "definition") for e in es)


def _only_table_rows(es):
    return bool(es) and all((e.get("ref") or {}).get("row") is not None and (e.get("ref") or {}).get("line") is None for e in es)


def feature_catalogue(model, inventory):
    """Adds the features the document's structure holds and the detail of every feature. Returns the number of features added."""
    features = model.get("features") or []
    secs = _sections(inventory)
    rule_ids = {e.get("bizId") for e in _entries(inventory) if e.get("category") in REQUIREMENTS and e.get("bizId")}
    owned = {}
    for f in features:
        f["_sections"] = set() if f["id"] == GENERAL else _feature_sections(f, inventory)          # the catch-all feature owns entries, never whole sections
        for k in f["_sections"]:
            owned[k] = f
    by_name = {" ".join(f["name"].lower().split()): f for f in features if f["id"] != GENERAL}
    nums = [int(f["id"][2:]) for f in features if re.fullmatch(r"F-\d+", f["id"])]
    nxt = max(nums, default=0) + 1
    added = 0
    ordered = sorted(secs.items(), key=lambda kv: (kv[0][0], _key(kv[1][0])))
    for (source, sec), es in ordered:                         # a sub-section of a step that is already a feature is part of that feature
        par = _parent(es)
        if par and par in secs and par != (source, sec) and par in owned:
            owned[par]["_sections"].add((source, sec))
            owned[(source, sec)] = owned[par]
    for (source, sec), es in ordered:
        if (source, sec) in owned or _NOT_FEATURE.match(_title(sec).strip()) or _NOT_FEATURE.match(sec.strip()) or _is_rule_section(es) or _only_table_rows(es) or _only_context(es):
            continue
        par = _parent(es)
        if par and par in secs:                               # a sub-section waits for its parent step
            continue
        if len(es) < 2 and not re.match(r"(?i)^(?:step|stage|phase|part|section)\s+\d+", sec):
            continue
        name = _title(sec)
        twin = by_name.get(" ".join(name.lower().split()))
        if twin is not None:                                  # the same step in another document: one feature, both sources
            twin["_sections"].add((source, sec))
            owned[(source, sec)] = twin
            continue
        fid = f"F-{nxt:02d}"
        nxt += 1
        added += 1
        nf = {"id": fid, "name": name, "kind": "feature", "purpose": None, "actors": [], "requirementIds": [], "otherItemIds": [], "sources": [source], "questionIds": [],
              "relatedFeatureIds": [], "basis": "document structure", "_sections": {(source, sec)}}
        features.append(nf)
        by_name[" ".join(name.lower().split())] = nf
        owned[(source, sec)] = nf
    for (source, sec), es in ordered:                         # sub-sections whose parent became a feature above
        if (source, sec) in owned:
            continue
        par = _parent(es)
        if par and par in owned:
            owned[par]["_sections"].add((source, sec))
            owned[(source, sec)] = owned[par]
    for f in features:
        es_all = [e for s2 in f["_sections"] for e in secs.get(s2, [])]
        if f.get("basis") == "document structure":
            f["requirementIds"] = [e.get("bizId") or e["id"] for e in es_all if e.get("category") in REQUIREMENTS]
            f["otherItemIds"] = [e.get("bizId") or e["id"] for e in es_all if e.get("category") not in REQUIREMENTS]
        f["sources"] = sorted({e["source"] for e in es_all} | set(f.get("sources") or []))
    first = {}
    for f in features:
        if f["id"] == GENERAL:
            continue
        keys = [(e["source"], _key(e)[0]) for s2 in f["_sections"] for e in secs.get(s2, [])[:1]]
        first[f["id"]] = min(keys) if keys else ("~", 10 ** 9)
    for n, fid in enumerate(sorted(first, key=lambda x: first[x]), 1):
        next(f for f in features if f["id"] == fid)["sequence"] = n
    model["_sectionFeature"] = {k: f["id"] for f in features if f["id"] != GENERAL for k in f["_sections"]}          # private: lets the role analysis place a step in its feature
    for f in features:
        f.setdefault("basis", "requirement grouping")
        f_secs = f.pop("_sections", set())
        entries = sorted([e for s2 in f_secs for e in secs.get(s2, [])], key=lambda e: (e["source"], _key(e)))
        if f["id"] == GENERAL:
            entries = sorted([e for e in _entries(inventory) if e.get("featureId") == GENERAL], key=lambda e: (e["source"], _key(e)))
        f.update(_details(entries, rule_ids))
        if f["purpose"] is None:
            # Only a section NAMED after the feature states its purpose: a feature also owns the module sections its requirements sit in, and their "Business Objective"
            # belongs to that module, not to this feature (17 Dec 2026: four use-case features showed the Reviews Queue / Workbench objective).
            own_secs = {k for k in f_secs if _names_feature(k[1], f.get("name"))}
            f["purpose"] = next(({"text": _q(e["originalText"]), "ref": _ref_of(e), "basis": "explicit"} for e in entries
                                 if (e["source"], _section(e)) in own_secs and states_purpose_of(e["originalText"], f.get("name")) and e.get("category") != "Business Rule"), None)
        f["specifiedness"] = _specifiedness(f)
        f.setdefault("sequence", None)
    return added


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _guard(model, label, fn, default=None):
    """Runs one layer; a failure is recorded as a limitation and the other layers are unaffected."""
    try:
        return fn()
    except Exception as err:                              # noqa: BLE001  nothing in this layer may make Discovery fail
        lim = model.setdefault("limitations", [])
        msg = f"{label} could not be built ({type(err).__name__}: {err}); the rest of the output is unaffected"
        if isinstance(lim, list):
            lim.append({"area": label, "detail": msg} if lim and isinstance(lim[0], dict) else msg)
        return default


def build(model, inventory, questions):
    """The understanding layer. Never raises: each layer that fails is recorded as a limitation and its keys are simply absent."""
    out = {}
    scopes = _guard(model, "the role-scope assumptions", lambda: role_scopes(inventory), [])
    if scopes:
        def _assume():
            res = [{"id": f"AS-{i:02d}", "kind": "role-scope", "statement": f'"{s["title"]}" is written for the {s["role"]} role: its steps describe what that role does.', "basis": "derived",
                    "rule": s["rule"], "evidence": s["evidence"], "status": "unconfirmed", "source": s["source"]} for i, s in enumerate(scopes, 1)]
            q = _scope_question(scopes, len(questions) + 1)
            from . import qpriority
            qpriority.enrich([q])
            questions.append(q)
            for a in res:
                a["questionId"] = q["id"]
            return res
        out["derivedAssumptions"] = _guard(model, "the derived assumptions", _assume, [])
    else:
        out["derivedAssumptions"] = []
    derived_actors({"requirements": model.get("requirements")}, scopes)
    dp = _guard(model, "the document purpose", lambda: document_purpose(model, inventory, scopes))
    if dp is not None:
        out["documentPurpose"] = dp
    _guard(model, "the feature details", lambda: feature_catalogue(model, inventory))

    def _roles():
        from . import permissions, qpriority
        built = permissions.build(model, inventory, questions, scopes)
        assumed = list(getattr(built["_roles"], "assumed", []))
        scope_qid = next((a.get("questionId") for a in out.get("derivedAssumptions") or [] if a.get("kind") == "role-scope"), None)
        aq = None
        if assumed:
            aq = _assumed_role_question(assumed, len(questions) + 1)
            qpriority.enrich([aq])
            questions.append(aq)
        permissions.apply_to_model(model, built, scope_question_id=scope_qid, assumed_question_id=aq["id"] if aq else None)
        res = {"roleMatrix": built["roleMatrix"]}
        if model.get("actors"):
            res["actors"] = model["actors"]                 # the roles the sources name (the document has no actors table of its own)
        if model.get("assumedActors"):
            res["assumedActors"] = model["assumedActors"]
        return res
    rm = _guard(model, "the role and permission matrix", _roles)
    if rm:
        out.update(rm)

    def _specs():
        from . import featurespec
        return featurespec.build(model, inventory, questions, (rm or {}).get("roleMatrix"))
    fs = _guard(model, "the feature specifications and state model", _specs)
    if fs:
        out.update(fs)
    return out


def derived_actors(result, scopes):
    """For each requirement of a document written for ONE role that names no actor of its own, `derivedActor` carries that role as an assumption (rule, evidence, unconfirmed). `actor` itself is
    left as the source stated it, so nothing downstream reads an unconfirmed role as a fact. Never raises."""
    try:
        by_source = {s["source"]: s for s in scopes}
        for r in result.get("requirements") or []:
            src = next((x.get("source") for x in r.get("sources") or [] if isinstance(x, dict)), None)
            sc = by_source.get(src)
            if sc and str(r.get("actor") or "").startswith("Not specified"):
                r["derivedActor"] = {"role": sc["role"], "basis": "derived", "status": "unconfirmed", "rule": sc["rule"], "source": sc["title"]}
    except Exception:                                    # noqa: BLE001
        pass


def refresh_coverage(result):
    """The coverage rows that depend on what this layer found: Actors (roles are found even when the document has no actors table). Never raises."""
    try:
        actors = result.get("actors") or []
        for row in (result.get("coverage") or {}).get("areas", []):
            if row.get("area") == "Actors" and actors:
                row["found"] = len(actors)
                row["status"] = "Covered" if any(a.get("basis") == "explicit" for a in actors) and all(a.get("basis") == "explicit" for a in actors) else "Partially Covered"
                row["note"] = "roles named in the sources" + ("; some only derived from a document title and unconfirmed" if any(a.get("basis") != "explicit" for a in actors) else "")
    except Exception:                                    # noqa: BLE001
        pass
