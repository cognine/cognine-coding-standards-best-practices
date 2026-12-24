"""Format adapters. Each adapter is `fn(path, art) -> None`, fills the artifact, and records limits instead of guessing."""
from . import tabular, documents, visual, api, archive

REGISTRY = {
    "json": tabular.read_json, "csv": tabular.read_csv, "tsv": tabular.read_csv, "xlsx": tabular.read_xlsx,
    "xlsm": tabular.read_xlsx, "xls": tabular.read_xls,
    "docx": documents.read_docx, "doc": documents.read_doc, "pdf": documents.read_pdf, "txt": documents.read_text,
    "md": documents.read_text, "markdown": documents.read_text, "rtf": documents.read_rtf, "xml": documents.read_xml, "html": documents.read_html,
    "htm": documents.read_html, "pptx": documents.read_pptx, "ppt": documents.read_ppt,
    "png": visual.read_image, "jpg": visual.read_image, "jpeg": visual.read_image, "gif": visual.read_image,
    "webp": visual.read_image, "svg": visual.read_svg, "vsdx": visual.read_vsdx, "vsd": visual.read_vsd,
    "yaml": api.read_yaml, "yml": api.read_yaml,
    "zip": archive.read_zip,
    "drawio": visual.read_drawio, "dio": visual.read_drawio, "fig": visual.read_fig, "bmpr": visual.read_bmpr,
}


# Bump PARSER_VERSION when any adapter's output changes (every cached local extraction is then rebuilt); PARSER_VERSIONS can bump just one format.
PARSER_VERSION = "2"                                                # 2: unreadable characters are repaired and Windows text is no longer read as UTF-16
PARSER_VERSIONS = {"md": "3", "markdown": "3", "csv": "3", "tsv": "3"}       # 2: a plugin-written copy's identity line is read as metadata
_OPTIONAL = {"pdf": "pypdf", "yaml": "yaml", "yml": "yaml", "xls": "xlrd"}


def parser_version(fmt):
    """Version of the parser for a format, including whether its optional library is installed (installing pypdf must not keep serving a
    cached extraction made by the basic PDF reader)."""
    base = PARSER_VERSIONS.get(fmt, PARSER_VERSION)
    mod = _OPTIONAL.get(fmt)
    if mod:
        import importlib.util
        base += "+" + (mod if importlib.util.find_spec(mod) else "no-" + mod)
    return base
