from backend.graph import neo4j_adapter as neo
from backend.graph.projection import project
from backend.graph.local_adapter import LocalGraph


def explore(db, v, **options):
    mirror = db.get(neo.Mirror, v.id)
    status = mirror.status if mirror else "unsynced"
    why = mirror.error if mirror else None
    adapter = "NetworkX"
    data = None
    if neo.configured() and mirror and mirror.status == "synced":
        if mirror.revision == v.revision:
            try:
                data = neo.read(v)
                adapter = "Neo4j"
            except Exception:
                status = "unavailable"
                why = "Neo4j unavailable or stale. Showing the local projection."
        else:
            status = "stale"
    if data is None:
        data = project(v)
    graph = LocalGraph(data)
    return {
        **graph.explore(**options),
        "adapter": adapter,
        "sync_status": status,
        "neo4j_configured": neo.configured(),
        "notice": why,
        "sources": {sid: s["source_name"] for sid, s in v.inputs.items()},
    }
