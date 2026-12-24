"""Requirements Discovery: the in-depth specification of every feature, the state model, feature dependencies and implementation readiness.

Pure functions over the classified inventory and the model that `features.build`, `understanding.feature_catalogue` and `permissions.build` produced. Nothing is invented: every item is the
source's own sentence with its reference, and an area the sources say nothing about is `Not specified` (never filled, and never `Not applicable` without a stated reason).

  featureSpecs[]  one per feature, the 13 areas: UI / Frontend, User actions, Workflow, Roles, Business rules, Data, APIs, Backend, Integrations, Exceptions, Security, Notifications, NFR.
                  Each area: items[{text, ref, basis}], status (Specified | Not specified), gaps[].
  stateModel      the statuses and transitions the sources state ("A -> B", "Status moves to B"), with how each is triggered, and the states with no way in or out.
  dependencies    which feature must exist before another (a state one feature creates and another starts from, or an explicit citation), a build order, and any cycle.
  impacts         where one feature changes something another reads (a status, a rule, a notification).
  readiness       per feature: Ready | Needs decisions | Blocked, with the questions that block it.
  requirements[].quality  vague / compound / not testable, with the reason (additive field).

Questions raised here are few on purpose (a state-changing feature with no stated refusal or failure behaviour; fields with no stated mandatory/format/limit): at most one of each kind per
feature and MAX_QUESTIONS per run.
"""
import re

from .features import GENERAL, NOT_SPECIFIED, REQUIREMENTS, _is_ui, _ref_of, _section

MAX_QUESTIONS = 8
MAX_ITEMS = 12
AREAS = ("UI / Frontend", "User actions", "Workflow", "Roles", "Business rules", "Data", "APIs", "Backend", "Integrations", "Exceptions", "Security", "Notifications", "NFR")

_UI = re.compile(r"(?i)(?:^|[^a-z])(?:click|button|tab|screen|page|field|dropdown|drop-down|modal|toolbar|bell|menu|form|table|filter|checkbox|sidebar|icon|badge|alert bar|column|label|text area|list)(?:s|es)?(?:[^a-z]|$)")
_API = re.compile(r"(?i)(?:^|[^a-z])(?:api|endpoint|rest|http|https|request body|response code|json|webhook|payload|status code)(?:s)?(?:[^a-z]|$)")
_BACKEND = re.compile(r"(?i)(?:^|[^a-z])(?:saved?|stored?|recorded?|persist\w*|status (?:moves|changes|becomes|flips)|moves to|sealed|read-only|assign\w*|automatically|unlocks?|tagged)(?:[^a-z]|$)")
_INTEGRATION = re.compile(r"(?i)(?:^|[^a-z])(?:email|e-mail|sms|third-party|external system|integration|sso|ldap|git|slack|teams)(?:[^a-z]|$)")
_EXCEPTION = re.compile(r"(?i)(?:^|[^a-z])(?:cannot|can not|must not|not allowed|blocked|refus\w*|reject\w*|invalid|error|fails?|failed|unavailable|read-only|only)(?:[^a-z]|$)")
_SECURITY = re.compile(r"(?i)(?:^|[^a-z])(?:audit|permission|authori[sz]\w*|authenticat\w*|mandatory reason|access|sealed|read-only|role switcher|logged)(?:[^a-z]|$)")
_NOTIFY = re.compile(r"(?i)(?:^|[^a-z])(?:notif\w*|notified|email|alert|bell)(?:[^a-z]|$)")
_NFR = re.compile(r"(?i)(?:^|[^a-z])(?:within \d+|seconds?|milliseconds?|latency|availability|uptime|scalab\w*|accessib\w*|performance|concurrent|throughput)(?:[^a-z]|$)")
_FIELD_RULE = re.compile(r"(?i)(?:^|[^a-z])(?:mandatory|required|optional|format|length|maximum|minimum|at most|at least|default|characters?|unique)(?:[^a-z]|$)")
_TOK = r"[A-Z][A-Z0-9/&-]+(?![A-Za-z])"                                        # a status word: capitals only, two or more characters, never the start of an ordinary word
_STATUS = _TOK + r"(?:\s+" + _TOK + r"){0,3}"
_BEFORE = r"(?<![A-Za-z0-9/&-])(?<![A-Z0-9/&-]\s)"                   # a status phrase starts at its first word, never on the second word of "IN PROGRESS"
_ARROW = re.compile(_BEFORE + r"(?=(?P<a>" + _STATUS + r")\s*(?:→|->)\s*(?P<b>" + _STATUS + r"))")
_TO = re.compile(r"(?:[Ss]tatus|[Ii]tem)\s+(?:[Mm]oves|[Ff]lips|[Cc]hanges|[Bb]ecomes|[Gg]oes)\s+(?:back\s+)?to\s+(?P<b>" + _STATUS + r")")
_VAGUE = re.compile(r"(?i)(?:^|[^a-z])(?:easy|easily|fast|quick(?:ly)?|appropriate|adequate|user-friendly|intuitive|robust|flexible|efficient|seamless|as needed|etc|and so on|reasonable|sufficient|timely|better)(?:[^a-z]|$)")
_MODAL = re.compile(r"(?i)(?:^|[^a-z])(?:must|shall|should|can|may|will|cannot)(?:[^a-z]|$)")
_TERMINAL = re.compile(r"(?i)^(?:completed|complete|cancelled|canceled|closed|done|rejected|archived|resolved|approved|sealed|not required)$")


def _entries(inventory):
    return [e for e in inventory if not _is_ui(e) and isinstance(e.get("originalText"), str) and e["originalText"].strip()]


def _item(e, basis="explicit"):
    t = " ".join(e["originalText"].split())
    return {"text": t if len(t) <= 300 else t[:300].rsplit(" ", 1)[0] + " ...", "ref": _ref_of(e), "basis": basis}


def _by_feature(model, inventory):
    """{feature id: [entries]}: requirement-like entries by their feature, and every step by the section the feature owns."""
    sect = model.get("_sectionFeature") or {}
    out = {}
    for e in _entries(inventory):
        fid = e.get("featureId") or sect.get((e["source"], _section(e)))
        if fid:
            out.setdefault(fid, []).append(e)
        if (e.get("featureId") and sect.get((e["source"], _section(e))) not in (None, e.get("featureId"))):
            out.setdefault(sect[(e["source"], _section(e))], []).append(e)
    return out


def _area_items(f, es, model, matrix, rules=None):
    items = {a: [] for a in AREAS}
    seen = {a: set() for a in AREAS}

    def add(area, e, basis="explicit"):
        t = " ".join(e["originalText"].split())
        if t in seen[area] or len(items[area]) >= MAX_ITEMS:
            return
        seen[area].add(t)
        items[area].append(_item(e, basis))
    for e in es:
        t = e["originalText"]
        cat = e.get("reqCategory") or ""
        sec = e.get("secondaryCategories") or []
        classes = {cat, *sec}
        if _UI.search(t) or "UI / Frontend" in classes:
            add("UI / Frontend", e)
        if _API.search(t):
            add("APIs", e)
        if _BACKEND.search(t) or "Backend" in classes:
            add("Backend", e)
        if _INTEGRATION.search(t) or "Integration" in classes:
            add("Integrations", e)
        if _EXCEPTION.search(t) or "Exception Handling" in classes:
            add("Exceptions", e)
        if _SECURITY.search(t) or "Security" in classes:
            add("Security", e)
        if _NOTIFY.search(t):
            add("Notifications", e)
        if _NFR.search(t) or "Non-Functional" in classes:
            add("NFR", e)
        if "Data" in classes or (e.get("category") in REQUIREMENTS and _FIELD_RULE.search(t)):
            add("Data", e)
        if "Workflow" in classes or _ARROW.search(t) or _TO.search(t) or re.match(r"(?i)^outcome\s*:", t.strip()):
            add("Workflow", e)
        if e.get("category") == "Business Rule" or "Business Rule" in classes:
            add("Business rules", e)
    has_form = any(_FORM.search(s["text"]) for s in (f.get("steps") or []))
    for fld in f.get("inputs") or []:                    # a form's fields are data; a list of choices (flow types, outcomes) is user interface
        area = "Data" if has_form else "UI / Frontend"
        if len(items[area]) < MAX_ITEMS:
            items[area].insert(0, {"text": f'{fld["label"]} - {fld["description"]}', "ref": fld["ref"], "basis": "explicit"})
    for rid in f.get("relatedRules") or []:
        r = (rules or {}).get(rid) or next((e for e in es if e.get("bizId") == rid), None)
        if r is not None and not any(i["ref"].get("id") == rid for i in items["Business rules"]):
            items["Business rules"].append(_item(r))
    if matrix:
        names = {a["id"]: a["name"] for a in matrix.get("actions", [])}
        roles = {r["id"]: r["name"] for r in matrix.get("roles", [])}
        acts = {}
        for c in matrix.get("cells", []):
            if c.get("featureId") == f["id"] and c["state"] in ("Allowed", "Conditional", "Conflicting"):
                acts.setdefault(c["action"], []).append((roles.get(c["role"], c["role"]), c["state"], c["basis"]))
        for aid, who in acts.items():
            items["User actions"].append({"text": f'{names.get(aid, aid)}: ' + ", ".join(f"{r} ({s.lower()}, {b})" for r, s, b in who), "ref": {"id": aid, "source": "role matrix", "where": ""}, "basis": "derived" if all(b == "derived" for _, _, b in who) else "explicit"})
        for r in f.get("actors") or []:
            items["Roles"].append({"text": r, "ref": {"id": f["id"], "source": "role matrix", "where": ""}, "basis": f.get("actorsBasis", "explicit")})
        for sg in f.get("suggestedActors") or []:                   # a suggestion is shown with its own basis (derived / assumed), never as a confirmed role
            items["Roles"].append({"text": f'{sg["role"]} (suggested, unconfirmed)', "ref": {"id": f["id"], "source": "role matrix", "where": ""}, "basis": sg["basis"]})
    return items


_FORM = re.compile(r"(?i)(?:^|[^a-z])(?:fill in|inline form|form appears|enter |type your|text area|input)(?:[^a-z]|$)")


_GUARD = re.compile(r"(?i)(?:^|[^a-z])(?:cannot|can not|can only|only (?:if|when|after)|blocked|not allowed|mandatory|required|until|unless|must be (?:closed|completed|resolved|provided|valid|unique)|before (?:the|a|an|you)[^.]{0,60}(?:can|may))(?:[^a-z]|$)")


def _guards(items, limit=2):
    """Statements that set a condition an action must meet (a must, only-when, blocked, mandatory) and say nothing about what happens when it is not met. Each is its own failure condition, so each is
    asked about on its own; a feature with none gets no failure question, because changing something is not by itself evidence of a missing refusal behaviour."""
    out, seen = [], set()
    for area in ("Business rules", "Workflow", "Backend", "Security", "Data", "User actions", "UI / Frontend"):
        for i in items.get(area, []):
            t = " ".join(str(i.get("text") or "").split())
            if t and t not in seen and _GUARD.search(t) and not _EXCEPTION.search(t) and len(t.split()) >= 4:
                seen.add(t)
                out.append(i)
    return out[:limit]


_MANDATORY = re.compile(r"(?i)\b(?:mandatory|required|must (?:have|include|contain|provide|enter|specify)|cannot be (?:empty|blank)|compulsory)\b")
_LIMIT = re.compile(r"(?i)\b(?:\d+\s*(?:characters?|digits?|chars?|words?|mb|kb)|maximum|minimum|max\b|min\b|at most|at least|format|pattern|length|allowed values?|one of|range|between \d)")
_FIELD_STOP = {"the", "and", "for", "with", "field", "text", "write", "select", "enter", "choose", "from", "clear", "type", "actionable", "standard", "your"}


def _field_words(label):
    return {w[:6] for w in re.findall(r"[a-z]{4,}", str(label).lower()) if w not in _FIELD_STOP}


def field_knowledge(fields, corpus):
    """What the sources already say about each field, so only the unresolved part is asked. `fields` [{label, description, ref}], `corpus` [(text, ref)] every requirement and rule. Per field:
    `mandatory` the rule that says it is required (or optional), `limits` the statement that gives a format, length or allowed values. A rule that names several fields ("each finding must have a
    category and description") answers for all of them. Nothing is inferred from the field being listed."""
    out = []
    for fld in fields:
        words = _field_words(fld["label"])
        mand = lim = None
        for text, ref in corpus:
            low = str(text).lower()
            if not words or not any(w in re.sub(r"[^a-z ]", " ", low) for w in words):
                continue
            if mand is None and _MANDATORY.search(text):
                mand = {"text": " ".join(str(text).split()), "ref": ref}
            if lim is None and _LIMIT.search(text) and not re.search(r"(?i)\bselect from \d+ ", text):
                lim = {"text": " ".join(str(text).split()), "ref": ref}
        if lim is None and _LIMIT.search(fld.get("description") or "") and not re.search(r"(?i)\bselect from \d+ ", fld.get("description") or ""):
            lim = {"text": fld["description"], "ref": fld.get("ref")}
        listed = None
        for text, ref in corpus + [(fld.get("description") or "", fld.get("ref"))]:
            if not (words and any(w in re.sub(r"[^a-z ]", " ", str(text).lower()) for w in words)):
                continue
            m = re.search(r"(?i)\bselect from (\d+)\b[^(]*\(\s*(?:e\.?g\.?,?|for example,?|such as)\s*([^)]+)\)", str(text))
            if m:
                vals = [v.strip(" .") for v in re.split(r",| and ", m.group(2)) if v.strip(" .")]
                listed = {"total": int(m.group(1)), "given": vals, "ref": ref, "text": " ".join(str(text).split())}
                break
        out.append({"label": fld["label"], "ref": fld.get("ref"), "mandatory": mand, "limits": lim, **({"values": listed} if listed else {})})
    return out


def _gaps(f, items, state_changing, corpus=()):
    gaps = []
    has_form = any(_FORM.search(s["text"]) for s in (f.get("steps") or []))
    if state_changing and not items["Exceptions"]:
        for g in _guards(items):
            gaps.append({"area": "Exceptions", "kind": "no-refusal-or-failure-behaviour", "guard": g, "text": f'The condition "{" ".join(str(g["text"]).split())[:140]}" has no stated outcome when it is not met in "{f["name"]}".'})
    know = field_knowledge(f.get("inputs") or [], corpus) if has_form and items["Data"] else []
    if know and any(k["mandatory"] is None or k["limits"] is None or (k.get("values") and k["values"]["total"] > len(k["values"]["given"])) for k in know):
        gaps.append({"area": "Data", "kind": "no-field-rules", "knowledge": know,
                     "text": f'Part of the field definition of "{f["name"]}" is unresolved: ' + "; ".join(f'{k["label"]}: ' + ", ".join(x for x, miss in (("mandatory or optional", k["mandatory"] is None), ("format, length or allowed values", k["limits"] is None)) if miss) for k in know if k["mandatory"] is None or k["limits"] is None) + "."})
    if state_changing and not items["Security"]:
        gaps.append({"area": "Security", "kind": "no-audit-or-access-statement", "text": f'Nothing states who may perform, or whether anyone is recorded performing, the changes in "{f["name"]}".'})
    return gaps


def _question(n, f, gap, priority):
    q = {"id": f"CQ-{n:02d}", "kind": "client-clarification", "questionType": "missing-decision", "gapKind": gap["kind"], "status": "open", "askWho": "Product Owner / business analyst",
         "featureId": f["id"], "options": [], "freeText": True, "answer": None, "priority": priority, "source": ", ".join(f.get("sources") or []) or "the supplied sources", "decisionId": f["id"], "relatedIds": [f["id"]] + f.get("requirementIds", [])[:5],
         "about": {"id": f["name"], "source": (f.get("sources") or [""])[0], "ref": {}}}
    if gap["kind"] == "no-refusal-or-failure-behaviour":
        g = gap["guard"]
        quote = " ".join(str(g["text"]).split())
        quote = quote if len(quote) <= 160 else quote[:157].rstrip() + "..."
        ref = g.get("ref") or {}
        q["relatedIds"] = [f["id"]] + [x for x in (ref.get("id"),) if x]
        q["evidence"] = [{"text": quote, "ref": ref}]
        q["decisionNeeded"] = "Decide what happens when this condition is not met: the message the user sees, whether the action is blocked or disabled, and whether the attempt is recorded."
        q["question"] = f'In "{f["name"]}", the sources say "{quote}" but not what happens when this is not met. What should the system do (a message, blocking the action, recording the attempt)?'
        q["whyNeeded"] = "A condition is stated without its failure outcome, so the error handling and the negative test for it cannot be written."
        return q
    know = gap.get("knowledge") or []
    known_lines, open_lines, ev, rel = [], [], [], [f["id"]]
    for k in know:
        bits = []
        if k["mandatory"]:
            bits.append("required by the sources")
            ev.append({"text": k["mandatory"]["text"][:160], "ref": k["mandatory"]["ref"]})
            rel += [x for x in ((k["mandatory"]["ref"] or {}).get("id"),) if x]
        if k["limits"]:
            bits.append("limits stated")
            ev.append({"text": k["limits"]["text"][:160], "ref": k["limits"]["ref"]})
            rel += [x for x in ((k["limits"]["ref"] or {}).get("id"),) if x]
        if k["ref"]:
            ev.append({"text": k["label"] + " is named as a field", "ref": k["ref"]})
            rel += [x for x in ((k["ref"] or {}).get("id"),) if x]
        vals = k.get("values")
        if vals:
            bits.append(f'{vals["total"]} allowed values, {len(vals["given"])} listed as examples: {", ".join(vals["given"])}')
            ev.append({"text": vals["text"][:160], "ref": vals["ref"]})
        known_lines.append(f'{k["label"]} ({", ".join(bits) if bits else "named only"})')
        incomplete = bool(vals and vals["total"] > len(vals["given"]))
        missing = [m for m, miss in (("whether it is mandatory", k["mandatory"] is None), (f'the complete list of its {vals["total"]} allowed values (only {len(vals["given"])} are given)' if incomplete else "its format, length or allowed values",
                                                                                      k["limits"] is None or incomplete)) if miss]
        if missing:
            open_lines.append(f'{k["label"]}: ' + " and ".join(missing))
    q["relatedIds"] = list(dict.fromkeys(rel))
    q["evidence"] = ev[:8]
    q["alreadyKnown"] = known_lines
    q["whatIsKnown"] = known_lines
    q["whatIsUnknown"] = open_lines + ["whether any other field exists"]
    q["originSkill"] = "requirements-discovery"
    q["relatedRequirementIds"] = [x for x in dict.fromkeys(rel) if x != f["id"]]
    q["decisionNeeded"] = "For each open item decide: " + "; ".join(open_lines) + ". Also say whether any other field exists."
    q["question"] = (f'In "{f["name"]}" the sources identify {", ".join(k["label"] for k in know)}. Still open: ' + "; ".join(open_lines) + ". Are there any other fields?")
    q["whyNeeded"] = "The fields are named, but part of their definition is not stated, so validation and its tests cannot be completed. What the sources already state is not asked again."
    return q


# --- state model ------------------------------------------------------------------------------------------------------------------------------------------------------------
_STATE_NODE = re.compile(r"^[A-Z][A-Z0-9 _/-]{2,40}$")


def _chain(text):
    """[(from, to, trigger)] read from a status-flow line such as "A \u2192 B \u2192 (cond) \u2192 C" or "C \u2190 (cond) \u2190 action". A node that is a status (all capitals) is a state; a parenthesised
    node or any other wording between two arrows is what triggers the change; a flow that starts from an action rather than a status gives a transition with no stated from-state."""
    t = " ".join(str(text).split())
    if not re.search(r"[\u2192\u2190]|->", t):
        return []
    reverse = "\u2190" in t and "\u2192" not in t
    parts = [p.strip() for p in re.split(r"\s*(?:\u2192|\u2190|->)\s*", t) if p.strip()]
    if reverse:
        parts = parts[::-1]
    out, prev, between = [], None, []
    for p in parts:
        node = re.sub(r"^\(|\)$", "", p).strip()
        state = node.split("/")[0].strip() if "/" in node else node
        if _STATE_NODE.match(state) and not p.startswith("("):
            if prev is not None or between:
                out.append((prev, state, "; ".join(between) or None))
            prev, between = state, []
        else:
            between.append(node.rstrip("\u2713 ").strip())
    return out


_DRAW_CH = "─-╿▲▼►◄"
_SEG = re.compile(r"(?:[^\s" + _DRAW_CH + r"]| (?=[^\s" + _DRAW_CH + r"]))+")


def _diagram_segments(line):
    """[(start, end, text, kind)] of one diagram line: runs of text separated by two spaces or a drawing character. kind is "state" (all capitals), "note" (in brackets) or "text"."""
    out = []
    for m in _SEG.finditer(line):
        text = m.group(0).strip()
        head, sep, tail = text.partition(" (")
        if sep and not _STATE_NODE.match(head):                         # a bracket after ordinary words belongs to those words
            head, sep, tail = text, "", ""
        parts = [(m.start(), m.start() + len(head), head)] + ([(m.start() + len(head) + 1, m.end(), "(" + tail)] if sep else [])
        for s, e, t in parts:
            kind = "state" if _STATE_NODE.match(t) else ("note" if t.startswith("(") else "text")
            out.append((s, e, t, kind))
    return out


def diagram_transitions(text):
    """[(from, to, trigger)] read from a drawn flow (box-drawing lines, arrows, fixed-width text): a status label is a line of capitals; the words beside a vertical connector are what triggers the
    change; a connector that returns to an earlier status (an arrow head, a corner and a return line) is a transition back; a branch marked "any" starts from no particular status. Nothing is guessed:
    a connector that cannot be followed gives no transition."""
    lines = str(text).split(chr(10))
    segs = [_diagram_segments(l) for l in lines]
    known = {t for ss in segs for (_s, _e, t, k) in ss if k == "state"}
    out, states, pending, back, last_down = [], [], [], None, []

    def source_for(col):
        for st in reversed(states):
            if st["start"] <= col < st["end"]:
                return st["name"]
        for st in reversed(states):
            if st["start"] <= col:
                return st["name"]
        return states[-1]["name"] if states else None
    for i, line in enumerate(lines):
        downs = [c for c, ch in enumerate(line) if ch == "▼"]
        if downs:
            last_down = downs
        branch = bool(re.search(r"[├└]─*►", line))
        on_line = []
        for (s, e, t, k) in segs[i]:
            if k == "state":
                arrow_before = "►" in line[max(0, s - 6):s]
                if branch and arrow_before:
                    anyw = next((txt for (_c, txt) in pending if re.search(r"(?i)\bany\b", txt)), None)
                    col = line.find("├") if "├" in line else line.find("└")
                    out.append((None if anyw else source_for(col), t, anyw))
                    pending = [p for p in pending if p[1] != anyw]
                elif arrow_before and (on_line or states):                      # "A ──► B" on one line
                    out.append(((on_line or states)[-1]["name"], t, None))
                else:
                    if "◄" in line[e:]:                                    # a status that a return connector points back to
                        c = line.find("┐", e)
                        back = {"target": t, "col": c if c >= 0 else 10 ** 6, "labels": []}
                    if back and "┘" in line[e:]:                           # the corner where the return connector leaves a status
                        out.append((t, back["target"], " ".join(back["labels"]) or None))
                        back = None
                    if last_down and states:
                        bar = min(last_down, key=lambda c: 0 if s <= c < e else min(abs(c - s), abs(c - e)))
                        labels = [txt for (c, txt) in pending if max([b for b in last_down if b <= c] or [min(last_down)]) == bar]
                        out.append((source_for(bar), t, " ".join(labels) or None))
                        pending = [p for p in pending if p[1] not in labels]
                on_line.append({"name": t, "start": s, "end": e})
        for (s, e, t, k) in segs[i]:
            if k == "text":
                if back and s > back["col"]:
                    back["labels"].append(t)
                else:
                    pending.append((s, t))
            elif k == "note":
                inner = t.strip("() ")
                if "►" in line[max(0, s - 6):s]:
                    target = next((n for n in sorted(known, key=len, reverse=True) if re.search(r"\b" + re.escape(n) + r"\b", inner)), None)
                    if target and on_line:
                        out.append((on_line[-1]["name"], target, inner))
                elif not on_line:                                                 # a note on a status line only describes that status
                    pending.append((s, inner))
        states.extend(on_line)
        if len(last_down) == 1 and on_line:
            last_down = []
    seen, result = set(), []
    for a, b, trig in out:
        if a == b or (a, b) in seen:
            continue
        seen.add((a, b))
        result.append((a, b, trig))
    return result


def state_model(model, inventory):
    sect = model.get("_sectionFeature") or {}
    trans, seen = [], set()
    for d in model.get("_diagrams") or []:                                       # a drawn flow gives its transitions, with the words beside each connector as the trigger
        fid = sect.get((d.get("source"), str((d.get("ref") or {}).get("section", ""))))
        for a, b, trig in diagram_transitions(d.get("text") or ""):
            key = (a, b, fid)
            if key in seen:
                continue
            seen.add(key)
            trans.append({"from": a, "to": b, "trigger": trig, "featureId": fid, "basis": "explicit", "ref": d.get("ref") or {}, "text": "drawn flow: " + (f"{a} → " if a else "any status → ") + b})
    for e in _entries(inventory):
        t = " ".join(e["originalText"].split())
        fid = e.get("featureId") or sect.get((e["source"], _section(e)))
        chain = _chain(t)
        found = [(a_, b_) for a_, b_, _ in chain] or [(m.group("a").strip(), m.group("b").strip()) for m in _ARROW.finditer(t)]       # overlapping, so "A -> B -> C" gives A->B and B->C
        chain_trig = {(a_, b_): g_ for a_, b_, g_ in chain}
        if not found:
            m = _TO.search(t)
            if m:
                found = [(None, m.group("b").strip())]
        for a, b in found:
            if (a and len(a) < 3) or len(b) < 3:
                continue
            key = (a, b, fid)
            if key in seen:
                richer = chain_trig.get((a, b))
                if richer:                                                # the same transition read again from a flow that states its trigger: keep the trigger
                    for t_ in trans:
                        if (t_["from"], t_["to"], t_["featureId"]) == key and not t_["trigger"]:
                            t_["trigger"] = richer
                continue
            seen.add(key)
            trig = re.search(r"(?i)(?:when|once|after|if)\s+([^.;,]{5,90})", t)
            trig_text = chain_trig.get((a, b)) or (trig.group(1).strip() if trig else None)
            trans.append({"from": a, "to": b, "trigger": trig_text, "featureId": fid, "basis": "explicit", "ref": _ref_of(e), "text": t[:200]})
    states = {}
    for t in trans:
        for name, side in ((t["from"], "out"), (t["to"], "in")):
            if name:
                s = states.setdefault(name, {"name": name, "incoming": 0, "outgoing": 0})
                s["incoming" if side == "in" else "outgoing"] += 1
    out_states = []
    for s in sorted(states.values(), key=lambda s: s["name"]):
        kind = "initial" if s["incoming"] == 0 else ("terminal" if s["outgoing"] == 0 else "intermediate")
        out_states.append({**s, "kind": kind, "statedAsTerminal": bool(_TERMINAL.match(s["name"]))})
    gaps = [{"state": s["name"], "text": f'No transition out of "{s["name"]}" could be read from the sources (it may still be stated in prose that names no status); it is not assumed.'}
            for s in out_states if s["kind"] == "terminal" and not s["statedAsTerminal"]]
    conflicts = []
    by_from = {}
    for t in trans:
        if t["from"]:
            by_from.setdefault((t["from"], t["featureId"]), set()).add(t["to"])
    return {"states": out_states, "transitions": trans, "gaps": gaps, "conflicts": conflicts,
            "note": "Read from the sources' own 'A -> B', 'status moves to B' and status-flow statements. A state with no way out is listed, never invented."}


# --- dependencies, impacts -----------------------------------------------------------------------------------------------------------------------------------------------------
def dependencies(model, sm):
    features = [f for f in model.get("features") or [] if f["id"] != GENERAL]
    ids = {f["id"] for f in features}
    creates, needs = {}, {}
    for t in sm["transitions"]:
        if t["featureId"] in ids:
            if t["to"]:
                creates.setdefault(t["to"], set()).add(t["featureId"])
            if t["from"]:
                needs.setdefault(t["featureId"], set()).add(t["from"])
    dep = {f["id"]: {} for f in features}
    for f in features:
        for r in f.get("relatedFeatureIds") or []:
            if r in ids and r != f["id"]:
                dep[f["id"]].setdefault(r, "cites an item of that feature")
        for st in needs.get(f["id"], ()):
            for maker in creates.get(st, ()):
                if maker != f["id"]:
                    dep[f["id"]].setdefault(maker, f'starts from the state "{st}" that it creates')
    order, indeg = [], {k: len(v) for k, v in dep.items()}
    rev = {}
    for k, v in dep.items():
        for d in v:
            rev.setdefault(d, []).append(k)
    seq = {f["id"]: (f.get("sequence") or 10 ** 6) for f in features}
    ready = sorted([k for k, n in indeg.items() if n == 0], key=lambda k: seq[k])
    while ready:
        k = ready.pop(0)
        order.append(k)
        for nxt in rev.get(k, []):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
                ready.sort(key=lambda x: seq[x])
    cycle = sorted(k for k, n in indeg.items() if n > 0)
    return {"dependsOn": [{"feature": k, "requires": [{"feature": d, "because": why} for d, why in v.items()]} for k, v in dep.items() if v], "buildOrder": order,
            "cycles": cycle, "note": "A feature depends on another when it cites one of its items or starts from a state that the other creates."}


def impacts(model, sm, es_by_feature):
    out, seen = [], set()
    state_owner = {}
    for t in sm["transitions"]:
        if t["to"] and t["featureId"]:
            state_owner.setdefault(t["to"], t["featureId"])
    for t in sm["transitions"]:
        if t["from"] and t["featureId"] and state_owner.get(t["from"]) not in (None, t["featureId"]):
            key = (state_owner[t["from"]], t["featureId"], t["from"])
            if key not in seen:
                seen.add(key)
                out.append({"from": key[0], "to": key[1], "via": f'status "{t["from"]}"', "ref": t["ref"]})
    notif = {}
    for fid, es in es_by_feature.items():
        for e in es:
            for nid in re.findall(r"\b[A-Z]{2}-\d{2}\b", e["originalText"]):
                if nid.startswith(("NT-", "NF-")):
                    notif.setdefault(nid, set()).add(fid)
    for nid, fs in notif.items():
        fs = sorted(fs)
        for a in fs[1:]:
            key = (fs[0], a, nid)
            if key not in seen:
                seen.add(key)
                out.append({"from": fs[0], "to": a, "via": f"notification {nid}", "ref": {}})
    return out


# --- requirement quality ----------------------------------------------------------------------------------------------------------------------------------------------------------
def requirement_quality(model):
    summary = {"vague": 0, "compound": 0, "notTestable": 0, "ok": 0}
    for r in model.get("requirements") or []:
        text = r.get("statement") or ""
        reasons = []
        if _VAGUE.search(text):
            reasons.append("vague wording")
        if len(_MODAL.findall(text)) >= 2 or text.count(";") >= 1 or len(re.findall(r"(?i)\b(?:and|or)\b", text)) >= 3:
            reasons.append("more than one requirement in one sentence")
        if r.get("expectedOutcome") == NOT_SPECIFIED and r.get("primaryClass") not in ("UI / Frontend",) and len(text.split()) >= 4:
            reasons.append("no observable outcome stated")
        r["quality"] = {"vague": "vague wording" in reasons, "compound": "more than one requirement in one sentence" in reasons, "notTestable": "no observable outcome stated" in reasons, "reasons": reasons}
        if r["quality"]["vague"] and r.get("statementQuality") == "Clear":
            r["statementQuality"] = "Vague wording"                      # DS-009: a statement that relies on an unmeasurable term is not "Clear"
        for k, key in (("vague", "vague"), ("compound", "compound"), ("notTestable", "notTestable")):
            summary[key] += 1 if r["quality"][k] else 0
        summary["ok"] += 0 if reasons else 1
    return summary


# --- build ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def build(model, inventory, questions, matrix):
    by = _by_feature(model, inventory)
    features = model.get("features") or []
    sm = state_model(model, inventory)
    rules = {}
    for e in _entries(inventory):
        if e.get("bizId") and e.get("category") in REQUIREMENTS:
            rules.setdefault(e["bizId"], e)
    corpus = [(r.get("originalText") or r.get("statement") or "", ((r.get("sources") or [{}])[0] | {"id": r.get("id")}) if r.get("sources") else {"id": r.get("id")}) for r in model.get("requirements") or []]
    corpus += [(e["originalText"], _ref_of(e)) for e in _entries(inventory) if e.get("category") in REQUIREMENTS]
    specs, created = [], []
    for f in sorted(features, key=lambda f: (f.get("sequence") or 10 ** 6, f["id"])):
        es = by.get(f["id"], [])
        items = _area_items(f, es, model, matrix, rules)
        state_changing = bool(items["User actions"]) or bool(items["Backend"])
        gaps = _gaps(f, items, state_changing and f["id"] != GENERAL, corpus)
        areas = {a: {"status": "Specified" if items[a] else "Not specified", "items": items[a], "gaps": [g for g in gaps if g["area"] == a]} for a in AREAS}
        specs.append({"featureId": f["id"], "name": f["name"], "areas": areas, "areasSpecified": sum(1 for a in AREAS if items[a]), "areasTotal": len(AREAS), "gaps": gaps})
        existing = {(q.get("featureId"), q.get("gapKind")) for q in questions}
        for g in gaps:
            if g["kind"] in ("no-refusal-or-failure-behaviour", "no-field-rules") and len(created) < MAX_QUESTIONS and (f["id"], g["kind"]) not in existing \
                    and not any(q.get("featureId") == f["id"] and q.get("gapKind") == "permission-denied-behaviour" for q in questions):
                created.append(_question(len(questions) + len(created) + 1, f, g, "Medium"))
    if created:
        from . import qpriority
        qpriority.enrich(created)
        questions.extend(created)
        by_id = {f["id"]: f for f in features}
        for q in created:
            f = by_id.get(q["featureId"])
            if f is not None:
                f.setdefault("questionIds", []).append(q["id"])
    dep = dependencies(model, sm)
    imp = impacts(model, sm, by)
    quality = requirement_quality(model)
    ready = []
    for f in features:
        qs = [q for q in questions if q.get("featureId") == f["id"] and str(q.get("status", "")).startswith("open")]
        spec = next((s for s in specs if s["featureId"] == f["id"]), None)
        blockers = [q["id"] for q in qs if q.get("priority") in ("Critical", "High")]
        if blockers:
            state = "Blocked"
        elif qs or (spec and spec["gaps"]):
            state = "Needs decisions"
        else:
            state = "Ready"
        ready.append({"featureId": f["id"], "name": f["name"], "state": state, "blockedBy": blockers, "openQuestions": [q["id"] for q in qs], "gaps": [g["text"] for g in (spec or {}).get("gaps", [])],
                      "rolesDerived": f.get("actorsBasis") == "derived" or any(x.get("basis") == "derived" for x in f.get("suggestedActors") or [])})
    return {"featureSpecs": specs, "stateModel": sm, "dependencies": dep, "impacts": imp, "readiness": ready, "requirementQuality": quality}
