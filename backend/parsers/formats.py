import csv
import json
import warnings
from io import BytesIO, StringIO

import pymupdf
from bs4 import BeautifulSoup
from defusedxml.ElementTree import fromstring
from docx import Document
from openpyxl import load_workbook
from PIL import Image
from backend.connectors.policy import InputError
from backend.parsers.base import BaseParser, MAX_TEXT, MAX_ROWS, office_guard, table
from backend.preprocessing.contract import Extraction


def decode(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    if (
        any(ord(char) < 32 and char not in "\r\n\t\f" for char in text)
        or text.startswith("%PDF-")
        or len(text) > MAX_TEXT
    ):
        raise InputError("Invalid or oversized text content.")
    return text


class TextParser(BaseParser):
    def parse(self, raw, ext):
        text = decode(raw)
        out = Extraction()
        if ext == "csv":
            table(out, csv.reader(StringIO(text), strict=True), table="CSV")
        elif ext == "json":
            value = json.loads(text, parse_constant=lambda _: invalid_json())
            items = value if isinstance(value, list) else [value]
            if len(items) > MAX_ROWS:
                raise InputError("Too many JSON records.")
            for i, row in enumerate(items):
                out.row(
                    row if isinstance(row, dict) else {"value": row},
                    pointer=f"/{i}" if isinstance(value, list) else "",
                )
        elif ext == "xml":
            root = fromstring(raw, forbid_dtd=True)
            out.metadata["root"] = root.tag
            for i, child in enumerate(root):
                out.row(
                    {
                        "tag": child.tag,
                        "attributes": child.attrib,
                        "text": " ".join(child.itertext()),
                    },
                    element=child.tag,
                    index=i,
                )
            out.text(" ".join(root.itertext()), element=root.tag)
        elif ext == "html":
            soup = BeautifulSoup(text, "html.parser")
            for tag in soup(["script", "style", "template"]):
                tag.decompose()
            for i, grid in enumerate(soup.find_all("table"), 1):
                rows = [
                    [
                        cell.get_text(" ", strip=True)
                        for cell in tr.find_all(["td", "th"], recursive=False)
                    ]
                    for tr in grid.find_all("tr")
                ]
                table(out, rows, table=f"HTML table {i}")
            out.text(soup.get_text("\n", strip=True), section="body")
        else:
            out.text(text, line_start=1, line_end=len(text.splitlines()))
        return out


def invalid_json():
    raise InputError("Invalid JSON number.")


class OfficeParser(BaseParser):
    def parse(self, raw, ext):
        out = Extraction()
        if ext == "docx":
            office_guard(raw, "word/document.xml")
            doc = Document(BytesIO(raw))
            out.metadata.update(
                title=doc.core_properties.title, author=doc.core_properties.author
            )
            for i, paragraph in enumerate(doc.paragraphs, 1):
                out.text(paragraph.text, paragraph=i)
            for i, grid in enumerate(doc.tables, 1):
                table(
                    out,
                    ([c.text for c in row.cells] for row in grid.rows),
                    table=f"DOCX table {i}",
                )
        else:
            office_guard(raw, "xl/workbook.xml")
            book = load_workbook(
                BytesIO(raw), data_only=True, read_only=True, keep_links=False
            )
            try:
                for sheet in book:
                    if (sheet.max_row or 0) > MAX_ROWS + 1 or (
                        sheet.max_column or 0
                    ) > 1000:
                        raise InputError("Sheet exceeds supported dimensions.")
                    table(out, sheet.values, sheet=sheet.title)
            finally:
                book.close()
        return out


def ocr(image):
    import pytesseract

    try:
        return pytesseract.image_to_string(image, timeout=30)
    except pytesseract.TesseractNotFoundError:
        raise InputError(
            "OCR requires Tesseract on PATH. Install it and retry extraction."
        )


class ImageParser(BaseParser):
    def parse(self, raw, ext):
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as image:
                if (
                    image.format != ("PNG" if ext == "png" else "JPEG")
                    or image.width * image.height > 16000000
                ):
                    raise InputError("Invalid image format or dimensions.")
                out = Extraction(
                    metadata={"width": image.width, "height": image.height, "ocr": True}
                )
                out.text(ocr(image), image=1)
                return out


class PdfParser(BaseParser):
    def parse(self, raw, ext):
        if not raw.startswith(b"%PDF-"):
            raise InputError("Invalid PDF signature.")
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            if pdf.needs_pass or len(pdf) > 200:
                raise InputError(
                    "Encrypted PDFs and PDFs over 200 pages are unsupported."
                )
            out = Extraction(
                metadata={
                    "pages": len(pdf),
                    "title": pdf.metadata.get("title"),
                    "ocr_pages": [],
                }
            )
            for page in pdf:
                number = page.number + 1
                text = page.get_text()
                if not text.strip() and page.get_image_info():
                    if page.rect.width * page.rect.height * 4 > 16000000:
                        raise InputError("Scanned page exceeds image limits.")
                    pix = page.get_pixmap(
                        matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB
                    )
                    text = ocr(
                        Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    )
                    out.metadata["ocr_pages"].append(number)
                out.text(text, page=number)
                for i, grid in enumerate(page.find_tables().tables, 1):
                    table(
                        out,
                        grid.extract(),
                        page=number,
                        table=f"Page {number} table {i}",
                    )
            return out
