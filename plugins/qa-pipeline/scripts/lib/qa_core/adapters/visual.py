"""Visual and diagram adapters.

Raster images carry no machine-readable text: they are registered (dimensions, hash) and marked
NEEDS_VISUAL_ANALYSIS so Claude must look at them; nothing is extracted or invented here.
Diagram formats with a structure (draw.io, VSDX, SVG text) yield components and connections with
their labels. A connection is a visual relationship only; it is never a business rule.
"""
from pathlib import Path
import base64
import re
import struct
import urllib.parse
import zipfile
from xml.etree import ElementTree as ET

from ..model import add_unit, limit, STATUS_NEEDS_VISUAL, STATUS_UNSUPPORTED
from .. import safe

VISUAL_ALT = ["Claude can view the image directly: attach/open it so it is analysed visually",
              "export the design as PDF/SVG with a text layer, or paste the labels as text"]


def _image_size(raw):
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", raw[16:24])
    if raw[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(raw):
            if raw[i] != 0xFF:
                i += 1
                continue
            marker = raw[i + 1]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", raw[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", raw[i + 2:i + 4])[0]
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", raw[6:10])
    return None


def read_image(path, art):
    raw = Path(path).read_bytes()
    size = _image_size(raw)
    if not size:
        return limit(art, "image header could not be read (corrupt or unsupported image)", ["re-export as PNG or JPG"], "ERROR", False)
    art["meta"].update(width=size[0], height=size[1], bytes=len(raw), imagePath=path)
    add_unit(art, f"Image {size[0]}x{size[1]}px (not yet analysed)", {"image": art["name"]}, "image")
    limit(art, "raster image: no text or structure was extracted; it must be analysed visually", VISUAL_ALT, STATUS_NEEDS_VISUAL)


def read_svg(path, art):
    try:
        root = safe.fromstring(Path(path).read_bytes())
    except ET.ParseError as err:
        return limit(art, f"invalid SVG: {err}", ["export again as PNG or PDF"], "ERROR", False)
    texts = [(" ".join("".join(t.itertext()).split())) for t in root.iter() if t.tag.split("}")[-1] in ("text", "title", "desc")]
    for t in texts:
        add_unit(art, t, {"svg": art["name"]}, "label")
    # draw.io embeds its model in content="..."; reuse that structure when present
    content = root.get("content")
    if content and "mxfile" in content:
        _drawio_xml(content, art)
    if not art["units"]:
        limit(art, "SVG has no text elements (labels may be outlined paths)", VISUAL_ALT, STATUS_NEEDS_VISUAL)


def _mx_cells(root):
    cells = {c.get("id"): c for c in root.iter("mxCell")}
    for c in root.iter("object"):          # draw.io wraps labelled cells in <object label=...>
        inner = c.find("mxCell")
        if inner is not None:
            inner.set("value", c.get("label", inner.get("value", "")))
            inner.set("id", c.get("id", inner.get("id")))
            cells[inner.get("id")] = inner
    return cells


def _clean(t):
    return re.sub(r"<[^>]+>", " ", (t or "")).replace("&nbsp;", " ").replace("&amp;", "&").strip()


def _drawio_xml(xml_text, art):
    try:
        root = safe.fromstring(xml_text)
    except ET.ParseError as err:
        return limit(art, f"draw.io XML invalid: {err}", ["export as PNG/SVG"], "ERROR", False)
    diagrams = list(root.iter("diagram")) or [root]
    for d_no, d in enumerate(diagrams, start=1):
        model = d if d.tag == "mxGraphModel" else d.find("mxGraphModel")
        if model is None and (d.text or "").strip():
            try:
                raw = base64.b64decode(d.text.strip())
                model = safe.fromstring(urllib.parse.unquote(safe.decompress(raw, -15).decode("utf-8")))
            except Exception:
                limit(art, f"diagram {d_no}: compressed content could not be decoded", ["export uncompressed XML or PNG/SVG"])
                continue
        if model is None:
            continue
        page = d.get("name") or f"page {d_no}"
        cells = _mx_cells(model)
        names = {i: _clean(c.get("value")) for i, c in cells.items()}
        for i, c in cells.items():
            ref = {"diagram": page, "cell": i}
            if c.get("edge") == "1":
                s, t = c.get("source"), c.get("target")
                add_unit(art, f"{names.get(s, '?')} -> {names.get(t, '?')}" + (f" [{names[i]}]" if names.get(i) else ""),
                         ref, "connection", source=names.get(s, ""), target=names.get(t, ""), label=names.get(i, ""),
                         resolved=bool(s and t and names.get(s) and names.get(t)))
            elif c.get("vertex") == "1" and names.get(i):
                style = c.get("style", "")
                add_unit(art, names[i], ref, "component", shape=(re.match(r"[^;=]+", style).group(0) if style else ""),
                         container=("container=1" in style or "swimlane" in style or "group" in style))
    art["meta"]["diagrams"] = len(diagrams)


def read_drawio(path, art):
    _drawio_xml(Path(path).read_text(encoding="utf-8", errors="replace"), art)
    if not art["units"] and art["status"]["ok"]:
        limit(art, "no labelled shapes found", VISUAL_ALT, STATUS_NEEDS_VISUAL)


def read_vsdx(path, art):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return limit(art, "not a valid VSDX", ["export the diagram as PDF/SVG/PNG from Visio"], "ERROR", False)
    pages = sorted(n for n in z.namelist() if re.match(r"visio/pages/page\d+\.xml$", n))
    page_names = {}
    if "visio/pages/pages.xml" in z.namelist():
        for p in safe.fromstring(safe.zread(z, "visio/pages/pages.xml")):
            page_names[len(page_names) + 1] = p.get("Name", "")
    for n in pages:
        no = int(re.search(r"(\d+)", n.split("/")[-1]).group(1))
        root = safe.fromstring(safe.zread(z, n))
        ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
        label = {}
        for sh in root.iter(ns + "Shape"):
            t = sh.find(ns + "Text")
            text = _clean("".join(t.itertext())) if t is not None else ""
            sid = sh.get("ID")
            label[sid] = text
            if text:
                add_unit(art, text, {"page": page_names.get(no) or no, "shape": sid}, "component", type=sh.get("Type", ""), master=sh.get("Master", ""))
        for c in root.iter(ns + "Connect"):
            pass
        links = {}
        for c in root.iter(ns + "Connect"):
            links.setdefault(c.get("FromSheet"), {})[c.get("FromCell", "")] = c.get("ToSheet")
        for sid, ends in links.items():
            b, e = ends.get("BeginX"), ends.get("EndX")
            if b and e:
                add_unit(art, f"{label.get(b, '?')} -> {label.get(e, '?')}" + (f" [{label[sid]}]" if label.get(sid) else ""),
                         {"page": page_names.get(no) or no, "shape": sid}, "connection",
                         source=label.get(b, ""), target=label.get(e, ""), label=label.get(sid, ""), resolved=bool(label.get(b) and label.get(e)))
    art["meta"]["pages"] = len(pages)
    if not art["units"]:
        limit(art, "no text-bearing shapes found", ["export to PDF/SVG/PNG from Visio"] + VISUAL_ALT, STATUS_NEEDS_VISUAL)


def read_vsd(path, art):
    limit(art, "legacy binary .vsd cannot be parsed", ["open in Visio and Save As .vsdx", "export to PDF/SVG/PNG"], STATUS_UNSUPPORTED, False)


def read_fig(path, art):
    limit(art, "a local .fig file is Figma's proprietary binary format and cannot be parsed",
          ["open the Figma link in the browser session", "export frames as PNG/PDF/SVG"], STATUS_UNSUPPORTED, False)


def read_bmpr(path, art):
    limit(art, "Balsamiq .bmpr is a SQLite container; its mockup JSON is not read by this adapter",
          ["export from Balsamiq as PDF or PNG", "open the Balsamiq Cloud link in the browser session"], STATUS_UNSUPPORTED, False)
