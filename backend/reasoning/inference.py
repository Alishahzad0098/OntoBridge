"""Bounded proof-carrying traversal. Proposed assertions cannot serve as formal premises."""

from collections import defaultdict, deque


def accepted(r):
    return r["review_status"] != "rejected" and (
        r["verification_status"] in {"structural", "verified", "direct"}
        or r["review_status"] == "approved"
    )


def infer(graph, start, depth=3, limit=80):
    terms = {t["id"]: t for t in graph["terms"] if t["review_status"] != "rejected"}
    if start not in terms:
        return []
    outgoing = defaultdict(list)
    for r in graph["relations"]:
        if not accepted(r):
            continue
        a, b, k = r["source_term_id"], r["target_term_id"], r["relation_type"]
        if a not in terms or b not in terms:
            continue
        k = {"is_a_type_of": "is_a", "is_part_of": "part_of"}.get(k, k)
        if (
            k == "equivalent_to"
            and r["verification_status"] != "verified"
            and r["review_status"] != "approved"
        ):
            continue
        transitive = (
            k in {"is_a", "equivalent_to"} or r["metadata"].get("transitive") is True
        )
        outgoing[a].append((b, k, r, transitive, False))
        inverse = r["metadata"].get("inverse_type")
        if k == "equivalent_to" or r["direction"] == "symmetric":
            inverse = k
        if isinstance(inverse, str) and inverse:
            outgoing[b].append((a, inverse, r, transitive, True))
    results = []
    seen = set()
    queue = deque([(start, None, [], [], True)])
    while queue and len(results) < limit:
        node, prev, path, proof, carry = queue.popleft()
        if len(path) >= depth:
            continue
        for end, k, r, trans, reverse in outgoing[node]:
            if prev and (k != prev or not carry or not trans):
                continue
            if end == start or (end, k) in seen:
                continue
            seen.add((end, k))
            ids = path + [r["id"]]
            ev = list(dict.fromkeys(proof + r["evidence_ids"]))
            results.append(
                {
                    "subject": start,
                    "predicate": k,
                    "object": end,
                    "premises": ids,
                    "evidence_ids": ev,
                    "basis": "formal inference"
                    if path or reverse
                    else "semantic assertion",
                }
            )
            if len(results) >= limit:
                break
            queue.append((end, k, ids, ev, trans or k == "depends_on"))
    # Dependencies are traversable paths even when no transitive semantic axiom is declared.
    dependencies = deque([(start, [], [])])
    visited = {start}
    while dependencies and len(results) < limit:
        node, path, proof = dependencies.popleft()
        if len(path) >= depth:
            continue
        for end, k, r, _, _ in outgoing[node]:
            if k != "depends_on" or end in visited:
                continue
            visited.add(end)
            ids = path + [r["id"]]
            ev = list(dict.fromkeys(proof + r["evidence_ids"]))
            if path:
                results.append(
                    {
                        "subject": start,
                        "predicate": "dependency_path",
                        "object": end,
                        "premises": ids,
                        "evidence_ids": ev,
                        "basis": "traversal",
                    }
                )
            dependencies.append((end, ids, ev))
    inherited = []
    for link in results:
        if link["predicate"] not in {"is_a", "equivalent_to"}:
            continue
        for rule in graph["constraints"]:
            if accepted(rule) and link["object"] in rule["applicable_term_ids"]:
                inherited.append(
                    {
                        "subject": start,
                        "predicate": "constrained_by",
                        "object": rule["id"],
                        "premises": link["premises"] + [rule["id"]],
                        "evidence_ids": list(
                            dict.fromkeys(link["evidence_ids"] + rule["evidence_ids"])
                        ),
                        "basis": "formal inference",
                    }
                )
                if len(results) + len(inherited) >= limit:
                    return (results + inherited)[:limit]
    return (results + inherited)[:limit]
