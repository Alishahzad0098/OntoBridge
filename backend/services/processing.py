import json
import os
from pathlib import Path
import subprocess
import sys
from time import time
from fastapi import HTTPException
from sqlalchemy import update
from backend.config import ROOT, cipher
from backend.connectors.base import ConnectionSpec
from backend.connectors.policy import InputError
from backend.connectors.registry import connector
from backend.database.models import Job, Snapshot, Source
from backend.preprocessing.contract import Extraction, json_value, normalize


def parser_output(source, *args):
    try:
        result = subprocess.run(
            [sys.executable, "-m", "backend.parsers.worker", *args],
            input=source.original,
            capture_output=True,
            timeout=100,
            cwd=ROOT,
            env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
        )
    except subprocess.TimeoutExpired:
        raise InputError("Document extraction timed out.")
    if result.returncode:
        msg = result.stderr.decode(errors="replace").split("ONTO_ERROR ")
        raise InputError(
            msg[-1][:250] if len(msg) > 1 else "Document processing stopped."
        )
    return result.stdout


def document_data(source):
    return Extraction.model_validate_json(parser_output(source, source.adapter))


def database_data(source, tables, limit, offset):
    spec = ConnectionSpec.model_validate_json(cipher().decrypt(source.secret))
    out = Extraction(
        metadata={"adapter": source.adapter, "offset": offset, "limit_per_table": limit}
    )
    size = 0
    with connector(spec) as conn:
        out.metadata["database_name"] = (
            Path(spec.path).name if spec.kind == "sqlite" else spec.database
        )
        out.metadata["schema_name"] = getattr(
            getattr(conn, "inspector", None), "default_schema_name", None
        )
        for name in dict.fromkeys(tables):
            out.schema_info[name] = conn.describe(name)
            for row, ref in conn.fetch(name, limit, offset):
                values = json_value(row)
                size += len(json.dumps(values))
                if size > 12_000_000:
                    raise InputError(
                        "Import exceeds the snapshot limit. Reduce the page size."
                    )
                out.row(values, **ref)
    return out


def process(db, ws, source, action, loader):
    claim = db.execute(
        update(Source)
        .where(Source.id == source.id, Source.status != "processing")
        .values(status="processing")
    )
    if not claim.rowcount:
        db.rollback()
        raise HTTPException(409, "This source is processing.")
    job = Job(workspace_id=ws.id, source_id=source.id, name=source.name, action=action)
    db.add(job)
    db.commit()
    try:
        data = normalize(source, loader(), ws.chunk_size)
        db.merge(Snapshot(source_id=source.id, workspace_id=ws.id, payload=data))
        source.status = job.status = "completed"
        job.finished = time()
        db.commit()
    except Exception as exc:
        db.rollback()
        job.status = source.status = "failed"
        job.error = (
            str(exc)
            if isinstance(exc, InputError)
            else "Operation failed. Check the source, driver and read permissions."
        )
        job.finished = time()
        db.commit()
    return job


def job_view(j):
    return {
        k: getattr(j, k)
        for k in (
            "id",
            "source_id",
            "name",
            "action",
            "status",
            "error",
            "started",
            "finished",
        )
    }
