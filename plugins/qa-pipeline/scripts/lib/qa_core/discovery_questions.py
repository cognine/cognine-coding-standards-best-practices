"""Curation of the client clarification register, applied once after every layer has added its questions.

What it does (nothing is specific to one document):
  1. A gap in a document's own id series is a SOURCE ANOMALY, not a question, unless some statement cites one of the missing ids (then it is a real missing requirement and is asked, once per series).
  2. Every question gets `decisionNeeded` (what the Product Owner must decide): from the question's own facts where the generator recorded them, otherwise from its kind. Never blank.
  3. Question ids are renumbered CQ-01.. in order and every reference to an old id (features, requirements, assumptions, readiness, traceability) is rewritten to the new one, so no stale id survives.
  4. Each question is checked for context, evidence, feature association and resolvable related ids; the result is stored on the question as `validation`.
Never raises: a failure leaves the register as it was and is recorded as a limitation."""
import re

_ID = re.compile(r"^([A-Za-z]+)-0*(\d+)$")
_REF_KEYS = {"questionIds", "relatedQuestionIds", "questionId", "blockedBy", "openQuestions"}

_DECIDE = {
    "missing-exception": "Decide how the system behaves when this fails: what the user sees, whether it is retried, and what state the data is left in.",
    "role-scope-assumption": "Confirm or correct whether what the document says applies only to the role it is written for, or to every role.",
    "permission-unknown": "For each action listed, decide for each role in doubt: allowed, not allowed, or allowed only under a stated condition.",
    "permission-conflict": "Decide which of the conflicting statements is correct.",
    "permission-scope-ambiguity": "Decide which group the less specific statement means.",
    "permission-denied-behaviour": "Decide how an attempt by a role that is not allowed is handled: the message, whether the control is disabled, and whether it is recorded.",
    "no-field-rules": "For each field decide: mandatory or optional, the allowed format, and the limits.",
    "no-refusal-or-failure-behaviour": "Decide what happens when the stated condition is not met: the message, blocking the action, and recording the attempt.",
    "duplicate-id": "Decide which item the identifier belongs to and what the others are called.",
    "unmeasurable-term": "State the measurable target that defines the term.",
    "undefined-provided-data": "Decide whether the item is mandatory and its allowed format and length.",
    "undefined-notification": "State the content and delivery channel of each notification.",
    "undefined-handover": "Decide how the receiving role is assigned or notified.",
    "id-gap": "Decide whether the requirement(s) with the missing identifier(s) exist and, if so, what they say.",
}
_BY_TYPE = {
    "approval-request": "Decide whether the proposal is approved, changed or rejected.",
    "scope-confirmation": "Decide which of the listed items stay out of this release and which are brought in.",
    "conflict": "Decide which of the conflicting statements is correct.",
    "partially-resolved": "State the part the confirmed rule does not cover.",
}


def _decision(q):
    for k in ("decisionNeeded",):
        if str(q.get(k) or "").strip():
            return str(q[k]).strip()
    from . import qtext
    det = qtext.details(q)
    if det:
        return det
    ui = q.get("uiGap") if isinstance(q.get("uiGap"), dict) else {}
    if ui.get("unknown"):
        return "Decide: " + " ".join(str(ui["unknown"]).split()).rstrip(".") + "."
    for key in (q.get("gapKind"), q.get("questionType")):
        if key in _DECIDE:
            return _DECIDE[key]
        if key in _BY_TYPE:
            return _BY_TYPE[key]
    text = " ".join(str(q.get("question") or "").split())
    first = re.split(r"(?<=[.?!])\s", text)[-1] if text else ""
    return ("Decide: " + first.rstrip("?. ") + ".") if first else "Decide the open point this question raises."


def _cited(result, missing):
    """Missing ids that some statement cites in its own text (not as its own id)."""
    found = set()
    for e in result.get("inventory") or []:
        own = {str(e.get("bizId") or "").upper(), str(e.get("sourceId") or "").upper(), str(e.get("id") or "").upper()}
        t = " ".join([str(e.get("originalText") or ""), str(e.get("text") or "")]).upper()
        for m in missing:
            if m not in own and re.search(r"(?<![A-Z0-9])" + re.escape(m) + r"(?![0-9])", t):
                found.add(m)
    return found


def _missing_ids(q):
    ids = [x for x in (q.get("relatedIds") or []) if _ID.match(str(x))]
    if len(ids) < 2:
        return []
    ma, mb = _ID.match(ids[0]), _ID.match(ids[1])
    if ma.group(1) != mb.group(1):
        return []
    width = len(re.search(r"\d+$", ids[0]).group(0))
    lo, hi = sorted((int(ma.group(2)), int(mb.group(2))))
    return [f"{ma.group(1).upper()}-{n:0{width}d}" for n in range(lo + 1, hi)]


def _rewrite(obj, mapping, key=None):
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k == "openQuestions" and isinstance(v, list) and v and isinstance(v[0], dict):
                continue
            obj[k] = _rewrite(v, mapping, k)
        return obj
    if isinstance(obj, list):
        out = [_rewrite(v, mapping, key) for v in obj]
        return [x for x in out if x is not None] if key in _REF_KEYS else out
    if isinstance(obj, str) and key in _REF_KEYS:
        return mapping.get(obj, None) if re.match(r"^CQ-\d+$", obj) else obj
    return obj


MAX_UNMEASURABLE = 4
_PROVIDED = re.compile(r"(?i)\b(?:read|check|review|inspect|verify|open|see|use)s?\s+(?:the\s+)?(?P<obj>[^.;\u2192]{3,70}?)\s+(?:they|he|she|the\s+[a-z]+)\s+(?:provided|supplied|submitted|entered|attached|wrote)\b|"
                       r"\b(?:read|review|check)s?\s+the\s+(?P<who>[a-z]+)'s\s+(?:written\s+)?(?P<obj2>[a-z][a-z ]{2,40}?)(?=[.,;\u2192]|$)")
_NOTIF_ID = re.compile(r"(?i)notif\w*\s*(?:\(|\s)\s*(?P<id>[A-Z]{2,}-\d+)")
_CONTENT = re.compile(r"(?i)\b(?:content|contains?|message|text|subject|body|template|e-?mail|sms|channel|delivered|delivery|payload|wording)\b")
_HANDOVER = re.compile(r"(?i)\b(?:unlock(?:s|ed)?|assign(?:s|ed)?|sent|routed|escalated|forwarded|handed over)\b[^.;]{0,40}?\b(?:for|to)\s+the\s+(?P<role>[A-Za-z][A-Za-z/ -]{2,40}?)(?=\s*[.,;)]|\s*$)")


def _mk(result, kind, question, why, decide, known, unknown, reqs, priority, evidence):
    index = result.get("referenceIndex") or {}
    canon = list(dict.fromkeys(index.get(str(r)) or str(r) for r in reqs if r))
    feats = []
    for r in result.get("requirements") or []:
        if r.get("id") in canon or index.get(r.get("id")) in canon:
            feats += [f for f in (r.get("strongFeatureIds") or []) if f not in feats]
    return {"id": "CQ-9", "kind": "client-clarification", "questionType": "missing-decision", "gapKind": kind, "status": "open", "askWho": "Product Owner / business analyst", "originSkill": "requirements-discovery",
            "question": question, "whyNeeded": why, "decisionNeeded": decide, "whatIsKnown": known, "whatIsUnknown": unknown, "evidence": evidence[:4], "relatedRequirementIds": canon, "relatedFeatureIds": feats,
            "affectedFeatureIds": feats, "priority": priority, "blocking": priority in ("Critical", "High"), "decisionId": canon[0] if canon else kind, "relatedIds": canon or [kind],
            "options": [], "freeText": True, "answer": None, "source": ", ".join(sorted({(e.get("ref") or {}).get("source", "") for e in evidence} - {""})) or "the supplied sources",
            "about": {"id": canon[0] if canon else kind, "source": (evidence[0].get("ref") or {}).get("source", "") if evidence else "", "ref": {}}}


def _gap_questions(result, qs):
    """Three generic gaps the sources leave when they USE something they never define:
      undefined-provided-data     a person reads or checks something another person supplied ("the reference they provided"), and nothing says whether it must be supplied or what it looks like
      undefined-notification      a notification is named by an identifier, and nothing says what it contains or how it is delivered
      undefined-handover          work is unlocked, assigned or sent to a role, and nothing says how that role is assigned or told
    Each needs the use in one statement and the absence in every other; nothing is asked when a statement already says it."""
    inv = [e for e in result.get("inventory") or [] if isinstance(e, dict) and e.get("originalText") and e.get("category") not in ("Technical Evidence / Metadata",)]
    text_of = [(e, " ".join(str(e["originalText"]).split())) for e in inv]
    made = []
    from .records import split_label
    rid = lambda e: e.get("bizId") or e.get("id")
    # 1. data a person reads or checks that someone else supplied
    seen = set()
    for e, t in text_of:
        body = split_label(t)[1]
        for m in _PROVIDED.finditer(body):
            obj = (m.group("obj") or "").strip(" .'")
            if not obj and m.group("obj2"):
                obj = f"{m.group('who')}'s written {m.group('obj2').strip(' .')}" if "written" in m.group(0).lower() else f"{m.group('who')}'s {m.group('obj2').strip(' .')}"
            if obj and not re.match(r"(?i)^(?:the|a|an)\b", obj):
                obj = "the " + obj
            key = re.sub(r"[^a-z]", "", obj.lower())
            if not key or key in seen:
                continue
            words = [w for w in re.findall(r"[a-z]{4,}", obj.lower()) if w not in ("provided", "written", "their", "they", "that", "this")]
            stated = [x for x, tx in text_of if x is not e and words and any(w in tx.lower() for w in words[-2:]) and re.search(r"(?i)\b(?:must|required|mandatory|optional|format|length|characters?|maximum|minimum)\b", tx)]
            if stated:
                continue
            seen.add(key)
            made.append(_mk(result, "undefined-provided-data", f'The sources say "{body[:140].rstrip(" .")}". Must {obj} be provided before the work can move on, and what format, length or content is expected?',
                            f'{obj[:1].upper() + obj[1:]} is used as input to a decision, but nothing says whether it is mandatory or what it must contain, so its validation and its tests cannot be written.',
                            f"Decide whether {obj} is mandatory, and its allowed format and length (or state that it is free text).", [f'"{body[:140]}"'],
                            [f"whether {obj} is mandatory", "its format and length"], [rid(e)], "Medium", [{"text": body[:160], "ref": {"id": rid(e), "source": e.get("source"), "where": (e.get("ref") or {}).get("section")}}]))
    # 2. notifications named by an identifier, with no stated content or channel
    ids = {}
    for e, t in text_of:
        for m in _NOTIF_ID.finditer(t):
            ids.setdefault(m.group("id").upper(), e)
    undefined = [(i, e) for i, e in ids.items() if not any(x is not e and i in tx.upper() and _CONTENT.search(tx) for x, tx in text_of) and not _CONTENT.search(" ".join(str(e["originalText"]).split()))]
    if undefined:
        names = ", ".join(i for i, _ in undefined)
        made.append(_mk(result, "undefined-notification", f"What should {names} contain, and how is {'it' if len(undefined) == 1 else 'each of them'} delivered (for example only in the application, or also by another channel)?",
                        "The notifications are named and their triggers are stated, but not their content or delivery, so they cannot be built or tested beyond 'a notification is sent'.",
                        f"State the content (title, text, link) and the delivery channel(s) of {names}.", [f'{i} is triggered: "{" ".join(str(e["originalText"]).split())[:110]}"' for i, e in undefined],
                        ["the content of each notification", "the delivery channel(s)"], [rid(e) for _, e in undefined], "Low",
                        [{"text": " ".join(str(e["originalText"]).split())[:160], "ref": {"id": rid(e), "source": e.get("source"), "where": (e.get("ref") or {}).get("section")}} for _, e in undefined]))
    # 3. work handed over to a role whose assignment or notification is never described
    done = set()
    for e, t in text_of:
        m = _HANDOVER.search(split_label(t)[1])
        if not m:
            continue
        role = m.group("role").strip()
        if role.lower() in done or any(w in role.lower() for w in ("next", "following", "same", "other", "end", "user")):
            continue
        first = role.split()[0]
        described = any(x is not e and re.search(r"\b" + re.escape(first) + r"\b.{0,70}\b(?:notified|notification|receives?|assigned|assignment|selected|chosen|picked|informed)\b|"
                                              r"\b(?:notif\w+|assign\w*|inform\w*|alert\w*)\b.{0,50}\b" + re.escape(first) + r"\b", tx, re.I) for x, tx in text_of)
        if described:
            continue
        done.add(role.lower())
        made.append(_mk(result, "undefined-handover", f'The sources say "{split_label(t)[1][:140]}". How is the {role} assigned or told that it is now their turn?',
                        f"The hand-over to the {role} is stated, but not how that role is chosen or notified, so the next step of the workflow cannot be specified or tested.",
                        f"Decide how the {role} is assigned or notified when the work is handed over.", [f'"{split_label(t)[1][:140]}"'], [f"how the {role} is assigned", f"how the {role} is notified"], [rid(e)], "Medium",
                        [{"text": split_label(t)[1][:160], "ref": {"id": rid(e), "source": e.get("source"), "where": (e.get("ref") or {}).get("section")}}]))
    for n, q in enumerate(made, 1):
        q["id"] = f"CQ-9{n:02d}"
    if made:
        from . import qpriority
        keep = {q["id"]: q.get("priority") for q in made}
        qpriority.enrich(made)
        for q in made:
            q["priority"] = keep[q["id"]]
        qs.extend(made)


def _gaps_entry(result, qs):
    try:
        _gap_questions(result, qs)
    except Exception as ex:                                    # noqa: BLE001
        result.setdefault("limitations", []).append(f"The undefined-use questions could not be computed ({type(ex).__name__}).")


def _unmeasurable(result, qs):
    """One question per unmeasurable term ("quickly", "easy to use", "reliably") that a requirement relies on without any figure, listing the requirements that use it. A requirement that
    states a number or a limit next to the term is already measurable and is not asked about. Capped, so vague wording never floods the register."""
    from . import featurespec
    groups = {}
    asked = set()                                                       # what an existing question already points at: it is not asked a second time
    for q in qs:
        if q.get("gapKind") in ("id-gap", "role-assumption"):
            continue                        # DS-009: a numbering-gap question names the neighbours of the gap, and a role question asks who a name is; neither says anything about the wording of the requirements it lists
        asked.update(str(x) for x in (q.get("relatedIds") or []))
        if isinstance(q.get("about"), dict) and q["about"].get("id"):
            asked.add(str(q["about"]["id"]))
    for r in result.get("requirements") or []:
        if asked & {str(r.get("id")), str(r.get("entryId")), str(r.get("sourceId"))} - {"None"}:
            continue
        text = " ".join(str(r.get("statement") or "").split())
        if re.search(r"\d", text) or r.get("primaryClass") in ("UI / Frontend",) and False:
            continue
        for m in featurespec._VAGUE.finditer(text):
            groups.setdefault(m.group(0).strip().lower(), []).append(r)
    made = []
    for term, rs in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:MAX_UNMEASURABLE]:
        ids = [r["id"] for r in rs][:6]
        if any(q.get("gapKind") == "unmeasurable-term" and term in str(q.get("question")).lower() for q in qs):
            continue
        ev = [{"text": " ".join(str(r["originalText"]).split())[:160], "ref": (r.get("sources") or [{}])[0]} for r in rs[:3]]
        feats = sorted({f for r in rs for f in (r.get("featureIds") or [])})
        made.append({"id": f"CQ-9{len(made) + 1:02d}", "kind": "client-clarification", "questionType": "missing-decision", "gapKind": "unmeasurable-term", "status": "open",
                     "askWho": "Product Owner / business analyst", "decisionId": ids[0], "relatedIds": ids, "options": [], "freeText": True, "answer": None,
                     "source": ", ".join(sorted({(r.get("sources") or [{}])[0].get("source", "") for r in rs} - {""})) or "the supplied sources",
                     "about": {"id": ids[0], "source": (rs[0].get("sources") or [{}])[0].get("source", ""), "ref": {}},
                     "question": f'"{term}" is used in {len(rs)} requirement(s) ({", ".join(ids)}) without a measurable target. What target should apply (for example a time limit, a count or an acceptance rule)?',
                     "whyNeeded": "A requirement with no measurable target cannot be built to a standard or tested pass or fail.",
                     "decisionNeeded": f'State the measurable target (a figure and its unit, or a clear rule) that defines "{term}" for the listed requirements.',
                     "evidence": ev, **({"featureId": feats[0]} if len(feats) == 1 else ({"featureIds": feats} if feats else {}))})
    if made:
        from . import qpriority
        qpriority.enrich(made)
        qs.extend(made)


_TOPIC_MERGE_GAPS = {"no-refusal-or-failure-behaviour", "no-field-rules", "missing-exception", "permission-denied-behaviour", "undefined-notification", "undefined-provided-data", "undefined-handover"}


def _merge_by_topic(qs):
    """Questions that ask for the SAME decision on the SAME subject (one gap kind, one feature or subject) are one question: the first keeps its wording and gains the others' evidence,
    related ids and sources (`alsoRaisedAt`). Different decisions on one subject stay separate (one decision per question). -> (kept, {merged id: keeper id})."""
    kept, by_key, merged = [], {}, {}
    for q in qs:
        gap = q.get("gapKind")
        about = q.get("about") if isinstance(q.get("about"), dict) else {}
        subject = q.get("featureId") or about.get("id")
        key = (q.get("questionType"), gap, subject) if gap in _TOPIC_MERGE_GAPS and subject else None
        if key is None or key not in by_key:
            if key is not None:
                by_key[key] = q
            kept.append(q)
            continue
        k = by_key[key]
        for f in ("relatedIds", "relatedRequirementIds", "relatedFeatureIds", "affectedFeatureIds"):
            if isinstance(q.get(f), list):
                k[f] = list(dict.fromkeys(list(k.get(f) or []) + q[f]))
        k["evidence"] = (list(k.get("evidence") or []) + [e for e in (q.get("evidence") or []) if e not in (k.get("evidence") or [])])[:6]
        k.setdefault("alsoRaisedAt", []).append({"question": q.get("question"), "source": q.get("source"), "was": q.get("id")})
        order = ["Critical", "High", "Medium", "Low"]
        if q.get("priority") in order and k.get("priority") in order and order.index(q["priority"]) < order.index(k["priority"]):
            k["priority"], k["blocking"] = q["priority"], q.get("blocking", k.get("blocking"))
        merged[str(q.get("id"))] = str(k.get("id"))
    return kept, merged


def curate(result):
    try:
        qs = (result.get("clarification") or {}).get("openQuestions")
        if not isinstance(qs, list):
            return
        _unmeasurable(result, qs)
        _gaps_entry(result, qs)
        anomalies, kept = [], []
        for q in qs:
            if q.get("gapKind") == "id-gap":
                miss = _missing_ids(q)
                cited = _cited(result, miss) if miss else set()
                if not cited:
                    anomalies.append({"kind": "id-gap", "ids": miss or q.get("relatedIds"), "source": q.get("source"), "note": "A number is missing inside the document's own id series. "
                                      "Nothing in the supplied sources cites the missing id, so this is recorded as a source anomaly and not read as a missing requirement.", "was": q.get("id")})
                    continue
                q["question"] = (f'{", ".join(sorted(cited))} {"is" if len(cited) == 1 else "are"} cited by another statement but not defined in {q.get("source")}. '
                                 "Does the requirement exist, and what does it say?")
                q["relatedIds"] = [q.get("decisionId") or (q.get("relatedIds") or [""])[0]] + sorted(cited)
                q["missingIds"] = sorted(cited)                     # kept: the related ids no longer show the gap once rewritten
                q["decisionNeeded"] = _DECIDE["id-gap"]
            kept.append(q)
        kept, merged_into = _merge_by_topic(kept)
        for q in kept:
            q["decisionNeeded"] = _decision(q)
        new_ids = [f"CQ-{n:02d}" for n in range(1, len(kept) + 1)]          # by position: two questions that arrived with the same id still get two ids
        mp = {}
        for q, new in zip(kept, new_ids):
            mp.setdefault(str(q.get("id")), new)                            # a reference to a repeated id points at its first question
        for old, keeper in merged_into.items():                              # a reference to a merged question now points at the question that holds it
            mp[old] = mp[keeper]
        for k, v in list(result.items()):                                   # references still hold the old ids: rewrite them, then give the questions their new ids
            if k != "clarification":
                _rewrite(v, mp, k)
        for q, new in zip(kept, new_ids):
            q["id"] = new
        qs[:] = kept                                                          # the same list object: callers that hold it see the curated register
        if anomalies:
            result["sourceAnomalies"] = anomalies
        elif "sourceAnomalies" in result:
            del result["sourceAnomalies"]
        sm = result["clarification"].get("summary") or {}
        sm["openQuestions"] = len(kept)
        sm["sourceAnomalies"] = len(anomalies)
        _associate(result, kept)
    except Exception as e:                                    # noqa: BLE001
        (result.setdefault("limitations", [])).append(f"The clarification register could not be curated ({type(e).__name__}); it is listed as generated.")


_FEATURE_GAPS = {"no-field-rules", "no-refusal-or-failure-behaviour"}


def _associate(result, qs):
    """Three different relationships, never inferred from where the evidence happens to sit:
      evidenceLocations   where in the sources the question comes from (source, section, id)
      relatedFeatureIds   the capability the question is about: the feature a feature-level gap was raised for, or the features whose requirements (linked by strong evidence) the question's
                          requirements or action belong to; a link that rests only on word overlap does not count
      affectedFeatureIds  the features whose behaviour may change with the answer: the related ones, and those of requirements related to them (overlap, dependency, parent-child)
    Any of them may be empty when the evidence does not establish it. `featureId` (legacy) holds the one related feature, `featureIds` several, `featureNote` says none is established."""
    from .reqrelations import _tokens
    reqs = {r["id"]: r for r in result.get("requirements") or [] if isinstance(r, dict)}
    by_entry = {r.get("entryId"): r for r in reqs.values() if r.get("entryId")}
    rel_of = {}
    for rr in result.get("requirementRelations") or []:
        x, y = rr["requirementIds"]
        if rr["type"] not in ("related-independent", "sequence"):
            rel_of.setdefault(x, set()).add(y)
            rel_of.setdefault(y, set()).add(x)
    for q in qs:
        locs, seen = [], set()
        refs = [e.get("ref") if isinstance(e, dict) and isinstance(e.get("ref"), dict) else e for e in q.get("evidence") or []]
        if isinstance(q.get("about"), dict) and q["about"].get("source"):
            refs.append({"source": q["about"].get("source"), "id": q["about"].get("id")})
        for ref in refs:
            if isinstance(ref, dict) and (ref.get("source") or ref.get("where")):
                key = (ref.get("source"), ref.get("where"), ref.get("id"))
                if key not in seen:
                    seen.add(key)
                    locs.append({"source": ref.get("source"), "where": ref.get("where"), "id": ref.get("id")})
        rel_reqs = []
        for i in q.get("relatedIds") or []:
            r = reqs.get(i) or by_entry.get(i)
            if r and r["id"] not in rel_reqs:
                rel_reqs.append(r["id"])
        gap_fid = q.get("featureId")
        if str(q.get("gapKind")) in _FEATURE_GAPS and gap_fid:
            related = [gap_fid]
        else:
            related = []
            if str(q.get("gapKind", "")).startswith("permission"):
                names = q.get("action") if isinstance(q.get("action"), list) else [q.get("action")]
                stems = set().union(*[_tokens(n) for n in names if n]) if any(names) else set()
                need = max(1, len(stems) // 2 + (1 if len(stems) > 1 else 0))
                for r in reqs.values():
                    if stems and len(stems & _tokens(r["statement"])) >= need and r["id"] not in rel_reqs:
                        rel_reqs.append(r["id"])
            for rid in rel_reqs:
                for f in reqs[rid].get("strongFeatureIds") or []:
                    if f not in related:
                        related.append(f)
        affected = list(related)
        for rid in rel_reqs:
            for other in rel_of.get(rid, ()):
                for f in (reqs[other].get("strongFeatureIds") or []):
                    if f not in affected:
                        affected.append(f)
        if gap_fid and gap_fid not in related:
            q["evidenceFeatureIds"] = [gap_fid]
        q["evidenceLocations"] = locs
        q["relatedRequirementIds"] = rel_reqs
        q["relatedFeatureIds"] = related
        q["affectedFeatureIds"] = affected
        for k in ("featureId", "featureIds", "featureNote"):
            q.pop(k, None)
        if len(related) == 1:
            q["featureId"] = related[0]
        elif related:
            q["featureIds"] = related
        else:
            q["featureNote"] = "No single feature is established by the evidence; where it comes from is in evidenceLocations."
    for f in result.get("features") or []:                      # a feature lists the questions that concern it (related or affected), rebuilt from the curated register
        f["questionIds"] = [q["id"] for q in qs if f.get("id") in (q.get("relatedFeatureIds") or []) or f.get("id") in (q.get("affectedFeatureIds") or [])]


def known_ids(result):
    ids = set()
    for e in result.get("inventory") or []:
        for k in ("id", "bizId", "sourceId"):
            if e.get(k):
                ids.add(str(e[k]))
    for key in ("requirements", "features", "actors", "assumedActors", "uiScreens", "uiControls"):
        for r in result.get(key) or []:
            if isinstance(r, dict) and r.get("id"):
                ids.add(str(r["id"]))
                if r.get("entryId"):
                    ids.add(str(r["entryId"]))
    rm = result.get("roleMatrix") or {}
    for key in ("roles", "actions"):
        ids.update(str(x.get("id")) for x in rm.get(key) or [] if isinstance(x, dict))
    ids.update(str(g["id"]) for g in (result.get("uiAnalysis") or {}).get("gaps") or [] if isinstance(g, dict) and g.get("id"))      # the screen-gap ids (UG-nn) a UI question cites
    ids.add("role-scope")
    return ids


def check_question(q, ids):
    """What a question lacks: [] when it has context, evidence, a feature (or a cross-feature note), a decision to make, and related ids that all resolve."""
    bad = []
    if not (str(q.get("whyNeeded") or "").strip() or str(q.get("context") or "").strip()):
        bad.append("no context (why it matters)")
    ev = q.get("evidence") or ((q.get("about") or {}).get("source") if isinstance(q.get("about"), dict) else None) or q.get("source")
    if not ev:
        bad.append("no source evidence")
    if not (q.get("featureId") or q.get("featureIds") or q.get("featureNote")):
        bad.append("no feature association")
    if not str(q.get("decisionNeeded") or "").strip():
        bad.append("no decision stated")
    if not q.get("relatedIds"):
        bad.append("no related ids")
    asked_missing = set(q.get("missingIds") or [])                  # an id-gap question is ABOUT ids the sources cite but never define: they cannot resolve, by definition
    miss = [i for i in q.get("relatedIds") or [] if str(i) not in ids and str(i) not in asked_missing]
    if miss:
        bad.append("related ids that do not resolve: " + ", ".join(map(str, miss[:6])))
    return bad
