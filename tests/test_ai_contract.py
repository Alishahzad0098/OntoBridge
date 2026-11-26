import json
import httpx
import pytest
from backend.ai.providers import HTTPProvider
from backend.connectors.policy import InputError


@pytest.mark.parametrize("kind", ["openai", "ollama"])
def test_provider_contract(kind, monkeypatch):
    monkeypatch.setenv("ONTO_" + kind.upper() + "_URL", "https://provider.example/v1")
    monkeypatch.setenv("ONTO_" + kind.upper() + "_MODEL", "contract-model")

    def respond(req):
        data = json.loads(req.content)
        assert data["messages"][0]["role"] == "system" and "sample-secret" not in str(
            data
        )
        content = json.dumps(
            {
                "proposals": [
                    {
                        "slot": 0,
                        "kind": "concept",
                        "name": "Measure",
                        "description": "Observed quantity",
                        "quote": "Observed quantity",
                    }
                ]
            }
        )
        return httpx.Response(
            200,
            json={"message": {"content": content}}
            if kind == "ollama"
            else {"choices": [{"message": {"content": content}}]},
        )

    p = HTTPProvider(kind, True, httpx.MockTransport(respond))
    assert (
        p.propose(["Observed quantity. token=sample-secret"], ["What is Measure?"])[
            0
        ].name
        == "Measure"
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"slot": 5},
        {"quote": "invented"},
        {"evidence_ids": ["made-up"]},
        {"verification_status": "verified"},
    ],
)
def test_fabricated_or_invalid_provider_output_rejected(monkeypatch, bad):
    monkeypatch.setenv("ONTO_OPENAI_URL", "https://provider.example")
    monkeypatch.setenv("ONTO_OPENAI_MODEL", "mock")
    calls = []

    def respond(req):
        calls.append(req)
        proposal = {
            "kind": "concept",
            "slot": 0,
            "name": "A",
            "description": "A definition",
            "quote": "actual",
            **bad,
        }
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": json.dumps({"proposals": [proposal]})}}
                ]
            },
        )

    p = HTTPProvider("openai", True, httpx.MockTransport(respond))
    with pytest.raises(InputError):
        p.propose(["actual passage"], [])
    assert len(calls) == 2


def test_unavailable_provider_keeps_published_parent(client, base, monkeypatch):
    from test_ontology import build
    from unittest.mock import patch

    root, v, url = build(client, base)
    assert (
        client.post(
            url + "/publish", json={"reviewed": True, "revision": v["revision"]}
        ).status_code
        == 200
    )
    monkeypatch.setenv("ONTO_OLLAMA_MODEL", "fixture")
    config = {
        k: v["config"][k]
        for k in ("source_ids", "workload", "domain", "chunk_limit", "sample_limit")
    }
    with patch.object(
        HTTPProvider, "propose", side_effect=InputError("Provider unavailable.")
    ):
        result = client.post(
            root + "/build",
            json={**config, "provider": "ollama", "share_passages": True},
        )
    assert result.status_code == 202
    last = client.get(root + "/versions").json()[0]
    assert last["status"] == "failed" and last["error"] == "Provider unavailable."
    assert (
        client.get(root + "/versions/active/manifest").json()["version_id"] == v["id"]
    )


def test_provider_proposal_stays_proposed(client, base, monkeypatch):
    from backend.ai.providers import Proposal

    monkeypatch.setenv("ONTO_OLLAMA_MODEL", "mock")

    def propose(self, passages, questions):
        return [
            Proposal(
                slot=0,
                kind="concept",
                name="Throughput",
                description="A proposed output measure",
                quote=passages[0],
            )
        ]

    monkeypatch.setattr(HTTPProvider, "propose", propose)
    sid = client.post(
        base + "/documents",
        files={"files": ("memo.txt", b"Daily output is recorded by location.")},
    ).json()[0]["source_id"]
    result = client.post(
        base + "/ontologies",
        json={
            "name": "Proposals",
            "source_ids": [sid],
            "provider": "ollama",
            "share_passages": True,
        },
    ).json()
    path = (
        base
        + "/ontologies/"
        + result["project"]["id"]
        + "/versions/"
        + result["version"]["id"]
    )
    graph = client.get(path + "/export").json()["records"]
    claim = next(t for t in graph["terms"] if t["name"] == "Throughput")
    assert (
        claim["verification_status"] == "proposed"
        and claim["confidence"] == "AI estimate"
    )
    proof = client.get(path + "/evidence/" + claim["evidence_ids"][0]).json()
    assert (
        proof["matches_captured_source"]
        and proof["record"]["verification_status"] == "verified"
    )
