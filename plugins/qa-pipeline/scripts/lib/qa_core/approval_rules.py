"""Approval rules, in one place (the policy table is in scripts/ORCHESTRATION-REFERENCE.md): who is recorded as the approver and which decision an answer stands for. No name is asked for or typed: the person presses Approve and the session user is recorded.
Nothing here touches a run; state.py calls these when an approval prompt is answered."""
import re


def _state_error():
    from .state import StateError                       # imported when needed: state.py imports this module, so a top-level import would be circular
    return StateError


PLACEHOLDER_NAME_WORDS = {"user", "me", "admin", "administrator", "test", "tester", "testing", "unknown", "n/a", "na", "none", "null", "tbd", "anonymous", "guest", "approver", "name",
                          "fullname", "sample", "dummy", "demo", "fake", "placeholder", "qa", "xxx", "asdf", "first", "last", "firstname", "lastname", "someone", "nobody"}


def session_user():
    """The operating-system user of the session that recorded an answer: evidence of the session, never proof of who the person is."""
    import getpass
    try:
        return getpass.getuser()
    except Exception:                                              # noqa: BLE001 - the environment may not know a user
        return ""


def resolve_approver(name=None):
    """Who is recorded as the approver. Nobody is asked to type a name: when none is given (the normal case) the session user is recorded. A name given on purpose is kept as given."""
    return (name or "").strip() or session_user() or "session user"


def approver_identity(name):
    """What the environment can say about WHO approved. The recorded name is the session user unless one was given on purpose; it is never authenticated here."""
    import platform
    given = bool((name or "").strip())
    return {"displayName": resolve_approver(name), "identity": "name given with the decision; not authenticated" if given else "session user; not authenticated", "verified": False,
            "sessionOsUser": session_user(), "sessionHost": platform.node(),
            "note": "the session's OS user is whoever runs Claude Code; it does not prove who pressed Approve"}


def approver_name_problem(name):
    """No approver name is required any more, so nothing is refused for its name. Kept so older callers keep working."""
    return ""


APPROVE_RX = re.compile(r"(?i)^\s*approve(d)?\b")
DECISION_RX = (("Rejected", re.compile(r"(?i)^\s*reject(ed)?\b")),
               ("Changes requested", re.compile(r"(?i)^\s*(changes requested|needs? changes|request(ed)? changes|changes needed)\b")),
               ("Draft", re.compile(r"(?i)^\s*(keep as draft|keep draft|draft|not approved)\b")))

APPROVAL_OPTIONS = ("Approve", "Keep as draft", "Changes requested")       # what an approval offers in the question dialog when `workflow ask` named no options (the dialog needs at least two)
_DECISION_LABELS = {"approve": "Approved", "approved": "Approved", "keep as draft": "Draft", "keep draft": "Draft", "draft": "Draft", "reject": "Rejected", "rejected": "Rejected",
                    "changes requested": "Changes requested", "request changes": "Changes requested", "needs changes": "Changes requested", "changes needed": "Changes requested"}


def prompt_options(prompt):
    """The options to offer for an open prompt: its own, or the standard decisions for an approval that was asked without any."""
    return list(prompt.get("options") or (APPROVAL_OPTIONS if prompt.get("approval") else ()))


def decision_of_label(label):
    """The decision a dialog label stands for, or None. The WHOLE label must be a decision: 'Approve but fix story 3' is not an approval."""
    return _DECISION_LABELS.get(re.sub(r"\s+", " ", str(label or "")).strip().rstrip(".!").lower())


def approval_decision(answer, explicit, approver):
    """The decision an answer to an approval prompt stands for: Approved | Rejected | Changes requested | Draft. Only an explicit approval is an approval: Go Ahead,
    silence, a skip or any other text is refused, never read as approval. Approve is the word Approve (or the decision Approved); an empty answer is refused."""
    if explicit:
        key = str(explicit).strip().lower()
        for label, rx in (("Approved", APPROVE_RX),) + DECISION_RX:
            if rx.match(key) or key == label.lower():
                return label
        raise _state_error()(f"unknown decision '{explicit}': use Approved, Rejected, Changes requested or Draft")
    a = (answer or "").strip()
    if a == "":
        raise _state_error()("an approval needs an explicit decision: press Approve (answer Approve), or answer Changes requested, Reject or Keep as draft. A name or --approver alone is never an approval. Nothing was approved.")
    if APPROVE_RX.match(a):
        return "Approved"
    for label, rx in DECISION_RX:
        if rx.match(a):
            return label
    raise _state_error()(f"'{a[:40]}' is not an approval decision (a name is never an approval): answer Approve, Changes requested, Reject or Keep as draft. Nothing was approved.")
