import io
import shutil
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
import pytest
import pymupdf
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.exc import OperationalError
from backend.connectors.base import ConnectionSpec
from backend.connectors.registry import connector
from backend.parsers.registry import extract
from backend.parsers.formats import ocr
from backend.preprocessing.contract import Extraction, normalize


@pytest.mark.parametrize(
    "ext,raw",
    [
        ("md", b"# Header"),
        ("txt", b"Text"),
        ("json", b'[{"id":"001","n":2}]'),
        ("csv", b"id,n\n001,2\n"),
        ("xml", b"<root><item>value</item></root>"),
        (
            "html",
            b"<script>unsafe()</script><table><tr><th>id</th></tr><tr><td>1</td></tr></table>",
        ),
    ],
)
def test_text_formats(ext, raw):
    out = extract(raw, ext)
    assert out.sections or out.records
    if ext == "html":
        assert out.records[0]["values"]["id"] == "1" and "unsafe" not in str(
            out.sections
        )
    if ext == "csv":
        assert out.records[0]["values"]["id"] == "001"


def test_xlsx():
    book = Workbook()
    sheet = book.active
    sheet.title = "Cohort"
    sheet.append(["id", "joined"])
    sheet.append(["S001", date(2024, 5, 1)])
    buf = io.BytesIO()
    book.save(buf)
    row = extract(buf.getvalue(), "xlsx").records[0]
    assert row["ref"] == {"sheet": "Cohort", "row": 2}


def test_xml_entities_rejected():
    from defusedxml.common import DTDForbidden

    with pytest.raises(DTDForbidden):
        extract(b'<!DOCTYPE r [<!ENTITY item "value">]><r>&item;</r>', "xml")


def test_normalization():
    data = Extraction()
    data.text(" Hello   world\r\n student ", page=1)
    data.text("Hello world\nstudent", page=2)
    data.row({"cost": Decimal("12.50"), "date": date(2024, 1, 2), "count": 3}, row=1)
    out = normalize(
        SimpleNamespace(
            id="source", name="Example", kind="document", workspace_id="workspace"
        ),
        data,
        8,
    )
    assert out["extracted_text"] == "Hello world\nstudent"
    assert out["text_chunks"][0]["references"] == [{"page": 1}, {"page": 2}]
    assert out["structured_records"][0]["values"] == {
        "cost": "12.50",
        "date": "2024-01-02",
        "count": 3,
    }


def test_read_only_sqlite():
    spec = ConnectionSpec(
        kind="sqlite", path="education/education.sqlite", name="Campus"
    )
    with connector(spec) as c:
        with pytest.raises(OperationalError):
            c.connection.exec_driver_sql("CREATE TABLE forbidden(id INTEGER)")


def picture():
    im = Image.new("RGB", (700, 140), "white")
    ImageDraw.Draw(im).text(
        (30, 30), "ONTOBRIDGE 123", font=ImageFont.load_default(size=52), fill="black"
    )
    return im


@pytest.mark.skipif(
    not shutil.which("tesseract"), reason="system Tesseract unavailable"
)
@pytest.mark.parametrize("ext", ["jpg", "jpeg", "png", "scanned-pdf"])
def test_ocr(ext):
    buf = io.BytesIO()
    picture().save(buf, format="PNG" if ext in {"png", "scanned-pdf"} else "JPEG")
    raw = buf.getvalue()
    if ext == "scanned-pdf":
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=700, height=140)
            page.insert_image(page.rect, stream=raw)
            raw = pdf.tobytes()
        ext = "pdf"
    assert "123" in extract(raw, ext).sections[0]["text"]


def test_optional_ocr_error(monkeypatch):
    import pytesseract
    from backend.connectors.policy import InputError

    monkeypatch.setattr(
        pytesseract.pytesseract, "tesseract_cmd", "ontobridge-missing-tesseract"
    )
    with pytest.raises(InputError, match="requires Tesseract"):
        ocr(picture())
