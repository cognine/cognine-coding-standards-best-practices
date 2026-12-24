"""The ONE requirement identity every skill and every report uses.

Requirements Discovery owns the register. Each statement-level requirement gets one canonical id (the id Discovery gave it: the document's own id when the document has one, else its REQ-nn).
The identifiers the sources carry (FR-10, BR-18), the plugin's own statement ids and keys (ART-001-...-S37, ...-N13) and the ids of the atoms a statement splits into (REQ-28.1) are kept as ALIASES of
that one id in `referenceIndex`, never as replacement ids. A downstream skill or a report resolves any alias through the index; it never numbers requirements itself.

  canonicalRequirements  [{canonicalId, kind, sourceIds[], statementId, uid, atomIds[], statement, featureIds[], source, evidence}]
  referenceIndex         {alias -> canonicalId}

`resolve` answers one reference, `check` validates a list of references and names the ones that do not resolve (an invented or dangling id is reported, never guessed at). Never raises."""

KIND = "requirement"


def build(result):
    try:
        reqs = [r for r in result.get("requirements") or [] if isinstance(r, dict)]
        inv = {str(e.get("id")): e for e in result.get("inventory") or [] if isinstance(e, dict)}
        by_entry = {}
        for r in reqs:
            by_entry.setdefault(r.get("entryId"), []).append(r)
        records, index = [], {}
        for entry_id, atoms in by_entry.items():
            e = inv.get(str(entry_id)) or {}
            parents = {a.get("parentId") for a in atoms if a.get("parentId")}
            cid = next(iter(parents)) if len(parents) == 1 and all(a.get("parentId") for a in atoms) else atoms[0]["id"]
            atom_ids = [a["id"] for a in atoms] if cid != atoms[0]["id"] or len(atoms) > 1 else []
            source_ids = [x for x in dict.fromkeys([str(e.get("bizId") or ""), str(e.get("sourceId") or "")]) if x and x != cid]
            feats = []
            for a in atoms:
                for f in a.get("featureIds") or ([a["featureId"]] if a.get("featureId") else []):
                    if f not in feats:
                        feats.append(f)
            rec = {"canonicalId": cid, "kind": KIND, "sourceIds": source_ids, "idOrigin": e.get("idOrigin") if cid == e.get("bizId") and e.get("idOrigin") else "generated", "statementId": entry_id, "uid": e.get("uid"), "atomIds": atom_ids, "featureIds": feats, "source": e.get("source"),
                   "statement": " ".join(str(e.get("originalText") or atoms[0].get("originalText") or "").split()), "evidence": atoms[0].get("sources") or []}
            records.append(rec)
            for alias in [cid, entry_id, e.get("uid"), e.get("bizId"), e.get("sourceId")] + atom_ids:
                if alias and str(alias) not in index:
                    index[str(alias)] = cid
        result["canonicalRequirements"] = records
        result["referenceIndex"] = index
    except Exception as ex:                                    # noqa: BLE001
        result.setdefault("limitations", []).append(f"The canonical requirement register could not be built ({type(ex).__name__}).")


def resolve(index, ref):
    """The canonical id a reference stands for, or None."""
    return (index or {}).get(str(ref)) if ref is not None else None


def check(index, refs, what="reference"):
    """[problem, ...] for every reference that does not resolve to a canonical requirement. An empty `index` (no register to check against) reports nothing: it cannot judge."""
    if not index:
        return []
    return [f'{what} "{r}" does not resolve to a canonical requirement' for r in dict.fromkeys(str(x) for x in refs if x not in (None, "")) if r not in index]


def display(index, ref):
    """What a report shows for a reference: its canonical id, else the reference itself (never a number a report invented)."""
    return resolve(index, ref) or (str(ref) if ref is not None else "")
