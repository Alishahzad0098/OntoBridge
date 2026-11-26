"""Regenerate the three bundled synthetic datasets. Only replaces the named sample files."""

import csv
import json
from pathlib import Path
import sqlite3

import pymupdf
from docx import Document

ROOT = Path(__file__).resolve().parents[1] / "sample_data"
DOMAINS = {
    "education": {
        "departments": (
            "id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE",
            [("DEP01", "Computing"), ("DEP02", "Design")],
        ),
        "teachers": (
            "id TEXT PRIMARY KEY, name TEXT, department_id TEXT REFERENCES departments(id)",
            [("T01", "Mina Vale", "DEP01"), ("T02", "Ivo Lake", "DEP02")],
        ),
        "courses": (
            "id TEXT PRIMARY KEY, title TEXT, teacher_id TEXT REFERENCES teachers(id)",
            [("CS101", "Data Foundations", "T01"), ("DS201", "Visual Systems", "T02")],
        ),
        "students": (
            "id TEXT PRIMARY KEY, name TEXT, department_id TEXT REFERENCES departments(id)",
            [
                ("S001", "Ari Reed", "DEP01"),
                ("S002", "Noor Lane", "DEP02"),
                ("S003", "Sam Ash", "DEP01"),
            ],
        ),
        "enrollments": (
            "id TEXT PRIMARY KEY, student_id TEXT REFERENCES students(id), course_id TEXT REFERENCES courses(id), term TEXT",
            [
                ("E01", "S001", "CS101", "Spring"),
                ("E02", "S002", "DS201", "Spring"),
                ("E03", "S003", "CS101", "Autumn"),
            ],
        ),
    },
    "healthcare": {
        "patients": (
            "id TEXT PRIMARY KEY, name TEXT",
            [("P01", "Robin West"), ("P02", "Dana Hill")],
        ),
        "doctors": (
            "id TEXT PRIMARY KEY, name TEXT",
            [("D01", "Alex Birch"), ("D02", "Cleo Vale")],
        ),
        "diseases": (
            "id TEXT PRIMARY KEY, name TEXT UNIQUE",
            [("C01", "Condition Alpha"), ("C02", "Condition Beta")],
        ),
        "treatments": (
            "id TEXT PRIMARY KEY, patient_id TEXT REFERENCES patients(id), doctor_id TEXT REFERENCES doctors(id), disease_id TEXT REFERENCES diseases(id), label TEXT",
            [
                ("TR1", "P01", "D02", "C01", "Review A"),
                ("TR2", "P02", "D01", "C02", "Review B"),
            ],
        ),
    },
    "ecommerce": {
        "customers": (
            "id TEXT PRIMARY KEY, name TEXT",
            [("CU1", "River Stone"), ("CU2", "Finch Moss")],
        ),
        "suppliers": (
            "id TEXT PRIMARY KEY, name TEXT UNIQUE",
            [("SU1", "Fable Goods"), ("SU2", "Cedar Paper")],
        ),
        "products": (
            "id TEXT PRIMARY KEY, name TEXT, supplier_id TEXT REFERENCES suppliers(id), price REAL",
            [("PR1", "Field notebook", "SU2", 12.5), ("PR2", "Canvas tote", "SU1", 18)],
        ),
        "orders": (
            "id TEXT PRIMARY KEY, customer_id TEXT REFERENCES customers(id), product_id TEXT REFERENCES products(id), quantity INTEGER",
            [("OR1", "CU1", "PR2", 2), ("OR2", "CU2", "PR1", 3)],
        ),
    },
}
NOTES = {
    "education": "Ari Reed (S001) enrolled in Data Foundations (CS101), taught by Mina Vale (T01).",
    "healthcare": "Synthetic case TR1 links patient P01 to doctor D02 and condition C01.",
    "ecommerce": "Order OR1 links customer CU1 to two Canvas totes (PR2) supplied by SU1.",
}


def generate(domain, tables):
    folder = ROOT / domain
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / (domain + ".sqlite")
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        for name, (ddl, rows) in tables.items():
            db.execute(f"CREATE TABLE {name} ({ddl})")
            db.executemany(
                f"INSERT INTO {name} VALUES ({','.join('?' for _ in rows[0])})", rows
            )
        name = list(tables)[-1]
        cursor = db.execute(f"SELECT * FROM {name}")
        fields = [col[0] for col in cursor.description]
        records = [dict(zip(fields, row)) for row in cursor]
    with (folder / (name + ".csv")).open("w", newline="", encoding="utf8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    (folder / (name + ".json")).write_text(
        json.dumps(records, indent=2), encoding="utf8"
    )
    doc = Document()
    doc.add_heading(domain.title() + " source brief", 0)
    doc.add_paragraph(NOTES[domain])
    grid = doc.add_table(rows=0, cols=len(fields))
    grid.style = "Table Grid"
    for row in [fields] + [list(x.values()) for x in records]:
        for cell, value in zip(grid.add_row().cells, row):
            cell.text = str(value)
    doc.save(folder / "source-brief.docx")
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((50, 75), domain.title() + " source brief", fontsize=22)
        page.insert_textbox((50, 105, 540, 165), NOTES[domain], fontsize=11)
        width = 490 / len(fields)
        for i, row in enumerate([fields] + [list(x.values()) for x in records]):
            for j, value in enumerate(row):
                x, y = 50 + j * width, 180 + i * 24
                page.draw_rect(pymupdf.Rect(x, y, x + width, y + 24), width=0.6)
                page.insert_text((x + 4, y + 15), str(value), fontsize=9)
        pdf.save(folder / "source-brief.pdf")


if __name__ == "__main__":
    for name, tables in DOMAINS.items():
        generate(name, tables)
