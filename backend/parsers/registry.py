from pathlib import PurePath
import pandas as pd
from backend.connectors.policy import InputError
from backend.parsers.base import MAX_ROWS, MAX_TEXT
from backend.parsers.formats import ImageParser, OfficeParser, PdfParser, TextParser

PARSERS = {
    **dict.fromkeys(("txt", "md", "csv", "json", "xml", "html"), TextParser()),
    **dict.fromkeys(("docx", "xlsx"), OfficeParser()),
    **dict.fromkeys(("png", "jpg", "jpeg"), ImageParser()),
    "pdf": PdfParser(),
}


def extension(name):
    ext = PurePath(name).suffix.lower().lstrip(".")
    if ext not in PARSERS:
        raise InputError("Unsupported file extension.")
    return ext


def extract(raw, ext):
    out = PARSERS[ext].parse(raw, ext)
    if (
        len(out.records) > MAX_ROWS
        or sum(len(s["text"]) for s in out.sections) > MAX_TEXT
    ):
        raise InputError("Extracted document exceeds the processing limit.")
    if out.records and not out.schema_info:
        sample = pd.DataFrame.from_records([r["values"] for r in out.records[:100]])
        out.schema_info["sample_fields"] = {
            str(k): str(v) for k, v in sample.dtypes.items()
        }
    out.metadata.update(format=ext, size_bytes=len(raw))
    return out
