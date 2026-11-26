from contextlib import asynccontextmanager
import asyncio
import logging
from time import time
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import update
from backend.api import accounts, sources, ontology, explorer, phase4
from backend.ontology.storage.models import Edition
from backend.ontology.storage.repository import Missing, Conflict
from sqlalchemy.orm.exc import StaleDataError
from backend.config import MAX_BATCH, ORIGINS, cipher
from backend.connectors.policy import InputError
from backend.database.models import Base, Job, Source
from backend.database.session import Session, engine


@asynccontextmanager
async def lifespan(app):
    from collections import OrderedDict

    app.state.rate_windows = OrderedDict()
    Base.metadata.create_all(engine)
    cipher()
    # Single application process on a laptop. Recover jobs interrupted by a shutdown.
    with Session.begin() as db:
        db.execute(
            update(Job)
            .where(Job.status == "processing")
            .values(
                status="failed",
                finished=time(),
                error="Application restarted. Retry this operation.",
            )
        )
        db.execute(
            update(Edition)
            .where(Edition.status.in_(["queued", "building"]))
            .values(status="failed", error="Build interrupted by application restart.")
        )
        db.execute(
            update(Source).where(Source.status == "processing").values(status="failed")
        )
    from backend.trajectories.store import Preferences, expire
    from sqlalchemy import select

    def sweep():
        with Session() as db:
            from backend.evolution.engine import expire_sessions

            expire_sessions(db)
            for wid, days in db.execute(
                select(Preferences.workspace_id, Preferences.retention_days)
            ).all():
                expire(db, wid, days)

    async def maintain():
        while True:
            try:
                await asyncio.to_thread(sweep)
            except Exception:
                logging.getLogger(__name__).exception("Task retention sweep failed")
            await asyncio.sleep(3600)

    cleanup = asyncio.create_task(maintain())
    try:
        from mcp_server.server import build_server, ProtectedHTTP

        service = build_server("/")
        app.state.mcp_service = service
        app.state.mcp_app = ProtectedHTTP(service.streamable_http_app())
        async with service.session_manager.run():
            yield
    finally:
        cleanup.cancel()
        await asyncio.gather(cleanup, return_exceptions=True)


app = FastAPI(title="OntoBridge", version="4.0.0", lifespan=lifespan)


class RequestBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        origin = headers.get(b"origin")
        if origin and origin.decode("latin1") not in ORIGINS:
            return await JSONResponse({"detail": "Origin is not allowed."}, 403)(
                scope, receive, send
            )
        # Count actual bytes before Starlette parses multipart; also handle chunked clients.
        cap = MAX_BATCH if scope["path"].endswith("/documents") else 65536
        body = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            part = event.get("body", b"")
            if len(body) + len(part) > cap:
                return await JSONResponse({"detail": "Request is too large."}, 413)(
                    scope, receive, send
                )
            body.extend(part)
            if not event.get("more_body"):
                break
        pending = True

        async def replay():
            nonlocal pending
            if pending:
                pending = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


from backend.auth.throttle import RequestLimits

app.add_middleware(RequestBoundary)
app.add_middleware(RequestLimits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation(request: Request, exc):
    # Validation errors can contain the submitted password in 'input'.
    errors = [f"{'.'.join(map(str, e['loc'][1:]))} {e['msg']}" for e in exc.errors()]
    return JSONResponse({"detail": " / ".join(errors)}, status_code=422)


@app.exception_handler(InputError)
async def invalid(request: Request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(Missing)
async def missing(request: Request, exc):
    return JSONResponse({"detail": str(exc)}, 404)


@app.exception_handler(Conflict)
@app.exception_handler(StaleDataError)
async def conflict(request: Request, exc):
    return JSONResponse(
        {
            "detail": str(exc)
            if isinstance(exc, Conflict)
            else "Concurrent update. Refresh and retry."
        },
        409,
    )


app.include_router(explorer.router, prefix="/api", tags=["Graph and data agent"])
app.include_router(ontology.router, prefix="/api", tags=["Ontology Studio"])
app.include_router(accounts.router, prefix="/api", tags=["Accounts and workspaces"])
app.include_router(sources.router, prefix="/api", tags=["Workspace ingestion"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


async def mcp_transport(scope, receive, send):
    await app.state.mcp_app(scope, receive, send)


app.mount("/mcp", mcp_transport)
app.include_router(phase4.router, prefix="/api", tags=["Evolution and MCP"])
