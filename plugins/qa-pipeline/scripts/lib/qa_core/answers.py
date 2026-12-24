"""Answers a person recorded in a run, by question id: the one shared reader for the hand-off, the engines and the report.

A question is answered in the run with `workflow ask --context '<question id>: ...'` followed by `workflow go --answer`. This module reads those pairs back:
the latest real answer for each question id named at the START of the prompt's context. A control word, a pause or a "keep it open" is not an answer.
Nothing here changes the run; `apply` marks the questions of a skill's output (a new document, before it is written) and never deletes one.
"""
import re

QUESTION_ID = re.compile(r"^\s*([A-Z]{1,6}-\d{1,4})\b")
NOT_AN_ANSWER = re.compile(r"(?i)^\s*(go ahead|skip|finish|cancel|stop|pause|keep (?:it |all |them )?open|continue)\b")


def recorded(st, skills=None):
    """{question id: {answer, skill, prompt, at}} from a loaded run record: the latest real answer per id. `skills` limits it to those skills' prompts."""
    hist = st.get("history") or []
    given = {h.get("prompt"): h for h in hist if h.get("event") == "go_ahead" and h.get("prompt")}
    out = {}
    for h in hist:
        if h.get("event") != "ask" or h.get("approval") or (skills is not None and h.get("skill") not in skills):
            continue
        m = QUESTION_ID.match(str(h.get("context") or ""))
        g = given.get(h.get("prompt"))
        if not m or g is None:
            continue
        ans = str(g.get("answer") or "").strip()
        if not ans or NOT_AN_ANSWER.match(ans):
            continue
        out[m.group(1)] = {"answer": ans, "skill": h.get("skill"), "prompt": h.get("prompt"), "at": g.get("at") or ""}
    return out


def apply(doc, answers):
    """Marks every question of `doc` whose id has a recorded answer: status 'answered', the answer and where it was recorded. Returns the ids marked.
    Looks in the top-level `openQuestions` and in `clarification.openQuestions`; a question is never removed and its other fields are kept."""
    if not isinstance(doc, dict) or not answers:
        return []
    marked = []
    lists = [doc.get("openQuestions")] + [((doc.get("clarification") or {}) if isinstance(doc.get("clarification"), dict) else {}).get("openQuestions")]
    for qs in lists:
        for q in qs if isinstance(qs, list) else []:
            if not isinstance(q, dict):
                continue
            a = answers.get(str(q.get("id") or "")) or answers.get(str(q.get("followUpOf") or ""))
            if not a:
                continue
            q["status"] = "answered"
            q["answer"] = a["answer"]
            q["answerRecorded"] = {"skill": a["skill"], "prompt": a["prompt"], "at": a["at"], "channel": "recorded in the run"}
            marked.append(q.get("id"))
    if marked:
        doc.setdefault("answersApplied", {"count": 0, "ids": [], "note": "answers recorded in the run for these question ids; the questions are kept, marked answered"})
        ids = list(dict.fromkeys(doc["answersApplied"]["ids"] + marked))
        doc["answersApplied"].update(count=len(ids), ids=ids)
    return marked
