from abc import ABC, abstractmethod
from io import BytesIO
from zipfile import ZipFile
from defusedxml.ElementTree import fromstring
from backend.connectors.policy import InputError

MAX_ROWS = 20000
MAX_TEXT = 2_000_000


class BaseParser(ABC):
    @abstractmethod
    def parse(self, raw, ext):
        """Return an Extraction containing data and its locations."""


def office_guard(raw, main):
    with ZipFile(BytesIO(raw)) as archive:
        files = archive.infolist()
        if len(files) > 2000 or sum(f.file_size for f in files) > 32 * 1024**2:
            raise InputError("Expanded Office file exceeds the processing limit.")
        if main not in archive.namelist():
            raise InputError("Office content does not match its extension.")
        for f in files:
            if f.filename.endswith((".xml", ".rels")):
                fromstring(archive.read(f), forbid_dtd=True)


def table(out, rows, *, first_row=1, **ref):
    rows = iter(rows)
    first = next(rows, None)
    if first is None:
        return
    names = []
    used = set()
    for i, v in enumerate(first):
        base = str(v).strip() if v is not None else ""
        name = base or f"column_{i + 1}"
        while name in used:
            name += "_"
        names.append(name)
        used.add(name)
    label = str(ref.get("table", ref.get("sheet", "records")))
    out.schema_info[label] = {"columns": names}
    for i, row in enumerate(rows, first_row + 1):
        if len(out.records) >= MAX_ROWS or len(row) > 1000:
            raise InputError("Table exceeds supported dimensions.")
        values = dict(zip(names, row))
        for j in range(len(names), len(row)):
            key = f"extra_column_{j + 1}"
            while key in values:
                key += "_"
            values[key] = row[j]
        if any(v is not None and v != "" for v in row):
            out.row(values, **ref, row=i)
