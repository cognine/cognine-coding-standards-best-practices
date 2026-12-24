from pathlib import Path
import csv
import io
import json
import re
import zipfile

from ..model import decode_bytes, add_unit, limit, STATUS_UNSUPPORTED
from .. import safe

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def _table(art, ref, headers, rows, nums=None, header_row=None):
    """`nums` (XLSX only): the worksheet's own row number of each data row and of the header row, so a reference names the row Excel shows
    even when blank rows or title rows above the header were skipped. Without them the row is the position after the header (header = row 1)."""
    table = {"ref": ref, "headers": headers, "rows": rows}
    if nums is not None and len(nums) == len(rows):
        table["rowNums"], table["headerRow"] = list(nums), header_row
    art["tables"].append(table)
    for i, row in enumerate(rows, start=2):
        data = {h: v for h, v in zip(headers, row) if h}
        add_unit(art, " | ".join(str(v) for v in row if str(v).strip()), {**ref, "row": i}, "row", **data)   # unit refs keep their position numbering (unchanged behaviour)


def _split_header_nums(grid, numbers=None):
    """(headers, rows, source row numbers of the rows, source row number of the header). `numbers` are the source row numbers of `grid`, when known."""
    numbers = list(numbers) if numbers is not None else list(range(1, len(grid) + 1))
    keep = [k for k, r in enumerate(grid) if any(str(c).strip() for c in r)]
    grid, numbers = [grid[k] for k in keep], [numbers[k] for k in keep]
    if not grid:
        return [], [], [], None
    width = max(len(r) for r in grid)
    grid = [list(r) + [""] * (width - len(r)) for r in grid]
    start = _header_row(grid)
    headers = [str(c).strip() or f"col{i + 1}" for i, c in enumerate(grid[start])]
    return headers, grid[start + 1:], numbers[start + 1:], numbers[start]


def _split_header(grid):
    headers, rows, _, _ = _split_header_nums(grid)
    return headers, rows


def _header_row(grid):
    """Exports often start with a title row (e.g. an Azure DevOps test-plan title): use the first of the top
    rows that holds at least two known header names; otherwise the first row."""
    from ..records import canonical_header
    for i, row in enumerate(grid[:12]):
        if sum(1 for c in row if canonical_header(c)) >= 2:
            return i
    return 0


CSV_MARK = "#qa-pipeline-representation"


def read_csv(path, art):
    text = decode_bytes(Path(path).read_bytes())
    if text.startswith(CSV_MARK):                               # a readable copy written by this plugin (audit.render_view_csv): row 1 says what it is
        first, _, rest = text.partition("\n")
        row = next(csv.reader([first.rstrip("\r")]), [])
        try:
            meta = json.loads(row[1]) if len(row) >= 2 and row[0] == CSV_MARK else None
        except ValueError:
            meta = None
        if isinstance(meta, dict):
            art["meta"]["representation"] = meta
            text = rest
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    headers, rows = _split_header(list(csv.reader(io.StringIO(text), dialect)))
    _table(art, {"file": art["name"]}, headers, rows)


TRAILING = re.compile(r"(?:\s|//[^\n]*\n|/\*.*?\*/)*[}\]]", re.S)


def strip_jsonc(text):
    """JSON with // or /* */ comments and trailing commas (tsconfig.json and the like) as plain JSON. Text inside strings is never touched."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':                                            # a string is copied as it is, escapes included
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            while i < n and text[i] not in "\r\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            out.append(" ")
        elif c == "," and TRAILING.match(text, i + 1):
            i += 1                                              # a trailing comma
        else:
            out.append(c)
            i += 1
    return "".join(out)


def read_json(path, art):
    raw = Path(path).read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw)
    except ValueError as err:
        try:
            data = json.loads(strip_jsonc(raw))                 # strict JSON failed: comments and trailing commas (JSONC) are tolerated
        except ValueError:
            return limit(art, f"invalid JSON: {err}", ["fix the JSON or export the content as CSV/XLSX"], "ERROR", False)
    from . import api
    if api.is_openapi(data):          # OpenAPI / Swagger: operations, parameters, schemas, responses
        art["meta"]["json"] = None
        return api.read_openapi(data, art)
    art["meta"]["json"] = data if len(json.dumps(data)) < 2_000_000 else None
    _walk_json(art, data)


def _walk_json(art, data, path="$"):
    """Lists of flat dicts become a table; every other string leaf becomes a unit with its JSON path."""
    if isinstance(data, list) and data and all(isinstance(x, dict) for x in data) and \
            all(not isinstance(v, (dict, list)) for x in data for v in x.values()):
        headers = list(dict.fromkeys(k for x in data for k in x))
        _table(art, {"jsonPath": path}, headers, [[x.get(h, "") for h in headers] for x in data])
        return
    if isinstance(data, dict):
        for k, v in data.items():
            _walk_json(art, v, f"{path}.{k}")
    elif isinstance(data, list):
        for i, v in enumerate(data):
            _walk_json(art, v, f"{path}[{i}]")
    elif data not in (None, ""):
        add_unit(art, str(data), {"jsonPath": path}, "value")


def _col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _xlsx_cell_comments(z, sheet_part, name, art):
    """Cell notes (xl/comments*.xml) and threaded comments (xl/threadedComments/*.xml) of one worksheet become units of their own: "[Cell comment on B2 by Pat] text", a reply says which comment
    it answers. A part that cannot be parsed is reported as a limitation, never skipped silently (DS-011)."""
    rels_name = sheet_part.rsplit("/", 1)[0] + "/_rels/" + sheet_part.rsplit("/", 1)[1] + ".rels"
    if rels_name not in z.namelist():
        return
    base = sheet_part.rsplit("/", 1)[0]
    targets = []
    for rel in safe.fromstring(safe.zread(z, rels_name)):
        kind = str(rel.get("Type") or "").rsplit("/", 1)[-1]
        if kind in ("comments", "threadedComment"):
            t = str(rel.get("Target") or "")
            parts = [] if t.startswith("/") else base.split("/")
            for seg in t.lstrip("/").split("/"):
                if seg == "..":
                    if parts:
                        parts.pop()
                elif seg and seg != ".":
                    parts.append(seg)
            targets.append((kind, "/".join(parts)))
    persons = {}
    if "xl/persons/person.xml" in z.namelist():
        try:
            for pe in safe.fromstring(safe.zread(z, "xl/persons/person.xml")):
                persons[pe.get("id")] = pe.get("displayName") or ""
        except Exception as ex:                                        # noqa: BLE001 - reported below, the comments are still read
            limit(art, f"workbook persons part could not be parsed ({type(ex).__name__}): comment authors may be missing")
    q = lambda tag: "{%s}%s" % (NS["m"], tag)
    threaded_refs = set()
    for kind, part in targets:
        if kind != "threadedComment" or part not in z.namelist():
            continue
        try:
            root = safe.fromstring(safe.zread(z, part))
        except Exception as ex:                                        # noqa: BLE001
            limit(art, f"sheet '{name}': threaded comments ({part}) could not be parsed ({type(ex).__name__}); they were not read")
            continue
        ids = {}
        for tc in root:
            if not str(tc.tag).endswith("threadedComment"):
                continue
            text = "".join(x.text or "" for x in tc.iter() if str(x.tag).endswith("}text")).strip()
            cell = tc.get("ref") or ""
            ids[tc.get("id")] = cell
            if text:
                threaded_refs.add(cell)
                who = persons.get(tc.get("personId"), "")
                reply = f" (reply to a comment on {cell})" if tc.get("parentId") else ""
                resolved = " [resolved]" if tc.get("done") == "1" else ""
                add_unit(art, f"[Cell comment on {cell}{' by ' + who if who else ''}{reply}{resolved}] {text}", {"sheet": name, "cell": cell, "comment": tc.get("id")}, "text")
    for kind, part in targets:
        if kind != "comments" or part not in z.namelist():
            continue
        try:
            root = safe.fromstring(safe.zread(z, part))
        except Exception as ex:                                        # noqa: BLE001
            limit(art, f"sheet '{name}': cell notes ({part}) could not be parsed ({type(ex).__name__}); they were not read")
            continue
        authors = [a.text or "" for a in root.iter(q("author"))]
        for cm in root.iter(q("comment")):
            text = " ".join("".join(t.text or "" for t in cm.iter(q("t"))).split())
            cell = cm.get("ref") or ""
            if not text or (cell in threaded_refs and text.startswith("[Threaded comment]")):
                continue                                               # the legacy placeholder of a threaded comment: the thread itself was read above
            aid = cm.get("authorId")
            who = authors[int(aid)] if str(aid or "").isdigit() and int(aid) < len(authors) else ""
            add_unit(art, f"[Cell comment on {cell}{' by ' + who if who else ''}] {text}", {"sheet": name, "cell": cell, "comment": True}, "text")


def read_xlsx(path, art):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return limit(art, "not a valid XLSX (corrupt, or password protected)", ["re-save as XLSX without a password, or export CSV"], "ERROR", False)
    with z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in safe.fromstring(safe.zread(z, "xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        wb = safe.fromstring(safe.zread(z, "xl/workbook.xml"))
        rels = {r.get("Id"): r.get("Target") for r in safe.fromstring(safe.zread(z, "xl/_rels/workbook.xml.rels"))}
        for sheet in wb.find("m:sheets", NS):
            rid = sheet.get("{%s}id" % NS["r"])
            target = rels.get(rid, "").lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            name = sheet.get("name")
            if target not in z.namelist():
                limit(art, f"sheet '{name}' part missing")
                continue
            grid, numbers = [], []
            for row in safe.fromstring(safe.zread(z, target)).iter("{%s}row" % NS["m"]):
                cells = {}
                for c in row.findall("m:c", NS):
                    v = c.find("m:v", NS)
                    t = c.get("t")
                    if t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
                    elif v is None:
                        val = ""
                    elif t == "s":
                        val = shared[int(v.text)]
                    else:
                        val = v.text or ""
                    cells[_col_index(c.get("r"))] = val
                if cells:
                    grid.append([cells.get(i, "") for i in range(max(cells) + 1)])
                    numbers.append(int(row.get("r")) if str(row.get("r") or "").isdigit() else (numbers[-1] + 1 if numbers else 1))
            headers, rows, nums, header_row = _split_header_nums(grid, numbers)
            if headers:
                _table(art, {"sheet": name}, headers, rows, nums, header_row)
            try:
                _xlsx_cell_comments(z, target, name, art)
            except Exception as ex:                                    # noqa: BLE001 - reported, the cell values were read
                limit(art, f"sheet '{name}': cell comments could not be read ({type(ex).__name__}: {ex})")
        art["meta"]["sheets"] = [t["ref"]["sheet"] for t in art["tables"]]


def read_xls(path, art):
    try:
        import xlrd  # optional
    except ImportError:
        return limit(art, "legacy .xls needs the optional 'xlrd' package, which is not installed",
                     ["open it in Excel and Save As .xlsx", "pip install xlrd"], STATUS_UNSUPPORTED, False)
    book = xlrd.open_workbook(path)
    for sh in book.sheets():
        headers, rows = _split_header([[sh.cell_value(r, c) for c in range(sh.ncols)] for r in range(sh.nrows)])
        if headers:
            _table(art, {"sheet": sh.name}, headers, rows)
