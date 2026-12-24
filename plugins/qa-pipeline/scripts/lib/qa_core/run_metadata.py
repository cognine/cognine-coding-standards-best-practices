"""The "Run Metadata" worksheet: the audit trail of one run, kept apart from the business content.

Five titled parts, all taken from the recorded run state (nothing is computed from worksheet text and nothing is invented):
  A. Input sources   B. Execution details   C. Phase and skill execution   D. Questions and answers history   E. Output and artifacts
No run id, no timestamps, no prompt ids and no error section: the sheet says what was read, what ran, what was asked and answered, and what was produced.
Names of the people who answered are not shown: an answer or an approval is a recorded decision, not a signature.
"""
import os
import re

TITLE, HEAD = 3, 6
NCOL = 5
WIDTHS = [26, 34, 24, 70, 40]


def _when(v):
    return str(v or "").replace("T", " ")


class _S:
    def __init__(self):
        self.rows, self.styles = [], {}

    def title(self, text):
        if self.rows:
            self.rows.append([""] * NCOL)
        self.rows.append([text] + [""] * (NCOL - 1))
        self.styles[len(self.rows)] = TITLE

    def table(self, head, body, empty="None recorded."):
        self.rows.append(list(head) + [""] * (NCOL - len(head)))
        self.styles[len(self.rows)] = HEAD
        for r in body or [[empty]]:
            self.rows.append([("" if c is None else c) for c in r] + [""] * (NCOL - len(r)))


def _renumber(text, ids):
    """The question ids a skill wrote in a prompt (CQ-01, CQ-03 to CQ-19) become the numbers the Open Questions sheet shows (Q10, Q4 to Q21)."""
    if not ids:
        return text

    def runs(nums):
        nums = sorted(set(nums))
        out, i = [], 0
        while i < len(nums):
            j = i
            while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                j += 1
            out.append(f"Q{nums[i]}" if j == i else (f"Q{nums[i]} and Q{nums[j]}" if j == i + 1 else f"Q{nums[i]} to Q{nums[j]}"))
            i = j + 1
        return ", ".join(out)

    def span(m):
        pre = m.group(1)
        lo, hi = int(m.group(2)), int(m.group(4))
        got = [int(v) for k, v in ids.items() if k.startswith(pre) and re.fullmatch(r"\d+", k[len(pre):]) and lo <= int(k[len(pre):]) <= hi]
        return runs(got) if got else m.group(0)
    text = re.sub(r"\b([A-Z]{1,3}-)(\d+) to ([A-Z]{1,3}-)(\d+)", span, str(text))
    return re.sub(r"\b[A-Z]{1,3}-\d+\b", lambda m: f"Q{ids[m.group(0)]}" if m.group(0) in ids else m.group(0), text)


def _label(v):
    return str(v or "").replace("_", " ").capitalize()


def _kind(i):
    loc = str(i.get("location") or "")
    if loc.startswith(("http://", "https://")):
        return "Live application (link)", "Web page"
    if i.get("artifactType") == "ui-design":
        return "UI evidence (read from the live application)", "JSON evidence file"
    return {"requirements": "Requirements document"}.get(i.get("artifactType"), str(i.get("artifactType") or "")), str(i.get("format") or "").upper()


def _input_status(i):
    """A removed, replaced or duplicate input stays listed (history is truthful) but is never shown as an ordinary one: it did not count in the run."""
    if i.get("removed"):
        return "Removed (not used)" if not i.get("replacedBy") else f"Removed, replaced by {i['replacedBy']} (not used)"
    if i.get("replacedBy"):
        return f"Replaced by {i['replacedBy']} (not used)"
    if i.get("duplicateOf"):
        return f"Excluded: duplicate of {i['duplicateOf']}"
    return "Used"


def build(st, order, skills, arts, names, load, numbers=None, execution_rows=None):
    """-> (sheet name, rows, widths, chart, opts). `names` maps a skill id to its display name; `load` reads a JSON file. `execution_rows` ([field, value]) are the run's execution and
    audit facts the Summary refers to instead of repeating (scope, output formats, which skills ran, evidence checks): they join part B."""
    s = _S()
    hist = st.get("history", [])
    ev = lambda *n: [h for h in hist if h.get("event") in n]
    s.title("A. Input sources")
    s.table(["Input ID", "File or link", "Type", "Format", "Status"],
            [[i.get("id"), i.get("name"), *_kind(i), _input_status(i)] for i in st.get("inputs", []) if isinstance(i, dict)], "No input was recorded.")
    s.title("B. Execution details")
    prj = st.get("project") or {}
    s.table(["Field", "Value"], [["Execution mode", {"e2e": "End to end", "individual": "Individual skill"}.get(st.get("mode"), st.get("mode"))], ["Execution status", _label(st.get("status"))],
                                 ["Started", _when(st.get("createdAt"))], ["Last update", _when(st.get("updatedAt"))], ["Project", prj.get("name")], ["Workflow configuration (skill order)", ", ".join(names.get(n, n) for n in order)],
                                 ["Output folder", st.get("outputDir")]] + [list(r) for r in execution_rows or []])
    s.title("C. Phase and skill execution")
    rows = []
    for n, sid in enumerate(order, 1):
        sk = skills[sid]
        outs = ", ".join(os.path.basename(a.get("path", "")) for a in arts if a.get("skill") == sid)
        rows.append([n, names.get(sid, sid), _label(sk.get("state")), outs, sk.get("reason") or sk.get("summary") or ""])
    s.table(["Sequence", "Skill", "Execution status", "Output", "Reason or summary"], rows, "No phase.")
    s.title("D. Questions and answers history")
    answers = {g.get("prompt"): g for g in ev("go_ahead") if g.get("prompt")}
    confirmed = {e.get("prompt") for e in ev("approval_confirmed")}
    qa = []
    for h in ev("ask"):
        g = answers.get(h.get("prompt"))
        kind = "Approval" if h.get("approval") else ("Question" if h.get("kind") != "gate" else "Go-ahead gate")
        resp = ""
        if g is not None:
            resp = str(g.get("answer") or g.get("decision") or "")
            if h.get("approval"):
                resp = "Approved" if g.get("prompt") in confirmed else (str(g.get("decision") or "Recorded, not confirmed"))
        qa.append([names.get(h.get("skill"), h.get("skill") or ""), kind, _renumber(h.get("text") or "", (numbers or {}).get(h.get("skill"))), resp])
    s.table(["Skill", "Kind", "Question", "Response"], qa, "No question was asked in this run.")
    s.title("E. Output and artifacts")
    s.table(["Skill", "Artifact", "Type"], [[names.get(a.get("skill"), a.get("skill")), os.path.basename(a.get("path", "")), os.path.splitext(a.get("path", ""))[1].lstrip(".").upper()] for a in arts],
            "No output yet.")
    return ("Run Metadata", [["Run Metadata: audit trail of this run"] + [""] * (NCOL - 1)] + s.rows, WIDTHS, None, {"row_styles": {1: 3, **{k + 1: v for k, v in s.styles.items()}}, "body_style": 5})
