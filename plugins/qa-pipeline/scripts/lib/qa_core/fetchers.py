"""Remote content retrieval for PUBLIC links only: one shared HTTP helper and one function, returning the normal normalized artifact.

  web / direct file links   plain GET; the body goes to the existing file adapter chosen by content type

The plugin holds NO credential: no token, password or API key is read, typed, stored or sent. A link that needs a sign-in (Jira, Confluence, Azure DevOps, Figma, SharePoint, OneDrive,
an internal site) is never fetched here: it is opened in the user's own signed-in Claude-in-Chrome session (see UI-AND-URLS.md), and the user is asked to sign in there when a wall appears.

What this module guarantees (and the tests pin):
  * Everything stored goes through redact()/safe_url(): no query string, fragment or user info is kept.
  * 401 and 403 stay different statuses (AUTH_REQUIRED, PERMISSION_DENIED).
  * Metadata or a URL alone is never reported as content: a source is COMPLETE only when its content was read; anything less is PARTIAL,
    METADATA_ONLY, INACCESSIBLE, AUTH_REQUIRED or PERMISSION_DENIED, with the reason.
"""
import hashlib
import ipaddress
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from . import model, store
from .adapters import REGISTRY
from .adapters import documents as _documents  # noqa: F401 - imported to register the document adapters in REGISTRY (a side effect, not a name used here)
from .model import (STATUS_AUTH, STATUS_FORBIDDEN, STATUS_INACCESSIBLE, STATUS_UNSUPPORTED, STATUS_BROWSER, STATUS_EXTRACTED, limit)

USER_AGENT = "qa-pipeline/1 content-retrieval"
MAX_SLEEP = 30
ATTEMPTS = 3
MAX_CHILDREN = 25          # child pages / work items / folder files pulled in with a parent (more -> PARTIAL, listed)
MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_PAGES = 20             # paging cap for comment/children lists (more -> PARTIAL)
MAX_FIGMA_UNITS = 50000

_sleep = time.sleep        # tests replace this
_deadline = [None]         # monotonic time at which this resolve call's retrieval budget ends (None = unlimited)
DEFAULT_RETRIEVAL_SECONDS = 60
DEFAULT_REQUEST_TIMEOUT = 20


def retrieval_seconds():
    """How long all remote retrieval of one resolve call may take (QA_RETRIEVAL_SECONDS, default 60: the rest of the 120 s target is for the analysis)."""
    return _int_env("QA_RETRIEVAL_SECONDS", DEFAULT_RETRIEVAL_SECONDS)


def set_deadline(seconds):
    _deadline[0] = (time.monotonic() + seconds) if seconds else None


def time_left():
    return None if _deadline[0] is None else max(0.0, _deadline[0] - time.monotonic())


def _int_env(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def max_bytes():
    return _int_env("QA_MAX_DOWNLOAD_MB", 50) * 1024 * 1024


# ---------------------------------------------------------------------------------------------------------------- secrets
_SECRET_NAME = re.compile(r"(TOKEN|PAT|SECRET|PASSWORD|KEY|EMAIL)$", re.I)


def _secret_values():
    return sorted({v for k, v in os.environ.items() if k.startswith("QA_") and _SECRET_NAME.search(k) and len(v) >= 4}, key=len, reverse=True)


def redact(text):
    """Remove every configured secret value (and the Basic-auth strings derived from them) and any Authorization-like text from a string before it is
    stored or shown. Deliberately NOT a pattern for ordinary words: 'basic built-in extractor' must survive."""
    t = str(text)
    for v in _secret_values():
        t = t.replace(v, "***")
    t = re.sub(r"(?i)\b(authorization|x-figma-token|private-token|cookie)\s*[:=]\s*[^\s,;]+(?:\s+[^\s,;]+)?", r"\1: ***", t)
    t = re.sub(r"\bBearer\s+[A-Za-z0-9._~+/=-]{24,}", "Bearer ***", t)
    return t


def safe_url(url, hide_path=False):
    """What may be stored or shown for a URL: scheme, host, port and path. Never the query, fragment or user info (they can carry tokens).
    Capability links (SharePoint/OneDrive sharing links) carry the secret in the path, so only host and a short hash are kept."""
    p = urllib.parse.urlparse(url or "")
    host = p.hostname or ""
    port = f":{p.port}" if p.port else ""
    if hide_path:
        return f"{p.scheme}://{host}{port}/#{hashlib.sha256((url or '').encode()).hexdigest()[:10]}"
    return f"{p.scheme}://{host}{port}{p.path}"


class Fallback(Exception):
    """The source must go to the browser path instead (it is an application page, or no credential may be used)."""


class FetchError(Exception):
    """kind: AUTH_REQUIRED | PERMISSION_DENIED | NOT_FOUND | RATE_LIMITED | SERVER | NETWORK | TOO_LARGE | BLOCKED | TIME_LIMIT"""

    def __init__(self, kind, message, status=None):
        super().__init__(redact(message))
        self.kind, self.status = kind, status


# ---------------------------------------------------------------------------------------------------------------- http
_AUTH_HEADERS = {"authorization", "x-figma-token", "private-token", "cookie"}


def _private_ok():
    return os.environ.get("QA_ALLOW_PRIVATE_URLS", "") not in ("", "0", "false")


def _named_hosts():
    """Every host the user named in a QA_<PLATFORM>_HOSTS variable: naming a host is the user's statement that it may be contacted, private or not."""
    return {x.strip().lower() for k, v in os.environ.items() if k.startswith("QA_") and k.endswith("_HOSTS") for x in v.split(",") if x.strip()}


def _resolve_host(host, port):
    """getaddrinfo has no timeout of its own and can hang for a minute or more on a bad network: run it in a daemon thread and give up after
    QA_DNS_TIMEOUT seconds (default 10, never more than the time left in the retrieval budget)."""
    import threading
    box = {}

    def work():
        try:
            box["r"] = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        except OSError as err:
            box["e"] = err
    t = threading.Thread(target=work, daemon=True)
    t.start()
    wait = _int_env("QA_DNS_TIMEOUT", 10)
    left = time_left()
    t.join(min(wait, left) if left is not None else wait)
    if "r" in box:
        return box["r"]
    if "e" in box:
        raise FetchError("NETWORK", f"host {host} could not be resolved")
    raise FetchError("TIME_LIMIT" if left is not None and left <= wait else "NETWORK", f"host {host} was not resolved in time (the network is not answering)")


def _check_url(url, allow_private):
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise FetchError("BLOCKED", "only http and https links are retrieved")
    if allow_private or (p.hostname or "").lower() in _named_hosts() or (p.netloc or "").lower() in _named_hosts():
        return
    infos = _resolve_host(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise FetchError("BLOCKED", f"{p.hostname} is a private or local address; set QA_ALLOW_PRIVATE_URLS=1 to allow it")


class _Redirect(urllib.request.HTTPRedirectHandler):
    """Re-checks every redirect target and never forwards a credential to another host or down to plain http."""

    def __init__(self, allow_private):
        self.allow_private = allow_private

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is None:
            return None
        _check_url(newurl, self.allow_private)
        a, b = urllib.parse.urlparse(req.full_url), urllib.parse.urlparse(newurl)
        if (a.scheme, a.netloc) != (b.scheme, b.netloc):
            for store_ in (new.headers, new.unredirected_hdrs):
                for h in list(store_):
                    if h.lower() in _AUTH_HEADERS:
                        del store_[h]
        return new


class Resp:
    def __init__(self, status, headers, body, url):
        self.status, self.headers, self.body, self.url = status, headers, body, url

    def json(self):
        try:
            return json.loads(self.body.decode("utf-8-sig"))
        except ValueError:
            raise FetchError("SERVER", "the server did not return valid JSON")


def _retry_after(headers):
    try:
        return float(headers.get("Retry-After", ""))
    except (TypeError, ValueError):
        return None


def _http_error(code, host):
    if code == 401:
        return FetchError("AUTH_REQUIRED", f"{host} answered 401: the credential is missing, wrong or expired", code)
    if code == 403:
        return FetchError("PERMISSION_DENIED", f"{host} answered 403: the credential was accepted but is not allowed to read this", code)
    if code in (404, 410):
        return FetchError("NOT_FOUND", f"{host} answered {code}: not found, or not visible to this identity", code)
    return FetchError("SERVER", f"{host} answered HTTP {code}", code)


def request(url, headers=None, *, method="GET", allow_private=None, limit_bytes=None, timeout=None, attempts=ATTEMPTS):
    """One GET with redirect handling, size cap, bounded retry on 429/5xx (honouring Retry-After) and clear failure kinds.
    A 304 is returned as a normal response so conditional requests work."""
    allow_private = _private_ok() if allow_private is None else allow_private
    cap = limit_bytes or max_bytes()
    _check_url(url, allow_private)
    host = urllib.parse.urlparse(url).hostname
    opener = urllib.request.build_opener(_Redirect(allow_private))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})}, method=method)
    timeout = timeout or _int_env("QA_REQUEST_TIMEOUT", DEFAULT_REQUEST_TIMEOUT)
    for attempt in range(1, attempts + 1):
        left = time_left()
        if left is not None and left <= 0:
            raise FetchError("TIME_LIMIT", f"{host} was not read: the retrieval time limit ({retrieval_seconds()} s) was reached")
        try:
            with opener.open(req, timeout=min(timeout, left) if left is not None else timeout) as r:
                declared = r.headers.get("Content-Length")
                if declared and declared.isdigit() and int(declared) > cap:
                    raise FetchError("TOO_LARGE", f"{host} reports {int(declared) // 1048576} MB, above the {cap // 1048576} MB limit")
                body = r.read(cap + 1)
                if len(body) > cap:
                    raise FetchError("TOO_LARGE", f"response from {host} is larger than the {cap // 1048576} MB limit")
                return Resp(r.status, {k.lower(): v for k, v in r.headers.items()}, body, r.geturl())
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return Resp(304, {k.lower(): v for k, v in e.headers.items()}, b"", url)
            if e.code in (429, 500, 502, 503, 504):
                if attempt < attempts:
                    wait = min(_retry_after(e.headers) or 2 ** (attempt - 1), MAX_SLEEP)
                    if time_left() is not None and wait >= time_left():       # no time left to wait and try again: say so now
                        raise FetchError("TIME_LIMIT", f"{host} answered HTTP {e.code} and the retrieval time limit ({retrieval_seconds()} s) leaves no time to retry")
                    _sleep(wait)
                    continue
                raise FetchError("RATE_LIMITED" if e.code == 429 else "SERVER", f"{host} answered HTTP {e.code} after {attempts} attempts", e.code)
            raise _http_error(e.code, host)
        except FetchError:
            raise
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError, ssl.SSLError) as e:
            if attempt < attempts and (time_left() is None or time_left() > 2 ** (attempt - 1)):
                _sleep(min(2 ** (attempt - 1), MAX_SLEEP))
                continue
            if time_left() is not None and time_left() <= 0:
                raise FetchError("TIME_LIMIT", f"{host} was not read: the retrieval time limit ({retrieval_seconds()} s) was reached")
            raise FetchError("NETWORK", f"could not reach {host} ({type(e).__name__})")
    raise FetchError("NETWORK", f"could not reach {host}")


def get_json(url, headers=None, **kw):
    h = {"Accept": "application/json", **(headers or {})}
    return request(url, h, **kw).json()


# ---------------------------------------------------------------------------------------------------------------- helpers
def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()


def _blank(name, fmt):
    """An artifact-shaped holder for content parsed out of a download. It does not consume an ART id."""
    return {"id": "SUB", "name": name, "origin": {"kind": "file"}, "format": fmt, "artifactType": "unknown",
            "status": {"stage": STATUS_EXTRACTED, "ok": True, "limitations": [], "alternatives": []}, "units": [], "tables": [], "meta": {}}


def _ext(name, content_type=""):
    ext = os.path.splitext(urllib.parse.urlparse(name).path if "://" in name else name)[1].lower().lstrip(".")
    if ext in REGISTRY:
        return ext
    ct = (content_type or "").split(";")[0].strip().lower()
    return CONTENT_TYPES.get(ct) or ext


CONTENT_TYPES = {
    "text/html": "html", "application/xhtml+xml": "html", "application/pdf": "pdf", "application/json": "json", "text/json": "json",
    "application/yaml": "yaml", "application/x-yaml": "yaml", "text/yaml": "yaml", "text/x-yaml": "yaml", "text/plain": "txt", "text/markdown": "md",
    "text/csv": "csv", "application/xml": "xml", "text/xml": "xml", "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp",
    "image/svg+xml": "svg", "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx", "application/vnd.ms-visio.drawing": "vsdx",
}


def _adapt(name, body, ext, extra_ref=None):
    """Run the EXISTING adapter for `ext` over downloaded bytes (kept in the download store) and return the filled holder."""
    sub = _blank(name, ext)
    fn = REGISTRY.get(ext)
    if fn is None:
        limit(sub, f"unsupported format '.{ext}'", ["export to PDF, DOCX, XLSX, CSV, TXT, PNG or SVG"], STATUS_UNSUPPORTED, False)
        return sub
    path = store.save_download(body, ext)
    sub["origin"] = {"kind": "file", "path": path}
    sub["meta"]["sha256"] = hashlib.sha256(body).hexdigest()
    try:
        fn(path, sub)
    except Exception as err:  # noqa: BLE001 - an adapter bug must not abort the retrieval
        limit(sub, f"{ext} adapter failed: {type(err).__name__}", ["export to another format"], "ERROR", False)
    return sub


def _merge(art, sub, extra_ref, label):
    """Fold the units/tables of a parsed attachment or child file into the parent, tagging each with where it came from."""
    for u in sub["units"]:
        art["units"].append(dict(u, ref={**extra_ref, **u["ref"]}))
    for t in sub["tables"]:
        art["tables"].append(dict(t, ref={**extra_ref, **t["ref"]}))
    for lim in sub["status"]["limitations"]:
        partial(art, f"{label}: {lim}")
    if sub["status"]["stage"] != STATUS_EXTRACTED and not sub["units"]:
        partial(art, f"{label}: content not read ({sub['status']['stage']})")


def partial(art, message):
    limit(art, redact(message))
    if art["status"].get("retrieval") != "PARTIAL":
        art["status"]["retrieval"] = "PARTIAL"


def _new(info, name, key, fmt, artifact_type, hide_path=False):
    loc = safe_url(info["url"], hide_path)
    art = model.new_artifact(redact(name), {"kind": "url", "url": loc}, fmt, artifact_type, assign_id=False)
    art["meta"]["url"] = dict(info, url=loc)
    art["meta"]["source"] = {"type": info["type"], "key": key, "location": loc}
    art["meta"]["parserVersion"] = store.remote_version()
    return art


def _finish(art):
    """COMPLETE unless something was reported through partial(). Plain limitations are notes about scope (for example 'related items are listed by
    title only'); they do not claim that content was missed."""
    if art["status"]["stage"] == STATUS_EXTRACTED and not art["status"].get("retrieval"):
        art["status"]["retrieval"] = "COMPLETE"
    return art


def _inherit(art, sub):
    """Take the outcome of the existing adapter that parsed a download: its stage, and its limitations (a read that missed something is PARTIAL)."""
    art["status"]["stage"], art["status"]["ok"] = sub["status"]["stage"], sub["status"]["ok"]
    for lim in sub["status"]["limitations"]:
        (partial if sub["status"]["stage"] == STATUS_EXTRACTED else limit)(art, lim)
    art["status"]["alternatives"] += [a for a in sub["status"]["alternatives"] if a not in art["status"]["alternatives"]]


STAGES = {"AUTH_REQUIRED": STATUS_AUTH, "PERMISSION_DENIED": STATUS_FORBIDDEN}


def _failure(info, err, alternatives, hide_path=False):
    stage = STAGES.get(err.kind, STATUS_INACCESSIBLE)
    art = _new(info, safe_url(info["url"], hide_path), source_key(info), info["type"], "unknown", hide_path)
    limit(art, f"{info['type']}: {err}", alternatives, stage, False)
    art["status"]["retrieval"] = {"AUTH_REQUIRED": "AUTH_REQUIRED", "PERMISSION_DENIED": "PERMISSION_DENIED"}.get(err.kind, "INACCESSIBLE")
    return art


def fetch_web(info, cache):
    url = info["url"]
    skey = source_key(info)
    val = cache.validators(skey) if cache else None
    headers = {"Accept": "text/html,application/xhtml+xml,application/json,application/pdf,*/*;q=0.5"}
    if val and val.get("etag"):
        headers["If-None-Match"] = val["etag"]
    elif val and val.get("lastModified"):
        headers["If-Modified-Since"] = val["lastModified"]
    r = request(url, headers)
    if r.status == 304:
        hit = _reuse(cache, skey, notModified=True)
        if hit:
            return hit
        r = request(url, {"Accept": headers["Accept"]})
    sha = hashlib.sha256(r.body).hexdigest()
    hit = _reuse(cache, skey, contentSha=sha)
    if hit:
        return hit
    ext = _ext(url, r.headers.get("content-type", ""))
    name = os.path.basename(urllib.parse.urlparse(url).path) or urllib.parse.urlparse(url).hostname
    art = _new(info, safe_url(url), skey, ext or "unknown", "document")
    art["meta"].update(sha256=sha, bytes=len(r.body), http={"contentType": r.headers.get("content-type", ""), "etag": r.headers.get("etag", ""), "lastModified": r.headers.get("last-modified", "")})
    if ext not in REGISTRY:
        limit(art, f"the link returned content of type '{r.headers.get('content-type', 'unknown')}', which cannot be read", ["download the file and pass it", "open it in the browser session"], STATUS_UNSUPPORTED, False)
        art["status"]["retrieval"] = "UNSUPPORTED"
        return art
    sub = _adapt(name, r.body, ext)
    art["units"], art["tables"] = sub["units"], sub["tables"]
    art["meta"].update({k: v for k, v in sub["meta"].items() if k != "sha256"})
    _inherit(art, sub)
    from .records import detect_artifact_type
    art["artifactType"] = detect_artifact_type(art)
    if art["artifactType"] == "unknown" and not art["units"]:
        art["artifactType"] = "document"
    if ext == "html":
        controls = [u for u in art["units"] if u["kind"] == "element" and (u.get("data") or {}).get("tag") in ("input", "select", "textarea")
                    and (u.get("data") or {}).get("type", "") not in ("hidden", "search", "submit", "button", "checkbox", "radio", "image", "reset")]
        text_units = [u for u in art["units"] if u["kind"] in ("text", "heading", "label")]
        if len(controls) >= 2 and sum(len(u["text"]) for u in text_units) < 1500:      # an article or documentation page may carry a search box and menu toggles
            raise Fallback("the page has form controls and little text, so it is an application page: its UI is captured by opening it in the browser")
        if sum(len(u["text"]) for u in text_units) < 200:
            limit(art, "the page has almost no static text: it is probably built by scripts and must be read in the browser session",
                  ["open it with Claude-in-Chrome (browser-plan)", "export or save the page as PDF"], STATUS_BROWSER, False)
            art["status"]["retrieval"] = "PARTIAL"
            art["status"]["urlStatus"] = "URL_RECEIVED"
            return art
        art["artifactType"] = "document"
    if art["status"]["stage"] == STATUS_EXTRACTED:
        _remember(cache, skey, _finish(art), contentSha=sha, etag=r.headers.get("etag", ""), lastModified=r.headers.get("last-modified", ""))
    return _finish(art)


# -------------------------------------------------------------------------------------------------------------- dispatch
def source_key(info):
    """Stable identity of a remote source (never contains a query string, token or sharing-link secret)."""
    t, p = info["type"], urllib.parse.urlparse(info["url"])
    host = (p.hostname or "").lower() + (f":{p.port}" if p.port else "")
    if t == "jira" and "jira" in info:
        return f"jira:{host}:{info['jira']['key']}"
    if t == "ado" and "ado" in info:
        return f"ado:{urllib.parse.urlparse(info['ado']['base']).netloc.lower()}{urllib.parse.urlparse(info['ado']['base']).path}:{info['ado']['id']}"
    if t == "confluence" and "confluence" in info:
        c = info["confluence"]
        return f"confluence:{host}:{c.get('pageId') or (c.get('space', '') + '/' + c.get('title', ''))}"
    if t == "figma" and "figma" in info:
        return f"figma:{info['figma']['key']}:{info['figma'].get('node', '')}"
    return f"{'graph' if t in ('sharepoint', 'microsoft365') else 'web'}:{hashlib.sha256(info['url'].encode()).hexdigest()[:20]}"


def _reuse(cache, key, **evidence):
    return cache.reuse(key, evidence) if cache else None


def _remember(cache, key, art, **evidence):
    if cache:
        cache.remember(key, art, evidence)


BROWSER_ALT = ["open it with Claude-in-Chrome in your signed-in browser session (browser-plan)", "export it (PDF, DOCX, XLSX, PNG, SVG) and pass the file"]
SIGN_IN_TYPES = {"jira": "Jira", "confluence": "Confluence", "ado": "Azure DevOps", "figma": "Figma", "sharepoint": "SharePoint", "microsoft365": "Microsoft 365"}


def applicable(info):
    """Only a public page or a direct file link is fetched by the plugin. Anything that needs a sign-in (Jira, Confluence, Azure DevOps, Figma, SharePoint, OneDrive) is read in the
    user's own signed-in Claude-in-Chrome session: the plugin never holds a credential."""
    return bool(info.get("valid")) and not info.get("local") and info.get("type") in ("web", "remote-file")


def fetch(info, cache=None):
    """(artifact, None) when the source was fetched (or fetching failed with a reportable status), or (None, why) when it must go to the browser path."""
    t = info["type"]
    skey = source_key(info)
    hide = False
    if not os.environ.get("QA_FRESH") and cache:
        hit = cache.within_ttl(skey)
        if hit:
            return hit, None
    try:
        return fetch_web(info, cache), None
    except Fallback as why:
        return None, str(why)
    except FetchError as err:
        art = _failure(info, err, BROWSER_ALT, hide)
        if cache:
            stale = cache.stale(skey)
            if stale is not None:
                if os.environ.get("QA_ALLOW_STALE"):
                    return stale, None
                limit(art, f"a cached copy from {cache.age_text(skey)} exists but could not be verified as current; set QA_ALLOW_STALE=1 to use it knowingly")
        return art, None
    except Exception as err:  # noqa: BLE001 - retrieval must never abort a multi-input run
        art = _new(info, safe_url(info["url"], hide), skey, t, "unknown", hide)
        limit(art, redact(f"{t} retrieval failed: {type(err).__name__}: {err}"), BROWSER_ALT, "ERROR", False)
        art["status"]["retrieval"] = "INACCESSIBLE"
        return art, None


def preflight(url):
    """What WOULD happen to a link, decided without contacting anything: its type and whether it is downloaded (public link) or must be opened in the signed-in browser session."""
    from .urls import classify_url
    info = classify_url(url)
    if not info["valid"]:
        return {"input": url, "ok": False, "type": "invalid", "reason": "This is not a usable link: " + "; ".join(info["problems"])}
    t = info["type"]
    row = {"input": safe_url(info["url"], t in ("sharepoint", "microsoft365")), "ok": True, "type": t}
    if applicable(info):
        row.update(route="download", reason="A public link: it will be downloaded and read.")
    elif t in SIGN_IN_TYPES:
        row.update(route="browser", reason=f"{SIGN_IN_TYPES[t]} needs a sign-in: sign in to it in the Claude-in-Chrome tab and the page will be read there. No password or token is ever typed or stored by the plugin.")
    else:
        row.update(route="browser", reason="A link to be opened in the browser session before it counts as read.")
    return row
