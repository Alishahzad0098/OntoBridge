"""Lossless, version-scoped graph projection of the semantic records and their locations."""

from backend.ontology.content.models import stable_id

KINDS = {
    "terms": "Term",
    "mappings": "Mapping",
    "relations": "Relation",
    "constraints": "Constraint",
    "evidence": "Evidence",
}
VIEWS = {
    "semantic": set(KINDS.values()) | {"Source", "Location"},
    "concept": {"Term"},
    "mapping": {"Term", "Mapping", "Source", "Location"},
    "evidence": {
        "Evidence",
        "Term",
        "Constraint",
        "Mapping",
        "Relation",
        "Source",
        "Location",
    },
}


def project(v):
    nodes, edges = {}, {}
    scope = {
        "workspace_id": v.workspace_id,
        "ontology_id": v.ontology_id,
        "version_id": v.id,
        "version": f"ontology_v{v.number}" if v.number is not None else v.status,
    }

    def add_node(id, label, kind, **info):
        nodes[id] = {
            **scope,
            "id": id,
            "label": label,
            "kind": kind,
            "verification_status": "direct",
            "confidence": "direct observation",
            "review_status": "unreviewed",
            "source_ids": [],
            "evidence_ids": [],
            **info,
        }

    def edge(a, b, kind, record):
        if a not in nodes or b not in nodes:
            return
        eid = stable_id(v.ontology_id, "edge", a, b, kind, record["id"])
        edges[eid] = {
            **scope,
            "id": eid,
            "source": a,
            "target": b,
            "label": kind,
            "kind": record["kind"],
            "record_id": record["id"],
            **{
                k: record[k]
                for k in (
                    "verification_status",
                    "review_status",
                    "confidence",
                    "source_ids",
                    "evidence_ids",
                )
            },
        }

    evidence = {e["id"]: e for e in v.graph["evidence"]}
    for family, rows in v.graph.items():
        for r in rows:
            refs = {
                evidence[e]["source_id"] for e in r["evidence_ids"] if e in evidence
            }
            sid = r.get("source_id") or r["metadata"].get("source_id")
            if sid:
                refs.add(sid)
            add_node(
                r["id"],
                r["name"],
                KINDS[family],
                source_ids=sorted(refs),
                **{
                    k: r[k]
                    for k in (
                        "verification_status",
                        "confidence",
                        "review_status",
                        "evidence_ids",
                    )
                },
            )
    for sid, s in v.inputs.items():
        add_node(
            "source:" + sid,
            s["source_name"],
            "Source",
            source_ids=[sid],
            location={"source_id": sid, "source_type": s["source_type"]},
        )

    def location(sid, path, label, parent):
        rid = stable_id(v.ontology_id, "location", sid, path)
        if rid not in nodes:
            add_node(rid, label, "Location", source_ids=[sid], location=path)
            edge(rid, parent, "belongs_to", nodes[rid])
        return rid

    for family, rows in v.graph.items():
        for r in rows:
            rid = r["id"]
            node = nodes[rid]
            for e in r["evidence_ids"]:
                edge(rid, e, "supported_by", node)
            if family == "relations":
                a, b = r["source_term_id"], r["target_term_id"]
                edge(a, b, r["relation_type"], node)
                edge(a, rid, "relation_source", node)
                edge(rid, b, "relation_target", node)
                for mid in r["mapping_ids"]:
                    edge(rid, mid, "derived_from", node)
            elif family == "mappings":
                edge(r["term_id"], rid, "maps_to", node)
                if r["target_term_id"]:
                    edge(rid, r["target_term_id"], "alignment_target", node)
                sid = r["source_id"]
                parent = "source:" + sid
                table = r["table_name"] or r["collection_name"]
                if table:
                    key = "table" if r["table_name"] else "collection"
                    parent = location(sid, {key: table}, table, parent)
                    for field in r["column_names"] + r["field_paths"]:
                        child = location(
                            sid, {key: table, "field": field}, field, parent
                        )
                        edge(rid, child, "maps_to", node)
                if r["source_locator"]:
                    loc = r["source_locator"]
                    parent = location(sid, loc, locator_label(loc), parent)
                edge(rid, parent, "maps_to", node)
            elif family == "constraints":
                for target in r["applicable_term_ids"] + r["applicable_mapping_ids"]:
                    edge(target, rid, "constrained_by", node)
            elif family == "evidence":
                sid = r["source_id"]
                loc = r["source_locator"]
                at = location(sid, loc, locator_label(loc), "source:" + sid)
                edge(rid, at, "derived_from", node)
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def locator_label(loc):
    if loc.get("table"):
        return loc["table"]
    ref = next(iter(loc.get("references", [])), {})
    for key in ("page", "sheet", "paragraph", "record_id", "row"):
        if key in ref:
            return f"{key.title()} {ref[key]}"
    return f"{loc.get('kind', 'Location').title()} {loc.get('chunk_id', loc.get('record_index', ''))}".strip()
