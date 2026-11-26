import hashlib
from pathlib import PurePosixPath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.config import MAX_FILE, cipher
from backend.connectors.base import ConnectionSpec
from backend.connectors.policy import destination, InputError
from backend.connectors.registry import connector
from backend.database.models import Job, Snapshot, Source
from backend.database.session import database
from backend.parsers.registry import extension
from backend.preprocessing.contract import json_value
from backend.services.processing import (
    database_data,
    document_data,
    job_view,
    process,
    parser_output,
)
from backend.workspaces.access import source, workspace

router = APIRouter(prefix="/workspaces/{wid}")


def source_view(s):
    return {
        k: getattr(s, k)
        for k in ("id", "name", "kind", "adapter", "status", "created", "workspace_id")
    }


def require(s, kind):
    if s.kind != kind:
        raise HTTPException(404, "Source type does not match.")


def spec(s):
    require(s, "database")
    return ConnectionSpec.model_validate_json(cipher().decrypt(s.secret))


def inspect_source(config, action):
    try:
        with connector(config) as c:
            return action(c)
    except InputError as exc:
        raise HTTPException(422, str(exc))
    except Exception:
        raise HTTPException(
            422,
            "Could not read this database. Check the driver, endpoint and read permissions.",
        )


@router.get("/sources")
def list_sources(ws=Depends(workspace), db=Depends(database)):
    return [
        source_view(s)
        for s in db.scalars(
            select(Source)
            .where(Source.workspace_id == ws.id)
            .order_by(Source.created.desc())
        )
    ]


@router.post("/connections/test")
def test_spec(body: ConnectionSpec, ws=Depends(workspace)):
    inspect_source(body, lambda c: c.test())
    return {"ok": True}


@router.post("/connections", status_code=201)
def add_connection(body: ConnectionSpec, ws=Depends(workspace), db=Depends(database)):
    destination(body)
    s = Source(
        workspace_id=ws.id,
        name=body.name.strip(),
        kind="database",
        adapter=body.kind,
        secret=cipher().encrypt(body.model_dump_json().encode()),
    )
    db.add(s)
    db.commit()
    return source_view(s)


@router.post("/connections/{sid}/test")
def test_saved(s=Depends(source)):
    inspect_source(spec(s), lambda c: c.test())
    return {"ok": True}


@router.get("/connections/{sid}/schema")
def schema(s=Depends(source)):
    return json_value(inspect_source(spec(s), lambda c: c.schema()))


@router.get("/connections/{sid}/records")
def records(
    table: str,
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(25, ge=1, le=100),
    s=Depends(source),
):
    return json_value(
        inspect_source(
            spec(s),
            lambda c: [
                {"values": row, "reference": ref}
                for row, ref in c.fetch(table, limit, offset)
            ],
        )
    )


class ImportRequest(BaseModel):
    tables: list[Annotated[str, Field(min_length=1, max_length=255)]] = Field(
        min_length=1, max_length=20
    )
    limit: int | None = Field(None, ge=1, le=1000)
    offset: int = Field(0, ge=0, le=1000000)


@router.post("/connections/{sid}/import")
def run_import(
    body: ImportRequest, s=Depends(source), ws=Depends(workspace), db=Depends(database)
):
    require(s, "database")
    return job_view(
        process(
            db,
            ws,
            s,
            "Database import",
            lambda: database_data(
                s, body.tables, body.limit or ws.record_limit, body.offset
            ),
        )
    )


@router.post("/documents")
def upload(
    files: list[UploadFile] = File(...), ws=Depends(workspace), db=Depends(database)
):
    if not 1 <= len(files) <= 12:
        raise HTTPException(422, "Choose 1 to 12 files per batch.")
    results = []
    for file in files:
        name = PurePosixPath((file.filename or "unnamed").replace("\\", "/")).name[:255]
        try:
            ext = extension(name)
            raw = file.file.read(MAX_FILE + 1)
            if not raw or len(raw) > MAX_FILE:
                raise InputError("File must be between 1 byte and 8 MiB.")
        except InputError as exc:
            job = Job(
                workspace_id=ws.id,
                name=name,
                action="File validation",
                status="failed",
                error=str(exc),
            )
            from time import time

            job.finished = time()
            db.add(job)
            db.commit()
            results.append(job_view(job))
            continue
        checksum = hashlib.sha256(raw).hexdigest()
        s = Source(
            workspace_id=ws.id,
            kind="document",
            name=name,
            adapter=ext,
            original=raw,
            fingerprint=checksum,
        )
        db.add(s)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(Source).where(
                    Source.workspace_id == ws.id, Source.fingerprint == checksum
                )
            )
            if not existing:
                raise
            results.append(
                {"status": "duplicate", "name": name, "source_id": existing.id}
            )
            continue
        results.append(
            job_view(
                process(db, ws, s, "Document extraction", lambda: document_data(s))
            )
        )
    return results


@router.post("/documents/{sid}/extract")
def retry(s=Depends(source), ws=Depends(workspace), db=Depends(database)):
    require(s, "document")
    return job_view(process(db, ws, s, "Document extraction", lambda: document_data(s)))


@router.get("/documents/{sid}/preview")
def pdf_preview(page: int = Query(1, ge=1, le=200), s=Depends(source)):
    require(s, "document")
    if s.adapter != "pdf":
        raise HTTPException(422, "Page preview requires a PDF.")
    return Response(
        parser_output(s, "pdf-preview", str(page)),
        media_type="image/png",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/documents/{sid}/original")
def original(s=Depends(source)):
    require(s, "document")
    return Response(
        s.original,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(s.name, safe=""),
            "Content-Security-Policy": "sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/sources/{sid}/processed")
def processed(s=Depends(source), db=Depends(database)):
    snapshot = db.get(Snapshot, s.id)
    if not snapshot:
        raise HTTPException(404, "No successful extraction yet.")
    return snapshot.payload


@router.get("/processed")
def processed_index(ws=Depends(workspace), db=Depends(database)):
    return list(
        db.scalars(select(Snapshot.source_id).where(Snapshot.workspace_id == ws.id))
    )


@router.delete("/sources/{sid}", status_code=204)
def remove_source(s=Depends(source), db=Depends(database)):
    if s.status == "processing":
        raise HTTPException(409, "Wait for processing to finish.")
    db.delete(s)
    db.commit()


@router.get("/jobs")
def history(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    ws=Depends(workspace),
    db=Depends(database),
):
    q = (
        select(Job)
        .where(Job.workspace_id == ws.id)
        .order_by(Job.started.desc())
        .offset(offset)
        .limit(limit)
    )
    return [job_view(job) for job in db.scalars(q)]


@router.get("/jobs/{jid}")
def get_job(jid: str, ws=Depends(workspace), db=Depends(database)):
    j = db.scalar(select(Job).where(Job.workspace_id == ws.id, Job.id == jid))
    if not j:
        raise HTTPException(404, "Job not found.")
    return job_view(j)


@router.get("/stats")
def stats(ws=Depends(workspace), db=Depends(database)):
    def count(model, *conditions):
        return db.scalar(
            select(func.count())
            .select_from(model)
            .where(model.workspace_id == ws.id, *conditions)
        )

    return {
        "databases": count(Source, Source.kind == "database"),
        "documents": count(Source, Source.kind == "document"),
        "snapshots": count(Snapshot),
        "jobs": count(Job),
        "completed": count(Job, Job.status == "completed"),
        "failed": count(Job, Job.status == "failed"),
        "processing": count(Job, Job.status == "processing"),
    }
