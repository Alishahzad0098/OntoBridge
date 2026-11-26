from copy import deepcopy
from time import time
from sqlalchemy import select
from backend.connectors.policy import InputError
from backend.database.session import Session
from backend.ontology.builder.explore import BuildSettings, capture, probe
from backend.ontology.builder.pipeline import Construction
from backend.ontology.content.models import now
from backend.ontology.schema.registry import export_schema
from backend.ontology.schema.validation import validate_semantics
from backend.ontology.storage.models import Ontology, Edition
from backend.ontology.verification.evidence import hash_value


class Missing(LookupError):
    pass


class Conflict(ValueError):
    pass


def project(db, wid, oid):
    obj = db.scalar(
        select(Ontology).where(Ontology.workspace_id == wid, Ontology.id == oid)
    )
    if not obj:
        raise Missing("Ontology not found.")
    return obj


def edition(db, p, vid):
    obj = db.scalar(
        select(Edition).where(
            Edition.workspace_id == p.workspace_id,
            Edition.ontology_id == p.id,
            Edition.id == (p.active if vid == "active" else vid),
        )
    )
    if not obj:
        raise Missing("Version not found.")
    return obj


def view(v):
    return {
        k: getattr(v, k)
        for k in (
            "id",
            "parent_id",
            "number",
            "status",
            "created",
            "progress",
            "error",
            "digest",
            "revision",
            "published_at",
            "published_by",
            "config",
        )
    }


def enqueue(db, p, settings):
    if settings.provider != "offline":
        from backend.ai.providers import provider

        provider(settings.provider, settings.share_passages)
    inputs = capture(db, p.workspace_id, settings)
    v = Edition(
        ontology_id=p.id,
        workspace_id=p.workspace_id,
        parent_id=p.active,
        status="queued",
        inputs=inputs,
        config=settings.model_dump(),
        progress=[],
    )
    db.add(v)
    db.commit()
    return v


def run_build(vid):
    with Session() as db:
        v = db.get(Edition, vid)
        if not v or v.status != "queued":
            return

        def step(stage, detail):
            v.progress = [*v.progress, {"stage": stage, "detail": detail, "at": now()}]
            db.commit()

        try:
            v.status = "building"
            step("Select sources", f"{len(v.inputs)} selected")
            settings = BuildSettings.model_validate(v.config)
            inputs = deepcopy(v.inputs)
            if settings.live_probe:
                probe(db, v.workspace_id, inputs)
            engine = Construction(v.ontology_id, v.workspace_id, inputs, settings, step)
            step("Define workload", engine.questions["origin"])
            graph = engine.build()
            v.graph = graph
            v.inputs = inputs
            v.config = {**v.config, "effective_workload": engine.questions}
            v.status = "candidate"
            step("Review candidate", "Ready for review")
        except Exception as exc:
            db.rollback()
            v.status = "failed"
            v.error = (
                str(exc)[:300]
                if isinstance(exc, InputError)
                else "Build failed while processing the selected sources. Check schema, source availability and build limits."
            )
            db.commit()


def check_revision(v, revision):
    if revision != v.revision:
        raise Conflict("Version changed. Refresh and retry.")


def review(db, v, revision, rid, action, patch, user):
    check_revision(v, revision)
    if v.status not in {"draft", "candidate"}:
        raise Conflict("Only drafts and candidates can be reviewed.")
    graph = deepcopy(v.graph)
    for family, rows in graph.items():
        for i, r in enumerate(rows):
            if r["id"] != rid:
                continue
            if family == "evidence":
                raise InputError("Source evidence is immutable.")
            allowed = {"name", "description", "domain"}
            allowed.update(
                {
                    "terms": {"definition", "aliases", "semantic_type", "properties"},
                    "mappings": {
                        "target_term_id",
                        "column_names",
                        "field_paths",
                        "join_specification",
                        "aggregation",
                        "filter_conditions",
                    },
                    "relations": {"relation_type", "target_term_id", "cardinality"},
                    "constraints": {"structured_rule"},
                }[family]
            )
            if set(patch) - allowed:
                raise InputError("This field cannot be edited.")
            updated = {
                **r,
                **patch,
                "review_status": {
                    "approve": "approved",
                    "reject": "rejected",
                    "edit": "pending",
                }[action],
                "reviewed_at": now(),
                "reviewed_by": user,
            }
            if patch or action == "reject" or r["verification_status"] == "rejected":
                updated["verification_status"] = (
                    "rejected" if action == "reject" else "proposed"
                )
            rows[i] = updated
            report = validate_semantics(graph, v.inputs, v.workspace_id)
            if not report["valid"]:
                raise InputError(report["errors"][0]["message"])
            # A content edit reopens the candidate as a draft for validation.
            if v.status == "candidate" and (action == "edit" or patch):
                v.status = "draft"
            v.graph = graph
            db.commit()
            return v
    raise Missing("Record not found.")


def fork(db, p, v):
    if v.status != "published":
        raise Conflict("Choose a published parent.")
    d = Edition(
        ontology_id=p.id,
        workspace_id=p.workspace_id,
        parent_id=v.id,
        status="draft",
        config=v.config,
        graph=v.graph,
        inputs=v.inputs,
        progress=[],
    )
    db.add(d)
    db.commit()
    return d


def publish(db, p, v, revision, user):
    check_revision(v, revision)
    if v.status != "candidate" or v.parent_id != p.active:
        raise Conflict("Candidate must be based on the active version.")
    report = validate_semantics(v.graph, v.inputs, p.workspace_id)
    if not report["valid"]:
        raise InputError("Publication blocked by structural errors.")
    v.number = p.next_number
    v.schema_snapshot = export_schema()
    v.digest = hash_value({"graph": v.graph, "schema": v.schema_snapshot})
    v.status = "published"
    v.published_by = user
    v.published_at = time()
    p.next_number += 1
    p.active = v.id
    from sqlalchemy.exc import IntegrityError

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Conflict("Another candidate was published. Refresh the active parent.")
    return v


def rollback(db, p, target, expected):
    if p.active != expected:
        raise Conflict("Active version changed.")
    if target.status != "published":
        raise Conflict("Select a published version.")
    p.active = target.id
    db.commit()
