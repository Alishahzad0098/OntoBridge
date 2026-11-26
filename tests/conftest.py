import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

state = tempfile.TemporaryDirectory()
os.environ["ONTO_STATE"] = state.name
os.environ["ONTO_DATABASE_URL"] = (
    "sqlite:///" + (Path(state.name) / "test.db").as_posix()
)
os.environ["ONTO_SQLITE_ROOT"] = str(
    Path(__file__).resolve().parents[1] / "sample_data"
)
from backend.main import app
from backend.database.models import Base
from backend.database.session import engine


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


def signup(c, name="tester"):
    r = c.post(
        "/api/auth/register",
        json={
            "email": name + "@example.com",
            "name": name,
            "password": "long-passphrase",
        },
    )
    assert r.status_code == 201, r.text
    return "/api/workspaces/" + c.get("/api/workspaces").json()[0]["id"]


@pytest.fixture
def base(client):
    return signup(client)
