import os
import shutil
import sqlite3
import pytest
from test_ontology import build
from conftest import signup
from backend import config
from backend.config import SQLITE_ROOT
from backend.agent.data_access import validate_select
from backend.connectors.policy import InputError


@pytest.fixture
def published(client, base):
    root, v, url = build(client, base)
    r = client.post(
        url + "/publish", json={"revision": v["revision"], "reviewed": True}
    )
    assert r.status_code == 200, r.text
    return root, r.json(), url


def test_semantic_graph(client, published):
    _, v, url = published
    g = client.get(url + "/graph/export").json()
    assert {n["kind"] for n in g["nodes"]} == {
        "Term",
        "Mapping",
        "Constraint",
        "Evidence",
        "Relation",
        "Source",
        "Location",
    }
    assert all(n["version_id"] == v["id"] for n in g["nodes"] + g["edges"])
    relations = {e["id"] for e in g["edges"]}
    assert len(relations) == len(g["edges"])
    result = client.get(url + "/graph", params={"mode": "concept", "limit": 4}).json()
    assert all(n["kind"] == "Term" for n in result["nodes"]) and result["next"] == 4
    search = client.get(
        url + "/graph", params={"q": "Order volume", "kinds": "Term"}
    ).json()
    assert search["total"] == 1
    rid = search["nodes"][0]["id"]
    near = client.get(url + "/graph", params={"focus": rid}).json()
    other = next(n["id"] for n in near["nodes"] if n["id"] != rid)
    path = client.get(url + "/graph", params={"focus": rid, "target": other}).json()
    assert path["total"] == 2
    assert (
        client.get(
            url + "/graph",
            params={"mode": "evidence", "source": v["config"]["source_ids"][1]},
        ).json()["total"]
        > 0
    )


def test_draft_creation_and_rejection(client, published):
    root, v, url = published
    graph = client.get(url + "/export").json()["records"]
    body = {
        "revision": v["revision"],
        "action": "create",
        "family": "terms",
        "values": {
            "name": "Example measure",
            "definition": "Reviewer interpretation",
            "semantic_type": "metric",
            "evidence_ids": [graph["evidence"][0]["id"]],
        },
    }
    resp = client.post(url + "/edit", json=body)
    assert resp.status_code == 200, resp.text
    draft = resp.json()
    d = root + "/versions/" + draft["version_id"]
    assert client.get(url + "/browse?q=Example%20measure").json()["total"] == 0
    assert client.get(d + "/validate").json()["valid"]
    diff = client.get(
        root + "/compare", params={"left": v["id"], "right": draft["version_id"]}
    ).json()
    assert draft["record_id"] in diff["terms"]["added"]
    # An ungrounded quote is rejected before the draft changes.
    anchor = client.get(d + "/anchors").json()[0]
    assert (
        client.post(
            d + "/edit",
            json={
                "revision": draft["revision"],
                "action": "create",
                "family": "evidence",
                "values": {
                    **{k: anchor[k] for k in ("source_id", "locator")},
                    "excerpt": "nonexistent passage",
                },
            },
        ).status_code
        == 422
    )
    assert (
        client.post(d + "/reject", json={"revision": draft["revision"]}).json()[
            "status"
        ]
        == "rejected"
    )
    assert (
        client.get(root + "/versions/active/manifest").json()["version_id"] == v["id"]
    )


def test_measured_policy_and_logging(client, base, tmp_path, monkeypatch):
    # This fixture writer represents upstream activity outside OntoBridge.
    copy = tmp_path / "ecommerce"
    shutil.copytree(SQLITE_ROOT / "ecommerce", copy)
    monkeypatch.setattr(config, "SQLITE_ROOT", tmp_path)
    monkeypatch.setenv("ONTO_SQLITE_ROOT", str(tmp_path))
    path = copy / "ecommerce.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO orders VALUES ('OR3','CU1','PR1',-2)")
    root, v, url = build(client, base)
    client.post(url + "/publish", json={"reviewed": True, "revision": v["revision"]})
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO orders VALUES ('OR4','CU2','PR2',7)")
        naive = db.execute("SELECT sum(quantity) FROM orders").fetchone()[0]
    ask = {"question": "What is order volume?", "allow_proposed": True}
    result = client.post(url + "/ask", json=ask).json()
    assert result["status"] == "completed", result
    value = result["results"][0]["rows"][0]["value"]
    assert (naive, value) == (10, 12)
    assert (
        result["constraint_ids"]
        and result["evidence"]
        and "WHERE" in result["results"][0]["query"]
    )
    assert (
        client.post(url + "/ask", json={**ask, "allow_proposed": False}).json()[
            "status"
        ]
        == "clarification"
    )
    assert (
        client.post(
            url + "/ask", json={**ask, "question": "What is order volume in October?"}
        ).json()["status"]
        == "clarification"
    )
    doc = client.post(url + "/ask", json={"question": "Define order volume"}).json()
    assert doc["results"][0]["coverage"] == "cited passages"
    tid = result["task_id"]
    assert (
        client.post(
            base + "/tasks/" + tid + "/feedback",
            json={"rating": "correct", "explanation": "Matches ledger"},
        ).status_code
        == 201
    )
    assert client.get(base + "/semantic-stats").json()["feedback"] == 1
    trace = next(
        t["trace"] for t in client.get(base + "/tasks").json() if t["id"] == tid
    )
    assert trace["question"] is None and trace["source_queries"]
    assert client.delete(base + "/tasks/" + tid).status_code == 204
    assert client.get(base + "/semantic-stats").json()["feedback"] == 0
    prefs = client.get(base + "/agent-settings").json()
    client.put(base + "/agent-settings", json={**prefs, "logging": False})
    assert client.post(url + "/ask", json=ask).json()["task_id"] is None


def test_readonly_query_boundaries(client, published):
    _, _, url = published
    raw = "SELECT ?term ?name WHERE { ?term a ob:Term . ?term rdfs:label ?name . } LIMIT 4"
    assert len(client.post(url + "/sparql", json={"query": raw}).json()["rows"]) == 4
    assert (
        client.post(
            url + "/sparql",
            json={
                "query": "SELECT ?s WHERE { SERVICE <https://example.org> { ?s ?p ?o } } LIMIT 2"
            },
        ).status_code
        == 422
    )
    for sql in [
        "DELETE FROM orders",
        "SELECT value FROM unselected",
        "SELECT random() FROM orders",
        "SELECT 1; SELECT 2",
    ]:
        with pytest.raises(InputError):
            validate_select(sql, {"orders"})


def test_graph_task_tenant_isolation(client, base, published):
    _, _, url = published
    task = client.post(url + "/ask", json={"question": "Define order volume"}).json()[
        "task_id"
    ]
    other = signup(client, "foreign")
    for suffix in ["/graph", "/graph/export", "/anchors"]:
        assert client.get(url.replace(base, other) + suffix).status_code == 404
    assert client.delete(other + "/tasks/" + task).status_code == 404
    assert client.get(other + "/tasks").json() == []


def test_offline_fallback(client, published, monkeypatch):
    _, _, url = published
    monkeypatch.delenv("ONTO_NEO4J_URI", raising=False)
    assert client.get(url + "/graph").json()["adapter"] == "NetworkX"
    assert (
        client.post(
            url + "/cypher", json={"query": "MATCH (n:Term) RETURN n.name LIMIT 5"}
        ).status_code
        == 422
    )


@pytest.mark.skipif(
    not os.getenv("ONTO_TEST_NEO4J"), reason="Live Neo4j fixture not configured"
)
def test_live_neo4j(client, published):
    root, v, url = published
    for _ in range(2):
        response = client.post(url + "/graph/sync").json()
        assert response["status"] == "synced", response
    g = client.get(url + "/graph").json()
    assert g["adapter"] == "Neo4j"
    expected = client.get(url + "/graph/export").json()
    assert g["stats"]["nodes"] == len(expected["nodes"])
    assert g["stats"]["edges"] == len(expected["edges"])
    res = client.post(
        url + "/cypher",
        json={
            "query": "MATCH (n:Term)-[r:SEMANTIC]->(m) RETURN n.name,r.label,m.name LIMIT 3"
        },
    )
    assert len(res.json()["rows"]) == 3
    assert (
        client.post(url + "/cypher", json={"query": "MATCH (n) RETURN n"}).status_code
        == 422
    )
    assert client.delete(url + "/graph/sync").json()["status"] == "deleted"
    assert client.get(url + "/graph").json()["adapter"] == "NetworkX"


def test_live_join_and_identifier_scope():
    from backend.agent.data_access import SourceQuery, sql_read
    from backend.connectors.base import ConnectionSpec
    from backend.connectors.registry import connector

    with connector(
        ConnectionSpec(kind="sqlite", name="demo", path="ecommerce/ecommerce.sqlite")
    ) as c:
        catalog = c.schema()
        fk = next(
            f
            for f in catalog["orders"]["foreign_keys"]
            if f["referred_table"] == "products"
        )
        join = {
            "left_table": "orders",
            "right_table": "products",
            "left_columns": fk["constrained_columns"],
            "right_columns": fk["referred_columns"],
        }
        column = catalog["products"]["columns"][0]["name"]
        q = SourceQuery(
            source_id="test",
            table="orders",
            columns=["quantity", "products." + column],
            joins=[join],
        )
        rows = sql_read(c, q, catalog)
        assert len(rows["rows"]) == 2 and "JOIN" in rows["query"]
        with pytest.raises(InputError):
            sql_read(c, q.model_copy(update={"columns": ["private"]}), catalog)


def test_bounded_collection_contract():
    from backend.agent.data_access import SourceQuery, nosql_read

    class Collection:
        def __init__(self, size):
            self.size = size

        def fetch(self, name, limit, offset):
            assert (name, limit, offset) == ("items", 101, 0)
            return [
                ({"nested": {"value": i}}, {"id": i})
                for i in range(min(limit, self.size))
            ]

    q = SourceQuery(
        source_id="s",
        table="items",
        filters=[{"field": "nested.value", "operator": "gt", "value": 1}],
        aggregate={"function": "sum", "field": "nested.value"},
    )
    schema = {"items": {"fields": {"nested.value": "integer"}}}
    assert nosql_read(Collection(5), q, schema)["rows"] == [{"value": 9}]
    with pytest.raises(InputError):
        nosql_read(Collection(150), q, schema)


def test_reasoning_premises():
    from backend.reasoning.inference import infer

    terms = [{"id": s, "review_status": "approved"} for s in "abcd"]

    def rel(a, b, k, **meta):
        return dict(
            id=a + b,
            source_term_id=a,
            target_term_id=b,
            relation_type=k,
            review_status="approved",
            verification_status="verified",
            metadata=meta,
            direction="directed",
            evidence_ids=["ev" + a + b],
        )

    rule = dict(
        id="rule",
        review_status="approved",
        verification_status="verified",
        applicable_term_ids=["c"],
        evidence_ids=["policy"],
    )
    graph = {
        "terms": terms,
        "constraints": [rule],
        "relations": [
            rel("a", "b", "is_a", inverse_type="includes"),
            rel("b", "c", "is_a"),
            dict(rel("c", "d", "is_a"), review_status="rejected"),
        ],
    }
    facts = infer(graph, "a")
    inherited = next(f for f in facts if f["predicate"] == "constrained_by")
    assert inherited["premises"] == ["ab", "bc", "rule"] and inherited[
        "evidence_ids"
    ] == ["evab", "evbc", "policy"]
    assert not any(f["object"] == "d" for f in facts)
    assert any(
        f["predicate"] == "includes" and f["basis"] == "formal inference"
        for f in infer(graph, "b")
    )


def test_retention_and_step_budget(client, base, published):
    from backend.database.session import Session
    from backend.trajectories.store import Task

    _, _, url = published
    cfg = client.get(base + "/agent-settings").json()
    assert client.put(
        base + "/agent-settings", json={**cfg, "max_steps": 4, "record_text": True}
    ).is_success
    result = client.post(
        url + "/ask", json={"question": "What is order volume?", "allow_proposed": True}
    ).json()
    assert result["status"] == "incomplete" and "budget" in result["answer"]
    tid = result["task_id"]
    client.post(
        base + "/tasks/" + tid + "/feedback",
        json={
            "rating": "incorrect",
            "correction": "email me at foo@example.com token=secret-value",
        },
    )
    assert (
        client.get(base + "/tasks/" + tid + "/feedback").json()[0]["details"][
            "correction"
        ]
        == "email me at [email] [secret]"
    )
    with Session.begin() as db:
        db.get(Task, tid).started = 1
    assert client.get(base + "/tasks").json() == []
    assert client.get(base + "/semantic-stats").json()["feedback"] == 0


def test_evidence_view_and_edit_types(client, published):
    root, v, url = published
    graph = client.get(url + "/export").json()["records"]
    ev = next(
        r
        for r in graph["evidence"]
        if r["source_type"] == "document" and r["source_locator"]["kind"] == "chunk"
    )
    assert (
        ev["excerpt"]
        in client.get(url + "/evidence/" + ev["id"] + "/passage").json()["text"]
    )
    for family in ("terms", "relations", "constraints", "mappings"):
        row = graph[family][0]
        edit = {
            "revision": v["revision"],
            "action": "update",
            "family": family,
            "record_id": row["id"],
            "values": {"name": row["name"] + " (review)"},
        }
        res = client.post(url + "/edit", json=edit)
        assert res.is_success, res.text
        draft = root + "/versions/" + res.json()["version_id"]
        assert client.get(
            draft + "/graph", params={"q": row["name"] + " (review)"}
        ).json()["nodes"]
        assert not client.get(
            url + "/graph", params={"q": row["name"] + " (review)"}
        ).json()["nodes"]


def test_neo_unavailable_recovery_and_source_loss(client, published, base, monkeypatch):
    _, v, url = published
    monkeypatch.setenv("ONTO_NEO4J_URI", "bolt://127.0.0.1:1")
    assert client.post(url + "/graph/sync").json()["status"] == "failed"
    g = client.get(url + "/graph").json()
    assert g["sync_status"] == "failed" and g["adapter"] == "NetworkX" and g["notice"]
    source = v["config"]["source_ids"][0]
    from backend.database.session import Session
    from backend.database.models import Source

    with Session.begin() as db:
        obj = db.get(Source, source)
        assert obj.kind == "database"
        db.delete(obj)
    r = client.post(
        url + "/ask", json={"question": "What is order volume?", "allow_proposed": True}
    ).json()
    assert r["status"] == "incomplete" and not r["results"]


def test_studio_content_edit_reopens_candidate(client, base):
    root, v, url = build(client, base)
    term = client.get(url + "/browse").json()["items"][0]["id"]
    draft = client.patch(
        url + "/review",
        json={
            "revision": v["revision"],
            "record_id": term,
            "action": "edit",
            "patch": {"description": "Review in progress."},
        },
    )
    assert draft.is_success and draft.json()["status"] == "draft"
    assert (
        client.post(
            url + "/publish",
            json={"revision": draft.json()["revision"], "reviewed": True},
        ).status_code
        == 409
    )
