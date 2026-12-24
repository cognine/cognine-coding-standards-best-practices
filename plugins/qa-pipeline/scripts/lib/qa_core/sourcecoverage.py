"""Source-to-output coverage: for every meaningful behaviour the sources state, was it captured?

A source reference on every requirement proves only that what was extracted is traceable; it does not prove that everything meaningful was extracted. This module works the other way round. It cuts
every inventory statement into source units (sentences), decides for each unit whether it states something meaningful (an action, a response, a condition, a transition, a rule, a field, a role
constraint, a notification, a dependency) or only context, and then looks for the requirements that represent it. The coverage is never a ratio of requirements to sentences.

Disposition of each unit:
  fully captured      the requirements of its own statement cover its content words
  partially captured  they cover part of it (the rest is listed)
  related             no requirement of its own statement covers it, but another requirement of the same source does (a relationship, not a loss)
  context only        not a requirement, with the reason (label, example, location line, footer, diagram fragment, reviewer comment, background)
  excluded            set aside by the engine, with its reason
  missing             a meaningful behaviour that no requirement represents
Units whose mapping rests on a partial or indirect match are `uncertain` and listed for review. Never raises."""
import re

from .classify import EXAMPLE_SECTION as _EXAMPLE_SECTION
from .classify import context_heading as _context_heading
from .reqrelations import _tokens

FULL, PART = 0.8, 0.4
_SPLIT = re.compile(r"(?<=[a-z0-9)\]\"'][.!;])\s+(?=[A-Z•→\[(*\"'✓])|\n+")          # no split after an initial ("Nikhil J. (...)")
_REQ_CATEGORIES = ("Functional Requirement", "Business Rule", "Non-Functional Requirement", "Acceptance Criterion", "User Story")
_CONTEXT_REASON = (
    (re.compile(r"(?i)^\W*(?:where)\s*:"), "a location line (where the feature is found), kept as the feature's location"),
    (re.compile(r"(?i)^\W*(?:applicable flows?|source)\s*:|^\(\s*(?:footer|\d+ comments?)|^```"), "a label, footer or structural marker"),
    (re.compile(r"^[↑↓←→\s|/\\-]+$"), "a diagram fragment"),
    (re.compile(r"(?i)^\[?(?:document )?comment\b"), "a reviewer comment, kept in reviewComments"),
)


_COMMENT = re.compile(r"(?i)^\s*\[(?:document )?comment\b")



def _states_behaviour(unit):
    """The sentence itself says what a person does, what the system does or what is required (the form of the sentence, not the topic words it contains)."""
    from .records import describes_behaviour, split_label, states_obligation, states_what_happens
    return bool(describes_behaviour(unit) or states_obligation(split_label(unit)[1]) or states_what_happens(unit))


def _units(e):
    text = str(e.get("originalText") or "")
    parts = [p.strip() for p in _SPLIT.split(text) if p and p.strip()]
    return parts or [text.strip()]


def _kinds(e, unit, role_entries=()):
    from . import classification
    from .records import describes_behaviour, split_label, states_obligation, states_what_happens
    label, body = split_label(unit)
    if label in ("example", "e.g", "for example", "illustration"):
        return [], "an example: it illustrates behaviour stated elsewhere"
    for rx, why in _CONTEXT_REASON:
        if rx.search(unit):
            return [], why
    if len(body.split()) < 3 or body.rstrip().endswith(":"):
        return [], "a short label or list introduction"
    if e.get("id") in role_entries or e.get("bizId") in role_entries:
        return [], "a description of a role's responsibilities, kept in featureOverview.roleResponsibilities"
    kinds = list(classification.dimensions(e, unit)["behaviours"])
    if not kinds and (describes_behaviour(unit) or states_what_happens(unit) or states_obligation(body)):
        kinds = ["behaviour"]
    if not kinds and e.get("category") in _REQ_CATEGORIES:
        kinds = ["stated-requirement"]                                  # the source itself files the statement as a requirement or rule
    if re.match(r"(?i)^\W*(?:if|when|once|after|before|unless|until)\b", body) and "condition" not in kinds:
        kinds.append("condition")
    if label in ("note", "important", "warning", "caution", "reminder", "tip", "remember") and kinds:
        kinds.append("stated-in-a-note")
    return kinds, "" if kinds else "background or explanation: no behaviour, rule, field or condition is stated"


def build(result):
    try:
        inv = [e for e in result.get("inventory") or [] if isinstance(e, dict)]
        reqs = [r for r in result.get("requirements") or [] if isinstance(r, dict)]
        by_entry, by_source = {}, {}
        for r in reqs:
            by_entry.setdefault(r.get("entryId"), []).append(r)
            by_source.setdefault(next((s.get("source") for s in r.get("sources") or [] if isinstance(s, dict)), None), []).append(r)
        excluded = {str(x.get("id") or x.get("uid")): x for x in result.get("excluded") or [] if isinstance(x, dict)}
        role_entries = {str((x.get("ref") or {}).get("id")) for x in ((result.get("documentPurpose") or {}).get("roleDescriptions") or []) if isinstance(x, dict)}
        asked = set()                                                   # entries an open question is about: an open decision is recorded as that question, not as a requirement
        for q in (result.get("clarification") or {}).get("openQuestions") or []:
            if isinstance(q, dict):
                about = q.get("about") if isinstance(q.get("about"), dict) else {}
                asked.update(str(x) for x in [about.get("id"), q.get("decisionId")] + list(q.get("relatedIds") or []) if x)
        units, summary = [], {"fully captured": 0, "partially captured": 0, "related": 0, "context only": 0, "excluded": 0, "missing": 0}
        by_kind = {}
        for e in inv:
            for n, unit in enumerate(_units(e), 1):
                kinds, ctx = _kinds(e, unit, role_entries)
                u = {"id": f'{e.get("id")}#{n}', "entryId": e.get("id"), "source": e.get("source"), "where": (e.get("ref") or {}).get("section"), "text": " ".join(unit.split())[:200], "kinds": kinds}
                if kinds and _COMMENT.match(str(e.get("originalText") or "")):      # every sentence of a document comment ("[Document comment by X, date, on "..."] body"), not only the first
                    u.update(disposition="context only", kinds=kinds, uncertain=True,
                             reason="a reviewer's comment on the document, kept in reviewComments with its anchor: a change someone asks for, not a confirmed requirement; review whether it is one")
                elif kinds and (e.get("rowKind") == "example" or (e.get("category") == "Documentation / Process Guidance" and _EXAMPLE_SECTION.search(str((e.get("ref") or {}).get("path") or (e.get("ref") or {}).get("section") or "")))):                   # a worked example (issue 7): it illustrates rules stated elsewhere; kept as evidence and test data
                    u.update(disposition="context only", kinds=kinds, reason="a worked example under an examples heading: it illustrates rules stated elsewhere and is kept as test data, not as a requirement")
                elif kinds and e.get("category") == "Scope / Exclusion":               # a scope list (in scope, out of scope, current or future scope) bounds the work; it is not itself behaviour to build (17 Dec 2026)
                    u.update(disposition="context only", kinds=kinds,
                             reason="a scope statement (in scope, out of scope, current or future scope): it bounds the work; the behaviour it names is specified, or excluded, by the requirements themselves")
                elif kinds and e.get("rowKind") == "definition":
                    u.update(disposition="context only", kinds=kinds, reason="a glossary definition: what a term means, kept as reference for the rules that use it")
                elif kinds and e.get("category") == "Background / Context" and _context_heading((e.get("ref") or {}).get("section"), str(e.get("originalText") or "").split(":", 1)[0] if ":" in str(e.get("originalText") or "")[:40] else ""):
                    ctx_ = _context_heading((e.get("ref") or {}).get("section"), str(e.get("originalText") or "").split(":", 1)[0] if ":" in str(e.get("originalText") or "")[:40] else "")
                    u.update(disposition="context only", kinds=kinds, reason=f"{ctx_[1]}: its heading or row label files it as project context, even where it uses 'must' (a risk's mitigation, a challenge)")
                elif kinds and e.get("category") == "Background / Context" and not re.search(r"(?i)\b(?:shall|must)\b", unit):
                    u.update(disposition="context only", kinds=kinds, uncertain=True,
                             reason="filed as background by its section, but it reads like behaviour: review whether it is a requirement")
                elif kinds and e.get("category") == "Documentation / Process Guidance" and not _states_behaviour(unit):
                    u.update(disposition="context only", kinds=kinds, uncertain=True,
                             reason="filed as process guidance, and its form states no action, response or obligation (a heading, an id with a title, an option or a command line): "
                                    "it names a topic only; review whether it is a requirement")
                elif not kinds:
                    u.update(disposition="context only", reason=ctx)
                else:
                    ut = _tokens(unit)
                    own = by_entry.get(e.get("id")) or []
                    covered = set().union(*[_tokens(r["statement"]) | _tokens(r.get("originalText") or "") if r.get("parentId") is None else _tokens(r["statement"]) for r in own]) if own else set()
                    ratio = len(ut & covered) / len(ut) if ut else 1.0
                    if not own and e.get("category") == "Unresolved Business Decision" and ({str(e.get("id")), str(e.get("bizId"))} & asked):
                        u.update(disposition="related", requirementIds=[], coverage=1.0, representedBy={"openDecision": e.get("bizId") or e.get("id")},
                                 reason="an open decision: it is recorded as an open question about this item, not as a requirement")
                    elif not own and e.get("category") == "Proposed Decision":         # put to the business as an approval question (one per proposal section), never a confirmed requirement
                        u.update(disposition="related", requirementIds=[], coverage=1.0, representedBy={"proposal": e.get("bizId") or e.get("id")},
                                 reason="a proposal the document puts forward for approval: it is asked as an approval question, not recorded as a requirement until it is approved")
                    elif not own and e.get("category") == "User Story":              # a story is held in the inventory with its criteria (userStories), the drafting skill's input
                        u.update(disposition="fully captured", requirementIds=[], coverage=1.0, representedBy={"inventoryId": e.get("bizId") or e.get("id"), "category": e.get("category")},
                                 reason="a user story: held in the inventory with its criteria and linked to its feature, not an atomic requirement")
                    elif not own and e.get("category") == "Acceptance Criterion":          # DS-020: a criterion is held in the inventory (atomic requirements leave criteria out), so it is represented there
                        u.update(disposition="fully captured", requirementIds=[], coverage=1.0, representedBy={"inventoryId": e.get("bizId") or e.get("id"), "category": e.get("category")},
                                 reason="an acceptance criterion: held in the inventory and linked to its feature, not an atomic requirement")
                    elif own and ratio >= FULL:
                        u.update(disposition="fully captured", requirementIds=[r["id"] for r in own][:6], coverage=round(ratio, 2))
                    elif own and ratio >= PART:
                        u.update(disposition="partially captured", requirementIds=[r["id"] for r in own][:6], coverage=round(ratio, 2), uncaptured=sorted(ut - covered)[:8], uncertain=True)
                    else:
                        near = [(len(ut & _tokens(r["statement"])) / len(ut), r) for r in by_source.get(e.get("source"), []) if ut]
                        near = sorted([x for x in near if x[0] >= 0.6], key=lambda x: -x[0])
                        if near:
                            u.update(disposition="related", requirementIds=[near[0][1]["id"]], coverage=round(near[0][0], 2), uncertain=True,
                                     reason="no requirement of its own statement covers it; a related requirement of the same source does")
                        else:
                            u.update(disposition="missing", reason="a meaningful behaviour that no requirement represents", requirementIds=[r["id"] for r in own][:6])
                summary[u["disposition"]] += 1
                for k in kinds:
                    by_kind.setdefault(k, {"fully captured": 0, "partially captured": 0, "related": 0, "missing": 0})
                    if u["disposition"] in by_kind[k]:
                        by_kind[k][u["disposition"]] += 1
                units.append(u)
        for x in excluded.values():
            summary["excluded"] += 1
            units.append({"id": f'{x.get("id") or x.get("uid")}', "entryId": None, "source": x.get("source"), "where": (x.get("ref") or {}).get("section") if isinstance(x.get("ref"), dict) else None,
                          "text": " ".join(str(x.get("text") or x.get("title") or x.get("reason") or "")).strip()[:200], "kinds": [], "disposition": "excluded", "reason": x.get("reason") or "set aside by the engine"})
        meaningful = summary["fully captured"] + summary["partially captured"] + summary["related"] + summary["missing"]
        result["sourceCoverage"] = {
            "summary": {"meaningfulBehaviours": meaningful, **summary, "uncertainMappings": sum(1 for u in units if u.get("uncertain"))},
            "byKind": by_kind,
            "missing": [u for u in units if u["disposition"] == "missing"],
            "partial": [u for u in units if u["disposition"] == "partially captured"],
            "uncertain": [u for u in units if u.get("uncertain")],
            "units": units,
            "reading": "Counted per source unit (sentence), not as requirements divided by sentences. A unit is meaningful when it states an action, response, condition, transition, rule, field, role constraint, "
                       "notification or dependency; the rest is context with its reason. 'related' and 'partially captured' mappings are listed for review."}
        result.setdefault("clarification", {}).setdefault("summary", {})["sourceCoverage"] = result["sourceCoverage"]["summary"]
    except Exception as ex:                                    # noqa: BLE001
        result.setdefault("limitations", []).append(f"The source-to-output coverage could not be computed ({type(ex).__name__}); it is not claimed.")


def check(result):
    """Gate failures: a meaningful source behaviour that no requirement represents."""
    cov = result.get("sourceCoverage")
    if not cov:
        return []
    return [f'{u["source"]} ({u.get("where") or "-"}): "{u["text"][:90]}" is a meaningful behaviour ({", ".join(u["kinds"][:2])}) that no requirement represents' for u in cov.get("missing") or []]
