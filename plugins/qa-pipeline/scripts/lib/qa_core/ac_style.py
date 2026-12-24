"""How acceptance criteria are written: BDD (Given / When / Then) or functional points, as the person chose when User Story Generation started (decided 16 Dec 2026).

One rule for every producer and reader: the story engine records the chosen style and writes each criterion in it (`styled`), and the run report renders the same text. Nothing is
invented: a criterion is only re-arranged from its own wording. A Given, When or Then part exists only when the criterion's wording gives it; a statement with no condition and no
action becomes a Then line alone in BDD style (never a made-up Given or When), and stays the statement itself as a functional point.
"""
import re

STYLES = ("bdd", "functional")
LABELS = {"bdd": "BDD (Given / When / Then)", "functional": "Functional points"}
QUESTION = "How should the acceptance criteria be written?"
CONTEXT = "acceptance-criteria-style"          # the clarification context of the question: asked once per run (workflow ask --context)
MISSING = "[MISSING: acceptance criteria]"

_CHECKBOX = re.compile(r"^\s*(?:\[\s*[xX✓✔]?\s*\]|[☐☑☒])\s*")
_KEY = re.compile(r"(?:^|(?<=[,;.])\s*|\s+)(Given/When|Given|When|Then|And)\b\s*")          # capitalised keywords only: a "when" inside a sentence is not a step
_IF_THEN = re.compile(r"^(?:if|when|whenever|once)\s+(?P<cond>.+?),\s*(?:then\s+)?(?P<res>.+)$", re.I)


def style_of(answer):
    """The style key for a recorded answer (the option label or the key itself); None for anything else, never a guess."""
    a = str(answer or "").strip().lower()
    for key, label in LABELS.items():
        if a in (key, label.lower()) or a.startswith(key):
            return key
    return None


def _clean(t):
    return _CHECKBOX.sub("", re.sub(r"\s+", " ", str(t or "")).strip())


def _part(t):
    return t.strip().strip(",;").strip()


def parts(text):
    """[(keyword, phrase)] of a criterion, in its own order: Given, When, Then (And joins the part before it). A criterion written "If X, Y" or "When X, Y" is When X / Then Y;
    a plain statement is one Then part. The words of the criterion are kept; only the keyword case and the joining commas change."""
    t = _clean(text).rstrip(".")
    if not t:
        return []
    marks = list(_KEY.finditer(t))
    if marks and not t[: marks[0].start()].strip():                    # the criterion is written in steps from its first word
        out = []
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(t)
            kw = m.group(1).lower()
            kw = "When" if kw == "given/when" else kw.capitalize()
            phrase = _part(t[m.end():end])
            if phrase:
                out.append((kw, phrase))
        if out:
            return out
    m = _IF_THEN.match(t)
    if m:
        return [("When", _part(m.group("cond"))), ("Then", _part(m.group("res")))]
    return [("Then", t)]


def _sentence(t):
    t = t.strip()
    return t if not t or t[-1] in ".!?" else t + "."


def bdd(text):
    """One criterion as BDD lines, each keyword bold (**Given** ...), one part per line."""
    return "\n".join(f"**{kw}** {phrase}" for kw, phrase in parts(text))


def functional(text):
    """One criterion as one functional point with its outcome: the conditions first, then the result ("Given X, when Y, Z."). "Given" is kept because the precondition may be a
    clause ("the queue is open") or a noun phrase ("a user who is not Lead"); "If" fits only the first."""
    ps = parts(text)
    if not ps:
        return ""
    given = [p for k, p in ps if k == "Given"]
    when = [p for k, p in ps if k == "When"]
    then = [p for k, p in ps if k in ("Then", "And")] or [ps[-1][1]]
    lead = ", ".join(x for x in ((f"given {' and '.join(given)}" if given else ""), (f"when {' and '.join(when)}" if when else "")) if x)
    out = f"{lead}, {' and '.join(then)}" if lead else " and ".join(then)
    return _sentence(out[0].upper() + out[1:])


def styled(text, style):
    """The criterion in the chosen style; the criterion as written when no style was chosen (an older output)."""
    if MISSING in str(text):
        return MISSING
    if style == "bdd":
        return bdd(text)
    if style == "functional":
        return functional(text)
    return _sentence(_clean(text))


def apply(output, style):
    """Record the chosen style on a stories output and write every criterion in it: `acceptanceCriteriaStyle` on the output, `styled` on each criterion and
    `acceptanceCriteriaStyled` on each story. The criteria's own `text` and the story's `acceptanceCriteria` are never changed (later skills read them)."""
    if style not in STYLES:
        raise ValueError(f"unknown acceptance criteria style: {style!r}")
    output["acceptanceCriteriaStyle"] = style
    for s in output.get("stories") or []:
        if not isinstance(s, dict):
            continue
        items = [i for i in (s.get("acceptanceCriteriaItems") or []) if isinstance(i, dict)]
        for i in items:
            i["styled"] = styled(i.get("text"), style)
        s["acceptanceCriteriaStyled"] = cell([i.get("text") for i in items] or [s.get("acceptanceCriteria") or MISSING], style)
    return output


def cell(texts, style):
    """All criteria of one story in one cell: functional points one per line (numbered), BDD scenarios separated by an empty line (numbered, bold)."""
    items = [t for t in (texts or []) if _clean(t)]
    if not items or all(MISSING in str(t) for t in items):
        return MISSING
    if style == "bdd":
        return "\n\n".join(f"**Scenario {i}**\n{styled(t, style)}" for i, t in enumerate(items, 1))
    return "\n".join(f"{i}. {styled(t, style)}" for i, t in enumerate(items, 1))
