import asyncio
import os
import sqlite3
import shutil
import sys
import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client
from test_ontology import build
from conftest import signup
from backend import config
from backend.config import SQLITE_ROOT


def post(client, url, body):
    r = client.post(url, json=body)
    assert r.is_success, r.text
    return r.json()


def test_evolution_end_to_end(client, base, tmp_path, monkeypatch):
    # Experimental parent uses a disposable upstream dataset and an intentionally removed rule.
    shutil.copytree(SQLITE_ROOT / "ecommerce", tmp_path / "ecommerce")
    monkeypatch.setattr(config, "SQLITE_ROOT", tmp_path)
    monkeypatch.setenv("ONTO_SQLITE_ROOT", str(tmp_path))
    with sqlite3.connect(tmp_path / "ecommerce/ecommerce.sqlite") as db:
        db.execute("INSERT INTO orders VALUES ('R3','CU1','PR1',-2)")
        db.execute("INSERT INTO orders VALUES ('R4','CU2','PR2',-1)")
    root, v, url = build(client, base)
    graph = client.get(url + "/export").json()["records"]
    rule = next(
        c
        for c in graph["constraints"]
        if c["structured_rule"]["operation"] == "filter" and c["applicable_mapping_ids"]
    )
    mid = rule["applicable_mapping_ids"][0]
    draft = post(
        client,
        url + "/edit",
        {
            "revision": v["revision"],
            "action": "delete",
            "family": "constraints",
            "record_id": rule["id"],
        },
    )
    url = root + "/versions/" + draft["version_id"]
    draft = post(
        client,
        url + "/edit",
        {
            "revision": draft["revision"],
            "action": "update",
            "family": "mappings",
            "record_id": mid,
            "values": {"filter_conditions": []},
        },
    )
    candidate = post(client, url + "/candidate", {"revision": draft["revision"]})
    parent = post(
        client, url + "/publish", {"revision": candidate["revision"], "reviewed": True}
    )
    assert client.get(url + "/graph").json()["stats"]["nodes"] > 0
    result = post(
        client,
        url + "/ask",
        {"question": "What is order volume?", "allow_proposed": True},
    )
    assert result["results"][0]["rows"] == [{"value": 2}]
    tid = result["task_id"]
    post(
        client,
        base + "/tasks/" + tid + "/feedback",
        {
            "rating": "incorrect",
            "incorrect_constraint": "The reporting policy excludes negative quantities.",
        },
    )
    wizard = {
        "diagnosis_ids": [tid],
        "reserve": [
            {
                "question": "What is order volume where customer_id = CU1?",
                "expected": 2,
            },
            {
                "question": "What is order volume where customer_id = CU2?",
                "expected": 3,
            },
        ],
        "allow_proposed": True,
        "approved_expectations": True,
    }
    session = post(client, root + "/evolution", wizard)
    route = root + "/evolution/" + session["id"]

    def step(action):
        nonlocal session
        session = post(
            client, route, {"revision": session["revision"], "action": action}
        )

    step("generate")
    exp = root + "/versions/" + session["candidate"]
    assert (
        client.post(
            exp + "/publish", json={"reviewed": True, "revision": 1}
        ).status_code
        == 409
    )
    assert (
        client.get(root + "/versions/active/manifest").json()["version_id"]
        == parent["id"]
    )
    step("evaluate")
    gate = session["history"][-1]
    assert (
        gate["passed"]
        and gate["parent_accuracy"] == 0
        and gate["candidate_accuracy"] == 1
    ), gate
    step("approve")
    assert session["status"] == "accepted"
    play = post(client, root + "/mcp/play", {"name": "get_semantic_manifest"})
    assert (
        not play["isError"] and play["structuredContent"]["version"] == "ontology_v1"
    ), play
    resolved = post(
        client,
        root + "/mcp/play",
        {"name": "resolve_semantics", "arguments": {"ids": [rule["id"]]}},
    )
    assert (
        resolved["structuredContent"]["records"]["constraints"][0]["id"] == rule["id"]
    )
    assert client.get(url + "/manifest").json()["version"] == "ontology_v0"
    post(client, url + "/activate", {"expected_active": session["published"]})
    assert (
        post(client, root + "/mcp/play", {"name": "get_semantic_manifest"})[
            "structuredContent"
        ]["version"]
        == "ontology_v0"
    )


def test_real_stdio_and_authorization(client, base):
    root, v, url = build(client, base)
    post(client, url + "/publish", {"revision": v["revision"], "reviewed": True})
    token = post(client, root + "/mcp/grants", {})["token"]

    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            env={**os.environ, "ONTO_MCP_TOKEN": token},
        )
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            assert len((await session.list_tools()).tools) >= 23
            assert len((await session.list_prompts()).prompts) == 6
            assert (
                await session.read_resource("ontobridge://ontology/schema")
            ).contents
            result = await session.call_tool(
                "browse_semantics", {"query": "Order volume"}
            )
            info = result.structuredContent
            assert info is not None, result.content
            assert info["items"] and info["interaction_id"]
            resolved = await session.call_tool(
                "resolve_semantics", {"ids": [info["items"][0]["id"]]}
            )
            assert resolved.structuredContent["records"]["mappings"]
            assert (
                await session.call_tool(
                    "ask_ontology", {"question": "What is order volume?"}
                )
            ).isError
            rep = await session.call_tool(
                "report_task",
                {
                    "interaction_ids": [info["interaction_id"]],
                    "outcome": "completed",
                    "summary": "External client finished",
                },
            )
            assert rep.structuredContent["task_id"]

    asyncio.run(check())
    assert client.post("/mcp/", json={}).status_code == 401
    status = client.get(root + "/mcp").json()
    assert status["active"] and len(status["resources"]) >= 5
    assert (
        client.delete(root + "/mcp/grants/" + status["grants"][0]["id"]).status_code
        == 204
    )
    assert (
        client.post(
            "/mcp/", headers={"Authorization": "Bearer " + token}, json={}
        ).status_code
        == 401
    )
    other = signup(client, "outsider")
    assert client.get(root.replace(base, other) + "/evolution").status_code == 404


def test_rolling_boundary_cancel_and_reject(client, base):
    root, v, url = build(client, base)
    pub = post(client, url + "/publish", {"revision": v["revision"], "reviewed": True})
    settings = client.get(base + "/agent-settings").json()
    client.put(base + "/agent-settings", json={**settings, "record_text": True})
    ids = [
        post(client, url + "/ask", {"question": q, "allow_proposed": True})["task_id"]
        for q in (
            "Define order volume",
            "What is order volume?",
            "Calculate ordered units",
        )
    ]
    post(
        client,
        base + "/tasks/" + ids[0] + "/feedback",
        {
            "rating": "missing information",
            "missing_definition": "Additional terminology needs review.",
        },
    )
    wizard = {
        "diagnosis_ids": ids[:1],
        "mode": "rolling",
        "reserve": [{"task_id": x, "expected": 5} for x in ids[1:]],
        "allow_proposed": True,
        "approved_expectations": True,
        "rounds": 1,
    }
    assert (
        client.post(
            root + "/evolution", json={**wizard, "diagnosis_ids": ids}
        ).status_code
        == 422
    )
    s = post(client, root + "/evolution", wizard)
    route = root + "/evolution/" + s["id"]
    term = client.get(url + "/browse?q=Order%20volume").json()["items"][0]
    resolved = post(client, url + "/resolve", {"ids": [term["id"]], "depth": 0})
    evidence = resolved["records"]["terms"][0]["evidence_ids"]
    s = post(
        client,
        route,
        {
            "revision": s["revision"],
            "action": "generate",
            "patch": {
                "operation": "add_alias",
                "target_id": term["id"],
                "values": {"alias": "Review alias"},
                "evidence_ids": evidence,
                "hypothesis": "Additional alias may improve retrieval.",
            },
        },
    )
    s = post(client, route, {"revision": s["revision"], "action": "evaluate"})
    assert not s["history"][-1]["passed"]
    assert (
        client.post(
            route, json={"revision": s["revision"], "action": "approve"}
        ).status_code
        == 409
    )
    assert (
        post(client, route, {"revision": s["revision"], "action": "reject"})["status"]
        == "incomplete"
    )
    s = post(client, root + "/evolution", wizard)
    assert (
        post(
            client,
            root + "/evolution/" + s["id"],
            {"revision": s["revision"], "action": "cancel"},
        )["status"]
        == "cancelled"
    )
    assert (
        client.get(root + "/versions/active/manifest").json()["version_id"] == pub["id"]
    )


def test_remote_introspection_contract(client, base, monkeypatch):
    import httpx
    import time
    from mcp_server.remote import Verifier

    issuer = "https://issuer.example"
    resource = "https://mcp.example/mcp"
    monkeypatch.setenv("ONTO_OAUTH_ISSUER", issuer)
    root, v, url = build(client, base)
    g = post(client, root + "/mcp/grants", {"remote_subject": "reviewer"})
    reply = {
        "active": True,
        "iss": issuer,
        "aud": [resource],
        "scope": "ontobridge.read",
        "sub": "reviewer",
        "exp": time.time() + 600,
        "client_id": "test",
        "ontobridge_grant": g["grant_id"],
    }
    verifier = Verifier(
        issuer,
        resource,
        issuer + "/introspect",
        "client",
        "demo",
        httpx.MockTransport(lambda _: httpx.Response(200, json=reply)),
    )
    assert (
        asyncio.run(verifier.verify_token("opaque")).claims["grant_id"] == g["grant_id"]
    )
    for key, bad in [
        ("sub", "other"),
        ("aud", "another-resource"),
        ("iss", "other"),
        ("active", False),
        ("scope", ""),
        ("exp", 1),
    ]:
        old = reply[key]
        reply[key] = bad
        assert asyncio.run(verifier.verify_token("opaque")) is None
        reply[key] = old


def test_evaluation_resume_and_split_privacy(client, base, monkeypatch):
    from backend.evolution import engine

    root, v, url = build(client, base)
    post(client, url + "/publish", {"revision": v["revision"], "reviewed": True})
    tid = post(client, url + "/ask", {"question": "Define order volume"})["task_id"]
    body = {
        "diagnosis_ids": [tid],
        "reserve": [
            {"question": "What is order volume?", "expected": 5},
            {"question": "Calculate ordered units", "expected": 5},
        ],
        "allow_proposed": True,
        "approved_expectations": True,
    }
    assert (
        client.post(
            root + "/evolution",
            json={
                **body,
                "reserve": [
                    {"question": "DEFINE ORDER VOLUME!", "expected": 5},
                    body["reserve"][1],
                ],
            },
        ).status_code
        == 422
    )
    assert client.put(root + "/evolution-settings", json={"threshold": 7}).is_success
    assert client.get(root + "/evolution").json()["threshold"] == 7
    s = post(client, root + "/evolution", body)
    route = root + "/evolution/" + s["id"]
    target = client.get(url + "/browse?q=Order%20volume").json()["items"][0]["id"]
    term = post(client, url + "/resolve", {"ids": [target], "depth": 0})["records"][
        "terms"
    ][0]
    s = post(
        client,
        route,
        {
            "action": "generate",
            "revision": s["revision"],
            "patch": {
                "operation": "add_alias",
                "hypothesis": "Explore terminology.",
                "evidence_ids": term["evidence_ids"],
                "target_id": target,
                "values": {"alias": "Supplementary phrase"},
            },
        },
    )
    original = engine.score
    calls = []

    def interrupted(*args):
        calls.append(1)
        if len(calls) == 4:
            raise RuntimeError("simulated process interruption")
        return original(*args)

    monkeypatch.setattr(engine, "score", interrupted)
    with pytest.raises(RuntimeError, match="interruption"):
        client.post(route, json={"action": "evaluate", "revision": s["revision"]})
    restored = client.get(root + "/evolution").json()["sessions"][0]
    assert (
        restored["status"] == "evaluating"
        and len([h for h in restored["history"] if h["stage"] == "case evaluated"]) == 1
    )
    monkeypatch.setattr(engine, "score", original)
    done = post(client, route, {"action": "evaluate", "revision": restored["revision"]})
    assert len(done["history"][-1]["cases"]) == 2
    assert (
        client.post(
            route, json={"action": "approve", "revision": s["revision"]}
        ).status_code
        == 409
    )


def test_oauth_http_discovery_and_scopes(client, base, monkeypatch):
    import httpx
    import time
    from mcp.server.auth.settings import AuthSettings
    from mcp_server.remote import Verifier
    from mcp_server.server import build_server
    from mcp.client.streamable_http import streamable_http_client

    issuer = "https://auth.example"
    resource = "https://localhost:8765/mcp"
    monkeypatch.setenv("ONTO_OAUTH_ISSUER", issuer)
    root, v, url = build(client, base)
    post(client, url + "/publish", {"revision": v["revision"], "reviewed": True})
    grant = post(
        client, root + "/mcp/grants", {"remote_subject": "owner", "data": True}
    )
    payload = {
        "active": True,
        "iss": issuer,
        "scope": "ontobridge.read",
        "sub": "owner",
        "exp": time.time() + 120,
        "client_id": "registered",
        "aud": resource,
        "ontobridge_grant": grant["grant_id"],
    }
    verifier = Verifier(
        issuer,
        resource,
        issuer + "/introspect",
        "rp",
        "demo",
        httpx.MockTransport(lambda r: httpx.Response(200, json=payload)),
    )
    service = build_server(
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=issuer,
            resource_server_url=resource,
            required_scopes=["ontobridge.read"],
            validate_token_resource=True,
        ),
    )
    app = service.streamable_http_app()

    async def exercise():
        async with (
            service.session_manager.run(),
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as c,
        ):
            denied = await c.post(resource, json={})
            assert (
                denied.status_code == 401
                and "resource_metadata" in denied.headers["WWW-Authenticate"]
            )
            c.headers["Authorization"] = "Bearer fixture"
            async with (
                streamable_http_client(resource, http_client=c) as (r, w, _),
                ClientSession(r, w) as session,
            ):
                await session.initialize()
                manifest = await session.call_tool("get_semantic_manifest", {})
                assert manifest.structuredContent["source_reads"] is False
                assert (
                    await session.call_tool(
                        "ask_ontology", {"question": "Define order volume"}
                    )
                ).isError

    asyncio.run(exercise())


def test_auth_request_limit(client):
    for _ in range(40):
        assert client.post("/api/auth/login", json={}).status_code == 422
    limited = client.post("/api/auth/login", json={})
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
