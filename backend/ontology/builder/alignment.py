"""Candidate generation. Similar names or shared identifiers never merge term identities."""

from collections import defaultdict
import re
from backend.ontology.builder.discovery import tokens


def related_labels(terms):
    index = defaultdict(list)
    for t in terms:
        for token in set().union(*(tokens(k) for k in [t.name, *t.aliases])):
            index[token].append(t)
    seen = set()
    for source in terms:
        src = tokens(source.name)
        if len(src) < 2:
            continue
        for word in src:
            for target in index[word]:
                key = tuple(sorted((source.id, target.id)))
                if (
                    key in seen
                    or source.metadata["source_id"] == target.metadata["source_id"]
                ):
                    continue
                seen.add(key)
                dst = tokens(target.name)
                if src == dst or source.semantic_type != target.semantic_type:
                    continue
                common = src & dst
                if len(common) >= 2 and len(common) / len(src | dst) >= 0.6:
                    yield (
                        source,
                        target,
                        "Overlapping multiword labels and matching semantic types",
                    )


def instance_anchors(builder):
    # Look for distinctive single-component source keys explicitly mentioned in document text.
    # This associates an occurrence with an existing table concept. No row becomes a term.
    keys = defaultdict(list)
    for sid, s in builder.inputs.items():
        if s["source_type"] != "database":
            continue
        for i, row in enumerate(s["structured_records"]):
            for ref in row["references"]:
                table = ref.get("table") or ref.get("collection")
                rid = ref.get("record_id")
                if isinstance(rid, dict) and len(rid) == 1:
                    rid = next(iter(rid.values()))
                if (
                    not isinstance(rid, str)
                    or len(rid) < 3
                    or not re.search(r"\d", rid)
                ):
                    continue
                if not (table and (sid, table, None) in builder.physical):
                    continue
                keys[rid.casefold()].append((sid, table, i, row))
    for _, term, passage, text in builder.mentions:
        for token in {s.casefold() for s in re.findall(r"[\w-]+", text)}:
            for sid, table, i, row in keys.get(token, []):
                source = builder.inputs[sid]
                ev = builder.evidence(
                    source,
                    {
                        "kind": "record",
                        "index": i,
                        "record_index": row["original_index"],
                        "references": row["references"],
                    },
                )
                physical = builder.physical[sid, table, None][0]
                builder.align(
                    term,
                    physical,
                    "Passage contains a sampled source record identifier",
                    [passage.id, ev.id],
                )
