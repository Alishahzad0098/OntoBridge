"""Create an isolated demo account and exercise the running REST and MCP services."""

import asyncio
import json
import os
import secrets
import sqlite3
import time
from uuid import uuid4
from pathlib import Path
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[1]


async def discover(token, rule):
    async with (
        httpx.AsyncClient(
            trust_env=False, headers={"Authorization": "Bearer " + token}
        ) as h,
        streamable_http_client("http://127.0.0.1:8000/mcp/", http_client=h) as (
            r,
            w,
            _,
        ),
        ClientSession(r, w) as s,
    ):
        await s.initialize()
        tools = await s.list_tools()
        manifest = (await s.call_tool("get_semantic_manifest", {})).structuredContent
        resolved = (
            await s.call_tool("resolve_semantics", {"ids": [rule]})
        ).structuredContent
        assert (
            manifest["version"] == "ontology_v1"
            and resolved["records"]["constraints"][0]["id"] == rule
        )
        return {
            "discovered_tools": len(tools.tools),
            "external_client_version": manifest["version"],
            "restored_constraint": rule,
        }


def run():
    email = "demo-" + uuid4().hex[:12] + "@example.com"
    password = os.getenv("ONTO_DEMO_PASSWORD") or secrets.token_urlsafe(30)
    with httpx.Client(
        trust_env=False, base_url="http://127.0.0.1:8000/api", timeout=120
    ) as h:

        def post(path, body):
            r = h.post(path, json=body)
            r.raise_for_status()
            return r.json()

        def get(path):
            r = h.get(path)
            r.raise_for_status()
            return r.json()

        post(
            "/auth/register",
            {"name": "Evolution demonstration", "email": email, "password": password},
        )
        wid = get("/workspaces")[0]["id"]
        base = "/workspaces/" + wid
        source = post(
            base + "/connections",
            {
                "name": "Controlled ledger",
                "kind": "sqlite",
                "path": "evolution/ledger.sqlite",
            },
        )["id"]
        assert (
            post(
                base + "/connections/" + source + "/import",
                {"tables": ["orders", "customers", "products"]},
            )["status"]
            == "completed"
        )
        with (ROOT / "sample_data/ecommerce/order-policy.md").open("rb") as f:
            up = h.post(
                base + "/documents",
                files={"files": ("order-policy.md", f, "text/markdown")},
            )
            up.raise_for_status()
            doc = up.json()[0]["source_id"]
        build = post(
            base + "/ontologies",
            {"name": "Experimental order reporting", "source_ids": [source, doc]},
        )
        root = base + "/ontologies/" + build["project"]["id"]
        for _ in range(120):
            v = get(root + "/versions")[0]
            if v["status"] == "candidate":
                break
            if v["status"] == "failed":
                raise RuntimeError(v["error"])
            time.sleep(0.25)
        else:
            raise RuntimeError("Construction did not finish")
        url = root + "/versions/" + v["id"]
        graph = get(url + "/export")["records"]
        rule = next(
            r
            for r in graph["constraints"]
            if r["structured_rule"]["operation"] == "filter"
            and r["applicable_mapping_ids"]
        )
        d = post(
            url + "/edit",
            {
                "revision": v["revision"],
                "action": "delete",
                "family": "constraints",
                "record_id": rule["id"],
            },
        )
        url = root + "/versions/" + d["version_id"]
        d = post(
            url + "/edit",
            {
                "revision": d["revision"],
                "action": "update",
                "family": "mappings",
                "record_id": rule["applicable_mapping_ids"][0],
                "values": {"filter_conditions": []},
            },
        )
        v = post(url + "/candidate", {"revision": d["revision"]})
        post(url + "/publish", {"revision": v["revision"], "reviewed": True})
        assert get(url + "/graph?limit=5")["nodes"]
        failed = post(
            url + "/ask", {"question": "What is order volume?", "allow_proposed": True}
        )
        tid = failed["task_id"]
        post(
            base + "/tasks/" + tid + "/feedback",
            {
                "rating": "incorrect",
                "incorrect_constraint": "Check the positive quantity policy and its mapped ledger.",
            },
        )
        reserve = []
        with sqlite3.connect(
            (ROOT / "sample_data/evolution/ledger.sqlite").as_uri() + "?mode=ro",
            uri=True,
        ) as db:
            for customer, expected in db.execute(
                "SELECT customer_id,sum(quantity) FROM orders WHERE quantity>0 GROUP BY customer_id ORDER BY customer_id"
            ):
                reserve.append(
                    {
                        "question": "What is order volume where customer_id = "
                        + customer
                        + "?",
                        "expected": expected,
                    }
                )
        s = post(
            root + "/evolution",
            {
                "diagnosis_ids": [tid],
                "reserve": reserve,
                "allow_proposed": True,
                "approved_expectations": True,
            },
        )
        for action in ("generate", "evaluate", "approve"):
            s = post(
                root + "/evolution/" + s["id"],
                {"revision": s["revision"], "action": action},
            )
        gate = next(x for x in s["history"] if x["stage"] == "evaluation")
        grant = post(root + "/mcp/grants", {})["token"]
        try:
            mcp = asyncio.run(discover(grant, rule["id"]))
        finally:
            import hashlib

            h.delete(
                root + "/mcp/grants/" + hashlib.sha256(grant.encode()).hexdigest()
            ).raise_for_status()
        print(
            json.dumps(
                {
                    "account": email,
                    "initial_unfiltered_units": failed["results"][0]["rows"][0][
                        "value"
                    ],
                    "reserve": reserve,
                    "parent_score": gate["parent_accuracy"],
                    "candidate_score": gate["candidate_accuracy"],
                    "regressions": gate["regressions"],
                    **mcp,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    run()
