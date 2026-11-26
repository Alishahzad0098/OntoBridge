"""Only fixed labels and server-owned query templates enter Cypher."""

import json
import os
import re
from contextlib import contextmanager
from sqlalchemy import Column, ForeignKey, String, Integer
from backend.database.models import Base
from backend.connectors.policy import InputError
from backend.ontology.verification.evidence import canonical
from backend.graph.projection import KINDS

LABELS = set(KINDS.values()) | {"Source", "Location"}


class Mirror(Base):
    __tablename__ = "graph_mirrors"
    version_id = Column(
        ForeignKey("semantic_versions.id", ondelete="CASCADE"), primary_key=True
    )
    revision = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False)
    error = Column(String(300))


def configured():
    return bool(os.getenv("ONTO_NEO4J_URI"))


@contextmanager
def session():
    if not configured():
        raise InputError("Neo4j is not configured.")
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        os.environ["ONTO_NEO4J_URI"],
        auth=(
            os.getenv("ONTO_NEO4J_USER", "neo4j"),
            os.getenv("ONTO_NEO4J_PASSWORD", ""),
        ),
        connection_timeout=3,
        connection_acquisition_timeout=5,
        max_transaction_retry_time=2,
    )
    try:
        with driver.session(database=os.getenv("ONTO_NEO4J_DATABASE", "neo4j")) as s:
            yield s
    finally:
        driver.close()


def key(v):
    return "/".join([v.workspace_id, v.ontology_id, v.id])


def sync(db, v, data, remove=False):
    scope = key(v)
    row = db.get(Mirror, v.id) or Mirror(version_id=v.id)
    db.add(row)
    try:
        from neo4j import Query

        with session() as s:
            s.run(
                Query(
                    "CREATE CONSTRAINT ontobridge_key IF NOT EXISTS FOR (n:OntoBridge) REQUIRE n.uid IS UNIQUE",
                    timeout=8,
                )
            ).consume()
            with s.begin_transaction(timeout=30) as tx:
                # An edition marker serializes concurrent replacements for a single scope.
                marker = scope + "/@version"
                tx.run(
                    "MERGE (n:OntoBridge:Edition {uid:$uid}) SET n.lock=coalesce(n.lock,0)+1",
                    uid=marker,
                ).consume()
                tx.run(
                    "MATCH (n:OntoBridge:Semantic {scope:$scope}) DETACH DELETE n",
                    scope=scope,
                ).consume()
                if remove:
                    tx.run(
                        "MATCH (n:OntoBridge:Edition {uid:$uid}) DELETE n", uid=marker
                    ).consume()
                else:
                    for label in sorted(LABELS):
                        items = [
                            {
                                "uid": scope + "/" + n["id"],
                                "id": n["id"],
                                "name": n["label"],
                                "data": canonical(n),
                            }
                            for n in data["nodes"]
                            if n["kind"] == label
                        ]
                        if items:
                            tx.run(
                                "UNWIND $items AS r CREATE (n:OntoBridge:Semantic:"
                                + label
                                + " {uid:r.uid,scope:$scope,id:r.id,name:r.name,data:r.data})",
                                items=items,
                                scope=scope,
                            ).consume()
                    items = [
                        {
                            "a": scope + "/" + e["source"],
                            "b": scope + "/" + e["target"],
                            "label": e["label"],
                            "data": canonical(e),
                        }
                        for e in data["edges"]
                    ]
                    tx.run(
                        "UNWIND $items AS r MATCH (a:OntoBridge {uid:r.a}),(b:OntoBridge {uid:r.b}) CREATE (a)-[:SEMANTIC {scope:$scope,label:r.label,data:r.data}]->(b)",
                        scope=scope,
                        items=items,
                    ).consume()
                    tx.run(
                        "MATCH (n:OntoBridge:Edition {uid:$uid}) SET n.revision=$revision",
                        uid=marker,
                        revision=v.revision,
                    ).consume()
                tx.commit()
        row.status = "deleted" if remove else "synced"
        row.error = None
        row.revision = v.revision
    except Exception:
        row.status = "failed"
        row.error = "Neo4j synchronization failed. Check the service, credentials and projection permissions."
    db.commit()
    return {"status": row.status, "error": row.error}


def read(v):
    from neo4j import unit_of_work

    scope = key(v)
    with session() as s:

        @unit_of_work(timeout=8)
        def collect(tx):
            mark = tx.run(
                "MATCH (n:OntoBridge:Edition {uid:$uid}) RETURN n.revision AS rev",
                uid=scope + "/@version",
            ).single()
            if not mark or mark["rev"] != v.revision:
                raise InputError("Projection is stale.")
            return {
                "nodes": [
                    json.loads(r[0])
                    for r in tx.run(
                        "MATCH (n:OntoBridge:Semantic {scope:$scope}) RETURN n.data",
                        scope=scope,
                    )
                ],
                "edges": [
                    json.loads(r[0])
                    for r in tx.run(
                        "MATCH (:OntoBridge:Semantic {scope:$scope})-[r:SEMANTIC {scope:$scope}]->(:OntoBridge:Semantic {scope:$scope}) RETURN r.data",
                        scope=scope,
                    )
                ],
            }

        return s.execute_read(collect)


def read_cypher(v, query):
    # Accept a deliberately small Cypher grammar, then compile a tenant-bound statement.
    pattern = r"\s*MATCH\s*\(n:(Term|Mapping|Relation|Constraint|Evidence|Source|Location)\)\s*(?:-\[r:SEMANTIC\]->\(m\)\s*)?RETURN\s+(n\.name(?:\s*,\s*r\.label\s*,\s*m\.name)?)\s+LIMIT\s+(\d{1,3})\s*"
    matched = re.fullmatch(pattern, query, re.I)
    if not matched:
        raise InputError(
            "Use the supported node or one-hop query shown in the playground."
        )
    label = next(label for label in LABELS if label.lower() == matched[1].lower())
    limit = int(matched[3])
    if not 1 <= limit <= 100:
        raise InputError("Cypher LIMIT must be between 1 and 100.")
    hop = "->" in query
    if hop != ("," in matched[2]):
        raise InputError("Return fields must match the selected graph pattern.")
    scope = key(v)
    stmt = "MATCH (n:OntoBridge:Semantic:" + label + " {scope:$scope})"
    stmt += (
        "-[r:SEMANTIC {scope:$scope}]->(m:OntoBridge:Semantic {scope:$scope}) RETURN n.name AS name,r.label AS relation,m.name AS target"
        if hop
        else " RETURN n.name AS name"
    )
    from neo4j import unit_of_work

    with session() as s:

        @unit_of_work(timeout=5)
        def run(tx):
            marker = tx.run(
                "MATCH (n:OntoBridge:Edition {uid:$uid}) RETURN n.revision",
                uid=scope + "/@version",
            ).single()
            if not marker or marker[0] != v.revision:
                raise InputError("Synchronize this version before querying.")
            return tx.run(stmt + " LIMIT $limit", scope=scope, limit=limit).data()

        return s.execute_read(run)
