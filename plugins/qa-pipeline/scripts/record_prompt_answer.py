#!/usr/bin/env python3
"""PostToolUse hook (AskUserQuestion): a person's own answer to the question dialog is recorded in the run, so an answer given in the prompt is accepted without a second step.

The hook reads the REAL tool result (the answers the person gave), finds the run's ONE open prompt and records the answer with `go_ahead(via='prompt')`. That is the same call the
pane makes for its buttons, with the channel `prompt`. The model cannot use this channel from a shell: guard_bash.py refuses a command that claims `--via prompt`, and a hook is not
something the model can call.

Which question of the dialog answers the open prompt. A run has at most ONE open prompt, so the dialog's question is matched to it by, in order:
  1. the same text (whitespace and case ignored);
  2. the same set of offered options (the dialog offered exactly the prompt's answers, so the person chose among them), when the dialog's options are known;
  3. near-identical text (one contains the other, or most of the words are shared) when the answer is one of the prompt's options.
An APPROVAL is usually asked without options, so it is matched by its decisions instead: the dialog asked this one question, or near-identical text, and offered Approve next to another decision.
Its answer must be a whole decision label (Approve, Keep as draft, Changes requested, Reject), and a question that names another file never answers it. An approval answer that cannot be recorded is
reported to the model (`not recorded`), never dropped silently.
For any other prompt the answer itself must be exactly one of the open prompt's options (a trailing " (Recommended)" is ignored); for a question without options, free text is recorded. Anything else is
left for the model to ask again: never guessed. A duplicate (the pane or the model already recorded the answer) is harmless: the backend answers `duplicate`. It never approves
anything the person did not choose and never raises into the session."""
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

_RECOMMENDED = re.compile(r"\s*\((?:recommended|default)\)\s*$", re.I)


def _norm(text):
    return re.sub(r"\s+", " ", _RECOMMENDED.sub("", str(text or ""))).strip().strip("?.!:").strip().lower()


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", _norm(text)) if len(w) > 2}


def _similar(a, b):
    """Near-identical question text: one contains the other, or they share most of their words."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= 0.6


def _answers(resp):
    """{question text: answer} from the tool result, whatever shape the host used (dict, JSON text, or text such as `"Q"="A"`)."""
    if isinstance(resp, str):
        try:
            resp = json.loads(resp)
        except ValueError:
            return {m.group(1): m.group(2) for m in re.finditer(r'"([^"]+)"\s*=\s*"([^"]*)"', resp)}
    if isinstance(resp, list):                                      # a list of content blocks: [{type: text, text: ...}]
        for item in resp:
            found = _answers(item.get("text") if isinstance(item, dict) else item)
            if found:
                return found
        return {}
    if isinstance(resp, dict):
        for key in ("answers", "result", "toolUseResult", "content", "text"):
            v = resp.get(key)
            if isinstance(v, dict) and v and all(isinstance(x, str) for x in v.values()):
                return v
            if isinstance(v, (dict, str, list)) and v is not resp:
                found = _answers(v)
                if found:
                    return found
    return {}


def _offered(payload):
    """{question text: [option labels]} the dialog offered, from the tool input (and the result, which repeats the questions)."""
    out = {}
    for src in (payload.get("tool_input"), payload.get("tool_response")):
        if isinstance(src, str):
            try:
                src = json.loads(src)
            except ValueError:
                continue
        if not isinstance(src, dict):
            continue
        for q in src.get("questions") or []:
            if isinstance(q, dict) and q.get("question"):
                out.setdefault(q["question"], [str(o.get("label") if isinstance(o, dict) else o) for o in q.get("options") or []])
    return out


def _run_file(payload):
    """The active run's record: the pointer `<root>/outputs/.active-run.json`, looked up from the session's working directory, its parents and the project directory."""
    from qa_core import active
    starts = [payload.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"), os.getcwd()]
    seen = set()
    for start in starts:
        d = os.path.abspath(start) if start else None
        while d and d not in seen:
            seen.add(d)
            cur = active.read(d)
            if cur and cur.get("active") is not False and os.path.isfile(cur["file"]):
                return cur["file"]
            parent = os.path.dirname(d)
            d = parent if parent != d else None
    return None


_FILE = re.compile(r"[\w.\-]+\.(?:json|xlsx|csv|md|docx|pdf|zip|txt)\b", re.I)
_STAMP = re.compile(r"_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$")


def _other_file(asked, p):
    """The file a dialog question names when it is NOT the one this approval is about, else ''. The approval's file may be named without its time stamp."""
    named = [n.lower() for n in _FILE.findall(str(asked))]
    path = (p.get("artifact") or {}).get("path")
    if not named or not path:
        return ""
    base = os.path.basename(path).lower()
    stem, ext = os.path.splitext(base)
    return "" if {base, _STAMP.sub("", stem) + ext} & set(named) else named[0]


def _pick_approval(p, answers, offered):
    """(the chosen label, '') for the dialog question that answers the open approval `p`; (None, why) when it was about this approval but cannot be recorded; (None, '') when it was about something else."""
    from qa_core.approval_rules import decision_of_label
    own = {_norm(o): decision_of_label(_norm(o)) for o in p.get("options") or []}      # an approval asked with its own labels keeps them

    def decision(label):
        return decision_of_label(_norm(label)) or (str(label) if _norm(label) in own else None)

    why = ""
    for asked, given in sorted(answers.items(), key=lambda qa: _norm(qa[0]) != _norm(p.get("text"))):      # the exact question first
        exact = _norm(asked) == _norm(p.get("text"))
        offers = [decision(o) for o in offered.get(asked) or []]
        is_approval = "Approved" in offers and any(o and o != "Approved" for o in offers)
        if not (exact or (_similar(asked, p.get("text")) and (is_approval or decision(given))) or (is_approval and len(answers) == 1)):
            continue
        other = "" if exact else _other_file(asked, p)
        if other:
            why = why or f"the dialog asked about {other}, but the open approval is about {os.path.basename(p['artifact']['path'])}"
            continue
        if decision(given):
            return _RECOMMENDED.sub("", str(given)).strip(), ""     # the person's own words; the backend derives the decision from them
        why = why or f"'{str(given)[:60]}' is not one of the decisions Approve, Keep as draft, Changes requested or Reject; nothing was approved"
    return None, why


def _pick(p, answers, offered):
    """(asked question, the prompt's option label or free text) for the dialog question that answers the open prompt `p`, else (None, None)."""
    opts = [str(o) for o in p.get("options") or []]
    want = {_norm(o) for o in opts}

    def label_for(given):
        if not opts:
            return str(given)
        return next((o for o in opts if _norm(o) == _norm(given)), None)

    ranked = sorted(answers.items(), key=lambda qa: (
        0 if _norm(qa[0]) == _norm(p.get("text")) else
        1 if offered.get(qa[0]) and {_norm(o) for o in offered[qa[0]]} == want else
        2 if _similar(qa[0], p.get("text")) else 3))
    for asked, given in ranked:
        exact = _norm(asked) == _norm(p.get("text"))
        same_opts = bool(opts) and bool(offered.get(asked)) and {_norm(o) for o in offered[asked]} == want
        near = bool(opts) and _similar(asked, p.get("text"))
        if not (exact or same_opts or near):
            continue
        label = label_for(given)
        if label is not None:
            return asked, label
    return None, None


def record(payload):
    from qa_core import state
    run_file = _run_file(payload)
    if not run_file:
        return "no active run"
    answers = _answers(payload.get("tool_response"))
    if not answers:
        return "no answers in the tool result"
    wf = state.Workflow(run_file)
    p = wf.load().get("prompt")
    if not p or p.get("answered") or p.get("kind") == "auth":
        return "nothing to record"
    if p.get("approval"):
        label, why = _pick_approval(p, answers, _offered(payload))
        if why:
            return f"not recorded: {why}"
    else:
        _, label = _pick(p, answers, _offered(payload))
    if label is None:
        return "nothing to record"
    try:
        if p.get("approval"):
            wf.go_ahead(p["id"], answer=label, decision=label, question_id=p.get("questionId"), via="prompt")
        else:
            wf.go_ahead(p["id"], answer=label, question_id=p.get("questionId"), via="prompt")
    except Exception as exc:                                        # a refusal (stale prompt, blockers) is the backend's answer; the model sees it at `workflow next`
        sys.stderr.write(f"prompt answer not recorded: {exc}\n")
        return f"not recorded: {exc}"
    return f"recorded {p['id']} ({label})"


LOG_MAX = 256 * 1024


def _log(line):
    """One line per hook call in ~/.qa-pipeline/logs/record_prompt_answer.log (QA_HOOK_LOG_DIR overrides the folder; bounded), so a call that records nothing, or a hook the host never calls, is visible.
    Holds the outcome only: never the answer text or the question."""
    try:
        import datetime
        d = os.environ.get("QA_HOOK_LOG_DIR") or os.path.join(os.path.expanduser("~"), ".qa-pipeline", "logs")
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, "record_prompt_answer.log")
        if os.path.exists(f) and os.path.getsize(f) > LOG_MAX:
            os.replace(f, f + ".1")
        with open(f, "a", encoding="utf-8") as h:
            h.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {line}\n")
    except OSError:
        pass


def main():
    try:
        payload = json.load(sys.stdin)
        if str(payload.get("tool_name") or "") != "AskUserQuestion":
            return 0
        note = record(payload)
        _log(f"called: {note}")
        if note.startswith("recorded"):
            msg = f"The person's answer was recorded in the run ({note}). Do not record it again; continue from `workflow next`."
        elif note.startswith("not recorded"):
            msg = f"The QA run did not accept this answer ({note[len('not recorded: '):]}). Run `workflow next` and follow it; do not record the answer from the shell."
        else:
            return 0
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))
    except Exception as exc:   # noqa: BLE001  a hook never breaks the session, but its failure is logged and reported on stderr
        _log(f"failed: {type(exc).__name__}: {exc}")
        sys.stderr.write(f"QA answer hook failed: {type(exc).__name__}: {exc}\n")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
