"""Reads an HTML MOCKUP of an application the way a person sees it: pages, the controls on each page (with their labels, options, defaults and required marks) and the sentences the mockup itself states.

A plain HTML document (an article, a specification saved as HTML) is read as text by `adapters.documents`; an application mockup (buttons, inputs, selects, hidden pages, a dialog) is read here and handed to the same
evidence pipeline a live-application read uses (`browser.ingest`), so every later step (screens, controls, statements, open questions) treats both the same way.

What is NOT done, and is said so in the artifact's limitations: the page's JavaScript is never run. Content that scripts build (table rows, tabs, dialog bodies) is not in the HTML and is not read; the person is told to read the mockup in the browser.
Nothing is invented: a control is only what a tag says it is, a label only what the page prints next to it, a default only a selected or first option or a value attribute.
"""
import re
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SKIP = {"script", "style", "svg", "head", "template", "noscript"}
PAGE_ID = re.compile(r"(?:^|[-_ ])(page|view|screen|modal|dialog|panel)(?:$|[-_ ])", re.I)
PAGE_CLASS = re.compile(r"(?:^|[-_ ])(modal|dialog|drawer|overlay)(?:$|[-_ ])", re.I)
NAV_RX = re.compile(r"(?:^|[-_ ])(nav|sidebar|menu|tabs|tablist|breadcrumb)(?:$|[-_ ])", re.I)
TAB_RX = re.compile(r"(?:^|[-_ ])tab(?:s)?(?:$|[-_ ])", re.I)
NOTE_RX = re.compile(r"empty|hint|note|help|info|message|alert|error|warn|toast|caption", re.I)
BADGE_RX = re.compile(r"(?:^|[-_ ])(tag|badge|chip|pill|ntag)(?:$|[-_ ])", re.I)
LABEL_RX = re.compile(r"label|lbl", re.I)
BEHAVIOUR = re.compile(r"\b(will|shall|must|should|can|cannot|always|never|only|preserved|retained|allows?|appears?|required|automatically)\b", re.I)
TEXT_INPUT_ROLE = {"checkbox": "checkbox", "radio": "radio", "button": "button", "submit": "button", "reset": "button"}


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.kids = tag, dict(attrs), parent, []

    @property
    def tokens(self):
        return (self.attrs.get("id", "") + " " + self.attrs.get("class", "")).strip()

    def cls(self):
        return self.attrs.get("class", "")


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {}, None)
        self.cur = self.root
        self.scripts = []
        self._script = None

    def handle_starttag(self, tag, attrs):
        n = Node(tag, [(k, v if v is not None else "") for k, v in attrs], self.cur)
        self.cur.kids.append(n)
        if tag in ("script", "style"):
            self._script = [] if tag == "script" else None
            if tag == "script":
                self.scripts.append(self._script)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        n = Node(tag, [(k, v if v is not None else "") for k, v in attrs], self.cur)
        self.cur.kids.append(n)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent
        if tag == "script":
            self._script = None

    def handle_data(self, data):
        if self._script is not None and self.cur.tag == "script":
            self._script.append(data)
            return
        self.cur.kids.append(data)


def _walk(n):
    for k in n.kids:
        if isinstance(k, Node):
            yield k
            yield from _walk(k)


def _visible(n):
    return n.tag not in SKIP


def _text(n, drop_badges=False):
    out = []

    def go(x):
        for k in x.kids:
            if isinstance(k, str):
                out.append(k)
            elif k.tag in SKIP:
                continue
            elif drop_badges and re.fullmatch(r"\d+", " ".join(_text(k).split())):         # a count beside a label ("Reviews 12") is data, not part of its name
                continue
            elif drop_badges and BADGE_RX.search(k.cls()):
                continue
            else:
                go(k)
    go(n)
    return " ".join(" ".join(out).split())


def _ancestors(n):
    while n.parent is not None:
        n = n.parent
        yield n


def _is_page(n):
    if n.tag == "dialog" or n.attrs.get("role") in ("dialog", "tabpanel"):
        return True
    if n.tag in ("body", "html", "root", "main", "nav", "header", "footer", "aside", "form", "table"):
        return False
    return bool(PAGE_ID.search(n.attrs.get("id", "")) or PAGE_CLASS.search(n.cls()))


def is_app(html):
    """True for an application mockup (several controls, or hidden pages with a script), false for an HTML document that is only text."""
    t = _Tree()
    t.feed(html)
    nodes = list(_walk(t.root))
    controls = [n for n in nodes if n.tag in ("button", "select", "textarea") or (n.tag == "input" and n.attrs.get("type", "text") != "hidden")]
    pages = [n for n in nodes if _is_page(n)]
    return len(controls) >= 3 or (len(pages) >= 2 and bool(t.scripts))


def _title_of(n):
    for k in _walk(n):
        if k.tag in ("h1", "h2", "h3") and _text(k):
            return _text(k, True)
    return ""


def _key(t):
    return "".join(c for c in re.sub(r"\d+", "", str(t).lower()) if c.isalpha())


def _from_id(idv):
    t = re.sub(r"^(page|view|screen)[-_]", "", idv, flags=re.I).replace("-", " ").replace("_", " ").strip()
    return t[:1].upper() + t[1:] if t else ""


def _label_of(c, by_for):
    """What the page prints for a form control: a <label for>, a wrapping label, the label just before it, or its own aria-label / placeholder / name. Badges inside the label are returned apart."""
    lab = None
    idv = c.attrs.get("id", "")
    if idv and idv in by_for:
        lab = by_for[idv]
    if lab is None:
        for a in _ancestors(c):
            if a.tag == "label":
                lab = a
                break
            if a.tag in ("body", "root"):
                break
    if lab is None and c.parent is not None:
        sibs = [k for k in c.parent.kids if isinstance(k, Node)]
        before = sibs[:sibs.index(c)] if c in sibs else []
        for s in reversed(before):
            if s.tag == "label" or LABEL_RX.search(s.cls()):
                lab = s
                break
            if s.tag in ("input", "select", "textarea", "button"):
                break
    if lab is not None:
        text = _text(lab, True)
        badges = [_text(k) for k in _walk(lab) if BADGE_RX.search(k.cls()) and _text(k)]
        return text, badges
    return (c.attrs.get("aria-label") or c.attrs.get("placeholder") or c.attrs.get("title") or c.attrs.get("name") or idv or ""), []


def _elements(scope, by_for, outside=None, scope_title=""):
    """The controls inside `scope`, in page order. Nodes inside `outside` (pages, when reading the shell) are skipped."""
    els, seen = [], set()

    def add(role, label, **kw):
        label = " ".join(str(label or "").split())
        key = (role, label.lower())
        if not label or key in seen:
            return
        seen.add(key)
        els.append({"role": role, "label": label, **{k: v for k, v in kw.items() if v not in ("", None, [], False)}})

    def go(n):
        for k in n.kids:
            if not isinstance(k, Node) or k.tag in SKIP:
                continue
            if outside and outside(k):
                continue
            t = k.tag
            if t == "button" or (t == "input" and k.attrs.get("type") in ("button", "submit", "reset")):
                label = _text(k, True) or k.attrs.get("value") or k.attrs.get("aria-label") or k.attrs.get("title") or ""
                role = "tab" if (k.attrs.get("role") == "tab" or TAB_RX.search(k.cls())) else "button"
                add(role, label or "Icon button without a label", state="disabled" if "disabled" in k.attrs else "", documentedText=k.attrs.get("title", ""))
                continue
            if t == "a" and (k.attrs.get("href") or k.attrs.get("onclick")):
                add("tab" if (k.attrs.get("role") == "tab" or TAB_RX.search(k.cls())) else "link", _text(k, True) or k.attrs.get("aria-label") or k.attrs.get("title") or "", documentedText=k.attrs.get("title", ""))
                continue
            if t == "input" and k.attrs.get("type", "text") != "hidden":
                typ = k.attrs.get("type", "text")
                label, badges = _label_of(k, by_for)
                req = "required" in k.attrs or label.rstrip().endswith("*")
                add(TEXT_INPUT_ROLE.get(typ, "textbox"), label.rstrip(" *"), type=typ, required=req, placeholder=k.attrs.get("placeholder", ""), value=k.attrs.get("value", ""),
                    state="disabled" if "disabled" in k.attrs else "", tags=list(badges))
                continue
            if t == "textarea":
                label, badges = _label_of(k, by_for)
                add("textbox", label.rstrip(" *"), type="textarea", required="required" in k.attrs or label.rstrip().endswith("*"), placeholder=k.attrs.get("placeholder", ""), value=_text(k),
                    state="disabled" if "disabled" in k.attrs else "", tags=list(badges))
                continue
            if t == "select":
                label, badges = _label_of(k, by_for)
                opts = [o for o in _walk(k) if o.tag == "option"]
                names = [_text(o) for o in opts if _text(o)]
                chosen = next((_text(o) for o in opts if "selected" in o.attrs), names[0] if names else "")
                add("combobox", label.rstrip(" *") or (names[0] if names else ""), required="required" in k.attrs or label.rstrip().endswith("*"), options=names, value=chosen, state="disabled" if "disabled" in k.attrs else "",
                    tags=list(badges))
                continue
            if t == "table":
                heads = [_text(h, True) for h in _walk(k) if h.tag == "th" and _text(h, True)]
                if not heads:
                    first = next((r for r in _walk(k) if r.tag == "tr"), None)
                    heads = [_text(c) for c in (first.kids if first else []) if isinstance(c, Node) and _text(c)]
                cap = next((_text(c) for c in _walk(k) if c.tag == "caption"), "") or k.attrs.get("aria-label", "")
                col_tags = [f"{_text(h, True)}: {_text(b)}" for h in _walk(k) if h.tag == "th" for b in _walk(h) if BADGE_RX.search(b.cls()) and _text(b)]      # a badge on a column heading (NEW)
                add("table", cap or _from_id(k.attrs.get("id", "")) or (scope_title or "Page") + " table", text=", ".join(heads), tags=col_tags)
                continue
            if k.attrs.get("role") in ("button", "tab", "menuitem", "link") or (k.attrs.get("onclick") and t not in ("tr", "td", "th", "body", "html", "div", "main", "section", "li") and not _text(k).count(" ") > 6):
                add(k.attrs.get("role") if k.attrs.get("role") in ("button", "tab", "menuitem", "link") else "button", _text(k) or k.attrs.get("aria-label") or k.attrs.get("title"))
                continue
            if t in ("li", "div", "span") and k.attrs.get("onclick") and _text(k) and len(_text(k)) <= 60 and not any(isinstance(x, Node) and x.tag in ("button", "a", "input", "select") for x in _walk(k)):
                add("tab" if TAB_RX.search(k.cls()) else "button", _text(k))
                continue
            go(k)
    go(scope)
    return els


def _sentences(scope, outside=None):
    """Statements the mockup itself prints (a note, an empty-state message, an annotation): sentence-like text outside tables and controls."""
    out, seen = [], set()

    def go(n):
        for k in n.kids:
            if not isinstance(k, Node) or k.tag in SKIP or k.tag in ("button", "select", "option", "input", "textarea", "label", "table", "a", "h1", "h2", "h3", "h4"):
                continue
            if outside and outside(k):
                continue
            blocks = [x for x in k.kids if isinstance(x, Node) and x.tag not in ("span", "strong", "em", "b", "i", "small", "br")]
            if not blocks:
                t = _text(k, True)
                hint = bool(NOTE_RX.search(k.cls())) and len(t.split()) >= 3                    # an empty-state message, a hint, a note, an alert
                if (hint or (len(t.split()) >= 5 and (t[-1:] in ".!?" or BEHAVIOUR.search(t)))) and t.lower() not in seen:
                    seen.add(t.lower())
                    out.append(t)
            else:
                go(k)
    go(scope)
    return out


def _scripts_note(scripts):
    code = "\n".join("".join(s) for s in scripts)
    builds = re.findall(r"function\s+(render\w*|show\w*|open\w*|switch\w*|build\w*)", code)
    if not (re.search(r"innerHTML|insertAdjacentHTML|createElement|appendChild", code) or builds):
        return ""
    names = ", ".join(dict.fromkeys(builds[:8])) or "its scripts"
    return (f"The mockup builds part of its content with JavaScript ({names}): table rows, tabs, panels and dialog contents that scripts create are NOT in the HTML and were not read. "
            "Open the mockup in the browser and read each page to capture them.")


def evidence(html, name="mockup.html"):
    """The evidence record (browser.EVIDENCE_SCHEMA) of an HTML mockup: one page per page container (plus the shell around them), each with its controls."""
    t = _Tree()
    t.feed(html)
    t.close()
    root = t.root
    title = next((_text(n) for n in _walk(root) if n.tag == "title" and _text(n)), "") or name
    by_for = {}
    for n in _walk(root):
        if n.tag == "label" and n.attrs.get("for"):
            by_for[n.attrs["for"]] = n
    pages = []

    def top_pages(n):
        found = []
        for k in n.kids:
            if isinstance(k, Node):
                if _is_page(k):
                    found.append(k)
                else:
                    found += top_pages(k)
        return found
    containers = top_pages(root)
    page_ids = {id(c) for c in containers}
    inside = lambda n: id(n) in page_ids
    nav_labels = []
    for n in _walk(root):
        if n.tag in ("nav", "aside") or NAV_RX.search(n.tokens):
            if not any(a is not n and _is_page(a) for a in _ancestors(n)):
                for e in _elements(n, by_for):
                    if e["role"] in ("button", "link", "tab", "menuitem") and e["label"] not in nav_labels:
                        nav_labels.append(e["label"])
    body = next((n for n in _walk(root) if n.tag == "body"), root)
    if not containers:
        els = _elements(body, by_for)
        text = _text(body, True)
        pages.append({"name": _title_of(body) or title, "navigation": nav_labels, "elements": els, "visibleText": text, "sentences": _sentences(body)})
    else:
        shell = _elements(body, by_for, outside=inside)
        if shell:
            pages.append({"name": "Application header and navigation", "navigation": nav_labels, "elements": shell,
                          "visibleText": "", "sentences": _sentences(body, outside=inside)})
        for c in containers:
            name = _title_of(c) or _text(next((x for x in _walk(c) if x.attrs.get("id", "").endswith(("title", "heading", "eyebrow"))), Node("x", {}, None)), True)[:60] or _from_id(c.attrs.get("id", "")) or "Dialog"
            if PAGE_CLASS.search(c.cls()) or "modal" in c.attrs.get("id", "").lower() or c.tag == "dialog" or c.attrs.get("role") == "dialog":
                name = f"{name} (dialog)" if "dialog" not in name.lower() else name
            pages.append({"name": name, "elements": _elements(c, by_for, scope_title=name), "visibleText": _text(c, True), "sentences": _sentences(c)})
    for p in pages[1:]:                                                    # a page the header or sidebar names is entered from that entry
        if "navigation" not in p:
            mine = [lab for lab in nav_labels if _key(lab) and (_key(lab) == _key(p["name"]) or _key(lab) in _key(p["name"]) or _key(p["name"]) in _key(lab))]
            if mine and not p["name"].endswith("(dialog)"):
                p["navigation"] = mine
    for p in pages:
        p["textChars"] = len(p.get("visibleText") or "")
    return {"url": name, "source": "html-file", "title": title, "pages": pages, "interactions": [], "scriptsNote": _scripts_note(t.scripts)}


def read_into(art, html, name):
    """Fill `art` (the artifact of an HTML file) from the mockup: screens, controls, page text and the mockup's own statements. Returns True when it did."""
    from . import browser, model
    ev = evidence(html, name)
    if not any(p["elements"] for p in ev["pages"]):
        return False
    res = browser.ingest({k: v for k, v in ev.items() if k != "scriptsNote"} | {"pages": [{k: v for k, v in p.items() if k != "sentences"} for p in ev["pages"]]})
    got = res["artifact"]
    art["units"] = got["units"]
    art["meta"].update({k: v for k, v in got["meta"].items() if k != "browserEvidence"})
    art["meta"]["htmlMockup"] = {"pages": [p["name"] for p in ev["pages"]], "title": ev["title"], "scriptsNote": ev["scriptsNote"]}
    art["artifactType"] = "ui-design"
    for p in ev["pages"]:
        for s in p.get("sentences", []):
            model.add_unit(art, s, {"screen": p["name"], "element": "text"}, "text")
    for lim in got["status"]["limitations"]:
        model.limit(art, lim)
    if ev["scriptsNote"]:
        model.limit(art, ev["scriptsNote"], ["read the mockup in the browser (open it, then record each page, tab and dialog)"])
    return True
