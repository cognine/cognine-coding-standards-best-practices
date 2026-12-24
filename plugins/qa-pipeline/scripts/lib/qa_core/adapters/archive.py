"""Archive (.zip) inputs: a project or document bundle is read member by member through the normal format readers, with hard limits.

Never extracted to the project: each readable member is written to a private temporary folder, read, and removed. Folders that are never requirements
(node_modules, .git, build output, caches) are skipped without being opened, so an archive of a front-end project with tens of thousands of files is
read in seconds. What was read and what was skipped (and why) is recorded in the artifact's limitations, never silently dropped."""
import os
import posixpath
import shutil
import tempfile
import zipfile

from ..model import add_unit, limit, new_artifact

SKIP_DIRS = {".git", ".svn", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "out", "coverage", "allure-report", "allure-results",
             "playwright-report", "test-results", ".qa-cache", ".temp-cache", ".idea", ".vscode", ".next", ".cache", "target", "bin", "obj"}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", "poetry.lock", ".ds_store", "thumbs.db"}
DOC_EXT = {"md", "markdown", "txt", "docx", "pdf", "xlsx", "csv", "yaml", "yml", "html", "htm", "feature", "pptx", "rtf"}
CODE_EXT = {"ts", "js"}                                   # only test code (*.spec.*, *.test.*), which can be deduplicated and traced; application source is not a requirement
MAX_MEMBERS_READ = 300
MAX_MEMBER_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
MAX_RATIO = 200                                           # uncompressed / compressed: above this a member is treated as a zip bomb and skipped


def _unsafe(name):
    n = name.replace("\\", "/")
    return n.startswith("/") or (len(n) > 1 and n[1] == ":") or ".." in n.split("/")


def _classify(info):
    """(read it?, reason when not). Decided from the name and sizes only; nothing is opened."""
    name = info.filename.replace("\\", "/")
    if info.is_dir():
        return False, None
    if _unsafe(name):
        return False, "unsafe path"
    parts = name.split("/")
    base = parts[-1].lower()
    if any(p.lower() in SKIP_DIRS for p in parts[:-1]):
        return False, "inside a build, cache or dependency folder"
    if base in SKIP_NAMES:
        return False, "lock or system file"
    ext = base.rsplit(".", 1)[-1] if "." in base else ""
    is_test_code = ext in CODE_EXT and (".spec." in base or ".test." in base)
    is_small_json = ext == "json" and info.file_size <= 1024 * 1024
    if ext not in DOC_EXT and not is_test_code and not is_small_json:
        return False, "not a document, spreadsheet, test file or data file"
    if info.file_size > MAX_MEMBER_BYTES:
        return False, "larger than %d MB" % (MAX_MEMBER_BYTES // (1024 * 1024))
    if info.compress_size > 0 and info.file_size / info.compress_size > MAX_RATIO:
        return False, "compression ratio looks like a zip bomb"
    return True, None


def read_zip(path, art):
    from . import REGISTRY
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as err:
        return limit(art, "not a readable zip archive: %s" % err, ["re-create the archive", "pass the files themselves"], "ERROR", False)
    skipped = {}
    chosen = []
    with z:
        infos = z.infolist()
        art["meta"]["archiveEntries"] = len(infos)
        for info in infos:
            ok, why = _classify(info)
            if ok:
                chosen.append(info)
            elif why:
                skipped[why] = skipped.get(why, 0) + 1
        over = max(0, len(chosen) - MAX_MEMBERS_READ)
        if over:
            skipped["beyond the %d-file limit" % MAX_MEMBERS_READ] = over
            chosen = chosen[:MAX_MEMBERS_READ]
        tmp = tempfile.mkdtemp(prefix="qa-archive-")
        read, failed, total = 0, [], 0
        try:
            for i, info in enumerate(chosen):
                if total + info.file_size > MAX_TOTAL_BYTES:
                    skipped["beyond the %d MB total limit" % (MAX_TOTAL_BYTES // (1024 * 1024))] = len(chosen) - i
                    break
                name = info.filename.replace("\\", "/")
                ext = name.rsplit(".", 1)[-1].lower()
                adapter = REGISTRY.get(ext)
                if adapter is None:
                    skipped["format not supported"] = skipped.get("format not supported", 0) + 1
                    continue
                target = os.path.join(tmp, "m%04d.%s" % (i, ext))
                try:
                    with z.open(info) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                    sub = new_artifact(posixpath.basename(name), {"kind": "archive-member", "path": name}, ext, assign_id=False)
                    adapter(target, sub)
                except Exception as err:                  # one bad member must not stop the archive
                    failed.append("%s (%s)" % (name, type(err).__name__))
                    continue
                total += info.file_size
                read += 1
                for u in sub["units"]:
                    ref = dict(u.get("ref") or {})
                    ref["archiveMember"] = name
                    add_unit(art, u.get("text", ""), ref, u.get("kind", "text"), **(u.get("data") or {}))
                for t in sub.get("tables", []):
                    t = dict(t)
                    t["archiveMember"] = name
                    art["tables"].append(t)
                for lim in sub["status"]["limitations"]:
                    art["status"]["limitations"].append("%s: %s" % (name, lim))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    art["meta"]["archive"] = {"read": read, "skipped": skipped, "failed": failed}
    note = "archive: %d of %d entries read" % (read, len(infos))
    if skipped:
        note += "; skipped " + ", ".join("%d %s" % (n, why) for why, n in sorted(skipped.items(), key=lambda kv: -kv[1]))
    limit(art, note)
    if failed:
        limit(art, "could not be read: " + "; ".join(failed[:10]) + (" ..." if len(failed) > 10 else ""))
    if read == 0:
        limit(art, "the archive holds no readable requirement, test or data file", ["unpack it and pass the documents", "pass the files themselves"], "ERROR", False)
    return art
