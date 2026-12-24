"""API description adapter: OpenAPI 3.x / Swagger 2.0 as JSON, or YAML when the optional `pyyaml` package is installed.

Each operation becomes one `api-operation` unit whose ref is {path, method}. Only what the document states is extracted:
parameters, request-body fields with their stated schema constraints, response codes and the examples given. Nothing is
derived or invented. A document that is not OpenAPI/Swagger, or YAML without pyyaml, is reported, never guessed.
"""
from pathlib import Path

from ..model import add_unit, limit

METHODS = ("get", "post", "put", "patch", "delete", "head", "options")
CONSTRAINT_KEYS = ("type", "format", "minLength", "maxLength", "minimum", "maximum", "pattern", "enum", "minItems", "maxItems")


def is_openapi(data):
    return isinstance(data, dict) and isinstance(data.get("paths"), dict) and ("openapi" in data or "swagger" in data)


def _resolve(node, root, depth=0):
    """Follow local $ref (#/components/... or #/definitions/...) up to a small depth; remote refs are left unresolved."""
    while isinstance(node, dict) and "$ref" in node and depth < 8:
        ref = str(node["$ref"])
        if not ref.startswith("#/"):
            return {"_unresolved": ref}
        cur = root
        for part in ref[2:].split("/"):
            cur = cur.get(part.replace("~1", "/").replace("~0", "~")) if isinstance(cur, dict) else None
        node, depth = cur, depth + 1
    return node if isinstance(node, dict) else {}


def _fields(schema, root, required=(), prefix="", depth=0):
    """Flat list of {name, required, constraints, example?} for object properties (nested objects get dotted names)."""
    out = []
    schema = _resolve(schema, root)
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    req = set(schema.get("required") or []) | set(required)
    for name, raw in props.items():
        p = _resolve(raw, root)
        full = f"{prefix}{name}"
        if p.get("type") == "object" and depth < 3 and p.get("properties"):
            out += _fields(p, root, (), f"{full}.", depth + 1)
            continue
        c = {k: p[k] for k in CONSTRAINT_KEYS if k in p}
        item = {"name": full, "required": name in req, "constraints": c}
        if "example" in p:
            item["example"] = p["example"]
        elif "default" in p:
            item["example"] = p["default"]
        out.append(item)
    return out


def _body_fields(op, root):
    body = _resolve(op.get("requestBody") or {}, root)
    content = body.get("content") if isinstance(body.get("content"), dict) else {}
    for media in content.values():
        fields = _fields((media or {}).get("schema") or {}, root)
        if fields:
            return fields
    for prm in op.get("parameters") or []:        # Swagger 2.0: body parameter
        p = _resolve(prm, root)
        if p.get("in") == "body":
            return _fields(p.get("schema") or {}, root)
    return []


def read_openapi(data, art):
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    art["meta"]["api"] = {"title": info.get("title", ""), "version": info.get("version", ""), "spec": data.get("openapi") or data.get("swagger")}
    count = 0
    for path, item in data["paths"].items():
        item = _resolve(item, data)
        shared = item.get("parameters") or []
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            count += 1
            op_id = op.get("operationId") or f"{method.upper()} {path}"
            params = []
            for prm in list(shared) + list(op.get("parameters") or []):
                p = _resolve(prm, data)
                if p.get("in") in ("query", "path", "header", "cookie"):
                    sch = _resolve(p.get("schema") or {}, data)
                    params.append({"name": p.get("name", ""), "in": p.get("in"), "required": bool(p.get("required")) or p.get("in") == "path",
                                   "constraints": {k: sch[k] for k in CONSTRAINT_KEYS if k in sch}})
            responses = {}
            for code, resp in (op.get("responses") or {}).items():
                r = _resolve(resp, data)
                responses[str(code)] = r.get("description", "")
            text = f"{method.upper()} {path}: " + (op.get("summary") or op.get("description") or "no summary stated")
            add_unit(art, text, {"path": path, "method": method.upper()}, "api-operation", id=op_id, method=method.upper(), path=path,
                     summary=op.get("summary", ""), description=op.get("description", ""), parameters=params, requestFields=_body_fields(op, data),
                     responses=responses, tags=op.get("tags") or [])
    if count == 0:
        limit(art, "OpenAPI document has no operations under 'paths'", ["check the document", "export the API as JSON"])
    for key in ("components", "definitions"):
        if key in data:
            art["meta"]["schemasPresent"] = True


def read_yaml(path, art):
    try:
        import yaml
    except ImportError:
        return limit(art, "YAML needs the optional 'pyyaml' package, which is not installed: the file was not read",
                     ["pip install pyyaml", "export the API description as JSON", "paste the content as text"], "UNSUPPORTED", False)
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig"))
    except Exception as err:
        return limit(art, f"invalid YAML: {err}", ["fix the YAML or export the API description as JSON"], "ERROR", False)
    if is_openapi(data):
        art["meta"]["json"] = None
        return read_openapi(data, art)
    from .tabular import _walk_json
    art["meta"]["json"] = None
    limit(art, "YAML parsed, but it is not an OpenAPI/Swagger document: read as plain key/value text")
    _walk_json(art, data if data is not None else {})
