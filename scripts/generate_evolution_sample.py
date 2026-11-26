"""Create a separate synthetic ledger for the controlled evolution demonstration."""

from pathlib import Path
import shutil
import sqlite3

ROOT = Path(__file__).resolve().parents[1] / "sample_data"


def generate():
    folder = ROOT / "evolution"
    folder.mkdir(exist_ok=True)
    dest = folder / "ledger.sqlite"
    if dest.exists():
        return dest
    shutil.copyfile(ROOT / "ecommerce/ecommerce.sqlite", dest)
    with sqlite3.connect(dest) as db:
        db.executemany(
            "INSERT INTO orders VALUES (?,?,?,?)",
            [("R3", "CU1", "PR1", -2), ("R4", "CU2", "PR2", -1)],
        )
    return dest


if __name__ == "__main__":
    print(generate())
