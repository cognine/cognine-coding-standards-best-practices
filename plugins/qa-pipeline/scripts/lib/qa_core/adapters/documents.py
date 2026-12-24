from pathlib import Path
import json
import os
import re
import zipfile
import zlib
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

from ..model import add_unit, decode_bytes, limit, STATUS_UNSUPPORTED
from .. import safe

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
W15 = "{http://schemas.microsoft.com/office/word/2012/wordml}"


def _read_bytes_text(path):
    return decode_bytes(Path(path).read_bytes())


def _heading_path(stack, level, title):
    """Keep the chain of headings above the current one (document hierarchy): a level-2 heading replaces the previous level-2 and everything below it."""
    del stack[level - 1:]
    stack.extend([""] * (level - 1 - len(stack)))
    stack.append(title)
    return " > ".join(h for h in stack if h)


def _pipe_cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def read_rtf(path, art):
    """Rich Text Format: the plain text of the document (control words, fonts and groups such as headers dropped), then read as any text file."""
    raw = _read_bytes_text(path)
    for group in ("fonttbl", "colortbl", "stylesheet", "info"):                                                  # groups that hold no document text, with nested braces
        while True:
            i = raw.find("{\\" + group)
            if i < 0:
                break
            depth, j = 0, i
            while j < len(raw):
                depth += {"{": 1, "}": -1}.get(raw[j], 0)
                j += 1
                if depth == 0:
                    break
            raw = raw[:i] + raw[j:]
    text = re.sub(r"\{\\\*[^{}]*\}", "", raw)                                                                  # ignorable destinations ({\*\generator ...})
    text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "replace"), text)      # \'e9 -> an accented letter
    text = re.sub(r"\\(?:par|line|row)\b ?", "\n", text)
    text = re.sub(r"\\(?:tab|cell)\b ?", "\t", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)                                                               # the remaining control words
    text = re.sub(r"\\([\\{}])", r"\1", text)                                                                    # an escaped backslash or brace is a literal one
    read_text(path, art, text=re.sub(r"[{}]", "", text))



# Pasted text that lost its line breaks ("...EmployeesProvide an option ... Rename the Unraised Status Add ...") is one long line. A bullet that runs into the next one has no space between a
# lower-case word and the capitalised verb that starts the next bullet; the verbs are the general instruction verbs of a requirement ("Provide", "Add", "Rename" ...).
_GLUE_VERBS = ("Add|Allow|Apply|Assign|Capture|Change|Create|Disable|Display|Enable|Ensure|Export|Filter|Group|Hide|Improve|Include|Introduce|Keep|Limit|Make|Move|Notify|Prevent|Provide|"
               "Remove|Rename|Replace|Require|Restrict|Retain|Send|Set|Show|Sort|Store|Support|Track|Update|Use|Validate")
_BLOB_MIN = 500


def split_unbroken(text):
    """Lines of a text that arrived as one run-on paragraph (no line breaks): cut at sentence ends, at a colon glued to the next word (a list heading), and where one bullet runs into the next. A text that already has
    line breaks, or is short, is returned as it is (its own lines are its statements)."""
    lines = text.splitlines()
    filled = [ln for ln in lines if ln.strip()]
    if len(filled) > 2 or not filled or max(len(ln) for ln in filled) < _BLOB_MIN:
        return lines
    out = []
    for ln in filled:
        t = re.sub(r"(?<=[.!?;:])(?=[A-Z][a-z])", "\n", ln)                                      # "end.Next" and "Heading:Item": no space after the mark
        t = re.sub(r"(?<=[a-z0-9)\]])(?=(?:" + _GLUE_VERBS + r")\b)", "\n", t)                      # "EmployeesProvide an option": one bullet runs into the next
        t = re.sub(r"(?<=[.!?])\s+(?=[A-Z])", "\n", t)                                          # an ordinary sentence end
        out.extend(x.strip() for x in t.split("\n") if x.strip())
    return out


# A readable copy written by this plugin (audit.render_view_markdown) names what it is on its first line, in an HTML comment that a Markdown viewer hides:
# <!-- qa-pipeline-representation {"artifactType": ..., "skill": ..., "source": {...}} -->. The reader takes it out of the text and keeps it as the artifact's metadata.
REPRESENTATION_MD = re.compile(r"\A\ufeff?<!-- qa-pipeline-representation (\{.*\}) -->[ \t]*(?:\r?\n)?")


def take_representation(text):
    """(metadata, text without the marker line) for a plugin-written copy; (None, text) for any other text or a marker that is not valid JSON (then nothing is removed)."""
    m = REPRESENTATION_MD.match(text or "")
    if not m:
        return None, text
    try:
        meta = json.loads(m.group(1))
    except ValueError:
        return None, text
    return (meta, text[m.end():]) if isinstance(meta, dict) else (None, text)


def read_text(path, art, text=None):
    section, stack, table = "", [], []
    meta, raw = take_representation(text if text is not None else _read_bytes_text(path))
    if meta:
        art["meta"]["representation"] = meta
    lines = split_unbroken(raw)

    def flush():
        """A run of pipe-table lines (header, --- separator, rows) becomes a table, like a DOCX table: one row unit per data row, keyed by its header."""
        grid = [_pipe_cells(t) for _, t in table if not re.match(r"^\s*\|?[\s:|-]+\|?\s*$", t)]
        if len(grid) >= 2 and re.match(r"^\s*\|?[\s:|-]+\|?\s*$", table[1][1]):
            ref = {"section": section} if section else {}
            if stack:
                ref["path"] = " > ".join(h for h in stack if h)
            art["tables"].append({"ref": ref, "headers": grid[0], "rows": grid[1:]})
            for i, row in enumerate(grid[1:], start=2):
                row = row + [""] * (len(grid[0]) - len(row))
                add_unit(art, " | ".join(c for c in row if c), {**ref, "tableRow": i, "line": table[i][0]}, "row", **dict(zip(grid[0], row)))
        else:                                                   # pipes without a table structure: ordinary text lines
            for ln, t in table:
                add_unit(art, t.strip(), {"line": ln, **({"section": section} if section else {})}, "text")
        table.clear()
    for line_no, line in enumerate(lines, start=1):
        if re.match(r"^\s*\|.*\|\s*$", line):
            table.append((line_no, line))
            continue
        if table:
            flush()
        m = re.match(r"^\s{0,3}(#{1,6})\s+(.*)", line)
        if m:
            section = m.group(2).strip()
            _heading_path(stack, len(m.group(1)), section)
        if line.strip():
            ref = {"line": line_no}
            if section:
                ref["section"] = section
                if stack:
                    ref["path"] = " > ".join(h for h in stack if h)
            add_unit(art, line.strip(), ref, "heading" if m else "text")
    if table:
        flush()


def _docx_comments(z):
    """{comment id: {author, date, text}} from word/comments.xml (empty when the document has no comments)."""
    if "word/comments.xml" not in z.namelist():
        return {}
    try:
        root = safe.fromstring(safe.zread(z, "word/comments.xml"))
    except Exception:
        return {}
    out, para_of = {}, {}
    for c in root.iter(W + "comment"):
        text = " ".join("".join(t.text or "" for t in p.iter(W + "t")).strip() for p in c.iter(W + "p")).strip()
        if text:
            out[c.get(W + "id")] = {"author": c.get(W + "author", ""), "date": c.get(W + "date", ""), "text": text}
            last = list(c.iter(W + "p"))[-1:]
            if last and last[0].get(W14 + "paraId"):
                para_of[last[0].get(W14 + "paraId")] = c.get(W + "id")
    if "word/commentsExtended.xml" in z.namelist():                   # reply chain and resolved state (DS-012)
        try:
            ext = safe.fromstring(safe.zread(z, "word/commentsExtended.xml"))
        except Exception as ex:                                      # noqa: BLE001 - the comments themselves are still returned; the thread links are reported by the caller
            out["__thread_error__"] = {"author": "", "date": "", "text": f"{type(ex).__name__}"}
            return out
        for e in ext:
            cid = para_of.get(e.get(W15 + "paraId"))
            if cid in out:
                parent = para_of.get(e.get(W15 + "paraIdParent"))
                if parent in out:
                    out[cid]["replyTo"] = parent
                if e.get(W15 + "done") == "1":
                    out[cid]["resolved"] = True
    return out


def _thread_note(comments, c):
    """", reply to <author>" and ", resolved" for a comment that answers another or closes a thread (empty for a plain comment)."""
    note = ""
    if c.get("replyTo") in comments:
        note += f", reply to {comments[c['replyTo']]['author'] or 'an earlier comment'}'s comment {c['replyTo']}"
    if c.get("resolved"):
        note += ", resolved"
    return note


def _docx_notes_and_changes(z, root, art):
    """Footnotes and endnotes are read as units of their own; tracked changes and header/footer text are reported (DS-012). Deleted text is not read as a statement, but the document says it is there."""
    names = set(z.namelist())
    for part, label in (("word/footnotes.xml", "Footnote"), ("word/endnotes.xml", "Endnote")):
        if part not in names:
            continue
        try:
            notes = safe.fromstring(safe.zread(z, part))
        except Exception as ex:                                      # noqa: BLE001
            limit(art, f"{part} could not be parsed ({type(ex).__name__}): the {label.lower()}s were not read")
            continue
        for n in notes:
            if n.get(W + "type") in ("separator", "continuationSeparator", "continuationNotice"):
                continue
            text = " ".join("".join(t.text or "" for t in p.iter(W + "t")).strip() for p in n.iter(W + "p")).strip()
            if text:
                add_unit(art, f"[{label} {n.get(W + 'id')}] {text}", {"note": n.get(W + "id"), "kind": label.lower()}, "text")
    ins, dele = list(root.iter(W + "ins")), list(root.iter(W + "del"))
    if ins or dele:
        gone = [" ".join("".join(t.text or "" for t in d.iter(W + "delText")).split()) for d in dele]
        gone = [g for g in gone if g]
        limit(art, f"the document holds tracked changes: {len(ins)} insertion(s) are read as ordinary text; {len(dele)} deletion(s) are not read as statements"
              + (f" (deleted text, first {min(3, len(gone))}: " + "; ".join(f'"{g[:80]}"' for g in gone[:3]) + ")" if gone else "") + ". Accept or reject the changes in Word to settle the text.",
              ["accept or reject the tracked changes in Word and re-supply the file"])
    parts = sorted(n for n in names if re.match(r"word/(?:header|footer)\d*\.xml$", n))
    shown = []
    for part in parts:
        try:
            txt = " ".join("".join(t.text or "" for t in p.iter(W + "t")).strip() for p in safe.fromstring(safe.zread(z, part)).iter(W + "p")).strip()
        except Exception as ex:                                      # noqa: BLE001
            limit(art, f"{part} could not be parsed ({type(ex).__name__})")
            continue
        if txt:
            shown.append(txt[:60])
    if shown:
        limit(art, f"the document has header/footer text that is not read as statements ({len(shown)} part(s), e.g. \"{shown[0]}\")")


def _body_blocks(parent):
    """The paragraphs and tables of a body in reading order, looking inside content controls (w:sdt, a form field or a templated block), which Word wraps around real content."""
    for el in parent:
        if el.tag == W + "sdt":
            gallery = el.find(f"{W}sdtPr/{W}docPartObj/{W}docPartGallery")
            if gallery is not None and re.search(r"(?i)table of contents", gallery.get(W + "val", "")):
                continue                                          # the generated table of contents repeats the headings and their page numbers: navigation, not content
            content = el.find(W + "sdtContent")
            if content is not None:
                yield from _body_blocks(content)
        else:
            yield el


_MONO_FONT = re.compile(r"(?i)consolas|courier|lucida console|menlo|monaco|cascadia|source code|dejavu sans mono|\bmono\b")
_MONO_STYLE = re.compile(r"(?i)code|preformatted|verbatim|source|plain\s*text|macro\s*text")       # Word's Plain Text / Macro Text styles are fixed-width too
_DRAWN = re.compile("[─-╿▀-▟▲▼►◄]")       # box-drawing and block characters and the triangle arrows of a drawn flow


def _is_diagram_paragraph(el, text, style):
    """True for a line of a drawn flow or a code block: its runs use a fixed-width font, its style is a code style, or it holds box-drawing characters. Ordinary prose that uses an arrow
    ("Peer → Lead") is none of these."""
    if _DRAWN.search(text) or _MONO_STYLE.search(style or ""):
        return True
    mono = other = 0                                              # characters set in a fixed-width font and in any other font
    for r in el.iter(W + "r"):
        n = len("".join(t.text or "" for t in r.iter(W + "t")).strip())
        fonts = [f.get(W + a) or "" for f in r.iter(W + "rFonts") for a in ("ascii", "hAnsi")]
        fonts = [f for f in fonts if f]
        if fonts and all(_MONO_FONT.search(f) for f in fonts):
            mono += n
        else:
            other += n
    return mono > 0 and mono >= other


_STATE_LINE = re.compile(r"[A-Z][A-Z0-9 _/-]{2,40}(?: \([^)]*\))?")


def _diagram_flags(blocks):
    """[bool] per body block: True when the block is a line of a drawn flow. A status label that sits in the normal font between the lines of a flow ("OPEN", "RESPONSE_PROVIDED") belongs to it."""
    flags, texts = [], []
    for el in blocks:
        if el.tag != W + "p":
            flags.append(False)
            texts.append(None)
            continue
        text = "".join(t.text or "" for t in el.iter(W + "t")).strip()
        style = el.find(f"{W}pPr/{W}pStyle")
        sval = style.get(W + "val", "") if style is not None else ""
        texts.append(None if (not text or re.match(r"(?i)toc\d*$|tocheading|heading|title", sval)) else text)
        flags.append(bool(text) and not re.match(r"(?i)toc\d*$|tocheading|heading|title", sval) and _is_diagram_paragraph(el, text, sval))
    for _ in range(2):                                              # a label next to a flow line (a chain of them, one step at a time)
        for i, text in enumerate(texts):
            if text is None or flags[i] or not _STATE_LINE.fullmatch(text):
                continue
            prev = next((j for j in range(i - 1, -1, -1) if texts[j] is not None or blocks[j].tag != W + "p"), None)
            nxt = next((j for j in range(i + 1, len(blocks)) if texts[j] is not None or blocks[j].tag != W + "p"), None)
            if (prev is not None and flags[prev]) or (nxt is not None and flags[nxt]):
                flags[i] = True
    return flags


def read_docx(path, art):
    try:
        z = zipfile.ZipFile(path)
        root = safe.fromstring(safe.zread(z, "word/document.xml"))
    except (zipfile.BadZipFile, KeyError):
        return limit(art, "not a valid DOCX (corrupt or password protected)", ["re-save as DOCX, or export PDF/TXT"], "ERROR", False)
    section, stack = "", []
    comments = _docx_comments(z)
    if comments.pop("__thread_error__", None):
        limit(art, "word/commentsExtended.xml could not be parsed: the reply chain and resolved state of the comments are not known")
    seen_comments = set()

    def sec_ref():
        ref = {"section": section} if section else {}
        if section and stack:                                     # the chain of headings above this one (document hierarchy)
            ref["path"] = " > ".join(h for h in stack if h)
        return ref

    def add_comments(el):
        """Review comments anchored in this element become units of their own, with the commented text and the author, so they are read as source statements."""
        for p in (el.iter(W + "p") if el.tag != W + "p" else [el]):
            anchored = "".join(t.text or "" for t in p.iter(W + "t")).strip()
            for mark in list(p.iter(W + "commentRangeStart")) + list(p.iter(W + "commentReference")):
                cid = mark.get(W + "id")
                if cid in seen_comments or cid not in comments:
                    continue
                seen_comments.add(cid)
                c = comments[cid]
                who = " ".join(x for x in (c["author"], c["date"][:10]) if x)
                on = f' on "{anchored[:160]}"' if anchored else ""
                add_unit(art, f"[Document comment{' by ' + who if who else ''}{_thread_note(comments, c)}{on}] {c['text']}", {**sec_ref(), "comment": cid, **({"replyTo": c["replyTo"]} if c.get("replyTo") else {})}, "text")
    diagram = []                                                  # the lines of a drawn flow or a code block, kept together as ONE unit

    def flush_diagram():
        if diagram:
            unit = add_unit(art, "\n".join(diagram), sec_ref(), "diagram")
            if unit is not None:
                unit["text"] = "\n".join(diagram)                  # the columns are the meaning of a drawn flow: the first line keeps its indent
            diagram.clear()
    blocks = list(_body_blocks(root.find(W + "body")))
    drawn = _diagram_flags(blocks)
    for bi, el in enumerate(blocks):
        if el.tag in (W + "p", W + "tbl"):
            add_comments(el)
        if el.tag == W + "p":
            raw = "".join(t.text or "" for t in el.iter(W + "t"))
            text = raw.strip()
            style = el.find(f"{W}pPr/{W}pStyle")
            sval = style.get(W + "val", "") if style is not None else ""
            if not text or re.match(r"(?i)toc\d*$|tocheading", sval):          # TOC1/TOC2 lines and the contents heading are navigation, never statements
                continue
            if drawn[bi]:
                diagram.append(raw.rstrip())
                continue
            flush_diagram()
            if re.match(r"(?i)heading|title", sval):
                section = text
                lvl = re.search(r"\d+", sval)
                _heading_path(stack, 1 if re.match(r"(?i)title", sval) else int(lvl.group(0)) if lvl else 1, text)
                add_unit(art, text, {"section": text, **{k: v for k, v in sec_ref().items() if k == "path"}}, "heading")
            else:
                add_unit(art, text, sec_ref(), "text")
        elif el.tag == W + "tbl":
            flush_diagram()
            grid = [["".join(t.text or "" for t in c.iter(W + "t")).strip() for c in tr.findall(W + "tc")]
                    for tr in el.findall(W + "tr")]
            grid = [r for r in grid if any(r)]
            if grid:
                ref = sec_ref()
                art["tables"].append({"ref": ref, "headers": grid[0], "rows": grid[1:]})
                for i, row in enumerate(grid[1:], start=2):
                    add_unit(art, " | ".join(c for c in row if c), {**ref, "tableRow": i}, "row", **dict(zip(grid[0], row)))
    flush_diagram()
    for cid, c in comments.items():                               # a comment whose anchor could not be placed is still kept
        if cid not in seen_comments:
            who = " ".join(x for x in (c["author"], c["date"][:10]) if x)
            add_unit(art, f"[Document comment{' by ' + who if who else ''}{_thread_note(comments, c)}] {c['text']}", {"comment": cid, **({"replyTo": c["replyTo"]} if c.get("replyTo") else {})}, "text")
    if comments:
        art["meta"]["comments"] = len(comments)
    _docx_notes_and_changes(z, root, art)
    media = [n for n in z.namelist() if n.startswith("word/media/")]
    if media:
        saved = _extract_docx_images(z, media, art)
        text_chars = sum(len(u["text"]) for u in art["units"])
        where = f"; the pictures were extracted to {os.path.dirname(saved[0])} for visual analysis" if saved else ""
        mostly = " The document is mostly pictures: analyse them visually before relying on its text." if text_chars < 500 else ""
        limit(art, f"document contains {len(media)} embedded picture(s); picture content (screenshots, diagrams) was not read{where}.{mostly}",
              ["open the extracted images (Read the PNG/JPG) and analyse them visually", "or pass the images as separate PNG/JPG inputs"])
    art["meta"]["pageReferences"] = "DOCX stores no page numbers; section headings are used as references"


def _extract_docx_images(z, media, art):
    """Copies the pictures of a DOCX to a private folder in the OS temp directory (never next to the user's file) so they can be analysed visually."""
    import tempfile
    key = (art["meta"].get("sha256") or art.get("name") or "docx")[:12]
    folder = os.path.join(tempfile.gettempdir(), "qa-docx-images", key)
    saved = []
    try:
        os.makedirs(folder, exist_ok=True)
        for n in media:
            dest = os.path.join(folder, os.path.basename(n))
            with open(dest, "wb") as f:
                f.write(z.read(n))
            saved.append(dest)
        art["meta"]["embeddedImages"] = saved
    except OSError:
        return []
    return saved


def read_doc(path, art):
    limit(art, "legacy binary .doc cannot be parsed without Word or LibreOffice", ["Save As .docx", "export to PDF or TXT"], STATUS_UNSUPPORTED, False)


def read_ppt(path, art):
    limit(art, "legacy binary .ppt cannot be parsed", ["Save As .pptx", "export to PDF"], STATUS_UNSUPPORTED, False)


def read_pptx(path, art):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return limit(art, "not a valid PPTX", ["export to PDF"], "ERROR", False)
    num = lambda n: int(re.search(r"(\d+)", n.split("/")[-1]).group(1))
    slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=num)
    for n in slides:
        no = num(n)
        for p in safe.fromstring(safe.zread(z, n)).iter(A + "p"):
            add_unit(art, "".join(t.text or "" for t in p.iter(A + "t")), {"slide": no}, "text")
        notes = f"ppt/notesSlides/notesSlide{no}.xml"
        if notes in z.namelist():
            for p in safe.fromstring(safe.zread(z, notes)).iter(A + "p"):
                add_unit(art, "".join(t.text or "" for t in p.iter(A + "t")), {"slide": no, "part": "notes"}, "note")
    if any(x.startswith("ppt/media/") for x in z.namelist()):
        limit(art, "slides contain pictures; picture content (for example an architecture image) was not read",
              ["pass the exported PNG/PDF for visual analysis"])
    art["meta"]["slides"] = len(slides)


def _pdf_text_streams(raw):
    pages = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        data = m.group(1)
        try:
            data = safe.decompress(data)
        except zlib.error:
            pass
        if b"BT" in data and b"ET" in data:
            pages.append(data)
    return pages


def _pdf_strings(stream):
    out = []
    for m in re.finditer(rb"\((?:\\.|[^\\()])*\)\s*Tj|\[.*?\]\s*TJ|T\*", stream, re.S):
        tok = m.group(0)
        if tok == b"T*":
            out.append("\n")
            continue
        parts = re.findall(rb"\(((?:\\.|[^\\()])*)\)", tok)
        s = b"".join(parts).replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
        out.append(s.decode("latin-1") + ("\n" if tok.endswith(b"Tj") else ""))
    return "".join(out)


def read_pdf(path, art):
    try:
        from pypdf import PdfReader  # optional
    except ImportError:
        PdfReader = None
    if PdfReader:
        try:
            reader = PdfReader(path)
            for i, page in enumerate(reader.pages, start=1):
                for line in (page.extract_text() or "").splitlines():
                    add_unit(art, line, {"page": i}, "text")
            art["meta"]["pages"] = len(reader.pages)
        except Exception as err:  # encrypted or damaged
            return limit(art, f"PDF could not be read: {err}", ["export without a password", "pass screenshots"], "ERROR", False)
        if not art["units"]:
            limit(art, "no text layer found (scanned PDF?)", ["pass page images for visual analysis"], "NEEDS_VISUAL_ANALYSIS")
        return
    raw = Path(path).read_bytes()
    if b"/Encrypt" in raw:
        return limit(art, "PDF is encrypted", ["supply an unprotected copy"], "ERROR", False)
    for i, s in enumerate(_pdf_text_streams(raw), start=1):
        for line in _pdf_strings(s).splitlines():
            add_unit(art, line, {"page": i}, "text")
    limit(art, "pypdf is not installed: text was read with a basic built-in extractor; page numbers are the order of text streams (approximate) and complex font encodings may be missed",
          ["pip install pypdf for full extraction"])
    if not art["units"]:
        limit(art, "no extractable text (scanned or font-encoded PDF)", ["pass page images for visual analysis", "pip install pypdf"], "NEEDS_VISUAL_ANALYSIS")


def read_code(path, art):
    """Playwright/other test code: each test title becomes a unit so tests can be deduplicated and traced."""
    text = _read_bytes_text(path)
    art["meta"]["isPlaywright"] = "@playwright/test" in text
    for n, line in enumerate(text.splitlines(), start=1):
        m = re.search(r"\b(?:test|it)(?:\.(?!describe)\w+)?\s*\(\s*(['\"`])(.+?)\1", line)
        if m:
            add_unit(art, m.group(2), {"line": n}, "test", code=line.strip())
        elif re.search(r"\bdescribe\s*\(", line):
            d = re.search(r"describe\s*\(\s*(['\"`])(.+?)\1", line)
            if d:
                add_unit(art, d.group(2), {"line": n}, "suite")
    art["meta"]["code"] = text[:200000]   # not "source": that key holds the source identity (type/key/location)


def read_xml(path, art):
    try:
        root = safe.fromstring(Path(path).read_bytes())
    except ET.ParseError as err:
        return limit(art, f"invalid XML: {err}", ["fix the XML"], "ERROR", False)
    tag = root.tag.split('}')[-1].lower()
    if tag in ("testsuites", "testsuite") and (tag == "testsuite" or any(ch.tag.split('}')[-1].lower() == "testsuite" for ch in root)):
        art["meta"]["junit"] = True                         # a JUnit test report (Playwright, pytest, Maven ...): execution results, not a document

    def walk(el, trail):
        here = f"{trail}/{el.tag.split('}')[-1]}"
        if el.text and el.text.strip():
            add_unit(art, el.text, {"xmlPath": here}, "value")
        for k, v in el.attrib.items():
            if v.strip() and k.lower() in ("name", "label", "title", "text", "value", "id"):
                add_unit(art, v, {"xmlPath": here, "attr": k}, "value")
        for ch in el:
            walk(ch, here)
    walk(root, "")


class _Html(HTMLParser):
    """Plain mode (HTML files, unchanged): one unit per text node, plus an element unit for form-like tags.
    Structured mode (rich text from a platform: Confluence, Azure DevOps, Jira): inline text is joined into one unit per block, headings
    become `section`, and each table becomes a table plus one `row` unit per data row, all carrying `base_ref`."""
    BLOCK = {"p", "li", "div", "ul", "ol", "pre", "blockquote", "section", "article", "br", "hr", "table", "tr", "caption", "dd", "dt"}
    HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")

    def __init__(self, art, base_ref=None, structured=False):
        super().__init__(convert_charrefs=True)
        self.art, self.stack, self.title, self.skip = art, [], "", 0
        self.structured, self.base, self.section = structured, dict(base_ref or {}), ""
        self.buf, self.heading, self.href = [], False, ""
        self.tdepth, self.rows, self.row, self.cell, self.ntables = 0, [], None, None, 0
        self.open_el = None

    def _ref(self, **extra):
        ref = dict(self.base)
        if self.section:
            ref["section"] = self.section
        ref.update(extra)
        return ref

    def _flush(self):
        text = " ".join(" ".join(self.buf).split())
        self.buf = []
        if not text:
            return
        if self.heading:
            self.section = text
            add_unit(self.art, text, dict(self.base, section=text), "heading")
        else:
            add_unit(self.art, text, self._ref(), "text")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.structured:
            if tag in ("script", "style"):
                self.skip += 1
            if tag == "table":
                self._flush()
                self.tdepth += 1
                if self.tdepth == 1:
                    self.rows = []
            elif tag == "tr" and self.tdepth == 1:
                self.row = []
            elif tag in ("td", "th") and self.tdepth == 1:
                self.cell = []
            elif tag in self.HEADINGS:
                self._flush()
                self.heading = True
            elif tag in self.BLOCK and self.cell is None:
                self._flush()
            if tag == "a" and a.get("href"):
                self.href = a["href"]
            return
        self.stack.append(tag)
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("input", "select", "textarea", "button", "a", "form", "img", "nav", "table"):
            label = a.get("aria-label") or a.get("placeholder") or a.get("title") or a.get("alt") or a.get("name") or a.get("id") or ""
            role = a.get("role") or {"button": "button", "a": "link"}.get(tag, "")
            ref = {"element": tag}
            if self.title:
                ref["screen"] = self.title
            u = add_unit(self.art, label, ref, "element", tag=tag, type=a.get("type", ""), id=a.get("id", ""),
                         name=a.get("name", ""), href=a.get("href", ""), required="required" in a, placeholder=a.get("placeholder", ""), role=role)
            if tag in ("button", "a") and not label:
                self.open_el = u      # its visible text becomes the element name (handle_data)
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            ref = {"element": tag}
            if self.title:
                ref["screen"] = self.title
            self.open_el = add_unit(self.art, "", ref, "element", tag=tag, type="", id=a.get("id", ""), name="", href="", required=False, placeholder="", role="heading")

    def handle_endtag(self, tag):
        if self.structured:
            if tag in ("script", "style"):
                self.skip = max(0, self.skip - 1)
            if tag in ("td", "th") and self.tdepth == 1 and self.cell is not None:
                if self.row is not None:
                    self.row.append(" ".join(" ".join(self.cell).split()))
                self.cell = None
            elif tag == "tr" and self.tdepth == 1 and self.row is not None:
                if any(self.row):
                    self.rows.append(self.row)
                self.row = None
            elif tag == "table":
                if self.tdepth == 1:
                    self._table()
                self.tdepth = max(0, self.tdepth - 1)
            elif tag in self.HEADINGS:
                self._flush()
                self.heading = False
            elif tag in self.BLOCK and self.cell is None:
                self._flush()
            if tag == "a":
                self.href = ""
            return
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("button", "a", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.open_el = None
        if self.stack:
            self.stack.pop()

    def _table(self):
        rows = [r for r in self.rows if any(r)]
        self.rows = []
        if not rows:
            return
        self.ntables += 1
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        headers = [h or f"col{i + 1}" for i, h in enumerate(rows[0])]
        ref = self._ref(table=self.ntables)
        self.art["tables"].append({"ref": ref, "headers": headers, "rows": rows[1:]})
        for i, row in enumerate(rows[1:], start=2):
            add_unit(self.art, " | ".join(c for c in row if c), {**ref, "row": i}, "row", **dict(zip(headers, row)))

    def handle_data(self, data):
        if self.skip or not data.strip():
            return
        if self.structured:
            if self.cell is not None:
                self.cell.append(data.strip())
            else:
                self.buf.append(data.strip())
            if self.href and self.cell is None:
                add_unit(self.art, data.strip(), self._ref(), "link", href=self.href)
            return
        cur = self.stack[-1] if self.stack else ""
        if self.open_el is not None:
            self.open_el["text"] = (self.open_el["text"] + " " + data.strip()).strip()
        if cur == "title":
            self.title = data.strip()
        kind = "heading" if cur in ("h1", "h2", "h3", "h4", "h5", "h6") else ("label" if cur in ("label", "button", "th") else "text")
        add_unit(self.art, data, {"element": cur or "text"}, kind)

    def close(self):
        if self.structured:
            self._flush()
        super().close()


def html_units(art, html, base_ref=None):
    """Rich text from a platform API (storage-format XHTML, Azure DevOps HTML fields) -> units with sections, table rows and `base_ref`."""
    p = _Html(art, base_ref, structured=True)
    p.feed(html or "")
    p.close()


def read_html(path, art):
    raw = _read_bytes_text(path)
    from .. import htmlui
    if htmlui.is_app(raw) and htmlui.read_into(art, raw, art.get("name") or path):      # an application mockup: its pages and controls, not its text nodes
        return
    p = _Html(art)
    p.feed(raw)
    art["meta"]["title"] = p.title
