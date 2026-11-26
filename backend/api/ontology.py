"""Transport adapters for the workspace-authorized semantic services."""

from typing import Literal
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from pydantic import Field, JsonValue
from sqlalchemy import select
from backend.auth.service import current_user
from backend.database.session import database
from backend.workspaces.access import workspace
from backend.connectors.policy import InputError
from backend.ontology.builder.explore import BuildSettings
from backend.ontology.content.models import Typed
from backend.ontology.interoperability.exporter import export, shacl
from backend.ontology.schema.registry import export_schema
from backend.ontology.schema.validation import validate_semantics
from backend.ontology.storage import repository as repo
from backend.ontology.storage.models import Ontology, Edition
from backend.ontology.tools.retrieval import SemanticTools, compare_ontology_versions

router = APIRouter(prefix="/workspaces/{wid}/ontologies")


class Create(BuildSettings):
    name: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)


class Revision(Typed):
    revision: int = Field(ge=1)


class Review(Revision):
    record_id: str
    action: Literal["approve", "reject", "edit"]
    patch: dict[str, JsonValue] = Field(default_factory=dict)


class Publish(Revision):
    reviewed: bool


class Rollback(Typed):
    expected_active: str


class Resolve(Typed):
    ids: list[str] = Field(min_length=1, max_length=20)
    depth: int = Field(default=1, ge=0, le=3)
    limit: int = Field(default=80, ge=1, le=200)
    include_rejected: bool = False


def ontology(oid: str, ws=Depends(workspace), db=Depends(database)):
    return repo.project(db, ws.id, oid)


def version(vid: str, p=Depends(ontology), db=Depends(database)):
    return repo.edition(db, p, vid)


def semantic(v=Depends(version), p=Depends(ontology), db=Depends(database)):
    if v.status not in {"draft", "candidate", "published"}:
        raise repo.Conflict("This version has no reviewable content.")
    return SemanticTools(v, p.active, db)


def project_view(p):
    return {
        k: getattr(p, k)
        for k in ("id", "workspace_id", "name", "description", "active", "revision")
    }


@router.get("")
def list_projects(ws=Depends(workspace), db=Depends(database)):
    return [
        project_view(p)
        for p in db.scalars(
            select(Ontology)
            .where(Ontology.workspace_id == ws.id)
            .order_by(Ontology.name)
        )
    ]


@router.get("/schema")
def schema(ws=Depends(workspace)):
    return export_schema()


@router.post("", status_code=202)
def create(
    body: Create, tasks: BackgroundTasks, ws=Depends(workspace), db=Depends(database)
):
    p = Ontology(
        workspace_id=ws.id, name=body.name.strip(), description=body.description
    )
    if not p.name:
        raise InputError("Enter an ontology name.")
    db.add(p)
    db.flush()
    v = repo.enqueue(
        db,
        p,
        BuildSettings.model_validate(body.model_dump(exclude={"name", "description"})),
    )
    tasks.add_task(repo.run_build, v.id)
    return {"project": project_view(p), "version": repo.view(v)}


@router.post("/{oid}/build", status_code=202)
def rebuild(
    body: BuildSettings,
    tasks: BackgroundTasks,
    p=Depends(ontology),
    db=Depends(database),
):
    v = repo.enqueue(db, p, body)
    tasks.add_task(repo.run_build, v.id)
    return repo.view(v)


@router.get("/{oid}/versions")
def history(p=Depends(ontology), db=Depends(database)):
    return [
        repo.view(v)
        for v in db.scalars(
            select(Edition)
            .where(Edition.ontology_id == p.id, Edition.workspace_id == p.workspace_id)
            .order_by(Edition.created.desc())
        )
    ]


@router.get("/{oid}/compare")
def diff(left: str, right: str, p=Depends(ontology), db=Depends(database)):
    a, b = repo.edition(db, p, left), repo.edition(db, p, right)
    if not a.graph or not b.graph:
        raise repo.Conflict("Both versions must contain semantic records.")
    return compare_ontology_versions(a, b)


@router.post("/{oid}/versions/{vid}/fork", status_code=201)
def fork(p=Depends(ontology), v=Depends(version), db=Depends(database)):
    return repo.view(repo.fork(db, p, v))


@router.post("/{oid}/versions/{vid}/candidate")
def candidate(body: Revision, v=Depends(version), db=Depends(database)):
    repo.check_revision(v, body.revision)
    if v.status != "draft":
        raise repo.Conflict("Select a draft.")
    if not validate_semantics(v.graph, v.inputs, v.workspace_id)["valid"]:
        raise InputError("Draft is invalid.")
    v.status = "candidate"
    db.commit()
    return repo.view(v)


@router.post("/{oid}/versions/{vid}/publish")
def publish(
    body: Publish,
    v=Depends(version),
    p=Depends(ontology),
    db=Depends(database),
    user=Depends(current_user),
):
    if not body.reviewed:
        raise InputError("Review the candidate before publication.")
    return repo.view(repo.publish(db, p, v, body.revision, user.id))


@router.post("/{oid}/versions/{vid}/activate")
def activate(
    body: Rollback, v=Depends(version), p=Depends(ontology), db=Depends(database)
):
    repo.rollback(db, p, v, body.expected_active)
    return project_view(p)


@router.patch("/{oid}/versions/{vid}/review")
def review(
    body: Review, v=Depends(version), db=Depends(database), user=Depends(current_user)
):
    return repo.view(
        repo.review(
            db, v, body.revision, body.record_id, body.action, body.patch, user.id
        )
    )


@router.get("/{oid}/versions/{vid}/manifest")
def manifest(t=Depends(semantic)):
    return t.get_semantic_manifest()


@router.get("/{oid}/versions/{vid}/browse")
def browse(
    q: str = "",
    family: Literal[
        "terms", "mappings", "relations", "constraints", "evidence"
    ] = "terms",
    domain: str = "",
    semantic_type: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    include_rejected: bool = False,
    t=Depends(semantic),
):
    return t.browse_semantics(
        q, family, domain, semantic_type, offset, limit, include_rejected
    )


@router.post("/{oid}/versions/{vid}/resolve")
def resolve(body: Resolve, t=Depends(semantic)):
    return t.resolve_semantics(**body.model_dump())


@router.get("/{oid}/versions/{vid}/validate")
def validate(t=Depends(semantic)):
    return t.validate_semantics()


@router.get("/{oid}/versions/{vid}/evidence/{eid}")
def evidence(eid: str, t=Depends(semantic)):
    item = t.get_semantic_evidence(eid)
    if not item:
        raise repo.Missing("Evidence not found.")
    return item


@router.get("/{oid}/versions/{vid}/export")
def download(
    format: Literal["json", "zip", "ttl", "rdf", "owl", "jsonld"] = "json",
    t=Depends(semantic),
    p=Depends(ontology),
):
    data, mime, ext = export(p, t.v, format)
    return Response(
        data,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="ontobridge-{t.v.id}.{ext}"'
        },
    )


@router.get("/{oid}/versions/{vid}/shacl")
def projection_check(t=Depends(semantic)):
    return shacl(t.v)
