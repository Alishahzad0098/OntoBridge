import hashlib
import json
from backend.ontology.content.models import Evidence, stable_id


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def hash_value(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def passage(snapshot, locator):
    kind = locator["kind"]
    if kind == "schema":
        return canonical(snapshot["schema_info"][locator["table"]])
    if kind in {"chunk", "record"} and (
        type(locator.get("index")) is not int or locator["index"] < 0
    ):
        raise ValueError("Invalid source index")
    if kind == "chunk":
        item = snapshot["text_chunks"][locator["index"]]
        if (
            locator.get("chunk_id") != item.get("original_index", locator["index"])
            or locator.get("references") != item["references"]
        ):
            raise ValueError("Chunk locator changed")
        return item["text"]
    if kind == "record":
        row = snapshot["structured_records"][locator["index"]]
        if locator.get("record_index") != row.get(
            "original_index", locator["index"]
        ) or row["references"] != locator.get("references"):
            raise ValueError("Record locator changed")
        return canonical(row["values"])
    raise ValueError("Unknown evidence locator")


def mint(oid, source, locator, excerpt=None):
    text = passage(source, locator)
    excerpt = excerpt or text[:700]
    if not excerpt.strip() or excerpt not in text:
        raise ValueError("Passage does not support this excerpt")
    kind = locator["kind"]
    return Evidence(
        id=stable_id(oid, "ev", source["source_id"], locator, excerpt),
        workspace_id=source["workspace_id"],
        source_id=source["source_id"],
        source_type=source["source_type"],
        name=source["source_name"],
        source_locator=locator,
        excerpt=excerpt,
        content_hash=hash_value(text),
        snapshot_time=source["processed_at"],
        verification_method={
            "schema": "schema lookup",
            "record": "record lookup",
            "chunk": "chunk lookup",
        }[kind],
        verification_status="verified",
        confidence="direct observation",
    )


def verify(e, source):
    try:
        text = passage(source, e["source_locator"])
        return (
            source["source_id"] == e["source_id"]
            and source["workspace_id"] == e["workspace_id"]
            and source["source_type"] == e["source_type"]
            and e["content_hash"] == hash_value(text)
            and e["excerpt"] in text
            and bool(e["excerpt"].strip())
        )
    except (KeyError, IndexError, ValueError, TypeError):
        return False


def current_source_match(e, captured, current):
    """Re-map a frozen sample index to its original position in the Phase 1 snapshot."""
    if current is None:
        return "source unavailable"
    locator = dict(e["source_locator"])
    try:
        kind = locator["kind"]
        if kind in {"chunk", "record"}:
            collection = "text_chunks" if kind == "chunk" else "structured_records"
            locator["index"] = captured[collection][locator["index"]]["original_index"]
        return (
            "matches"
            if verify({**e, "source_locator": locator}, current)
            else "changed"
        )
    except (KeyError, IndexError, TypeError):
        return "changed"
