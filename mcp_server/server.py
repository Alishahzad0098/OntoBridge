"""Official SDK server. HTTP and STDIO share one authorized dispatch boundary."""

import os
import time
from contextvars import ContextVar
from typing import Annotated, Literal, Any
from pydantic import Field
from sqlalchemy import select
from mcp.server.fastmcp import FastMCP
from backend.connectors.policy import InputError
from backend.database.session import Session
from backend.ontology.tools.retrieval import (
    SemanticTools,
    compare_ontology_versions as compare,
)
from backend.ontology.schema.registry import export_schema
from backend.ontology.storage.models import Edition
from backend.ontology.storage.repository import project
from backend.trajectories import store
from backend.agent.task_runner import run_task
from backend.agent.data_access import SourceQuery, retrieve
from backend.graph.exploration import explore
from backend.ontology.verification.evidence import passage
from mcp_server.access import authorize

credential = ContextVar("mcp_credential", default=None)
Family = Literal["terms", "mappings", "relations", "constraints", "evidence"]
Limit = Annotated[int, Field(ge=1, le=100)]
Id = Annotated[str, Field(min_length=1, max_length=150)]
Text = Annotated[str, Field(max_length=1000)]


def token():
    v = credential.get()
    return os.environ.get("ONTO_MCP_TOKEN", "") if v is None else v


def version_for(db, g, vid):
    p = project(db, g.workspace_id, g.ontology_id)
    if vid not in ("active", p.active) and not g.historical:
        raise InputError("Historical access requires a historical grant.")
    t = SemanticTools.for_user(db, g.user_id, g.workspace_id, p.id, vid)
    if t.v.status != "published":
        raise InputError("MCP reads require a published version.")
    return t


def call(name, fn, version="active", data=False, parameters=None):
    with Session() as db:
        from mcp.server.auth.middleware.auth_context import get_access_token
        from mcp_server.access import by_digest

        remote = get_access_token()
        if remote:
            g = by_digest(db, (remote.claims or {}).get("grant_id", ""), True)
            from types import SimpleNamespace

            g = SimpleNamespace(
                digest=g.digest,
                workspace_id=g.workspace_id,
                ontology_id=g.ontology_id,
                user_id=g.user_id,
                data=g.data and "ontobridge.data" in remote.scopes,
                historical=g.historical and "ontobridge.history" in remote.scopes,
            )
        else:
            g = authorize(db, token(), True)
        if data and not g.data:
            raise InputError("This grant does not allow source data access.")
        t = version_for(db, g, version)
        start = time.time()
        pref = store.preferences(db, g.workspace_id)
        store.expire(db, g.workspace_id, pref.retention_days)

        def log(outcome, result=None):
            result = result or {}
            records = result.get("records", {}) if name == "resolve_semantics" else {}
            brief = {
                "term_ids": result.get("term_ids", [])
                or [r["id"] for r in records.get("terms", [])],
                "mapping_ids": result.get("mapping_ids", [])
                or [r["id"] for r in records.get("mappings", [])],
                "constraint_ids": result.get("constraint_ids", [])
                or [r["id"] for r in records.get("constraints", [])],
            }
            evidence = result.get("evidence")
            brief["evidence_ids"] = [r["id"] for r in records.get("evidence", [])] or (
                [evidence["record"]["id"]]
                if isinstance(evidence, dict) and evidence.get("record")
                else [r["id"] for r in evidence]
                if isinstance(evidence, list)
                else []
            )
            if "items" in result:
                brief["returned_ids"] = [
                    r["id"]
                    for r in result["items"]
                    if isinstance(r, dict) and "id" in r
                ][:100]
            if "rows" in result:
                brief["source_queries"] = [
                    {
                        "source_id": result.get("source_id"),
                        "statement": result.get("query"),
                        "rows_returned": len(result["rows"]),
                    }
                ]
            if not pref.logging:
                return None
            task = store.Task(
                workspace_id=g.workspace_id,
                ontology_id=g.ontology_id,
                version_id=t.v.id,
                started=start,
                duration=time.time() - start,
                status="observed",
                trace={
                    "channel": "mcp",
                    "grant": g.digest[:20],
                    "tools": [
                        {
                            "tool": name,
                            "outcome": outcome,
                            "parameters": parameters or {},
                        }
                    ],
                    **brief,
                    "summary": name + " · " + outcome,
                    "errors": [],
                    "question": None,
                },
            )
            db.add(task)
            db.commit()
            return task.id

        try:
            r = fn(t, g)
        except Exception:
            db.rollback()
            log("failed")
            raise
        tid = log("returned", r)
        return {**r, "interaction_id": tid}


def build_server(path="/mcp", **options):
    mcp = FastMCP(
        "OntoBridge",
        host="127.0.0.1",
        port=8765,
        streamable_http_path=path,
        stateless_http=True,
        json_response=True,
        **options,
        instructions="Start with get_semantic_manifest, browse_semantics, then resolve_semantics. Check evidence before requesting authorized live data. Report final outcomes explicitly.",
    )

    @mcp.tool()
    def get_semantic_manifest(version: str = "active") -> dict[str, Any]:
        """Discover the current ontology, schema, domains and capabilities."""
        return call(
            "get_semantic_manifest",
            lambda t, g: {
                **t.get_semantic_manifest(),
                "ontology_id": g.ontology_id,
                "source_reads": g.data,
                "retrieval_methods": [
                    "ranked browse",
                    "bounded resolution",
                    "verified evidence",
                    "graph traversal",
                ],
            },
            version,
        )

    @mcp.tool()
    def browse_semantics(
        query: Text = "",
        record_type: Family = "terms",
        domain: Text = "",
        semantic_type: Text = "",
        offset: Annotated[int, Field(ge=0)] = 0,
        limit: Limit = 20,
        version: str = "active",
    ) -> dict[str, Any]:
        """Search ranked lightweight summaries by name, alias, type and domain."""
        return call(
            "browse_semantics",
            lambda t, g: t.browse_semantics(
                query, record_type, domain, semantic_type, offset, limit
            ),
            version,
            parameters={"family": record_type, "offset": offset, "limit": limit},
        )

    @mcp.tool()
    def resolve_semantics(
        ids: Annotated[list[Id], Field(min_length=1, max_length=20)],
        depth: Annotated[int, Field(ge=0, le=3)] = 1,
        limit: Limit = 60,
        record_types: Annotated[list[Family], Field(max_length=5)] | None = None,
        include_evidence: bool = True,
        version: str = "active",
    ) -> dict[str, Any]:
        """Resolve definitions, physical mappings, relations, constraints and provenance."""

        def read(t, g):
            r = t.resolve_semantics(ids, depth, limit)
            r["records"] = {
                k: v
                for k, v in r["records"].items()
                if (record_types is None or k in record_types)
                and (include_evidence or k != "evidence")
            }
            return r

        return call(
            "resolve_semantics",
            read,
            version,
            parameters={"ids": ids, "depth": depth, "limit": limit},
        )

    @mcp.tool()
    def validate_semantics(version: str = "active") -> dict[str, Any]:
        """Check the authorized version’s structure, references and evidence."""
        return call("validate_semantics", lambda t, g: t.validate_semantics(), version)

    @mcp.tool()
    def get_semantic_evidence(id: Id, version: str = "active") -> dict[str, Any]:
        """Inspect an assertion’s captured evidence and current source status."""
        return call(
            "get_semantic_evidence",
            lambda t, g: {"evidence": t.get_semantic_evidence(id)},
            version,
        )

    @mcp.tool()
    def compare_ontology_versions(left: Id, right: Id = "active") -> dict[str, Any]:
        """Compare two authorized published versions."""
        return call(
            "compare_ontology_versions",
            lambda t, g: compare(version_for(t.db, g, left).v, t.v),
            right,
        )

    @mcp.tool()
    def list_ontologies() -> dict[str, Any]:
        """List the ontology authorized by this grant."""
        return call(
            "list_ontologies",
            lambda t, g: {
                "items": [
                    {
                        "id": g.ontology_id,
                        "name": project(t.db, g.workspace_id, g.ontology_id).name,
                    }
                ]
            },
        )

    @mcp.tool()
    def list_domains() -> dict[str, Any]:
        """List available semantic domains."""
        return call(
            "list_domains",
            lambda t, g: {"domains": t.get_semantic_manifest()["domains"]},
        )

    @mcp.tool()
    def list_terms(
        query: Text = "", offset: Annotated[int, Field(ge=0)] = 0, limit: Limit = 20
    ) -> dict[str, Any]:
        """Find terms by name or alias."""
        return browse_semantics(query, offset=offset, limit=limit)

    def lookup(family, id, version):
        def get(t, g):
            entry = t.by.get(id)
            return {"record": entry[1] if entry and entry[0] == family else None}

        return call("get_" + family, get, version)

    @mcp.tool()
    def get_term(id: Id, version: str = "active") -> dict[str, Any]:
        """Retrieve one term by identifier."""
        return lookup("terms", id, version)

    @mcp.tool()
    def get_mapping(id: Id, version: str = "active") -> dict[str, Any]:
        """Retrieve one physical or cross-source mapping."""
        return lookup("mappings", id, version)

    @mcp.tool()
    def get_relations(id: Id, version: str = "active") -> dict[str, Any]:
        """Retrieve the relationships around a concept."""
        return resolve_semantics([id], record_types=["relations"], version=version)

    @mcp.tool()
    def get_constraints(id: Id, version: str = "active") -> dict[str, Any]:
        """Retrieve rules around a concept or mapping."""
        return resolve_semantics([id], record_types=["constraints"], version=version)

    @mcp.tool()
    def get_evidence(id: Id, version: str = "active") -> dict[str, Any]:
        """Retrieve verified provenance for an evidence identifier."""
        return get_semantic_evidence(id, version)

    @mcp.tool()
    def get_source_schema(
        source_id: Id, table: Id, version: str = "active"
    ) -> dict[str, Any]:
        """Look up a selected table or collection in the captured catalog."""
        return call(
            "get_source_schema",
            lambda t, g: {
                "schema": t.v.inputs.get(source_id, {})
                .get("schema_info", {})
                .get(table)
            },
            version,
        )

    @mcp.tool()
    def get_graph_neighbors(
        id: Id, limit: Limit = 30, version: str = "active"
    ) -> dict[str, Any]:
        """Expand a graph neighborhood."""
        return call(
            "get_graph_neighbors",
            lambda t, g: explore(t.db, t.v, focus=id, limit=limit),
            version,
        )

    @mcp.tool()
    def find_semantic_path(
        source: Id, target: Id, limit: Limit = 40, version: str = "active"
    ) -> dict[str, Any]:
        """Find a path between authorized semantic records."""
        return call(
            "find_semantic_path",
            lambda t, g: explore(t.db, t.v, focus=source, target=target, limit=limit),
            version,
        )

    @mcp.tool()
    def get_ontology_version(version: str = "active") -> dict[str, Any]:
        """Get the selected version’s publication metadata."""
        return call(
            "get_ontology_version",
            lambda t, g: {
                "id": t.v.id,
                "number": t.v.number,
                "digest": t.v.digest,
                "published_at": t.v.published_at,
            },
            version,
        )

    @mcp.tool()
    def list_ontology_versions() -> dict[str, Any]:
        """List permitted published editions."""

        def items(t, g):
            stmt = select(Edition.id, Edition.number).where(
                Edition.ontology_id == g.ontology_id, Edition.status == "published"
            )
            if not g.historical:
                stmt = stmt.where(Edition.id == t.active)
            return {
                "items": [
                    {"id": id, "number": n}
                    for id, n in t.db.execute(
                        stmt.order_by(Edition.number.desc()).limit(100)
                    )
                ]
            }

        return call("list_ontology_versions", items)

    @mcp.tool()
    def execute_readonly_query(
        spec: SourceQuery, version: str = "active"
    ) -> dict[str, Any]:
        """Execute a validated, bounded source specification with an explicit data grant."""
        return call(
            "execute_readonly_query",
            lambda t, g: retrieve(
                t.db,
                t.v,
                spec,
                time.monotonic()
                + min(20, store.preferences(t.db, g.workspace_id).timeout_seconds),
            ),
            version,
            True,
        )

    @mcp.tool()
    def retrieve_document_evidence(id: Id, version: str = "active") -> dict[str, Any]:
        """Read a bounded original passage at a verified document anchor."""

        def read(t, g):
            e = t.get_semantic_evidence(id)
            if (
                not e
                or not e["matches_captured_source"]
                or e["record"]["source_type"] != "document"
            ):
                raise InputError("Unknown document evidence.")
            r = e["record"]
            return {
                "passage": passage(t.v.inputs[r["source_id"]], r["source_locator"])[
                    :8000
                ],
                "locator": r["source_locator"],
                "current_source": e["current_source"],
            }

        return call("retrieve_document_evidence", read, version, True)

    @mcp.tool()
    def ask_ontology(
        question: Text, allow_proposed: bool = False, version: str = "active"
    ) -> dict[str, Any]:
        """Use the shared ontology-grounded planner against authorized live sources."""
        return call(
            "ask_ontology",
            lambda t, g: run_task(t, question, allow_proposed),
            version,
            True,
        )

    @mcp.tool()
    def report_task(
        interaction_ids: Annotated[list[Id], Field(min_length=1, max_length=32)],
        outcome: Literal["completed", "incomplete", "clarification"],
        question: Text = "",
        summary: Text = "",
        correction: Text = "",
        version: str = "active",
    ) -> dict[str, Any]:
        """Explicitly group observed calls and submit a client-reported outcome."""

        def report(t, g):
            p = store.preferences(t.db, g.workspace_id)
            if not p.logging:
                raise InputError("Trajectory logging is disabled.")
            rows = [store.task(t.db, g.workspace_id, i) for i in interaction_ids]
            if any(
                x.trace.get("grant") != g.digest[:20] or x.version_id != t.v.id
                for x in rows
            ):
                raise InputError("Interaction outside this grant or version.")
            trace = {
                "channel": "client_report",
                "question_key": store.question_key(g.workspace_id, question),
                "interaction_ids": interaction_ids,
                **{
                    k: list(dict.fromkeys(i for x in rows for i in x.trace.get(k, [])))
                    for k in (
                        "term_ids",
                        "mapping_ids",
                        "constraint_ids",
                        "evidence_ids",
                    )
                },
                "tools": [step for x in rows for step in x.trace["tools"]],
                "summary": store.redact(summary)
                if p.record_text
                else "Client-reported " + outcome,
                "question": store.redact(question) if p.record_text else None,
                "errors": [],
            }
            task = store.Task(
                workspace_id=g.workspace_id,
                ontology_id=g.ontology_id,
                version_id=t.v.id,
                started=time.time(),
                duration=sum(x.duration for x in rows),
                status=outcome,
                trace=trace,
            )
            t.db.add(task)
            t.db.flush()
            if correction:
                t.db.add(
                    store.Feedback(
                        workspace_id=g.workspace_id,
                        task_id=task.id,
                        rating="incorrect",
                        details={"correction": store.redact(correction)},
                    )
                )
            t.db.commit()
            return {"task_id": task.id, "basis": "client reported"}

        return call("report_task", report, version)

    @mcp.resource("ontobridge://ontology/manifest")
    def manifest() -> dict[str, Any]:
        return get_semantic_manifest()

    @mcp.resource("ontobridge://ontology/schema")
    def schema() -> dict[str, Any]:
        return call("schema", lambda t, g: t.v.schema_snapshot or export_schema())

    @mcp.resource("ontobridge://ontology/versions")
    def versions() -> dict[str, Any]:
        return list_ontology_versions()

    @mcp.resource("ontobridge://ontology/statistics")
    def statistics() -> dict[str, Any]:
        return call(
            "statistics", lambda t, g: {"counts": t.get_semantic_manifest()["counts"]}
        )

    @mcp.resource("ontobridge://ontology/evidence")
    def evidence() -> dict[str, Any]:
        return browse_semantics(record_type="evidence")

    @mcp.resource("ontobridge://ontology/records/{rid}")
    def record(rid: str) -> dict[str, Any]:
        return resolve_semantics([rid], depth=0)

    for name, focus in {
        "understand_database": "catalog, tables and relationships",
        "explore_terminology": "definitions and aliases",
        "resolve_metric": "joins, aggregation and filters",
        "investigate_relationship": "relationship premises",
        "answer_with_evidence": "policy and physical data",
        "compare_versions": "published version changes",
    }.items():

        def make_prompt(focus):
            def prompt(question: str) -> str:
                return f"Read the semantic manifest. Browse relevant terms and resolve their mappings, rules and cited evidence. Investigate {focus}. Use authorized live retrieval only when needed. Distinguish evidence from interpretation. User question: {question}"

            return prompt

        mcp.prompt(name=name)(make_prompt(focus))

    return mcp


class ProtectedHTTP:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        from starlette.responses import PlainTextResponse

        headers = dict(scope["headers"])
        auth = headers.get(b"authorization", b"").decode("latin1")
        value = auth[7:] if auth.startswith("Bearer ") else ""
        try:
            with Session() as db:
                authorize(db, value, True)
        except InputError:
            return await PlainTextResponse(
                "Unauthorized", 401, headers={"WWW-Authenticate": "Bearer"}
            )(scope, receive, send)
        ctx = credential.set(value)
        try:
            await self.app(scope, receive, send)
        finally:
            credential.reset(ctx)


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--http", action="store_true")
    args = parser.parse_args()
    from backend.database.models import Base
    from backend.database.session import engine

    Base.metadata.create_all(engine)
    mcp = build_server()
    if args.http:
        import uvicorn

        uvicorn.run(
            ProtectedHTTP(mcp.streamable_http_app()),
            host="127.0.0.1",
            port=8765,
            access_log=False,
            proxy_headers=False,
        )
    else:
        with Session() as db:
            authorize(db, token())
        mcp.run("stdio")


if __name__ == "__main__":
    main()
