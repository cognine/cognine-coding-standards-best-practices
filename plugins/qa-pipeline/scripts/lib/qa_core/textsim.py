"""Neutral text-comparison helpers: how alike two pieces of text are, which numbers they contain, whether they contain a negation.

These are ordinary technical utilities. They hold NO skill logic: what counts as a duplicate, a conflict or an overlap, and what to do about it, belongs to the skill that
asks (Deduplication Validation for its findings, Requirements Discovery for its own cross-statement checks). Importing this module never couples one skill to another.
"""
import difflib
import re

from .model import norm

NUM = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|ms|s|sec|seconds|min|minutes|hours|days|chars?|characters|mb|kb|gb|px)?\b", re.I)
NEG = re.compile(r"\b(not|no|never|cannot|can't|without|invalid|fail|fails|reject|rejected|error)\b", re.I)
COMMENT_HEAD = re.compile(r"^\s*\[Document comment[^\]]*(?:\]|$)\s*")      # (a title cut at 80 characters can end inside it) the attribution a document reader puts before a review comment: who, when, which comment it answers


def strip_comment_head(t):
    """A review comment's own words, without the attribution wrapper (author, date, comment number, quoted anchor): the wrapper is provenance, not content to compare."""
    return COMMENT_HEAD.sub("", str(t or ""))


def tokens(s):
    """The set of normalised words of a text."""
    return set(norm(s).split())


def similarity(a, b):
    """0.0 to 1.0: the larger of word overlap and a blend of word overlap and sequence ratio (the sequence ratio is skipped for long texts)."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    jac = len(ta & tb) / len(ta | tb)
    seq = difflib.SequenceMatcher(None, norm(a), norm(b)).ratio() if len(a) + len(b) < 4000 else jac
    return round(max(jac, 0.5 * jac + 0.5 * seq), 3)


# --- meaning-level comparison (plain standard library): normalised phrases, synonyms, stemming, no stop/template words -------------------------------
_PHRASES = [
    (r"\b(?:without|lacking|lacks|having no|has no|with no)\s+(?:the\s+)?(?:permissions?|authori[sz]ation|access|rights?|privileges?)\b\b", "unauthorized"),
    (r"\bnot\s+(?:authori[sz]ed|permitted|allowed|entitled)\b\b", "unauthorized"),
    (r"\b(?:can\s?not|can't|unable to|not able to|is not allowed to|are not allowed to|isn't able to|may not|must not|is not permitted to)\b\b", "cannot"),
    (r"\b(?:sign|log)(?:s|ged|ging)?\s*[- ]?\s*(?:in|on)\b|\blogin\b|\bsignin\b\b", "login"),
    (r"\b(?:user\s?name|email)\s+and\s+password\b|\bcredentials?\b\b", "credential"),
    (r"\b(?:correct|right|proper|genuine)\b\b", "valid"),
    (r"\b(?:wrong|bad|incorrect|malformed)\b\b", "invalid"),
]
_SYN = {w: c for c, ws in {
    "succeed": "succeeds succeed successful successfully success passes pass accepted accepts accept allowed allows allow permitted",
    "reject": "rejects reject rejected refuse refuses refused deny denies denied block blocks blocked prevent prevents prevented disallow disallowed forbidden refused",
    "enter": "record records recorded enter enters entered capture captures captured submit submits",
    "display": "show shows shown display displays displayed present presents presented visible",
    "disabled": "unavailable disabled hidden greyed grayed unselectable",
    "unauthorized": "unauthorised unauthorized",
    "authorized": "authorised authorized",
    "remove": "delete deletes deleted remove removes removed erase",
    "create": "create creates created add adds added new",
    "edit": "edit edits edited modify modifies modified update updates updated change changes changed",
}.items() for w in ws.split()}
_STOP = set("a an the of to in on for and or with by at as is are was were be been being it its this that these those from into than then when if while whether "
            "can could should would shall will may might must do does did has have had not no".split())
_TEMPLATE = set("given verify verifies verified ensure ensures check checks step steps user users system application app page screen able test case scenario expected result results "
                "should shall click open navigate ability".split())
_OUTCOME = {"succeed", "reject", "cannot", "unauthorized", "disabled", "display", "error", "fail", "invalid", "not", "never"}


def _stem(w):
    if len(w) > 4:
        for suf, rep in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
            if w.endswith(suf) and not (suf == "s" and w.endswith("ss")):
                w = w[: -len(suf)] + rep
                break
        if len(w) > 4 and w.endswith("e"):
            w = w[:-1]
        if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
            w = w[:-1]
        if len(w) > 3 and w.endswith("ll"):
            w = w[:-1]
    return w


def concepts(s, keep_outcome=True):
    """The set of meaning-bearing terms of a text: phrases and synonyms folded to one term, stems, stop words and test-template boilerplate removed."""
    t = str(s or "").lower()
    for rx, rep in _PHRASES:
        t = re.sub(rx, f" {rep} ", t)
    out = set()
    for w in re.findall(r"[a-z0-9]+", t):
        mapped = _SYN.get(w)
        w = mapped or w
        if w in _STOP or w in _TEMPLATE or len(w) < 2:
            continue
        if not mapped:
            w = _stem(w)
            w = _SYN.get(w, w)
        if keep_outcome or w not in _OUTCOME:
            out.add(w)
    return out


def semantic_similarity(a, b):
    """0.0 to 1.0 on meaning terms: Dice overlap, raised toward containment when one text is a short restatement of the other (min three terms). Paraphrases score high,
    shared template words score nothing."""
    ca, cb = concepts(a), concepts(b)
    if not ca or not cb:
        return 0.0
    inter = len(ca & cb)
    dice = 2 * inter / (len(ca) + len(cb))
    if min(len(ca), len(cb)) >= 3:
        dice = max(dice, 0.5 * (dice + inter / min(len(ca), len(cb))))
    return round(dice, 3)


_STATUS_NAME = re.compile(r"\b[A-Z][a-z]+\s+Not\s+[A-Z][a-z]+\b|\bNot\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b")
# A negation word that is part of a NAME (a status, label, field or action name) says nothing about the statement's polarity. Three name shapes, by form, never by a list of names:
#   an ALL-CAPS name ("NOT STARTED", "NO SHOW"; an emphasised modal such as "MUST NOT" is kept, it is a real negation)
#   a Title-Case name inside a sentence ("marked review Not Required"; a capital at the start of a sentence is not a name)
#   a compound joined by a hyphen, underscore or slash ("Draft-reject", "on_error", "pass/fail")
_CAPS_MODAL = r"(?:MUST|SHALL|SHOULD|MAY|CAN|WILL|DO|DOES|IS|ARE|WAS|WERE|COULD|WOULD)"
_CAPS_NAME = re.compile(rf"\b(?!{_CAPS_MODAL}\b)[A-Z][A-Z0-9]*(?:[ _-]+(?!{_CAPS_MODAL}\b)[A-Z][A-Z0-9]*)*[ _-]+(?:NOT|NO)\b(?:[ _-]+[A-Z][A-Z0-9]*)*"
                        rf"|\b(?:NOT|NO)(?:[ _-]+(?!{_CAPS_MODAL}\b)[A-Z][A-Z0-9]*)+\b")
_TITLE_NAME = re.compile(r"(?<=[a-z0-9,;:)\]] )(?:Not|No)(?:\s+[A-Z][a-z]+)+\b")
_COMPOUND_NEG = re.compile(r"\w+[-_/](?=(?:not|no|never|without|invalid|fail|fails|reject|rejected|error)\b)\w+|\b(?:not|no|never|invalid|fail|fails|reject|rejected|error)[-_/]\w+", re.I)


def strip_named_negations(s):
    """The text with every negation word that belongs to a name taken out (see the three shapes above)."""
    t = _STATUS_NAME.sub(" ", str(s or ""))
    t = _CAPS_NAME.sub(" ", t)
    t = _TITLE_NAME.sub(" ", t)
    return _COMPOUND_NEG.sub(" ", t)


def states_negation(s):
    """True when the statement itself is negative (not, never, cannot, fails, rejected ...). A negation word inside a name ("NOT STARTED", "Not Required", "Draft-reject") does not count:
    two statements that differ only in which status or name they mention are not one positive and one negative statement."""
    return bool(NEG.search(strip_named_negations(s)))


def is_negative(s):
    """True when a text states a refusal / failure. A negation inside a status, label or action name ("Review Not Started", "NOT STARTED", "Draft-reject") is not one."""
    t = strip_named_negations(s)
    t = re.sub(r"\bno\s+(?:data|values?|input)\b", " ", t, flags=re.I)
    return bool(NEG.search(t)) or bool(concepts(t) & {"cannot", "unauthorized", "reject", "disabled"})


def numbers(s):
    """The distinct numbers (with a unit when one follows) found in a text, sorted."""
    return sorted(set(m.group(0).strip() for m in NUM.finditer(s or "")))


_QUANTITY = re.compile(r"(?<![\w.-])(\d+(?:[.,]\d+)?)\s*(%|[A-Za-z]{2,})(?!\w|\.\w)")      # "2 code_review.flow_types": a row number before an identifier, not a quantity
_LABEL_BEFORE = re.compile(r"(?i)\b(stage|step|phase|level|tier|round|cycle|version|section|chapter|page|item|row|line|column|part|option)\s*(?:#|no\.?)?\s*$")     # "Stage 1 comments": the number names the stage
_NOT_A_UNIT = set("the a an and or of to is are was were be been it its this that these those from into than then when if while with by at as for in on can could should would shall will may might must do does did has have had st nd rd th".split())


def unit_values(s):
    """{unit stem: {number: "<number> <unit>" as written}} for every "<number> <unit>" in a text. The unit is whatever word follows the number, so no list of units is needed."""
    out = {}
    s = str(s or "")
    for m in _QUANTITY.finditer(s):
        unit = m.group(2).lower()
        if _LABEL_BEFORE.search(s[max(0, m.start() - 24):m.start()]):      # only the words just before the number
            continue
        if unit not in _NOT_A_UNIT:
            out.setdefault(unit.rstrip("s")[:6], {})[m.group(1).replace(",", ".")] = f"{m.group(1)} {m.group(2)}"
    return out


def unit_clash(ta, tb):
    """The values of the same unit that only one of two texts states ("100 euros" / "250 euros"), or []. Different numbers of ONE unit about one subject cannot both be the whole rule;
    different units ("30 days" / "5 files") are different measures and clash with nothing."""
    qa, qb = unit_values(ta), unit_values(tb)
    return sorted((qa[u] | qb[u])[n] for u in set(qa) & set(qb) for n in (qa[u].keys() ^ qb[u].keys()))


def clash_why(clash):
    return f"same subject, different value of the same unit ({', '.join(clash[:6])}): the statements contradict each other unless each applies to a different case; a human must decide"


def record_body(r):
    """The comparable text of a normalised record: its title, text, steps, preconditions, data and acceptance criteria."""
    return " ".join(x for x in (strip_comment_head(r["title"]), strip_comment_head(r["text"]), r["steps"], r["pre"], r["data"], r["ac"]) if x)
