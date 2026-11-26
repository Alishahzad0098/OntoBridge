from typing import Literal
from fastapi import APIRouter, Depends, Request, Response, Query
from sqlalchemy import select
from pydantic import Field, JsonValue
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import httpx
from backend.auth.service import current_user
from backend.api.ontology import ontology
from backend.database.session import database
from backend.ontology.content.models import Typed
from backend.evolution import engine as evo
from backend.connectors.policy import InputError
from mcp_server.access import Grant, issue, digest

router = APIRouter(prefix="/workspaces/{wid}/ontologies/{oid}")


class GrantRequest(Typed):
    data: bool = False
    historical: bool = False
    remote_subject: str = Field(default="", max_length=250)
    hours: int = Field(default=24, ge=1, le=168)


class Action(Typed):
    revision: int
    action: Literal["generate", "evaluate", "approve", "reject", "cancel"]
    patch: evo.Patch = Field(default_factory=evo.Patch)


class Play(Typed):
    name: Literal["browse_semantics", "resolve_semantics", "get_semantic_manifest"]
    arguments: dict[str, JsonValue] = Field(default_factory=dict)


@router.get("/evolution")
def overview(
    threshold: int | None = Query(None, ge=1, le=100),
    p=Depends(ontology),
    db=Depends(database),
):
    return {
        **evo.overview(db, p, threshold),
        "sessions": [
            evo.view(s)
            for s in db.scalars(
                select(evo.Evolution)
                .where(
                    evo.Evolution.ontology_id == p.id,
                    evo.Evolution.workspace_id == p.workspace_id,
                )
                .order_by(evo.Evolution.created.desc())
                .limit(30)
            )
        ],
    }


class Threshold(Typed):
    threshold: int = Field(ge=1, le=100)


@router.put("/evolution-settings")
def configure(body: Threshold, p=Depends(ontology), db=Depends(database)):
    row = db.get(evo.TriggerSettings, p.id) or evo.TriggerSettings(ontology_id=p.id)
    row.threshold = body.threshold
    db.add(row)
    db.commit()
    return {"threshold": row.threshold}


@router.post("/evolution")
def start(body: evo.Start, p=Depends(ontology), db=Depends(database)):
    return evo.view(evo.start(db, p, body))


@router.post("/evolution/{sid}")
def advance(
    sid: str,
    body: Action,
    p=Depends(ontology),
    db=Depends(database),
    user=Depends(current_user),
):
    s = evo.owned(db, p, sid)
    return evo.view(
        evo.advance(db, p, s, body.action, body.revision, user.id, body.patch)
    )


@router.get("/mcp")
async def status(request: Request, p=Depends(ontology), db=Depends(database)):
    service = request.app.state.mcp_service
    return {
        "status": "running",
        "endpoint": "/mcp/",
        "workspace_id": p.workspace_id,
        "active": p.active,
        "transports": ["Streamable HTTP", "STDIO"],
        "tools": [t.model_dump(mode="json") for t in await service.list_tools()],
        "resources": [str(r.uri) for r in await service.list_resources()],
        "templates": [
            str(r.uriTemplate) for r in await service.list_resource_templates()
        ],
        "prompts": [r.name for r in await service.list_prompts()],
        "grants": [
            {
                "id": g.digest,
                "expires": g.expires,
                "data": g.data,
                "historical": g.historical,
            }
            for g in db.scalars(
                select(Grant).where(
                    Grant.ontology_id == p.id, Grant.workspace_id == p.workspace_id
                )
            )
        ],
    }


@router.post("/mcp/grants")
def grant(
    body: GrantRequest,
    response: Response,
    p=Depends(ontology),
    db=Depends(database),
    user=Depends(current_user),
):
    response.headers["Cache-Control"] = "no-store"
    import os
    from mcp_server.access import RemoteBinding

    issuer = os.getenv("ONTO_OAUTH_ISSUER", "")
    if body.remote_subject and not issuer:
        raise InputError("Configure the external issuer first.")
    token = issue(db, p, user.id, body.data, body.historical, body.hours * 3600)
    if body.remote_subject:
        db.add(
            RemoteBinding(
                grant_id=digest(token), issuer=issuer, subject=body.remote_subject
            )
        )
        db.commit()
    return {"token": token, "grant_id": digest(token)}


@router.delete("/mcp/grants/{gid}", status_code=204)
def revoke(gid: str, p=Depends(ontology), db=Depends(database)):
    g = db.get(Grant, gid)
    if not g or g.ontology_id != p.id or g.workspace_id != p.workspace_id:
        raise evo.repo.Missing("Grant not found.")
    db.delete(g)
    db.commit()


@router.post("/mcp/play")
async def play(
    body: Play,
    request: Request,
    p=Depends(ontology),
    db=Depends(database),
    user=Depends(current_user),
):
    token = issue(db, p, user.id, seconds=45)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=request.app),
            headers={"Authorization": "Bearer " + token},
        ) as client:
            async with streamable_http_client(
                "http://127.0.0.1:8000/mcp/", http_client=client
            ) as (r, w, _):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    result = await session.call_tool(body.name, body.arguments)
                    return result.model_dump(mode="json", exclude_none=True)
    finally:
        g = db.get(Grant, digest(token))
        if g:
            db.delete(g)
            db.commit()
