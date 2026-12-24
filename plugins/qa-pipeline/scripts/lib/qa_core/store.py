"""Download store for fetched binary content. There is NO cross-run extraction cache and no cache folder (`.qa-cache`, `.temp-cache`) is ever created. Within a run each input is extracted once and kept as the
run's extracted-input artifact (see `qa_core.keep_extraction`), which later calls read. Downloaded images and scanned PDFs are kept under their content hash in the OS temp folder only
so they stay readable for visual analysis; the OS temp folder is not part of the project, the run or the release.
"""
import datetime
import hashlib
import os
import tempfile
import time

from . import adapters

REMOTE_VERSION = "1"          # bump when fetchers.py changes what it extracts from a remote source


def remote_version():
    return f"{adapters.PARSER_VERSION}.{REMOTE_VERSION}"


def save_download(body, ext):
    """Keep downloaded bytes under their content hash in the OS temp folder and return the path."""
    sha = hashlib.sha256(body).hexdigest()
    folder = os.path.join(tempfile.gettempdir(), "qa-pipeline-downloads")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{sha[:24]}.{ext or 'bin'}")
    if not os.path.exists(path):
        tmp = path + ".tmp"
        with open(tmp, "wb") as h:
            h.write(body)
        os.replace(tmp, path)
    return path


def _iso(t=None):
    return datetime.datetime.fromtimestamp(t if t is not None else time.time()).isoformat(timespec="seconds")
