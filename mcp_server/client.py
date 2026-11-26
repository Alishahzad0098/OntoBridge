"""Official SDK example. Uses a locally issued grant and performs real discovery."""

import argparse
import asyncio
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
import httpx
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client
import json


@asynccontextmanager
async def connect(stdio):
    token = os.environ["ONTO_MCP_TOKEN"]
    if stdio:
        root = Path(__file__).resolve().parents[1]
        env = {
            k: os.environ[k]
            for k in (
                "ONTO_MCP_TOKEN",
                "ONTO_STATE",
                "ONTO_DATABASE_URL",
                "ONTO_KEY",
                "ONTO_SQLITE_ROOT",
            )
            if k in os.environ
        }
        async with (
            stdio_client(
                StdioServerParameters(
                    command=sys.executable,
                    args=["-m", "mcp_server.server"],
                    cwd=str(root),
                    env=env,
                )
            ) as (r, w),
            ClientSession(r, w) as session,
        ):
            await session.initialize()
            yield session
    else:
        async with (
            httpx.AsyncClient(
                trust_env=False, headers={"Authorization": "Bearer " + token}
            ) as client,
            streamable_http_client(
                "http://127.0.0.1:8000/mcp/", http_client=client
            ) as (r, w, _),
            ClientSession(r, w) as session,
        ):
            await session.initialize()
            yield session


async def run(args):
    async with connect(args.stdio) as s:
        print(
            "Discovered tools:", ", ".join(t.name for t in (await s.list_tools()).tools)
        )

        async def invoke(name, **kwargs):
            r = await s.call_tool(name, kwargs)
            if r.isError:
                raise RuntimeError(str(r.content))
            return r.structuredContent

        manifest = await invoke("get_semantic_manifest")
        matches = await invoke("browse_semantics", query=args.term)
        print("Ontology:", manifest["ontology_id"], manifest["version"])
        if not matches["items"]:
            print("No matching concepts.")
            return
        result = await invoke("resolve_semantics", ids=[matches["items"][0]["id"]])
        print(json.dumps(result["records"]["terms"], indent=2))
        if result["records"]["evidence"]:
            proof = await invoke(
                "get_semantic_evidence", id=result["records"]["evidence"][0]["id"]
            )
            print("Evidence:", proof["evidence"]["record"]["excerpt"])
        if args.ask:
            print(
                json.dumps(
                    await invoke(
                        "ask_ontology",
                        question=args.ask,
                        allow_proposed=args.allow_proposed,
                    ),
                    indent=2,
                )
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--stdio", action="store_true")
    p.add_argument("--term", default="Order volume")
    p.add_argument("--ask")
    p.add_argument("--allow-proposed", action="store_true")
    asyncio.run(run(p.parse_args()))
