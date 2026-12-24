"""Maps the steps, preconditions and expected results of a test case to the UI elements that were really recorded, and writes the body of an executable Playwright test.

All or nothing, and nothing is guessed: a test case becomes executable only when EVERY part of it maps. A part maps when its wording is understood and the control it names equals the name of exactly one
element of the current screen whose locator is verified (a selector observed in the running application). A value is typed only when the step or the test data states it. A text is asserted only when
that text was seen in the application. Anything else leaves the test case a placeholder, with the reason per part, so a person sees what is missing. No label is matched by similarity.

`Mapper(...).map_case(case)` -> {"ok", "body": [TypeScript lines], "parts": [{kind, text, mapped, page, element, locator, reason}], "texts": [locators of observed texts], "env": [names]}."""
import json
import re

from . import casesteps
from urllib.parse import urlsplit

_NUM = re.compile(r"^\s*(?:step\s*)?\d+\s*[.):]\s*", re.I)
_VERBS = r"click|tap|press|select|choose|enter|type|fill|input|check|uncheck|tick|untick|open|go|navigate|verify|confirm|observe"
_ACTOR = re.compile(r"^(?:(?:as|the|a|an)\s+)?(?P<who>(?:[A-Za-z][\w/-]*\s*){1,3}?),?\s+(?P<v>clicks|taps|presses|selects|chooses|enters|types|fills|inputs|checks|unchecks|ticks|unticks|opens|goes|navigates|verifies|confirms|observes)\b", re.I)
_BASE = {"presses": "press", "goes": "go", "verifies": "verify"}
_SPLIT = re.compile(r"(?:,\s*|\s+)(?:and(?:\s+then)?|then)\s+(?=(?:" + _VERBS + r")\b)", re.I)
_Q = r"[\"'“‘](?P<q>[^\"”]+?)[\"'”’]"
_NOUN = r"(?:\s+(?P<noun>button|link|tab|menu item|menu|icon|field|box|text ?box|text ?area|input|checkbox|check box|radio button|radio|dropdown|drop-down|list|combo ?box|heading|section|option))?"
_THE = r"(?:the\s+|a\s+|an\s+)?"
_ROLES = {"button": ("button",), "link": ("link",), "tab": ("tab",), "menu item": ("menuitem",), "menu": ("menuitem", "button"), "checkbox": ("checkbox",), "check box": ("checkbox",), "radio": ("radio",),
          "radio button": ("radio",), "heading": ("heading",), "dropdown": ("combobox", "listbox"), "drop-down": ("combobox", "listbox"), "combobox": ("combobox", "listbox"), "combo box": ("combobox", "listbox"),
          "field": ("textbox", "searchbox", "spinbutton", "combobox", ""), "box": ("textbox", "searchbox", "spinbutton", ""), "textbox": ("textbox", "searchbox", ""), "text box": ("textbox", "searchbox", "")}
_CLICKABLE = ("button", "link", "tab", "menuitem")
_TEXT_INPUT = ("textbox", "searchbox", "spinbutton")
_TEXT_TYPES = ("text", "email", "password", "number", "tel", "search", "url", "date", "textarea")
_SECRET = re.compile(r"(?i)\b(?:password|passcode|passphrase|secret|token|api key|otp|pin)\b")
_ENV = re.compile(r"^<env:([A-Za-z_][A-Za-z0-9_]*)>$")
_NOT_A_VALUE = re.compile(r"(?i)^\s*(?:one|two|three|four|five|six|a|an|the|some|another|several|each|all|any|valid|invalid|correct|incorrect|wrong|new|existing)\b[^:=\d\"'<{}]*$|^\s*(?:none\b.*|n/?a|tbd|open)\s*$"
                          r"|\b(?:D|TD|DS|DATA)[-_ ]?\d+\b|^\[")
_NO_PRE = re.compile(r"(?i)^(?:none\b.*|n/?a|-|no preconditions?.*|nothing)$")
_SIGNED_IN = re.compile(r"(?i)^(?!.*\b(?:not|no|never|out)\b)(?:.{0,60}\b)?(?:signed|logged)[ -]?in(?:\s+as\s+(?:(?!\b(?:with|and|who|that)\b).){1,60})?$")
_STATE = {"visible": "toBeVisible()", "displayed": "toBeVisible()", "shown": "toBeVisible()", "present": "toBeVisible()", "hidden": "toBeHidden()", "enabled": "toBeEnabled()", "disabled": "toBeDisabled()",
          "checked": "toBeChecked()", "selected": "toBeChecked()", "unchecked": "not.toBeChecked()", "empty": "toBeEmpty()"}
_OPPOSITE = {"toBeVisible()": "toBeHidden()", "toBeEnabled()": "toBeDisabled()", "toBeChecked()": "not.toBeChecked()", "toBeEmpty()": "not.toBeEmpty()"}


class Unmapped(Exception):
    """A part of a test case that cannot be turned into code without guessing; the message says why."""


def norm(t):
    return re.sub(r"\s+", " ", str(t or "").strip().strip("\"'“”‘’").strip().rstrip(":*").strip()).casefold()


def test_data(raw):
    """{name: value} of the test data a case states: a JSON object, or 'Name: value' pairs separated by ';' or line breaks (or ', Name: value')."""
    s = str(raw or "").strip()
    try:
        d = json.loads(s)
        if isinstance(d, dict):
            return {norm(k): str(v) for k, v in d.items() if isinstance(v, (str, int, float)) and not isinstance(v, bool)}
        s = "\n".join(str(x) for x in d) if isinstance(d, list) else str(d)
    except ValueError:
        pass
    out = {}
    for part in re.split(r"[;\r\n]+|,\s*(?=[A-Z][\w /-]{0,40}:\s)", s):
        m = re.match(r"^\s*([^:]{1,60}?)\s*:\s*(?!//)(\S.*?)\s*$", part)
        if m:
            out[norm(m.group(1))] = m.group(2).rstrip(".") if not re.search(r"[\"']$", m.group(2)) else m.group(2).strip("\"'")
    return out


def _lines(v):
    return [x.strip() for x in str(v or "").splitlines() if x.strip()]


def _clauses(text):
    """The separate statements of a text; a full stop, semicolon or line break inside quotes does not split."""
    out, cur, quote = [], "", None
    t = str(text or "")
    for i, ch in enumerate(t):
        if ch in "\"“”":
            quote = None if quote else ch
        if not quote and (ch in ";\r\n" or (ch == "." and (i + 1 == len(t) or t[i + 1].isspace()))):
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [x.strip() for x in out + [cur] if x.strip()]


class Mapper:
    def __init__(self, artifact, locs, landing, url, js, note):
        self.locs, self.landing, self.js, self.note = locs, landing, js, note
        units = artifact.get("units") or []
        seen = urlsplit(artifact["origin"].get("finalUrl") or artifact["origin"].get("url") or "")
        self.start = self._path(urlsplit(url or ""))
        self.names, self.urls = {}, {}
        for l in locs:
            self.names.setdefault(norm(l["screen"]), l["screen"])
        for u in units:
            name = u["ref"].get("screen")
            if u["kind"] == "screen" and name:
                self.names.setdefault(norm(name), name)
                p = urlsplit(str(u["ref"].get("url") or ""))
                if p.netloc and (p.scheme, p.netloc) == (seen.scheme, seen.netloc):
                    self.urls[name] = self._path(p)
        self.nav = {norm(u["text"]) for u in units if u["kind"] == "navigation"}
        self.text = {}
        for u in units:
            if u["kind"] == "pagetext":
                self.text[u["ref"].get("screen")] = self.text.get(u["ref"].get("screen"), "") + "\n" + str(u["text"])
        self.inter = [u for u in units if u["kind"] == "interaction" and (u.get("data") or {}).get("observed")]

    @staticmethod
    def _path(p):
        return (p.path or "/") + (f"?{p.query}" if p.query else "") + (f"#{p.fragment}" if p.fragment else "")

    # what is on the screen --------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def element(self, target, noun=None, roles=None):
        key = norm(target)
        noun = re.sub(r"\s+", " ", noun.lower()) if noun else None
        here = [l for l in self.locs if l["screen"] == self.screen and norm(l["element"]) == key]
        if not here and noun:                                            # "Main Menu" + "menu": the noun can be part of the control's own name
            here = [l for l in self.locs if l["screen"] == self.screen and norm(l["element"]) == norm(f"{target} {noun}")]
            noun = None if here else noun
        want = _ROLES.get(noun or "")
        if want and len(here) > 1:
            here = [l for l in here if l["role"] in want] or here
        if not here:
            other = sorted({l["screen"] for l in self.locs if norm(l["element"]) == key})
            raise Unmapped(f"no element named '{target}' was recorded on screen '{self.screen}'" + (f" (it was recorded on {', '.join(other)}, and how to get there from here was not observed)" if other else ""))
        if len(here) > 1 or here[0]["ambiguous"]:
            raise Unmapped(f"'{target}' matches more than one element on screen '{self.screen}'")
        l = here[0]
        if not l["verified"]:
            raise Unmapped(f"the locator of '{target}' is not verified in the running application")
        if want and l["role"] and l["role"] not in want:
            raise Unmapped(f"'{target}' was recorded as a {l['role']}, not a {noun}")
        if roles and l["role"] not in roles and not (l["role"] == "" and "" in roles):
            raise Unmapped(f"'{target}' was recorded as '{l['role'] or l['type'] or 'an element without a role'}', which this action does not fit")
        self.used[l["page"]] = True
        return l

    def ref(self, l):
        return f"new {l['page']}(page).{l['name']}"

    def go_to(self, name):
        real = self.names.get(norm(name))
        if not real:
            raise Unmapped(f"no screen named '{name}' was recorded")
        if real == self.screen and self.opened:
            return [], None
        if self.opened:
            try:
                l = self.element(real, roles=("link", "tab", "menuitem", "button"))
                self.screen = real
                return [f"await {self.ref(l)}.click();"], l
            except Unmapped:
                pass
        path = self.start if real == self.landing else self.urls.get(real)
        if not path or (real != self.landing and path in (self.start, self.urls.get(self.landing))):
            raise Unmapped(f"how to open screen '{real}' was not observed (no verified link to it and no address of its own)")
        self.screen, self.opened = real, True
        return [f"await page.goto({self.js(path)});"], None

    def after_click(self, l):
        """The screen a click leads to, when that was observed, or when the control is the navigation entry of that screen."""
        key, seen = norm(l["element"]), set()
        for u in self.inter:
            d = u["data"]
            if norm(d.get("control")) == key and norm(u["ref"].get("screen")) == norm(l["screen"]):
                for k, name in self.names.items():
                    if name != l["screen"] and len(k) >= 3 and re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", norm(d["observed"])) and re.search(r"(?i)\b(?:open|appear|display|show|navigat|redirect|load|went|land)", d["observed"]):
                        seen.add(name)
        if len(seen) == 1:
            self.screen = seen.pop()
        elif not seen and key in self.names and key in self.nav and l["role"] in _CLICKABLE:
            self.screen = self.names[key]

    def value(self, said, target, l):
        """(TypeScript expression) of the value to enter: quoted in the step, or stated for this field in the test data."""
        q = re.fullmatch(r"[\"'“‘](.+)[\"'”’]", (said or "").strip())
        v = q.group(1) if q else None
        if v is None:
            v = self.data.get(norm(target))
            if v is None and said and norm(said) in {norm(x) for x in self.data.values()}:
                v = said.strip()
            if v is not None and _NOT_A_VALUE.search(v):
                raise Unmapped(f"the test data for '{target}' is a description or a dataset id ('{v[:40]}'), not a value")
        if v is None and said and _ENV.match(said.strip()):
            v = said.strip()
        if v is None:
            raise Unmapped(f"no value is stated for '{target}' (quote it in the step, or give '{target}: <value>' in the test data)")
        env = _ENV.match(v.strip())
        if env:
            self.env.append(env.group(1))
            return f"requiredEnv({self.js(env.group(1))})"
        if l["type"] == "password" or _SECRET.search(l["element"]):
            raise Unmapped(f"'{target}' holds a secret: state it as <env:NAME>, a secret is never written into the suite")
        return self.js(v)

    # one step ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def action(self, t):
        m = re.match(r"(?i)^(?:verify|confirm|observe|check)\s+(?:that\s+|whether\s+)(.+)$", t) or re.match(r"(?i)^(?:verify|confirm|observe)\s+(.+)$", t)
        if m:
            return self.expectation(m.group(1))
        m = re.match(rf"(?i)^(?:open|go\s+to|navigate\s+to)\s+{_THE}(.+?)(?:\s+(page|screen|tab|view))?$", t)
        if m and norm(m.group(1)) in self.names:
            return self.go_to(m.group(1))
        m = re.match(rf"(?i)^(?:enter|type|input)\s+(.+?)\s+(?:in|into|to|for|as)\s+{_THE}(.+?){_NOUN}$", t)
        if m:
            return self.fill(m.group(2), m.group("noun"), m.group(1))
        m = re.match(rf"(?i)^fill\s+(?:in\s+|out\s+)?{_THE}(.+?){_NOUN}(?:\s+with\s+(.+))?$", t)
        if m:
            return self.fill(m.group(1), m.group("noun"), m.group(3))
        m = re.match(rf"(?i)^(?:select|choose)\s+(.+?)\s+(?:from|in)\s+{_THE}(.+?){_NOUN}$", t)
        if m:
            return self.choose(m.group(2), m.group("noun"), m.group(1))
        m = re.match(rf"(?i)^(check|tick|uncheck|untick)\s+{_THE}(.+?){_NOUN}$", t)
        if m:
            l = self.element(m.group(2), m.group("noun"), ("checkbox", "radio", "switch"))
            return [f"await {self.ref(l)}.{'uncheck' if m.group(1).lower().startswith('un') else 'check'}();"], l
        m = re.match(rf"(?i)^(?:enter|type|input)\s+{_THE}(.+?){_NOUN}$", t)
        if m:
            return self.fill(m.group(1), m.group("noun"), None)
        m = re.match(rf"(?i)^(?:click|tap|press|select|choose|open)\s+(?:on\s+)?{_THE}(.+?){_NOUN}$", t)
        if m:
            l = self.element(m.group(1), m.group("noun"), _CLICKABLE + ("checkbox", "radio"))
            if l["role"] in ("checkbox", "radio"):
                return [f"await {self.ref(l)}.check();"], l
            self.after_click(l)
            return [f"await {self.ref(l)}.click();"], l
        raise Unmapped("the wording is not an action the generator understands (click, enter ... in ..., select ... from ..., check, open)")

    def fill(self, target, noun, said):
        l = self.element(target, noun)
        if l["role"] not in _TEXT_INPUT and not (l["role"] == "" and l["type"] in _TEXT_TYPES):
            raise Unmapped(f"'{target}' was recorded as '{l['role'] or l['type'] or 'an element without a role'}', not a field to type in")
        return [f"await {self.ref(l)}.fill({self.value(said, target, l)});"], l

    def choose(self, target, noun, said):
        l = self.element(target, noun)
        if l["type"] not in ("select", "select-one"):
            raise Unmapped(f"'{target}' was not recorded as a standard dropdown (type 'select'), so how to pick an option is not known")
        opt = said.strip().strip("\"'“”‘’")
        if opt not in l["options"]:
            stated = self.data.get(norm(target))
            if stated not in l["options"]:
                raise Unmapped(f"option '{opt}' was not recorded in '{target}'")
            opt = stated
        return [f"await {self.ref(l)}.selectOption({{ label: {self.js(opt)} }});"], l

    # one expected result --------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def expectation(self, t):
        t = re.sub(r"(?i)^(?:that\s+)?(?:the\s+)?(?:system|application|app|page|screen|user)\s+(?:shows?|displays?|sees?)\s+(?=.*[\"“])", "shows ", t.strip())
        m = re.match(rf"(?i)^{_THE}(.+?)\s+(?:page|screen|view)\s+(?:opens?|loads?|appears?|(?:is|gets)\s+(?:opened|displayed|shown|loaded|open))$", t) or re.match(r"(?i)^(.+?)\s+opens$", t)
        if m and norm(m.group(1)) in self.names:
            real = self.names[norm(m.group(1))]
            path = self.start if real == self.landing else self.urls.get(real)
            if not path or (real != self.landing and path in (self.start, self.urls.get(self.landing))):
                raise Unmapped(f"screen '{real}' has no recorded address of its own to check")
            if re.search(r"\d", path):
                raise Unmapped(f"the recorded address of '{real}' holds an id or a number, which changes with the data")
            self.screen = real
            return [f"await expect(page).toHaveURL({self.js(path)});"], None
        kind = r"(?:(?:an?|the)\s+)?(?:(?:error|success|warning|confirmation|validation|info\w*)\s+)?(?:message|text|toast|notification|alert|banner|label|heading)?\s*"
        m = re.match(rf"(?i)^(?:shows?\s+)?{kind}{_Q}(?:\s+(?:message|text|toast|notification|alert|banner))?(?:\s+(?:(?P<v>appears?)|(?:is|are)(?P<neg>\s+not|\s+no longer)?\s+(?P<s>displayed|shown|visible|hidden)))?$", t)
        if m and (m.group("v") or m.group("s") or t.lower().startswith("show")):
            hidden = bool(m.group("neg")) != ((m.group("s") or "").lower() == "hidden")
            return self.observed_text(m.group("q"), "toBeHidden()" if hidden else "toBeVisible()")
        m = re.match(rf"(?i)^{_THE}(.+?){_NOUN}\s+(?:shows?|contains?|displays?|has(?:\s+the)?\s+value)\s+[\"“](?P<q>[^\"”]+)[\"”]$", t)
        if m:
            l = self.element(m.group(1), m.group("noun"))
            if l["role"] not in _TEXT_INPUT and not (l["role"] == "" and l["type"] in _TEXT_TYPES):
                raise Unmapped(f"'{m.group(1)}' is not a field whose value can be read")
            return [f"await expect({self.ref(l)}).toHaveValue({self.js(m.group('q'))});"], l
        m = re.match(rf"(?i)^{_THE}(.+?){_NOUN}\s+(?:is|are|becomes?|stays?|remains?)(?P<neg>\s+not|\s+no longer)?\s+(?P<s>{'|'.join(_STATE)})$", t)
        if m:
            l = self.element(m.group(1), m.group("noun"))
            check = _STATE[m.group("s").lower()]
            if m.group("neg"):
                check = _OPPOSITE.get(check) or check.replace("toBeHidden", "toBeVisible").replace("not.", "")
            if "Checked" in check and l["role"] not in ("checkbox", "radio", "switch"):
                raise Unmapped(f"'{m.group(1)}' is not a checkbox or radio button")
            return [f"await expect({self.ref(l)}).{check};"], l
        raise Unmapped("the wording does not name an observable result of a recorded element (for example: 'Save' is disabled; the message \"...\" is displayed; the Orders page opens)")

    def observed_text(self, text, check):
        try:
            l = self.element(text)
            return [f"await expect({self.ref(l)}).{check};"], l
        except Unmapped:
            pass
        low = norm(text)
        n = norm(self.text.get(self.screen)).count(low) + sum(1 for l in self.locs if l["screen"] == self.screen and low in norm(l["element"]) and low not in norm(self.text.get(self.screen)))
        if n > 1:
            raise Unmapped(f"the text \"{text}\" appears {n} times on screen '{self.screen}', so the check would not name one place")
        seen = n or any(low in norm(u["data"]["observed"]) for u in self.inter if norm(u["ref"].get("screen")) in {norm(s) for s in self.visited | {self.screen}})
        if not seen:
            raise Unmapped(f"the text \"{text}\" was never seen in the running application (compare the expected result with the real message)")
        loc = f"page.getByText({self.js(text)})"
        self.texts.append({"text": text, "locator": loc})
        return [f"await expect({loc}).{check};"], {"page": "(observed text)", "element": text, "locator": loc}

    # the whole case -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def map_case(self, c):
        self.screen, self.opened, self.used, self.env, self.texts, self.visited = self.landing, False, {}, [], [], {self.landing}
        self.data = test_data(c.get("data") or c.get("testData"))
        parts, body, actors = [], [], set()

        def add(kind, text, fn, *args):
            row = {"kind": kind, "text": text, "mapped": False, "page": "", "element": "", "locator": "", "reason": ""}
            parts.append(row)
            try:
                code, l = fn(*args)
            except Unmapped as e:
                row["reason"] = str(e)
                return None
            self.visited.add(self.screen)
            row.update(mapped=True, **({"page": l["page"], "element": l["element"], "locator": l["locator"]} if l else {}))
            return code

        start = self.landing
        for t in [x for cl in _clauses(c.get("pre") or c.get("preconditions")) for x in re.split(r"(?i),?\s+and\s+(?=the\b|an?\b)", cl)]:
            if _NO_PRE.match(t) or _SIGNED_IN.match(t):                    # a sign-in is the saved browser session of the suite (auth/storageState.json), never a typed password
                parts.append({"kind": "precondition", "text": t, "mapped": True, "page": "", "element": "", "locator": "", "reason": "supplied by the saved browser session" if _SIGNED_IN.match(t) else ""})
                continue
            m = re.match(rf"(?i)^{_THE}(.+?)\s+(?:page|screen|view)\s+is\s+(?:open|opened|displayed|shown)$", t) or re.match(rf"(?i)^.{{0,40}}\b(?:is|are)\s+(?:on|at)\s+{_THE}(.+?)(?:\s+(?:page|screen|view))?$", t)
            ok = bool(m and norm(m.group(1)) in self.names)
            if ok:
                start = self.names[norm(m.group(1))]
            parts.append({"kind": "precondition", "text": t, "mapped": ok, "page": "", "element": "", "locator": "", "reason": "" if ok else "it needs data or a state the generator cannot set up from the recorded UI"})
        steps = _lines(casesteps.steps_text(c))
        if not steps:
            parts.append({"kind": "step", "text": "(no steps supplied)", "mapped": False, "page": "", "element": "", "locator": "", "reason": "the test case has no steps"})
        first = _NUM.sub("", steps[0]).rstrip(". ") if steps else ""
        opens = re.match(rf"(?i)^(?:.{{0,40}}\b)?(?:opens?|go(?:es)?\s+to|navigates?\s+to)\s+{_THE}(.+?)(?:\s+(?:page|screen|view))?$", first)
        if not (opens and norm(opens.group(1)) in self.names and start == self.landing):      # the first step opens the screen itself: no second visit
            code = add("start", f"open screen '{start}'", self.go_to, start)
            body += [f"    {x}" for x in code or []]
        for raw in steps:
            lines = []
            for piece in _SPLIT.split(_NUM.sub("", raw).strip().rstrip(".")):
                piece = piece.strip()
                m = _ACTOR.match(piece)
                if m:
                    who = norm(re.sub(r"(?i)^(?:as|the|a|an)\s+", "", m.group("who")))
                    if who not in ("user", "tester", "they", "he", "she", "it"):
                        actors.add(who)
                    v = m.group("v").lower()
                    piece = (_BASE.get(v) or (v[:-1])) + piece[m.end("v"):]
                lines += add("step", piece, self.action, piece) or []
            body += [f"    await test.step({self.js(raw)}, async () => {{"] + [f"      {x}" for x in lines] + (["      // already on this screen"] if not lines else []) + ["    });"]
        if len(actors) > 1:
            parts.append({"kind": "step", "text": ", ".join(sorted(actors)), "mapped": False, "page": "", "element": "", "locator": "", "reason": "the steps are done by several roles, and one test has one signed-in session"})
        if not self.opened and steps:
            parts.append({"kind": "start", "text": "", "mapped": False, "page": "", "element": "", "locator": "", "reason": "no step opens a recorded screen"})
        wanted = _clauses(c.get("expected"))
        if not wanted:
            parts.append({"kind": "expected", "text": "(none supplied)", "mapped": False, "page": "", "element": "", "locator": "", "reason": "the test case states no expected result, so there is nothing to check"})
        for t in wanted:
            code = add("expected", t, self._expect_all, t)
            body += [f"    await test.step({self.js('Expected: ' + t)}, async () => {{"] + [f"      {x}" for x in code or []] + ["    });"]
        return {"ok": all(p["mapped"] for p in parts), "body": body, "parts": parts, "texts": self.texts, "env": sorted(set(self.env)), "pages": sorted(self.used)}

    def _expect_all(self, t):
        try:
            return self.expectation(t)
        except Unmapped as whole:
            pieces = re.split(r",?\s+and\s+(?=(?:[^\"“”]*[\"“”][^\"“”]*[\"“”])*[^\"“”]*$)", t)
            if len(pieces) < 2:
                raise
            code, last = [], None
            for p in pieces:                                             # "Save is disabled and the message "..." is displayed": every half must map
                try:
                    c, l = self.expectation(p)
                except Unmapped as e:
                    raise Unmapped(f"{e} [in '{p}']") from whole
                code, last = code + c, l or last
            return code, last
