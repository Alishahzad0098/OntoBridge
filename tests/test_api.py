import pytest
from conftest import signup
from backend.config import SQLITE_ROOT
from backend.database.models import Source, User
from backend.database.session import Session
from sqlalchemy import select

EDU = SQLITE_ROOT / "education"


def connect(c, w):
    spec = {
        "name": "Campus",
        "kind": "sqlite",
        "path": "education/education.sqlite",
        "password": "never-return-me",
    }
    assert c.post(w + "/connections/test", json=spec).json() == {"ok": True}
    r = c.post(w + "/connections", json=spec)
    assert r.status_code == 201 and "never-return-me" not in r.text
    return r.json()["id"]


def test_authentication(client):
    assert client.get("/api/users/me").status_code == 401
    signup(client)
    assert client.get("/api/users/me").json()["name"] == "tester"
    with Session() as db:
        assert db.scalar(select(User)).password.startswith("$argon2id$")
    old = client.cookies.get("onto_session")
    assert client.post("/api/auth/logout").status_code == 204
    assert (
        client.get(
            "/api/users/me", headers={"Cookie": "onto_session=" + old}
        ).status_code
        == 401
    )
    data = {"email": "tester@example.com", "password": "bad-password"}
    assert client.post("/api/auth/login", json=data).status_code == 401
    data["password"] = "long-passphrase"
    assert client.post("/api/auth/login", json=data).status_code == 200
    assert (
        client.post("/api/auth/register", json={**data, "name": "again"}).status_code
        == 409
    )


def test_workspace_management(client, base):
    assert client.patch(base, json={"name": "Research"}).json()["name"] == "Research"
    assert (
        client.put(
            base + "/settings", json={"record_limit": 4, "chunk_size": 150}
        ).json()["record_limit"]
        == 4
    )
    assert (
        client.put(
            base + "/settings", json={"record_limit": 0, "chunk_size": 150}
        ).status_code
        == 422
    )
    assert (
        client.post(
            base + "/documents", headers={"Origin": "https://unapproved.example"}
        ).status_code
        == 403
    )
    assert client.delete(base).status_code == 204
    assert client.get(base + "/stats").status_code == 404


def test_tenant_isolation(client, base):
    sid = connect(client, base)
    file = client.post(
        base + "/documents", files={"files": ("notes.txt", b"owner only")}
    ).json()[0]
    doc = file["source_id"]
    other = (
        "/api/workspaces/"
        + client.post("/api/workspaces", json={"name": "Second"}).json()["id"]
    )
    assert client.get(other + "/documents/" + doc + "/original").status_code == 404
    assert client.get(other + "/connections/" + sid + "/schema").status_code == 404
    client.post("/api/auth/logout")
    foreign = signup(client, "other")
    for route in [
        "/stats",
        "/jobs",
        "/sources",
        "/documents/" + doc + "/original",
        "/sources/" + doc + "/processed",
        "/jobs/" + file["id"],
    ]:
        assert client.get(base + route).status_code == 404
    assert client.get(foreign + "/jobs/" + file["id"]).status_code == 404
    assert client.delete(foreign + "/sources/" + doc).status_code == 404
    assert client.get(foreign + "/processed").json() == []


def test_sqlite_import_and_page(client, base):
    sid = connect(client, base)
    url = base + "/connections/" + sid
    schema = client.get(url + "/schema").json()
    assert schema["enrollments"]["primary_key"] == ["id"]
    assert schema["students"]["foreign_keys"][0]["referred_table"] == "departments"
    assert schema["departments"]["unique_constraints"]
    assert client.post(url + "/test").json()["ok"]
    page = client.get(
        url + "/records", params={"table": "students", "limit": 1, "offset": 1}
    ).json()
    assert page[0]["reference"]["record_id"] == {"id": "S002"}
    assert (
        client.post(
            url + "/import", json={"tables": ["students", "courses"], "limit": 1}
        ).json()["status"]
        == "completed"
    )
    snap = client.get(base + "/sources/" + sid + "/processed").json()
    assert len(snap["structured_records"]) == 2 and snap["format_version"] == 1
    assert (
        client.post(url + "/import", json={"tables": ["absent"]}).json()["status"]
        == "failed"
    )
    assert client.get(base + "/sources/" + sid + "/processed").json() == snap
    with Session() as db:
        assert b"never-return-me" not in db.get(Source, sid).secret
    assert client.get(base + "/stats").json()["failed"] == 1


@pytest.mark.parametrize("ext", ["pdf", "docx"])
def test_documents_end_to_end(client, base, ext):
    raw = (EDU / ("source-brief." + ext)).read_bytes()
    entries = [("files", ("campus." + ext, raw)), ("files", ("copy." + ext, raw))]
    result = client.post(base + "/documents", files=entries).json()
    assert [j["status"] for j in result] == ["completed", "duplicate"], result
    sid = result[0]["source_id"]
    snap = client.get(base + "/sources/" + sid + "/processed").json()
    assert "CS101" in snap["extracted_text"] and snap["structured_records"]
    assert snap["workspace_id"] == base.split("/")[-1] and snap["source_references"]
    if ext == "pdf":
        assert client.get(base + "/documents/" + sid + "/preview").content.startswith(
            b"\x89PNG"
        )
    assert client.get(base + "/documents/" + sid + "/original").content == raw
    assert (
        client.post(base + "/documents/" + sid + "/extract").json()["status"]
        == "completed"
    )
    assert client.delete(base + "/sources/" + sid).status_code == 204
    assert client.get(base + "/processed").json() == []
    assert len(client.get(base + "/jobs").json()) == 2


def test_validation_and_errors(client, base):
    files = [
        ("files", ("image.exe", b"text")),
        ("files", ("bad.pdf", b"wrong")),
        ("files", ("empty.txt", b"")),
        ("files", ("big.txt", b"a" * (8 * 1024**2 + 1))),
    ]
    jobs = client.post(base + "/documents", files=files).json()
    assert len(jobs) == 4 and all(j["status"] == "failed" and j["error"] for j in jobs)
    assert client.get(base + "/stats").json()["failed"] == 4
    assert (
        client.post(
            base + "/connections",
            json={
                "kind": "sqlite",
                "name": "escape",
                "path": "../.ontobridge/metadata.db",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            base + "/connections/test",
            json={"kind": "mysql", "name": "no", "host": "127.0.0.1", "database": "x"},
        ).status_code
        == 422
    )
    r = client.post(
        base + "/connections",
        json={"name": "x", "kind": "mysql", "password": "private-example", "port": 0},
    )
    assert r.status_code == 422 and "private-example" not in r.text
    assert client.get("/openapi.json").json()["info"]["title"] == "OntoBridge"
