from typing import Literal
from fastapi import APIRouter, Depends, Query, Response
from pydantic import Field, JsonValue
from sqlalchemy import select, func
from backend.api.ontology import semantic, version, Revision
from backend.auth.service import current_user
from backend.database.session import database
from backend.workspaces.access import workspace
from backend.connectors.policy import InputError
from backend.ontology.content.models import Typed, FAMILIES
from backend.ontology.storage.models import Edition, Ontology
from backend.ontology.storage.repository import Conflict, check_revision
from backend.graph.exploration import explore
from backend.graph.projection import project
from backend.graph import neo4j_adapter as neo, sparql
from backend.graph.editor import edit, anchor_options
from backend.reasoning.inference import infer
from backend.agent.task_runner import run_task
from backend.trajectories import store

router = APIRouter(prefix="/workspaces/{wid}")
V = "/ontologies/{oid}/versions/{vid}"
Family = Literal["terms", "relations", "mappings", "constraints", "evidence"]


class Ask(Typed):
    question: str = Field(min_length=1, max_length=1000)
    term_id: str | None = None
    mapping_id: str | None = None
    allow_proposed: bool = False


class QueryText(Typed):
    query: str = Field(min_length=1, max_length=1600)


class Edit(Revision):
    family: Family
    action: Literal["create", "update", "delete"]
    record_id: str = ""
    values: dict[str, JsonValue] = Field(default_factory=dict)


class Preferences(Typed):
    logging: bool
    record_text: bool
    retention_days: int = Field(ge=1, le=365)
    max_steps: int = Field(ge=4, le=64)
    timeout_seconds: int = Field(ge=1, le=60)


class Feedback(Typed):
    rating: Literal["correct", "incorrect", "partially correct", "missing information"]
    correction: str = Field(default="", max_length=1200)
    explanation: str = Field(default="", max_length=1200)
    missing_definition: str = Field(default="", max_length=600)
    incorrect_mapping: str = Field(default="", max_length=600)
    incorrect_constraint: str = Field(default="", max_length=600)
    source_reference: str = Field(default="", max_length=600)


@router.get(V + "/graph")
def graph(
    mode: Literal["semantic", "concept", "mapping", "evidence"] = "semantic",
    kinds: str = "",
    source: str = "",
    verification: str = "",
    confidence: str = "",
    q: str = "",
    focus: str = "",
    target: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(65, ge=1, le=300),
    t=Depends(semantic),
    db=Depends(database),
):
    return explore(
        db,
        t.v,
        mode=mode,
        kinds=kinds.split(",") if kinds else [],
        source=source,
        verification=verification,
        confidence=confidence,
        q=q,
        focus=focus,
        target=target,
        offset=offset,
        limit=limit,
    )


@router.get(V + "/graph/export")
def graph_export(t=Depends(semantic)):
    from backend.ontology.verification.evidence import canonical

    return Response(
        canonical(project(t.v)),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="semantic-graph.json"'},
    )


@router.post(V + "/graph/sync")
def sync(t=Depends(semantic), db=Depends(database)):
    if not neo.configured():
        raise InputError("Configure Neo4j to synchronize this version.")
    return neo.sync(db, t.v, project(t.v))


@router.delete(V + "/graph/sync")
def delete_projection(t=Depends(semantic), db=Depends(database)):
    if not neo.configured():
        raise InputError("Neo4j is not configured.")
    return neo.sync(db, t.v, {}, True)


@router.get(V + "/reasoning")
def reasoning(term: str, t=Depends(semantic)):
    return infer(t.graph, term)


@router.get(V + "/anchors")
def anchors(t=Depends(semantic)):
    return anchor_options(t.v)


@router.post(V + "/edit")
def editing(
    body: Edit, t=Depends(semantic), db=Depends(database), user=Depends(current_user)
):
    return edit(
        db,
        t.v,
        user.id,
        body.revision,
        body.family,
        body.action,
        body.record_id,
        body.values,
    )


@router.post(V + "/reject")
def reject(body: Revision, v=Depends(version), db=Depends(database)):
    check_revision(v, body.revision)
    if v.status not in {"draft", "candidate"}:
        raise Conflict("Choose an unpublished draft or candidate.")
    v.status = "rejected"
    db.commit()
    return {"status": v.status}


@router.post(V + "/ask")
def ask(body: Ask, t=Depends(semantic)):
    if t.v.status != "published":
        raise InputError("Publish this version before running data tasks.")
    return run_task(t, **body.model_dump())


@router.post(V + "/sparql")
def rdf_query(body: QueryText, t=Depends(semantic)):
    return {"rows": sparql.query(t.v, body.query)}


@router.post(V + "/cypher")
def cypher(body: QueryText, t=Depends(semantic)):
    if not neo.configured():
        raise InputError("Neo4j is not configured.")
    try:
        return {"rows": neo.read_cypher(t.v, body.query)}
    except InputError:
        raise
    except Exception:
        raise InputError(
            "Neo4j unavailable or the scoped projection could not be read."
        )


@router.get("/agent-settings")
def get_settings(ws=Depends(workspace), db=Depends(database)):
    return store.settings(store.preferences(db, ws.id))


@router.put("/agent-settings")
def save_settings(body: Preferences, ws=Depends(workspace), db=Depends(database)):
    p = store.preferences(db, ws.id)
    for k, value in body.model_dump().items():
        setattr(p, k, value)
    db.commit()
    store.expire(db, ws.id, p.retention_days)
    return store.settings(p)


def prune(db, wid):
    p = store.preferences(db, wid)
    store.expire(db, wid, p.retention_days)


@router.get("/tasks")
def tasks(
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    ws=Depends(workspace),
    db=Depends(database),
):
    prune(db, ws.id)
    rows = db.scalars(
        select(store.Task)
        .where(store.Task.workspace_id == ws.id)
        .order_by(store.Task.started.desc())
        .limit(limit)
        .offset(offset)
    )
    return [store.task_view(t) for t in rows]


@router.get("/tasks/{tid}/feedback")
def list_feedback(tid: str, ws=Depends(workspace), db=Depends(database)):
    prune(db, ws.id)
    store.task(db, ws.id, tid)
    rows = db.scalars(
        select(store.Feedback)
        .where(store.Feedback.workspace_id == ws.id, store.Feedback.task_id == tid)
        .order_by(store.Feedback.created.desc())
    )
    return [
        {"id": r.id, "rating": r.rating, "details": r.details, "created": r.created}
        for r in rows
    ]


@router.post("/tasks/{tid}/feedback", status_code=201)
def feedback(tid: str, body: Feedback, ws=Depends(workspace), db=Depends(database)):
    prune(db, ws.id)
    store.task(db, ws.id, tid)
    f = store.Feedback(
        workspace_id=ws.id,
        task_id=tid,
        rating=body.rating,
        details={
            k: store.redact(v)
            for k, v in body.model_dump(exclude={"rating"}).items()
            if v
        },
    )
    db.add(f)
    db.commit()
    return {"id": f.id, "rating": f.rating}


@router.delete("/tasks/{tid}", status_code=204)
def delete_task(tid: str, ws=Depends(workspace), db=Depends(database)):
    db.delete(store.task(db, ws.id, tid))
    db.commit()


@router.get("/semantic-stats")
def stats(ws=Depends(workspace), db=Depends(database)):
    prune(db, ws.id)
    graphs = db.scalars(
        select(Edition.graph)
        .join(Ontology, Ontology.active == Edition.id)
        .where(Ontology.workspace_id == ws.id, Edition.workspace_id == ws.id)
    )
    counts = dict.fromkeys(FAMILIES, 0)
    verified = pending = 0
    for g in graphs:
        for k, rows in g.items():
            counts[k] += len(rows)
            verified += sum(r["verification_status"] == "verified" for r in rows)
            pending += sum(r["review_status"] == "pending" for r in rows)
    statuses = dict(
        db.execute(
            select(store.Task.status, func.count())
            .where(store.Task.workspace_id == ws.id)
            .group_by(store.Task.status)
        ).all()
    )
    total = sum(n for status, n in statuses.items() if status != "observed")
    return {
        "counts": counts,
        "verified": verified,
        "pending": pending,
        "published": db.scalar(
            select(func.count())
            .select_from(Edition)
            .where(Edition.workspace_id == ws.id, Edition.status == "published")
        ),
        "tasks": total,
        "feedback": db.scalar(
            select(func.count())
            .select_from(store.Feedback)
            .where(store.Feedback.workspace_id == ws.id)
        ),
        "completed": statuses.get("completed", 0),
        "completion_rate": statuses.get("completed", 0) / total if total else None,
    }


@router.get(V + "/evidence/{rid}/passage")
def source_passage(rid: str, t=Depends(semantic)):
    from backend.ontology.verification.evidence import passage

    check = t.get_semantic_evidence(rid)
    if not check or not check["matches_captured_source"]:
        raise InputError("The cited passage could not be verified.")
    r = check["record"]
    value = passage(t.v.inputs[r["source_id"]], r["source_locator"])
    return {
        "text": value[:8000],
        "truncated": len(value) > 8000,
        "locator": r["source_locator"],
        "current_source": check["current_source"],
    }
