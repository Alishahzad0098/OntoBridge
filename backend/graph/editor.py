from copy import deepcopy
from uuid import uuid4
from pydantic import ValidationError
from backend.connectors.policy import InputError
from backend.ontology.content.models import FAMILIES, now
from backend.ontology.storage.models import Edition
from backend.ontology.storage.repository import Conflict, check_revision
from backend.ontology.schema.validation import validate_semantics
from backend.ontology.verification.evidence import mint

CONTROLLED = {
    "id",
    "workspace_id",
    "verification_status",
    "review_status",
    "confidence",
    "created_at",
    "created_by",
    "reviewed_at",
    "reviewed_by",
}


def anchor_options(v):
    out = []
    for sid, s in v.inputs.items():
        for table in s["schema_info"]:
            out.append(
                {
                    "source_id": sid,
                    "label": s["source_name"] + " / " + table,
                    "locator": {"kind": "schema", "table": table},
                }
            )
        for kind, key, original in [
            ("chunk", "text_chunks", "chunk_id"),
            ("record", "structured_records", "record_index"),
        ]:
            for i, item in enumerate(s[key]):
                out.append(
                    {
                        "source_id": sid,
                        "label": f"{s['source_name']} / {kind} {item['original_index']}",
                        "locator": {
                            "kind": kind,
                            "index": i,
                            original: item["original_index"],
                            "references": item["references"],
                        },
                    }
                )
    return out


def edit(db, v, user, revision, family, action, rid, values):
    check_revision(v, revision)
    if v.status not in {"published", "candidate", "draft"}:
        raise Conflict("Choose a reviewable version.")
    graph = deepcopy(v.graph)
    old = next((r for r in graph[family] if r["id"] == rid), None)
    if action == "create" and rid:
        raise InputError("New record identifiers are assigned by the server.")
    if action != "create" and not old:
        raise InputError("Unknown record in this version.")
    if action == "delete":
        graph[family].remove(old)
    elif family == "evidence":
        if set(values) - {"source_id", "locator", "excerpt"}:
            raise InputError(
                "Choose an original source anchor and optional exact quote."
            )
        sid = values.get("source_id")
        loc = values.get("locator")
        if not any(
            a["source_id"] == sid and a["locator"] == loc for a in anchor_options(v)
        ):
            raise InputError("Unknown source anchor.")
        if values.get("excerpt") is not None and not isinstance(values["excerpt"], str):
            raise InputError("Excerpt must be text.")
        try:
            e = mint(
                v.ontology_id, v.inputs[sid], loc, values.get("excerpt")
            ).model_dump()
        except (TypeError, ValueError):
            raise InputError("The excerpt must occur verbatim at this location.")
        if old and old["id"] != e["id"]:
            # Existing citations cannot silently change their supporting material.
            if any(
                old["id"] in r["evidence_ids"] for rows in graph.values() for r in rows
            ):
                raise InputError(
                    "Create a new evidence record and reattach citing assertions before removing the old evidence."
                )
            graph[family].remove(old)
        if not any(r["id"] == e["id"] for r in graph[family]):
            graph[family].append(e)
        rid = e["id"]
    else:
        if CONTROLLED & values.keys():
            raise InputError("Audit and identity fields are assigned by the server.")
        rec = {**(old or {}), **values}
        rid = old["id"] if old and action != "create" else family + "_" + uuid4().hex
        rec.update(
            id=rid,
            workspace_id=v.workspace_id,
            verification_status="proposed",
            review_status="pending",
            confidence="human assessment",
            created_by=old["created_by"] if old else user,
            reviewed_by=user,
            reviewed_at=now(),
        )
        if "name" in values and not isinstance(values["name"], str):
            raise InputError("Name must be text.")
        if family == "terms" and "name" in values:
            rec["canonical_name"] = values["name"].strip().casefold()
        try:
            rec = FAMILIES[family].model_validate(rec).model_dump()
        except (ValidationError, AttributeError) as exc:
            raise InputError(
                "Invalid record fields: "
                + str(
                    exc.errors()[0]["loc"]
                    if isinstance(exc, ValidationError)
                    else "name"
                )
            )
        if action == "update":
            graph[family].remove(old)
        graph[family].append(rec)
    report = validate_semantics(graph, v.inputs, v.workspace_id)
    if report["errors"]:
        raise InputError(report["errors"][0]["message"])
    if v.status != "draft":
        v = Edition(
            ontology_id=v.ontology_id,
            workspace_id=v.workspace_id,
            parent_id=v.id if v.status == "published" else v.parent_id,
            status="draft",
            graph=graph,
            inputs=v.inputs,
            config=v.config,
            progress=[],
        )
        db.add(v)
    else:
        v.graph = graph
    db.commit()
    return {"version_id": v.id, "revision": v.revision, "record_id": rid}
