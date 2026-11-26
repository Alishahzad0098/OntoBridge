from collections import Counter
import networkx as nx
from backend.graph.projection import VIEWS


class LocalGraph:
    def __init__(self, data):
        self.graph = nx.MultiDiGraph()
        for n in data["nodes"]:
            self.graph.add_node(n["id"], data=n)
        for e in data["edges"]:
            self.graph.add_edge(e["source"], e["target"], key=e["id"], data=e)

    def view(
        self, mode="semantic", kinds=(), source="", verification="", confidence=""
    ):
        g = self.graph

        def eligible(i):
            n = g.nodes[i]["data"]
            return (
                n["kind"] in VIEWS[mode]
                and (not kinds or n["kind"] in kinds)
                and (not source or source in n["source_ids"])
                and (not verification or n["verification_status"] == verification)
                and (not confidence or n["confidence"] == confidence)
            )

        def show_edge(a, b, k):
            edge = g.edges[a, b, k]["data"]
            if mode == "concept":
                return edge["kind"] == "Relation"
            if mode == "evidence":
                return edge["label"] in {
                    "supported_by",
                    "constrained_by",
                    "derived_from",
                    "belongs_to",
                }
            return True

        filtered = nx.subgraph_view(g, filter_node=eligible, filter_edge=show_edge)
        if mode in {"mapping", "evidence"}:
            active = [n for n in filtered if filtered.degree(n)]
            return filtered.subgraph(active)
        return filtered

    def explore(
        self,
        mode="semantic",
        kinds=(),
        source="",
        verification="",
        confidence="",
        q="",
        focus="",
        target="",
        offset=0,
        limit=70,
    ):
        g = self.view(mode, kinds, source, verification, confidence)
        undirected = g.to_undirected(as_view=True)
        ids = sorted(g, key=lambda n: (-g.degree(n), g.nodes[n]["data"]["label"], n))
        if q:
            ids = [
                n
                for n in ids
                if q.casefold() in g.nodes[n]["data"]["label"].casefold() or q == n
            ]
        if focus and target:
            try:
                ids = nx.shortest_path(undirected, focus, target)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                ids = []
        elif focus:
            ids = [focus, *sorted(undirected.neighbors(focus))] if focus in g else []
        selected = ids[offset : offset + limit]
        # Include edges connecting this page to previously loaded pages.
        previous = set(ids[:offset])
        visible = previous | set(selected)
        edges = [
            data["data"]
            for a, b, data in g.edges(data=True)
            if a in visible and b in visible and not (a in previous and b in previous)
        ]
        return {
            "nodes": [g.nodes[n]["data"] for n in selected],
            "edges": edges,
            "total": len(ids),
            "next": offset + limit if offset + limit < len(ids) else None,
            "stats": {
                "nodes": len(g),
                "edges": g.number_of_edges(),
                "by_type": dict(Counter(g.nodes[n]["data"]["kind"] for n in g)),
            },
        }
