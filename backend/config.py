import os
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
STATE = Path(os.getenv("ONTO_STATE", ROOT / ".ontobridge")).resolve()
STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
DB_URL = (
    os.getenv("ONTO_DATABASE_URL") or "sqlite:///" + (STATE / "metadata.db").as_posix()
)
SQLITE_ROOT = Path(os.getenv("ONTO_SQLITE_ROOT", ROOT / "sample_data")).resolve()
MAX_FILE = 8 * 1024 * 1024
MAX_BATCH = 32 * 1024 * 1024
ORIGINS = os.getenv(
    "ONTO_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8000,http://localhost:8000",
).split(",")


def secret_key():
    key = os.getenv("ONTO_KEY")
    if key:
        return key.encode()
    path = STATE / "key"
    if not path.exists():
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as file:
                file.write(Fernet.generate_key())
    return path.read_bytes()


def cipher():
    return Fernet(secret_key())
