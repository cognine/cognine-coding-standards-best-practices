"""URL classification and validation. Classification is lexical only: it never contacts the network
and therefore never claims a URL is accessible, opened or inspected."""
import ipaddress
import re
from urllib.parse import urlparse

# (type, host regex, human note, needs sign-in usually)
RULES = [
    ("figma", r"(^|\.)figma\.com$", "Figma design/prototype", True),
    ("balsamiq", r"(^|\.)balsamiq\.cloud$|(^|\.)balsamiq\.com$", "Balsamiq Cloud mockup", True),
    ("sharepoint", r"(^|\.)sharepoint\.com$", "SharePoint-hosted document", True),
    ("microsoft365", r"(^|\.)(office\.com|office365\.com|onedrive\.live\.com|1drv\.ms|microsoft365\.com|officeapps\.live\.com)$", "Microsoft 365 document", True),
    ("visio", r"(^|\.)visio\.microsoft\.com$|(^|\.)visio\.office\.com$", "Microsoft Visio (web)", True),
    ("drawio", r"(^|\.)(app\.diagrams\.net|diagrams\.net|draw\.io|viewer\.diagrams\.net)$", "draw.io / diagrams.net diagram", False),
    ("lucidchart", r"(^|\.)(lucid\.app|lucidchart\.com|lucid\.co)$", "Lucidchart diagram", True),
    ("atlassian", r"(^|\.)atlassian\.net$", "Atlassian Cloud (Jira or Confluence)", True),
    ("ado", r"(^|\.)dev\.azure\.com$|(^|\.)visualstudio\.com$", "Azure DevOps", True),
]
LOCAL = re.compile(r"^(localhost|127\.\d+\.\d+\.\d+|0\.0\.0\.0|\[::1\])$")


def file_url_to_path(value):
    """A `file:///C:/Users/me/My%20Folder/x.html` link is the local file it names; anything else is returned as it was. Nothing is read or checked here."""
    raw = str(value or "").strip().strip('"')
    if not raw.lower().startswith("file:"):
        return value
    from urllib.parse import unquote, urlparse
    p = urlparse(raw)
    path = unquote(p.path)
    if p.netloc and p.netloc.lower() != "localhost":                     # file://server/share/x.html: a network share
        return "\\\\" + p.netloc + path.replace("/", "\\")
    if re.match(r"^/[A-Za-z]:", path):                                   # /C:/Users/... -> C:/Users/...
        path = path[1:]
    return path


def classify_url(url):
    """Return {url, valid, type, note, scheme, host, local, likelyAuth, problems[]}."""
    out = {"url": url, "valid": False, "type": "unknown", "note": "", "problems": [], "local": False,
           "likelyAuth": False}
    raw = (url or "").strip()
    if not raw:
        out["problems"].append("empty URL")
        return out
    if re.match(r"^[A-Za-z]:[\/]", raw) or raw.startswith(("\\\\", "/")):
        out["problems"].append("this is a file path, not a URL")
        return out
    if "://" not in raw and re.match(r"^(localhost|[\w.-]+\.[a-z]{2,})(:\d+)?(/|$)", raw, re.I):
        scheme = "http" if LOCAL.match(re.split(r"[:/]", raw)[0]) else "https"
        raw = f"{scheme}://" + raw
        out["problems"].append(f"scheme missing; assumed {scheme}://")
    p = urlparse(raw)
    out["scheme"], out["host"] = p.scheme, (p.hostname or "")
    if p.scheme not in ("http", "https"):
        out["problems"].append(f"unsupported scheme '{p.scheme}' (only http and https can be opened in the browser)")
        return out
    if not p.hostname:
        out["problems"].append("no host")
        return out
    out["valid"], out["url"] = True, raw
    out["local"] = bool(LOCAL.match(p.hostname)) or _private(p.hostname)
    for kind, rx, note, auth in RULES:
        if re.search(rx, p.hostname, re.I):
            out.update(type=kind, note=note, likelyAuth=auth)
            break
    else:
        out.update(type="application" if out["local"] else "web", note="Local application URL" if out["local"] else "Web page or application URL")
    low = raw.lower()
    _platform(out, p)
    if out["type"] == "figma" and "/proto" in low:
        out["note"] = "Figma prototype (interactions only visible in the browser)"
    if out["type"] in ("sharepoint", "microsoft365") and re.search(r"\.(vsdx|vsd)(\?|$)", low):
        out["note"] += " (Visio file)"
    if re.search(r"\.(" + FILE_EXT + r")(\?|$)", p.path.lower() + ("?" + p.query if p.query else "")) and out["type"] in ("unknown", "web", "application", "remote-file"):
        out["type"] = "remote-file"
        out["note"] = "Direct link to a file"
    return out


# Direct links to a file the adapters can read (SharePoint/OneDrive links are left to their own type: those files come through the sharing API).
FILE_EXT = "png|jpe?g|gif|webp|svg|pdf|docx|xlsx|xlsm|pptx|csv|json|ya?ml|md|txt|xml|vsdx|drawio"
JIRA_KEY = re.compile(r"\b([A-Z][A-Z0-9_]+-\d+)\b")


def _platform(out, p):
    """Work out WHICH Atlassian/Azure DevOps product a link is, and keep the identifiers the API needs. Lexical only: nothing is contacted.
    Self-hosted products have no telltale domain, so they are recognised by their URL shape; whether credentials may be sent to such a host
    is decided separately (fetchers.py allow-list), never here."""
    path, query = p.path, p.query
    if out["type"] == "atlassian":
        out["type"] = "confluence" if path.startswith("/wiki") else "jira"
    m_jira = re.search(r"^(.*?)/browse/([A-Z][A-Z0-9_]+-\d+)", path)
    sel = re.search(r"selectedIssue=([A-Z][A-Z0-9_]+-\d+)", query)
    m_issues = re.search(r"/issues/([A-Z][A-Z0-9_]+-\d+)", path)
    m_ado = re.search(r"^(.*?)/_workitems/edit/(\d+)", path)
    m_conf = re.search(r"^(.*?)/spaces/([^/]+)/pages/(\d+)", path)
    m_view = re.search(r"pageId=(\d+)", query) if path.endswith("viewpage.action") else None
    m_disp = re.search(r"^(.*?)/display/([^/]+)/([^/?]+)", path)
    origin = f"{p.scheme}://{p.netloc}"
    if m_ado and out["type"] in ("ado", "unknown", "web", "application"):
        out.update(type="ado", note="Azure DevOps work item", likelyAuth=True, ado={"base": origin + m_ado.group(1), "id": int(m_ado.group(2))})
    elif out["type"] in ("jira", "unknown", "web", "application") and (m_jira or sel or m_issues):
        key = (m_jira.group(2) if m_jira else (sel or m_issues).group(1))
        prefix = m_jira.group(1) if m_jira else ""
        if out["type"] == "jira" and prefix.startswith("/jira"):
            prefix = ""
        out.update(type="jira", note="Jira issue", likelyAuth=True, jira={"base": origin + (prefix if not out.get("host", "").endswith("atlassian.net") else ""), "key": key})
    elif out["type"] in ("confluence", "unknown", "web", "application") and (m_conf or m_view or m_disp):
        info = {"origin": origin}
        if m_conf:
            info.update(base=origin + (m_conf.group(1)[:-5] if m_conf.group(1).endswith("/wiki") else m_conf.group(1)), pageId=m_conf.group(3), space=m_conf.group(2))
        elif m_view:
            info.update(base=origin + path[:-len("/pages/viewpage.action")], pageId=m_view.group(1))
        else:
            info.update(base=origin + m_disp.group(1), space=m_disp.group(2), title=m_disp.group(3).replace("+", " "))
        out.update(type="confluence", note="Confluence page", likelyAuth=True, confluence=info)
    elif out["type"] == "ado":
        out["note"] = "Azure DevOps (not a work-item link)"
    elif out["type"] == "jira":
        out["note"] = "Atlassian Jira (not an issue link)"
    elif out["type"] == "confluence" and "confluence" not in out:
        m = re.search(r"/pages/(\d+)", path)
        if m:
            out["confluence"] = {"origin": origin, "base": origin, "pageId": m.group(1)}
    if out["type"] == "figma":
        m = re.search(r"/(?:file|design|proto|board|slides|make)/([A-Za-z0-9]+)", path)
        if m:
            node = re.search(r"node-id=([\d]+[-:][\d]+)", query)
            out["figma"] = {"key": m.group(1), "node": node.group(1).replace("-", ":") if node else ""}


def _private(host):
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return False
