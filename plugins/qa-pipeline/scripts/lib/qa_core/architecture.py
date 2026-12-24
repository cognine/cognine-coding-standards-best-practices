"""Architecture diagram analysis: components, connections, boundaries and ambiguities from any diagram artifact.
A connection is a VISUAL relationship; its business meaning is never assumed. Unresolved or unlabeled connections are
reported as ambiguities."""


def extract(artifact):
    comps = [u for u in artifact["units"] if u["kind"] == "component"]
    conns = [u for u in artifact["units"] if u["kind"] == "connection"]
    boundaries = [c["text"] for c in comps if c.get("data", {}).get("container")]
    names = {c["text"] for c in comps}
    rels, amb = [], []
    for c in conns:
        d = c.get("data", {})
        s, t = d.get("source", ""), d.get("target", "")
        rel = {"source": s, "target": t, "label": d.get("label", ""), "ref": c["ref"], "meaning": "visual connection only; business meaning not established"}
        rels.append(rel)
        if not d.get("resolved") or not s or not t:
            amb.append({"ref": c["ref"], "issue": "connection has an unlabeled or missing endpoint", "text": c["text"]})
        elif not d.get("label"):
            amb.append({"ref": c["ref"], "issue": f"connection {s} -> {t} has no label: direction/protocol/data flow not stated", "text": c["text"]})
    connected = {r["source"] for r in rels} | {r["target"] for r in rels}
    for n in sorted(names - connected - set(boundaries)):
        amb.append({"issue": f"component '{n}' has no connection", "text": n})
    return {"components": [{"name": c["text"], "ref": c["ref"], "shape": c.get("data", {}).get("shape", "")} for c in comps], "connections": rels,
            "boundaries": boundaries, "ambiguities": amb,
            "summary": {"components": len(comps), "connections": len(rels), "boundaries": len(boundaries), "ambiguities": len(amb)}}
