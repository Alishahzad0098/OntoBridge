"""Version 1 is the boundary consumed by future ontology services."""

import base64
import json
import math
import re
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal
from pydantic import BaseModel, Field


class Extraction(BaseModel):
    schema_info: dict = Field(default_factory=dict)
    records: list[dict] = Field(default_factory=list)
    sections: list[dict] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)

    def text(self, content, **ref):
        if content:
            self.sections.append({"text": str(content), "ref": ref})

    def row(self, values, **ref):
        self.records.append({"values": values, "ref": ref})


def json_value(v):
    if isinstance(v, dict):
        return {str(k): json_value(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [json_value(x) for x in v]
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, bytes):
        return {"base64": base64.b64encode(v).decode()}
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if hasattr(v, "path"):
        return v.path
    return str(v)


def clean(text):
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n")
    return "\n".join(
        re.sub(r"[^\S\n]+", " ", line).strip()
        for line in text.splitlines()
        if line.strip()
    )


def grouped(entries, field):
    found = {}
    for entry in entries:
        value = json_value(entry[field]) if field == "values" else clean(entry[field])
        if field == "text" and not value:
            continue
        key = json.dumps(value, sort_keys=True, ensure_ascii=False)
        found.setdefault(key, {field: value, "references": []})["references"].append(
            json_value(entry["ref"])
        )
    return list(found.values())


def normalize(source, data, chunk_size):
    records = grouped(data.records, "values")
    sections = grouped(data.sections, "text")
    chunks = [
        {
            "text": section["text"][i : i + chunk_size],
            "start": i,
            "references": section["references"],
        }
        for section in sections
        for i in range(0, len(section["text"]), chunk_size)
    ]
    return {
        "format_version": 1,
        "source_id": source.id,
        "workspace_id": source.workspace_id,
        "source_type": source.kind,
        "source_name": source.name,
        "schema_info": json_value(data.schema_info),
        "structured_records": records,
        "extracted_text": "\n\n".join(s["text"] for s in sections),
        "text_chunks": chunks,
        "source_references": [
            r for group in records + sections for r in group["references"]
        ],
        "metadata": json_value(data.metadata),
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }
