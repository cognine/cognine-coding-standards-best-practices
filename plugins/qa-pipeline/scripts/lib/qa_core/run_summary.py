"""The project part of the run report's Summary (RPT-09, Batch 2): what the project is, read from the Requirements Discovery output only.

Eight parts, in this order: purpose, what is being built, application type, major features, frontend/UI requirements, backend/API/integration requirements, gaps, and decisions
that need a stakeholder. Every row is [part, content, source]: the content is the sources' own wording or a count of the Discovery output's own records, the source column names
where it comes from, and a part the sources do not cover says "Not specified in the supplied sources." Nothing is generated: no AI step, no template sentence about the project.
The written explanation a skill adds (`understanding`) is used only after the narrative guardrail checked it (`checkedBy`).
"""
import re

NS = "Not specified in the supplied sources."
DISC_SHEET = "Requirements Discovery sheet"
MAX_ITEMS = 12
_APP_KIND = re.compile(r"(?i)\b(?:(?:responsive |single[- ]page |progressive )?web(?:[- ]based)? (?:application|app|portal|site)|web portal|mobile (?:application|app)|(?:ios|android) (?:application|app)|"
                       r"desktop (?:application|app)|browser[- ]based (?:application|app|tool)|(?:rest(?:ful)?|graphql|web) (?:api|service)s?|microservices?|command[- ]line tool|cli tool|"
                       r"saas (?:application|platform|product))\b")


def _ref(r):
    """'BO-01 (BRD.docx, 4. Business Objectives)' from a reference object; '' when it names nothing."""
    if not isinstance(r, dict):
        return str(r or "")
    rid, src, where = r.get("id") or "", r.get("source") or "", r.get("where") or r.get("section") or ""
    inner = ", ".join(x for x in (src, where) if x)
    return (f"{rid} ({inner})" if inner else rid) if rid else inner


def _refs(refs, limit=4):
    """'BO-01, BO-02 (BRD.docx, 4. Objectives)': references that share a source and a place are written once, with all their ids."""
    groups = {}
    for r in refs:
        if isinstance(r, dict):
            inner = ", ".join(x for x in (r.get("source") or "", r.get("where") or r.get("section") or "") if x)
            groups.setdefault(inner, []).append(str(r.get("id") or ""))
        elif r:
            groups.setdefault("", []).append(str(r))
    out = []
    for inner, ids in groups.items():
        ids = list(dict.fromkeys(i for i in ids if i))
        shown = ", ".join(ids[:limit]) + (f" (+{len(ids) - limit} more)" if len(ids) > limit else "")
        out.append(f"{shown} ({inner})" if shown and inner else (shown or inner))
    return "; ".join(x for x in out if x)


def _quoted(items):
    """[(text, ref)] of evidence items {text, ref}."""
    return [(str(x.get("text")).strip(), x.get("ref")) for x in items or [] if isinstance(x, dict) and str(x.get("text") or "").strip()]


def _checked_overview(d):
    u = d.get("understanding")
    if isinstance(u, dict) and u.get("checkedBy") and isinstance(u.get("projectOverview"), dict) and u["projectOverview"].get("text"):
        return u["projectOverview"]
    return None


def _purpose(d):
    ov = d.get("featureOverview") if isinstance(d.get("featureOverview"), dict) else {}
    dp = d.get("documentPurpose") if isinstance(d.get("documentPurpose"), dict) else {}
    got = _quoted((ov.get("applicationPurpose") or {}).get("evidence")) or _quoted(dp.get("whyBuilt"))
    if got:
        return ["Project purpose", " ".join(t for t, _ in got), _refs([r for _, r in got])]
    objectives = _quoted((ov.get("businessObjectives") or {}).get("evidence")) or _quoted(dp.get("expectedOutcome"))
    if objectives:                                                       # the purpose itself is not stated: say so, then quote what the sources do state
        return ["Project purpose", NS + " Business objectives the sources state: " + "; ".join(t for t, _ in objectives), _refs([r for _, r in objectives])]
    return ["Project purpose", NS, ""]


def _built(d):
    dp = d.get("documentPurpose") if isinstance(d.get("documentPurpose"), dict) else {}
    got = _quoted(dp.get("whatIsBuilt"))
    if got:
        return ["What is being built", " ".join(t for t, _ in got), _refs([r for _, r in got])]
    po = _checked_overview(d)
    if po:
        return ["What is being built", str(po["text"]) + " (written explanation, checked against the sources)", _refs(po.get("refs") or [])]
    return ["What is being built", NS, ""]


def _app_type(d):
    """The kind of application, only when a statement of the sources names it ("a web application", "a mobile app", "a REST API"): quoted with its reference, never guessed."""
    for e in d.get("inventory") or []:
        if not isinstance(e, dict):
            continue
        m = _APP_KIND.search(str(e.get("originalText") or ""))
        if m:
            ref = dict(e.get("ref") or {}, id=e.get("bizId") or e.get("id"), source=e.get("source"))
            return ["Application type", f'{m.group(0)} (the sources say: "{str(e["originalText"]).strip()[:200]}")', _ref(ref)]
    return ["Application type", NS, ""]


def _features(d):
    """The features that hold requirements. A grouping with none (a section such as "In-Scope Features" that only lists names) is counted, not listed: it builds nothing by itself."""
    allf = [f for f in d.get("features") or [] if isinstance(f, dict) and f.get("kind") != "general" and f.get("name")]
    feats = [f for f in allf if f.get("requirementIds")]
    if not feats:
        return ["Major features", NS, ""]
    text = "; ".join(f'{f["name"]} ({len(f["requirementIds"])} requirement(s))' for f in feats[:MAX_ITEMS])
    if len(feats) > MAX_ITEMS:
        text += f"; and {len(feats) - MAX_ITEMS} more"
    empty = len(allf) - len(feats)
    if empty:
        text += f". {empty} more section(s) grouped as features hold no requirement and are not listed"
    srcs = sorted({s for f in feats for s in f.get("sources") or [] if isinstance(s, str)})
    return ["Major features", f"{len(feats)} feature(s): {text}", "; ".join(srcs) + (f"; {DISC_SHEET}" if srcs else DISC_SHEET)]


def _by_class(d):
    out = {}
    for r in d.get("requirements") or []:
        if isinstance(r, dict):
            out[r.get("primaryClass")] = out.get(r.get("primaryClass"), 0) + 1
    return out


def _ui(d, cls):
    screens = [s.get("name") for s in d.get("uiScreens") or [] if isinstance(s, dict) and s.get("name")]
    n = cls.get("UI / Frontend", 0)
    if not n and not screens:
        return ["Frontend / UI requirements", NS, ""]
    parts = [f"{n} UI / frontend requirement(s)"]
    if screens:
        parts.append(f"{len(screens)} screen(s): " + ", ".join(screens[:MAX_ITEMS]) + (f" and {len(screens) - MAX_ITEMS} more" if len(screens) > MAX_ITEMS else ""))
    return ["Frontend / UI requirements", "; ".join(parts), DISC_SHEET]


def _backend(d, cls):
    integ = [i for i in d.get("integrations") or [] if isinstance(i, dict)]
    counts = [(cls.get("Backend", 0), "backend"), (cls.get("Integration", 0), "integration"), (cls.get("Data", 0), "data"), (cls.get("Security", 0), "security")]
    parts = [f"{n} {label} requirement(s)" for n, label in counts if n]
    if integ:
        parts.append(f"{len(integ)} integration point(s) named")
    if not parts:
        return ["Backend, API and integration requirements", NS, ""]
    return ["Backend, API and integration requirements", "; ".join(parts), DISC_SHEET]


def _gaps(d):
    areas = [a for a in ((d.get("coverage") or {}).get("areas") or []) if isinstance(a, dict) and a.get("area")]
    say = {"Not Specified": "Not specified in the sources", "Partially Covered": "Partly specified", "Unable to Assess": "Could not be assessed from the inputs"}
    parts = []
    for status, label in say.items():
        names = [a["area"] for a in areas if a.get("status") == status]
        if names:
            parts.append(f"{label}: {', '.join(names)}")
    dp = d.get("documentPurpose") if isinstance(d.get("documentPurpose"), dict) else {}
    if dp.get("missing"):
        parts.append("The sources do not state: " + ", ".join(dp["missing"]))
    if not parts:
        return ["Gaps and unspecified details", "None recorded: every area the Discovery output measures is covered." if areas else NS, DISC_SHEET if areas else ""]
    return ["Gaps and unspecified details", ". ".join(parts) + ".", "Requirements Discovery: coverage by area"]


def _decisions(d):
    """Roles the sources suggest but nobody confirmed. The question count of the whole run is the Open Questions row, from the consolidated register: Discovery's own pre-register
    counts are not repeated, so the sheet never shows two different question totals."""
    rows = []
    assumed = [a.get("name") for a in d.get("assumedActors") or [] if isinstance(a, dict) and a.get("name")]
    dp = d.get("documentPurpose") if isinstance(d.get("documentPurpose"), dict) else {}
    derived = [u.get("role") for u in dp.get("intendedUsers") or [] if isinstance(u, dict) and u.get("basis") == "derived" and u.get("role")]
    roles = list(dict.fromkeys(assumed + derived))
    if roles:
        rows.append(["Roles assumed, not confirmed", f"{len(roles)}: " + ", ".join(roles) + " (each is asked on the Consolidated Open Questions sheet)", DISC_SHEET])
    return rows                                                          # how many questions, of which kinds: the Open Questions row, from the consolidated register only (one count)


def project_rows(d):
    """(parts 1 to 7, the Discovery rows of part 8), each row [part, content, source]. ([], []) when the run has no Discovery output (the Summary then starts with the QA outcome)."""
    if not isinstance(d, dict) or not d:
        return [], []
    cls = _by_class(d)
    return [_purpose(d), _built(d), _app_type(d), _features(d), _ui(d, cls), _backend(d, cls), _gaps(d)], _decisions(d)


def requirement_count(d, record_summary, sheet_rows=None):
    """ONE requirement count, the denominator coverage is measured against, and the line that explains the other counts a reader meets (RR-013). The traceability record's
    denominator wins when the run has one; else the Discovery output's own requirement count, which the record counts by the same rule. None when neither exists."""
    s = record_summary or {}
    sm = (((d or {}).get("clarification") or {}).get("summary") or {}) if isinstance(d, dict) else {}
    if s.get("sourceRequirements"):
        n, basis = s["sourceRequirements"], (s.get("denominator") or {}).get("text") or ""
    elif sm.get("requirements") is not None:
        n, basis = sm["requirements"], ""
    else:
        return None
    parts = []
    if sm.get("statements") is not None:
        parts.append(f"{sm['statements']} statement(s) read from the sources")
    parts.append(f"{n} of them are requirements (the figure every coverage line uses as its denominator)")
    if sm.get("atomicRequirements") is not None and sm["atomicRequirements"] != n:
        parts.append(f"a requirement that holds several obligations is split, giving {sm['atomicRequirements']} single requirements")
    if sheet_rows is not None and sheet_rows != sm.get("atomicRequirements", n):
        parts.append(f"the {DISC_SHEET} lists {sheet_rows} rows (single requirements, plus screens and controls, without the roles table)")
    other = [f"{sm[k]} {label}" for k, label in (("acceptanceCriteria", "acceptance criteria"), ("userStories", "user stories"), ("backgroundStatements", "other statements")) if sm.get(k)]
    if other:
        parts.append("not counted as requirements: " + ", ".join(other))
    text = f"{n}. " + "; ".join(parts) + "."
    if basis:
        text += f" Traceability basis: {basis}."
    return ["Requirements", text, "Traceability record" if s.get("sourceRequirements") else "Requirements Discovery"]
