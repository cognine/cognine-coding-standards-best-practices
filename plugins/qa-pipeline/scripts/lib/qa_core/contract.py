"""The one skill contract: reads scripts/skills_contract.json and answers every question about skill order, IDs, names,
prerequisites and E2E requirement. state.py, recommend.py, discover_inputs.py and build_run_report.py take their lists from here;
nothing else keeps its own copy. Legacy skill IDs (the four renamed ones) resolve to their current ID through `canonical`.
"""
import json
import os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "skills_contract.json")
with open(_PATH, encoding="utf-8") as _h:
    _DOC = json.load(_h)

SKILL_LIST = sorted(_DOC["skills"], key=lambda s: s["order"])
BY_ID = {s["id"]: s for s in SKILL_LIST}
ORDER = [s["id"] for s in SKILL_LIST]
TITLES = {s["id"]: s["title"] for s in SKILL_LIST}
NAMES = {s["id"]: s["name"] for s in SKILL_LIST}
ACCEPTS = {s["id"]: set(s["acceptedTypes"]) for s in SKILL_LIST}
MANDATORY = [s["id"] for s in SKILL_LIST if s["e2eRequired"]]
PRODUCES = {s["id"]: set(s.get("producesTypes", [])) for s in SKILL_LIST}
MODES = {s["id"]: list(s.get("modes", [])) for s in SKILL_LIST}
VALIDATE_AGAINST = {s["id"]: set(s.get("validateAgainst", [])) for s in SKILL_LIST}
MODE_CATALOG = _DOC.get("modeCatalog", {})
ALIASES = {alias: s["id"] for s in SKILL_LIST for alias in s.get("legacyAliases", [])}


TRACE_CONFIG = _DOC.get("traceability", {})
TRACE_SPEC = {s["id"]: s["traceability"] for s in SKILL_LIST if s.get("traceability")}
TRACE_PRODUCERS = [s["id"] for s in SKILL_LIST if (s.get("traceability") or {}).get("role") == "producer"]   # the ONE list of skills whose output joins the traceability record
TRACE_MIN_PRODUCERS = int(TRACE_CONFIG.get("minProducers", 2))


def milestones(skill):
    """The declared operational milestones of a skill (skills_contract.json `milestones`): [{key, label}]. Operations, not reasoning."""
    return [dict(m) for m in (BY_ID.get(canonical(skill)) or {}).get("milestones", [])]


# Optional readable representations (CSV / Markdown / Word) of a skill's output: `formats` says whether the skill's output is converted at all (the Playwright suite zip is not), and
# `canonical` lists, in order of preference, the file-name patterns of the ONE registered output they are made from (Test Failure Analysis: its one execution report).
REPRESENTATIONS = {s["id"]: {"formats": bool((s.get("representations") or {}).get("formats")), "canonical": list((s.get("representations") or {}).get("canonical") or [])} for s in SKILL_LIST}


def canonical_output(skill, artifacts):
    """The artifact record (of `artifacts`, in registration order) whose readable representations are written: the newest file matching the skill's first `canonical`
    pattern that has a match, or None when the skill has none or is not converted."""
    import fnmatch
    spec = REPRESENTATIONS.get(canonical(skill)) or {}
    if not spec.get("formats"):
        return None
    for pat in spec.get("canonical", []):
        hits = [a for a in artifacts if fnmatch.fnmatch(os.path.basename(str(a.get("path", ""))).lower(), pat.lower())]
        if hits:
            return hits[-1]
    return None


DEFAULT_VIEW = {"budgetChars": 24000, "prefer": ["heading", "row", "comment", "dependency", "text"]}


def view_profile(skill):
    """What `view` should favour for a skill and its default character budget (optional `view` key of the skill in skills_contract.json;
    QA_VIEW_BUDGET_CHARS overrides the budget for every skill)."""
    import os
    spec = BY_ID.get(canonical(skill)) or {}
    prof = {**DEFAULT_VIEW, **(spec.get("view") or {})}
    try:
        prof["budgetChars"] = int(os.environ.get("QA_VIEW_BUDGET_CHARS") or prof["budgetChars"])
    except ValueError:
        pass
    return prof


def canonical(skill):
    """Current ID for a current or legacy skill ID; unknown IDs come back unchanged (the caller rejects them)."""
    return ALIASES.get(skill, skill)


def live_inputs(inputs):
    """The inputs that count: a removed input (kept in the run record for history) and a duplicate of another input (the same source supplied twice)
    are neither shown nor counted, so a duplicate can never satisfy a prerequisite that needs two different inputs."""
    return [i for i in (inputs or []) if isinstance(i, dict) and not i.get("removed") and not i.get("duplicateOf")]


def usable(item):
    """An input counts only when the backend actually read it (never a URL that was not opened, never an unanalysed image)."""
    if item.get("urlStatus"):
        return item["urlStatus"] in ("UI_EXTRACTED", "ANALYSIS_COMPLETED")
    return item.get("status") == "EXTRACTED"


# What an earlier phase of THIS run produces, as an input type for Requirements Traceability (the only skill that compares two artifacts of one run).
# Scenarios and test cases are two different hand-off types (a scenario output must never take the slot of the test cases).
GENERATED_TYPE = {"requirements-analysis": "specification", "user-story-finalization": "user-stories", "test-scenario-design": "test-scenario",
                  "test-case-generation": "test-cases", "test-data-generation": "test-data", "playwright-generation": "playwright-tests"}


def run_inputs(skill, inputs, skills):
    """The workflow's inputs plus, for Requirements Traceability only, the artifacts that COMPLETED phases of the same run recorded.
    Each must still exist on disk; one per artifact type; artifacts of other (historical) runs are never considered."""
    inputs = live_inputs(inputs)
    if canonical(skill) != "requirements-traceability":
        return inputs
    seen = set()
    for name, s in (skills or {}).items():
        typ = GENERATED_TYPE.get(name)
        if typ and typ not in seen and isinstance(s, dict) and s.get("state") == "COMPLETED" \
                and any(os.path.isfile(a.get("path", "")) for a in s.get("artifacts", [])):
            seen.add(typ)
            inputs.append({"name": f"{name} output (this run)", "artifactType": typ, "status": "EXTRACTED", "generated": True})
    return inputs


def already_produced(skill, inputs):
    """True when at least one usable, classified input is already the kind of artifact the skill itself produces (for example test cases given to Test Case
    Generation, alone or together with requirements). The contract records what a skill accepts AND what it produces, so this can be noticed and the user
    asked (review and give feedback, refine, or generate new) instead of silently generating again."""
    spec = BY_ID[canonical(skill)]
    made = PRODUCES.get(spec["id"], set())
    ok = [i for i in (inputs or []) if isinstance(i, dict) and i.get("artifactType") and usable(i) and i["artifactType"] in spec["acceptedTypes"]]
    return bool(made) and bool(spec.get("modes")) and any(i["artifactType"] in made for i in ok)


def mode_options(skill):
    """The answers offered for a skill whose input is already its own output: [{key, label, description}] in contract order."""
    return [{"key": k, **MODE_CATALOG.get(k, {"label": k, "description": ""})} for k in MODES.get(canonical(skill), [])]


def mode_label(skill, mode):
    """The user-facing label of a recorded mode (None when no mode was chosen)."""
    return MODE_CATALOG.get(mode, {}).get("label", mode) if mode else None


def prerequisite_status(skill, inputs, mode=None):
    """('READY' | 'NEEDS INPUT' | 'NEEDS CLARIFICATION' | 'BLOCKED', detail). The same rule for individual and E2E execution.
    NEEDS INPUT: no inputs are recorded yet (the coordinator collects them, then checks again), or the chosen mode needs a further input.
    NEEDS CLARIFICATION: some input is already this skill's own output (alone or with other sources) and no mode (validate = review and give feedback / refine / generate / duplicate check) has been chosen: ask the user.
    BLOCKED: inputs are recorded and the usable ones cannot satisfy the skill."""
    spec = BY_ID[canonical(skill)]
    inputs = [i for i in (inputs or []) if isinstance(i, dict) and i.get("artifactType")]   # only inputs the resolver classified can judge a prerequisite
    hint = f" {spec['evidenceHint']}" if spec.get("evidenceHint") else ""          # what acceptable evidence looks like, for the skills where people ask
    if not inputs:
        return "NEEDS INPUT", f"Provide: {spec['requires'][0].lower()}{spec['requires'][1:]}.{hint}"
    ok = [i for i in inputs if usable(i) and i.get("artifactType") in spec["acceptedTypes"]]
    if len(ok) >= spec["minInputs"]:
        if already_produced(skill, inputs) and not mode:
            labels = ", ".join(o["label"] for o in mode_options(skill))
            return "NEEDS CLARIFICATION", (f"The supplied input is already {', '.join(sorted(PRODUCES[spec['id']]))}, which is what {spec['name']} produces. "
                                           f"Ask the user what to do: {labels}.")
        against = VALIDATE_AGAINST.get(spec["id"], set())
        if mode == "validate" and against and not [i for i in ok if i["artifactType"] in against and i["artifactType"] not in PRODUCES.get(spec["id"], set())]:
            return "NEEDS INPUT", f"Review needs {', '.join(sorted(against))} to check the supplied {', '.join(sorted(PRODUCES[spec['id']]))} against; none was supplied."
        return "READY", ""
    return "BLOCKED", f"{spec['name']} needs {spec['minInputs']} usable input(s) of: {', '.join(spec['acceptedTypes'])}; found {len(ok)}.{hint}"
