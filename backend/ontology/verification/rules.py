"""Evaluate supported constrained operations over bounded captured samples only."""

import operator
from backend.ontology.verification.evidence import canonical

OPS = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}


def matches(row, p):
    value = row.get(p.field)
    if p.operator == "present":
        return value is not None
    if p.operator not in OPS:
        return None
    try:
        return OPS[p.operator](value, p.value)
    except (TypeError, ValueError):
        return None


def sample_checks(rules, mappings, terms, inputs):
    results = []
    for r in rules.values():
        if r.review_status == "rejected":
            continue
        rule = r.structured_rule
        if rule.operation not in {"unique", "required", "allowed_values", "filter"}:
            continue
        targets = set()
        for rid in r.applicable_mapping_ids:
            m = mappings.get(rid)
            if (
                m
                and m.review_status != "rejected"
                and (m.table_name or m.collection_name)
            ):
                targets.add((m.source_id, m.table_name or m.collection_name))
        if not targets:
            for m in mappings.values():
                if (
                    m.term_id in r.applicable_term_ids
                    and m.review_status != "rejected"
                    and m.mapping_type in {"table", "column", "collection", "field"}
                ):
                    targets.add((m.source_id, m.table_name or m.collection_name))
        for sid, table in sorted(targets):
            rows = [
                item["values"]
                for item in inputs.get(sid, {}).get("structured_records", [])
                for ref in item["references"]
                if ref.get("table", ref.get("collection")) == table
            ]
            fields = r.metadata.get("columns", []) or (
                [rule.field] if rule.field else []
            )
            count = unknown = 0
            seen = set()
            for row in rows:
                if rule.operation == "unique" and fields:
                    key = [row.get(f) for f in fields]
                    if None in key:
                        unknown += 1
                        continue
                    encoded = canonical(key)
                    count += int(encoded in seen)
                    seen.add(encoded)
                elif rule.operation == "required" and rule.field:
                    count += int(row.get(rule.field) is None)
                elif rule.operation == "allowed_values" and rule.field:
                    count += int(row.get(rule.field) not in rule.allowed_values)
                elif rule.operation == "filter":
                    flags = [matches(row, p) for p in rule.conditions]
                    if None in flags:
                        unknown += 1
                    else:
                        count += int(all(flags))
                else:
                    unknown += 1
            results.append(
                {
                    "constraint_id": r.id,
                    "source_id": sid,
                    "table": table,
                    "sample_rows": len(rows),
                    "measure": "matching_rows"
                    if rule.operation == "filter"
                    else "violations",
                    "count": count,
                    "undetermined": unknown,
                }
            )
    return results
