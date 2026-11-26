from collections import Counter
from copy import deepcopy
import re
from pydantic import Field
from typing import Literal
from sqlalchemy import select
from backend.connectors.policy import InputError
from backend.database.models import Snapshot, Source
from backend.ontology.content.models import Typed, Text
from backend.connectors.base import ConnectionSpec
from backend.connectors.registry import connector
from backend.config import cipher


class BuildSettings(Typed):
    source_ids: list[Text] = Field(min_length=1, max_length=12)
    workload: list[str] = Field(default_factory=list, max_length=20)
    domain: str = Field(default="", max_length=100)
    provider: Literal["offline", "openai", "ollama"] = "offline"
    share_passages: bool = False
    live_probe: bool = False
    chunk_limit: int = Field(default=24, ge=1, le=80)
    sample_limit: int = Field(default=30, ge=1, le=100)


def words(text):
    return set(re.findall(r"[^\W_]+", text.casefold(), re.UNICODE))


def capture(db, wid, settings):
    ids = list(dict.fromkeys(settings.source_ids))
    snaps = db.scalars(
        select(Snapshot).where(
            Snapshot.workspace_id == wid, Snapshot.source_id.in_(ids)
        )
    ).all()
    if len(snaps) != len(ids):
        raise InputError(
            "Select processed sources in this workspace. Import database tables or extract documents first."
        )
    if any(len(q) > 500 for q in settings.workload):
        raise InputError("Workload questions are limited to 500 characters.")
    result = {}
    questions = words(" ".join(settings.workload))
    for snap in snaps:
        p = snap.payload
        out = {
            k: deepcopy(p[k])
            for k in (
                "source_id",
                "workspace_id",
                "source_type",
                "source_name",
                "processed_at",
                "schema_info",
                "metadata",
            )
        }
        if (
            len(out["schema_info"]) > 80
            or sum(
                len(t.get("columns", [])) + len(t.get("fields", {}))
                for t in out["schema_info"].values()
                if isinstance(t, dict)
            )
            > 1200
        ):
            raise InputError("Reduce the imported schema size for this build.")
        chunks = sorted(
            enumerate(p["text_chunks"]),
            key=lambda v: (-len(questions & words(v[1]["text"])), v[0]),
        )[: settings.chunk_limit]
        out["text_chunks"] = [
            dict(chunk, original_index=i) for i, chunk in sorted(chunks)
        ]
        counts = Counter()
        selected = []
        for i, row in enumerate(p["structured_records"]):
            # Deduplicated values can have more than one table reference.
            groups = {
                ref.get("table", ref.get("collection", ref.get("sheet", "records")))
                for ref in row["references"]
            }
            if any(counts[g] < settings.sample_limit for g in groups):
                selected.append(dict(row, original_index=i))
                counts.update(groups)
        out["structured_records"] = selected
        result[snap.source_id] = out
    from backend.ontology.verification.evidence import canonical

    if len(canonical(result).encode()) > 24 * 1024**2:
        raise InputError(
            "Captured build inputs exceed 24 MiB. Select fewer sources or reduce sampling."
        )
    return result


def probe(db, wid, inputs):
    for sid, s in inputs.items():
        if s["source_type"] != "database":
            continue
        src = db.scalar(
            select(Source).where(Source.id == sid, Source.workspace_id == wid)
        )
        if not src:
            raise InputError("Source no longer available for a live probe.")
        config = ConnectionSpec.model_validate_json(cipher().decrypt(src.secret))
        with connector(config) as conn:
            for table, schema in s["schema_info"].items():
                actual = conn.describe(table)
                from backend.ontology.schema.validation import fields

                if fields(actual) != fields(schema):
                    raise InputError(
                        "Source schema changed. Refresh the Phase 1 import before rebuilding."
                    )
                sample = list(conn.fetch(table, 1, 0))
                s["metadata"].setdefault("live_probes", {})[table] = {
                    "verified_fields": sorted(fields(actual)),
                    "row_observed": bool(sample),
                }


def workload(inputs, questions):
    supplied = [q.strip() for q in questions if q.strip()]
    if supplied:
        return {"origin": "user", "questions": supplied}
    names = [n for s in inputs.values() for n in s["schema_info"]][:6]
    return {
        "origin": "generated",
        "questions": [
            f"What does {n} represent and where is it recorded?" for n in names
        ]
        or [
            f"What definitions are supported by {s['source_name']}?"
            for s in inputs.values()
        ],
    }


def profile(s, table, field):
    values = []
    for row in s["structured_records"]:
        n = sum(
            ref.get("table", ref.get("collection")) == table
            for ref in row["references"]
        )
        if not n:
            continue
        if field in row["values"]:
            expanded = [row["values"][field]]
        else:
            expanded = [row["values"]]
            for part in field.split("."):
                items = []
                for value in expanded:
                    child = (
                        value.get(part.removesuffix("[]"))
                        if isinstance(value, dict)
                        else None
                    )
                    if part.endswith("[]") and isinstance(child, list):
                        items.extend(child[:10])
                    else:
                        items.append(child)
                expanded = items or [None]
        values.extend(expanded * n)
    counts = Counter(str(v) for v in values if v is not None)
    return {
        "sample_count": len(values),
        "null_or_missing": sum(v is None for v in values),
        "distinct": len(counts),
        "most_common_frequencies": [n for _, n in counts.most_common(5)],
    }
