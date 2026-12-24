"""Workflow coordinator: RECOMMENDS the next skill; never requires one. Every skill is selectable at any time.

Inputs: the user's request text, the artifact types the resolver found, the states of earlier skills and open questions.
The recommended order is a hint, not a dependency chain: a skill whose accepted inputs are present is always offered.
"""
import re

from . import contract

ORDER = contract.ORDER          # the canonical order, from skills_contract.json (never a second list)
TITLES = contract.TITLES
# artifact types each skill can start from (any ONE of them is enough: no previous skill output is required)
ACCEPTS = contract.ACCEPTS
# how many artifacts a skill needs before it can compare (dedup/trace work on one artifact too, but ask for a target)
# Tier 1 = the ACTION the user names (what to do with artifacts); tier 2 = the artifact NOUN (what to produce).
# An action beats a noun: "check my test cases for duplicates" is deduplication, not test-case generation.
ACTIONS = [
    (r"dedup|duplicate|redundan|overlap|quality valid", "deduplication-validation"),
    (r"traceab|coverage|rtm|map(?:ping)? (?:to|between)|\btrace\b", "requirements-traceability"),
    (r"test data|dataset|boundary data|negative data", "test-data-generation"),
    (r"playwright|automation|automate|e2e script", "playwright-generation"),
    (r"fail|allure|execution result|flaky|root cause", "test-failure-analysis"),
    (r"clarif|ambigu|missing info|open question|investigat|discover|raw requirement", "requirements-discovery"),
    (r"analy[sz]e requirement|specification|testab|completeness|non-?functional", "requirements-analysis"),
]
NOUNS = [
    (r"user stor|pbi|acceptance criteri|backlog|refine stor", "user-story-finalization"),
    (r"test scenario", "test-scenario-design"),
    (r"test cases?|testcases?", "test-case-generation"),
]
INTENTS = ACTIONS + NOUNS


def recommend(request="", artifact_types=(), states=None, open_questions=0):
    """Returns {'next': skill|None, 'ranked': [{skill, title, reason}], 'notes': [...]}."""
    states = states or {}
    types = set(artifact_types)
    ranked, seen = [], set()

    def add(skill, reason):
        if skill in seen or states.get(skill) in ("COMPLETED", "SKIPPED") and not _named(request, skill):
            return
        seen.add(skill)
        ranked.append({"skill": skill, "title": TITLES[skill], "reason": reason, "inputsPresent": bool(types & ACCEPTS[skill]) or not types})
    for rx, skill in ACTIONS:                      # 1. what the user asked for: actions first, then the earliest-named artifact
        if re.search(rx, request or "", re.I):
            add(skill, "you asked for it")
    hits = sorted((m.start(), skill) for rx, skill in NOUNS for m in [re.search(rx, request or "", re.I)] if m)
    for _, skill in hits:
        add(skill, "you asked for it")
    if open_questions:                              # 2. missing information comes before building on it
        add("requirements-discovery", f"{open_questions} open question(s) remain")
    last = max((ORDER.index(s) for s, v in states.items() if v == "COMPLETED" and s in ORDER), default=-1)
    for skill in ORDER[last + 1:]:                  # 3. the next logical skill whose inputs are present
        if not types or types & ACCEPTS[skill]:
            add(skill, "next in the recommended order and its inputs are available" if types else "next in the recommended order")
    for skill in ORDER:                             # 4. everything else with usable inputs stays selectable
        if types & ACCEPTS[skill]:
            add(skill, "your inputs can be used by this skill")
    ranked = [r for r in ranked if r["inputsPresent"]] or ranked
    notes = []
    for r in ranked:                                # an input that is already this skill's own output: say so and offer the other routes
        made = contract.PRODUCES.get(r["skill"], set())
        usable_types = types & ACCEPTS[r["skill"]]
        if made and contract.MODES.get(r["skill"]) and usable_types & made:
            r["alreadyProduced"] = True
            r["routes"] = contract.mode_options(r["skill"])
            r["reason"] += "; note: your input is already this skill's output, so ask whether to review and give feedback, refine or generate new"
            notes.append(f"{r['title']}: the supplied input includes {', '.join(sorted(usable_types & made))}, which this skill produces. Ask the Mode question ({', '.join(o['label'] for o in r['routes'])}) before running it.")
    if types and not ranked:
        notes.append("none of the supplied inputs fits a QA skill: provide requirements, stories, test cases, data or a UI link")
    if "playwright-generation" in seen and "ui-design" in types and "test-cases" not in types:
        notes.append("Playwright can be generated directly from UI input; selectors stay UNVERIFIED unless taken from real browser evidence")
    return {"next": ranked[0]["skill"] if ranked else None, "ranked": ranked, "notes": notes,
            "note": "Recommendation only: any listed skill can be run on its own."}


def _named(request, skill):
    return skill.replace("-", " ") in (request or "").lower()


