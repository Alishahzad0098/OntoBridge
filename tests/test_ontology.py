from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

import pytest
from pydantic import ValidationError
from rdflib import Graph
from conftest import signup
from backend.config import SQLITE_ROOT
from backend.database.session import Session
from backend.ontology.content.models import FAMILIES
from backend.ontology.schema.validation import validate_semantics
from backend.ontology.storage.models import Edition


def ingest(c, base, domain):
    sid = c.post(
        base + "/connections",
        json={"kind": "sqlite", "name": domain, "path": f"{domain}/{domain}.sqlite"},
    ).json()["id"]
    root = base + "/connections/" + sid
    names = list(c.get(root + "/schema").json())
    assert (
        c.post(root + "/import", json={"tables": names}).json()["status"] == "completed"
    )
    name = "order-policy.md" if domain == "ecommerce" else "source-brief.docx"
    raw = (SQLITE_ROOT / domain / name).read_bytes()
    did = c.post(base + "/documents", files={"files": (name, raw)}).json()[0][
        "source_id"
    ]
    return [sid, did]


def build(c, base, domain="ecommerce", questions=None):
    ids = ingest(c, base, domain)
    cfg = {
        "name": "Research",
        "source_ids": ids,
        "live_probe": True,
        "domain": domain,
        "workload": questions or [],
    }
    r = c.post(base + "/ontologies", json=cfg)
    assert r.status_code == 202, r.text
    p = r.json()["project"]["id"]
    url = base + "/ontologies/" + p
    v = c.get(url + "/versions").json()[0]
    assert v["status"] == "candidate", v
    return url, v, url + "/versions/" + v["id"]


@pytest.mark.parametrize("domain", ["education", "healthcare", "ecommerce"])
def test_domain_build(client, base, domain):
    root, v, url = build(client, base, domain)
    manifest = client.get(url + "/manifest").json()
    assert all(manifest["counts"][k] > 0 for k in FAMILIES)
    assert len({x["stage"] for x in v["progress"]}) >= 10
    assert v["config"]["effective_workload"]["origin"] == "generated"
    graph = client.get(url + "/export?format=json").json()["records"]
    for family in FAMILIES:
        for row in graph[family]:
            FAMILIES[family].model_validate(row)
    assert any(m["mapping_type"] == "cross_source" for m in graph["mappings"])
    assert client.get(url + "/validate").json()["valid"]
    assert client.get(root + "/versions/active/manifest").status_code == 404
    if domain == "ecommerce":
        metric = next(t for t in graph["terms"] if t["semantic_type"] == "metric")
        assert metric["name"] == "Order volume" and "Ordered units" in metric["aliases"]
        mapping = next(
            m for m in graph["mappings"] if m["mapping_type"] == "derived_metric"
        )
        assert mapping["aggregation"] == {"function": "sum", "field": "quantity"}
        assert mapping["filter_conditions"] == [
            {"field": "quantity", "operator": "gt", "value": 0}
        ]
        rule = next(
            r for r in graph["constraints"] if r["constraint_type"] == "business_rule"
        )
        assert (
            mapping["id"] in rule["applicable_mapping_ids"]
            and rule["verification_status"] == "proposed"
        )
        found = client.get(
            url + "/browse",
            params={"q": "Ordered units", "domain": domain, "semantic_type": "metric"},
        ).json()
        assert found["items"][0]["id"] == metric["id"]
        res = client.post(
            url + "/resolve", json={"ids": [metric["id"]], "depth": 1}
        ).json()["records"]
        assert all(res[k] for k in ("terms", "mappings", "constraints", "evidence"))
        ev = client.get(url + "/evidence/" + rule["evidence_ids"][0]).json()
        assert (
            ev["matches_captured_source"] and "quantity > 0" in ev["record"]["excerpt"]
        )


def test_history_immutability_and_exports(client, base):
    root, v, url = build(client, base, questions=["How is order volume calculated?"])
    assert v["config"]["effective_workload"]["origin"] == "user"
    assert (
        client.post(
            url + "/publish", json={"revision": v["revision"], "reviewed": False}
        ).status_code
        == 422
    )
    result = client.post(
        url + "/publish", json={"revision": v["revision"], "reviewed": True}
    )
    assert result.status_code == 200, result.text
    published = result.json()
    assert published["number"] == 0 and len(published["digest"]) == 64
    original = client.get(url + "/export").content
    source = client.get(url + "/browse").json()["items"][0]["id"]

    def edit(path, ver):
        return client.patch(
            path + "/review",
            json={
                "record_id": source,
                "revision": ver["revision"],
                "action": "edit",
                "patch": {"definition": "Reviewer interpretation"},
            },
        )

    assert edit(url, published).status_code == 409
    d = client.post(url + "/fork").json()
    draft = root + "/versions/" + d["id"]
    updated = edit(draft, d)
    assert updated.status_code == 200, updated.text
    assert edit(draft, d).status_code == 409
    assert (
        client.post(
            draft + "/publish",
            json={"reviewed": True, "revision": updated.json()["revision"]},
        ).status_code
        == 409
    )
    cv = client.post(
        draft + "/candidate", json={"revision": updated.json()["revision"]}
    ).json()
    pv = client.post(
        draft + "/publish", json={"revision": cv["revision"], "reviewed": True}
    ).json()
    assert pv["number"] == 1 and pv["parent_id"] == v["id"]
    diff = client.get(
        root + "/compare", params={"left": v["id"], "right": pv["id"]}
    ).json()
    assert [r["id"] for r in diff["terms"]["modified"]] == [source]
    assert (
        client.post(url + "/activate", json={"expected_active": pv["id"]}).status_code
        == 200
    )
    assert (
        client.get(root + "/versions/active/manifest").json()["version"]
        == "ontology_v0"
    )
    assert client.get(url + "/export").content == original
    pack = ZipFile(BytesIO(client.get(url + "/export?format=zip").content))
    assert len(pack.namelist()) == 9 and any(
        n.endswith("versions/ontology_v0/schema.json") for n in pack.namelist()
    )
    graphs = []
    for fmt, serializer in [
        ("ttl", "turtle"),
        ("rdf", "xml"),
        ("owl", "xml"),
        ("jsonld", "json-ld"),
    ]:
        r = client.get(url + "/export", params={"format": fmt})
        assert r.status_code == 200
        graphs.append(Graph().parse(data=r.content, format=serializer))
    assert all(len(g) == len(graphs[0]) for g in graphs)
    assert client.get(url + "/shacl").json()["conforms"]
    client.delete(base + "/sources/" + v["config"]["source_ids"][1])
    assert client.get(url + "/validate").json()["valid"]


def test_semantic_isolation(client, base):
    root, v, url = build(client, base)
    sid = v["config"]["source_ids"][0]
    other = (
        base.rsplit("/", 1)[0]
        + "/"
        + client.post("/api/workspaces", json={"name": "Other"}).json()["id"]
    )
    assert (
        client.post(
            other + "/ontologies", json={"name": "bad", "source_ids": [sid]}
        ).status_code
        == 422
    )
    for account in ["same", "different"]:
        foreign = other if account == "same" else signup(client, "different")
        path = url.replace(base, foreign)
        assert client.get(path + "/export").status_code == 404
        assert client.post(path + "/resolve", json={"ids": ["any"]}).status_code == 404
        assert client.get(foreign + "/ontologies").json() == []


def test_schema_and_integrity(client, base):
    _, v, url = build(client, base)
    with Session() as db:
        item = db.get(Edition, v["id"])
        original = item.graph
        inputs = item.inputs
        wid = item.workspace_id

        def invalid(mutator):
            g = deepcopy(original)
            mutator(g)
            assert not validate_semantics(g, inputs, wid)["valid"]

        invalid(lambda g: g["terms"].append(g["terms"][0]))
        invalid(lambda g: g["terms"][0].update(workspace_id="other"))
        invalid(lambda g: g["evidence"][0].update(excerpt="fabricated passage"))
        invalid(lambda g: g["terms"][0].update(evidence_ids=[]))
        invalid(lambda g: g["relations"][0].update(target_term_id="missing"))
        invalid(
            lambda g: next(
                m for m in g["mappings"] if m["mapping_type"] == "column"
            ).update(column_names=["absent"])
        )
        invalid(
            lambda g: g["constraints"][0].update(
                structured_rule={"operation": "run_code"}
            )
        )
    schema = client.get(base + "/ontologies/schema").json()
    assert set(schema["records"]) == set(FAMILIES)
    for kind, model in FAMILIES.items():
        with pytest.raises(ValidationError):
            model.model_validate({"verification_status": "unknown"})
    m = next(m for m in original["mappings"] if m["mapping_type"] == "cross_source")
    for action, expected in [("reject", "rejected"), ("approve", "approved")]:
        resp = client.patch(
            url + "/review",
            json={
                "revision": v["revision"],
                "record_id": m["id"],
                "action": action,
                "patch": {},
            },
        )
        assert resp.status_code == 200
        v = resp.json()
        item = client.post(
            url + "/resolve",
            json={"ids": [m["id"]], "depth": 0, "include_rejected": True},
        ).json()["records"]["mappings"][0]
        assert item["review_status"] == expected
    bad = client.patch(
        url + "/review",
        json={
            "revision": v["revision"],
            "record_id": m["id"],
            "action": "edit",
            "patch": {"target_term_id": "missing"},
        },
    )
    assert bad.status_code == 422


def test_conflicting_claims_remain_distinct(client, base):
    ids = []
    for i, text in enumerate(
        [
            "Index score means the sum of points.",
            "Index score means the average of points.",
        ]
    ):
        ids.append(
            client.post(
                base + "/documents", files={"files": (f"policy{i}.txt", text.encode())}
            ).json()[0]["source_id"]
        )
    r = client.post(
        base + "/ontologies", json={"name": "Review", "source_ids": ids}
    ).json()
    route = (
        base + "/ontologies/" + r["project"]["id"] + "/versions/" + r["version"]["id"]
    )
    terms = client.get(route + "/browse?q=Index%20score").json()
    assert terms["total"] == 2
    report = client.get(route + "/validate").json()
    assert any("Conflicting" in w["message"] for w in report["warnings"])
    assert client.get(route + "/browse?family=mappings&limit=1&offset=1").json()[
        "items"
    ]


def test_provider_configuration_failure_does_not_publish(client, base, monkeypatch):
    ids = ingest(client, base, "ecommerce")
    monkeypatch.delenv("ONTO_OPENAI_MODEL", raising=False)
    for consent in [False, True]:
        r = client.post(
            base + "/ontologies",
            json={
                "name": "Provider build",
                "source_ids": ids,
                "provider": "openai",
                "share_passages": consent,
            },
        )
        assert r.status_code == 422
    assert client.get(base + "/ontologies").json() == []


def test_source_evidence_drift_and_stale_parent(client, base):
    root, v, url = build(client, base)
    graph = client.get(url + "/export").json()["records"]
    eid = next(e["id"] for e in graph["evidence"] if e["source_type"] == "document")
    assert client.get(url + "/evidence/" + eid).json()["current_source"] == "matches"
    original = client.post(
        url + "/publish", json={"revision": v["revision"], "reviewed": True}
    ).json()
    drafts = [client.post(url + "/fork").json() for _ in range(2)]
    for i, draft in enumerate(drafts):
        path = root + "/versions/" + draft["id"]
        cand = client.post(
            path + "/candidate", json={"revision": draft["revision"]}
        ).json()
        r = client.post(
            path + "/publish", json={"revision": cand["revision"], "reviewed": True}
        )
        assert r.status_code == (200 if i == 0 else 409)
    client.delete(base + "/sources/" + v["config"]["source_ids"][1])
    proof = client.get(url + "/evidence/" + eid).json()
    assert (
        proof["matches_captured_source"]
        and proof["current_source"] == "source unavailable"
    )
    with Session() as db:
        stored = db.get(Edition, original["id"])
        stored.graph = {}
        with pytest.raises(ValueError, match="immutable"):
            db.commit()


def test_structured_document_claims(client, base):
    raw = b"term,definition\nParcel mass,Mass measured for the parcel\n"
    sid = client.post(
        base + "/documents", files={"files": ("glossary.csv", raw)}
    ).json()[0]["source_id"]
    r = client.post(
        base + "/ontologies", json={"name": "Glossary", "source_ids": [sid]}
    ).json()
    url = base + "/ontologies/" + r["project"]["id"] + "/versions/" + r["version"]["id"]
    graph = client.get(url + "/export").json()["records"]
    term = next(t for t in graph["terms"] if t["name"] == "Parcel mass")
    proof = client.get(url + "/evidence/" + term["evidence_ids"][0]).json()
    assert (
        proof["current_source"] == "matches"
        and proof["record"]["source_locator"]["references"][0]["row"] == 2
    )


def test_nosql_snapshot_contract():
    from backend.ontology.builder.explore import BuildSettings
    from backend.ontology.builder.pipeline import Construction

    source = {
        "source_id": "source",
        "workspace_id": "ws",
        "source_name": "Archive",
        "source_type": "database",
        "processed_at": "2026-11-25T00:00:00Z",
        "schema_info": {
            "items": {
                "fields": {"label": ["str"], "tags[].name": ["str"]},
                "possible_reference_fields": [],
            }
        },
        "metadata": {},
        "structured_records": [
            {
                "values": {"label": "Item", "tags": [{"name": "Demo"}]},
                "references": [{"collection": "items", "record_id": "X1"}],
            }
        ],
        "text_chunks": [],
    }
    result = Construction(
        "oid",
        "ws",
        {"source": source},
        BuildSettings(source_ids=["source"]),
        lambda *args: None,
    ).build()
    assert {m["mapping_type"] for m in result["mappings"]} == {"collection", "field"}
    nested = next(
        t for t in result["terms"] if t["properties"].get("field") == "tags[].name"
    )
    assert nested["properties"]["profile"]["null_or_missing"] == 0


def test_formal_schema_and_tool_scope(client, base):
    from jsonschema import Draft202012Validator
    from backend.ontology.tools.retrieval import SemanticTools
    from backend.ontology.storage.repository import Missing

    root, v, url = build(client, base)
    schema = client.get(base + "/ontologies/schema").json()
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    records = client.get(url + "/export").json()["records"]
    assert validator.is_valid(records)
    assert not validator.is_valid({"terms": []})
    owner = client.get("/api/users/me").json()["id"]
    with Session() as db:
        args = (base.split("/")[-1], root.split("/")[-1], v["id"])
        scoped = SemanticTools.for_user(db, owner, *args)
        assert scoped.get_semantic_manifest()["counts"]["terms"] == len(
            records["terms"]
        )
        with pytest.raises(Missing):
            SemanticTools.for_user(db, "foreign-owner", *args)


@pytest.mark.parametrize(
    "text,operation",
    [
        ("Cycle time is measured in hours", "unit"),
        ("A ticket must close within 5 days", "temporal"),
        ("A shipment must have at least 1 package", "cardinality"),
        ("Tier must be one of Gold or Silver", "allowed_values"),
    ],
)
def test_domain_independent_rule_forms(text, operation):
    from backend.ontology.builder.discovery import discover, rule_specification

    claim = discover(text)[0]
    assert (
        claim.kind == "rule"
        and rule_specification(claim.description)["operation"] == operation
    )
