from pydantic import ValidationError
from backend.ontology.content.models import FAMILIES
from backend.ontology.schema.registry import REFERENCES
from backend.ontology.verification.evidence import verify


def fields(schema):
    return set(schema.get("fields", {})) | {
        c["name"] if isinstance(c, dict) else c for c in schema.get("columns", [])
    }


def mapping_errors(m, s):
    kind = m.mapping_type
    if m.source_type != s["source_type"]:
        yield "Source type mismatch"
    if kind == "cross_source":
        if not m.target_term_id or m.target_term_id == m.term_id:
            yield "Cross-source proposal needs distinct endpoints"
        return
    if kind == "document":
        if s["source_type"] != "document":
            yield "Document mapping requires a document"
        return
    schema = s["schema_info"]
    table = m.table_name or m.collection_name
    if table not in schema:
        yield "Unknown table or collection"
        return
    names = fields(schema[table])
    if s["source_type"] != "database":
        yield "Physical mapping requires a database source"
    if kind in {"field", "collection"} and (
        not m.collection_name or "fields" not in schema[table]
    ):
        yield "Invalid collection mapping"
    if kind in {"table", "column"} and (
        not m.table_name or "columns" not in schema[table]
    ):
        yield "Invalid table mapping"
    used = set(m.column_names + m.field_paths + [f.field for f in m.filter_conditions])
    if m.aggregation and m.aggregation.field:
        used.add(m.aggregation.field)
    if kind in {"column", "field"} and not (m.column_names or m.field_paths):
        yield "Field mapping requires a field"
    if kind == "derived_metric" and not m.aggregation:
        yield "Derived metric requires an aggregate"
    if m.aggregation and m.aggregation.function != "count" and not m.aggregation.field:
        yield "Aggregate requires a field"
    if used - names:
        yield "Unknown columns or fields"
    for j in m.join_specification:
        if (
            len(j.left_columns) != len(j.right_columns)
            or j.left_table not in schema
            or j.right_table not in schema
            or set(j.left_columns) - fields(schema.get(j.left_table, {}))
            or set(j.right_columns) - fields(schema.get(j.right_table, {}))
        ):
            yield "Invalid join endpoints"


def validate_semantics(graph, inputs, wid):
    errors, warnings = [], []
    by = {k: {} for k in FAMILIES}
    seen = set()

    def issue(dest, rid, message):
        dest.append({"id": rid, "message": message})

    if set(graph) != set(FAMILIES):
        issue(errors, "graph", "Missing or unknown record family")
    for family, model in FAMILIES.items():
        for raw in graph.get(family, []):
            try:
                r = model.model_validate(raw)
            except ValidationError as e:
                issue(
                    errors,
                    raw.get("id", "unknown"),
                    "Invalid " + family + " fields: " + str(e.errors()[0]["loc"]),
                )
                continue
            if r.id in seen or r.workspace_id != wid:
                issue(errors, r.id, "Duplicate identifier or foreign workspace")
            seen.add(r.id)
            by[family][r.id] = r
    for family, rows in by.items():
        for r in rows.values():
            if family == "evidence":
                s = inputs.get(r.source_id, {})
                if r.snapshot_time != s.get("processed_at") or not verify(
                    r.model_dump(), s
                ):
                    issue(errors, r.id, "Evidence does not match captured source")
                continue
            if not r.evidence_ids:
                issue(errors, r.id, "Missing supporting evidence")
            for field, target in REFERENCES[family].items():
                ids = getattr(r, field)
                for rid in ids if isinstance(ids, list) else [ids] if ids else []:
                    if rid not in by[target]:
                        issue(errors, r.id, "Invalid " + field + " reference")
            if family == "mappings":
                source = inputs.get(r.source_id)
                if not source or source["workspace_id"] != wid:
                    issue(errors, r.id, "Invalid mapping source")
                else:
                    for msg in mapping_errors(r, source):
                        issue(errors, r.id, msg)
                    ev = [by["evidence"].get(i) for i in r.evidence_ids]
                    if not any(e and e.source_id == r.source_id for e in ev):
                        issue(errors, r.id, "Mapping lacks evidence for its source")
                    if r.mapping_type == "document":
                        pages = [
                            ref.get("page")
                            for ref in r.source_locator.get("references", [])
                            if isinstance(ref, dict)
                        ]
                        if (
                            r.document_id != r.source_id
                            or (
                                r.page_number is not None and r.page_number not in pages
                            )
                            or r.chunk_id != r.source_locator.get("chunk_id")
                        ):
                            issue(
                                errors,
                                r.id,
                                "Invalid document, page or chunk identifier",
                            )
                    if r.mapping_type == "document" and not any(
                        e and e.source_locator == r.source_locator for e in ev
                    ):
                        issue(
                            errors,
                            r.id,
                            "Document mapping locator lacks matching evidence",
                        )
                    if r.mapping_type == "cross_source":
                        a, b = (
                            by["terms"].get(r.term_id),
                            by["terms"].get(r.target_term_id),
                        )
                        if (
                            a
                            and b
                            and (
                                a.metadata.get("source_id")
                                == b.metadata.get("source_id")
                                or b.metadata.get("source_id") != r.source_id
                            )
                        ):
                            issue(
                                errors,
                                r.id,
                                "Alignment endpoints must belong to the declared sources",
                            )
                    if (
                        r.mapping_type == "cross_source"
                        and len({e.source_id for e in ev if e}) < 2
                    ):
                        issue(
                            errors, r.id, "Alignment requires evidence from two sources"
                        )
            if family == "constraints":
                rule = r.structured_rule
                if rule.operation == "filter" and not rule.conditions:
                    issue(errors, r.id, "Filter rule requires conditions")
                if rule.operation == "cardinality" and (
                    rule.min_count is None
                    and rule.max_count is None
                    or rule.min_count is not None
                    and rule.max_count is not None
                    and rule.min_count > rule.max_count
                ):
                    issue(errors, r.id, "Invalid cardinality bounds")
                if (
                    rule.operation == "unit"
                    and not rule.unit
                    or rule.operation == "temporal"
                    and not rule.temporal_scope
                ):
                    issue(errors, r.id, "Missing rule unit or temporal scope")
                if rule.operation == "aggregate" and not rule.aggregate:
                    issue(errors, r.id, "Aggregation rule needs an aggregate")
                if rule.operation == "allowed_values" and not rule.allowed_values:
                    issue(errors, r.id, "Allowed-values rule needs values")
                if rule.conditions:
                    candidates = [
                        by["mappings"].get(i) for i in r.applicable_mapping_ids
                    ]
                    physical = [
                        m
                        for m in candidates
                        if m and (m.table_name or m.collection_name)
                    ]
                    valid_fields = set().union(
                        *(
                            fields(
                                inputs.get(m.source_id, {})
                                .get("schema_info", {})
                                .get(m.table_name or m.collection_name, {})
                            )
                            for m in physical
                        )
                    )
                    if any(c.field not in valid_fields for c in rule.conditions):
                        issue(
                            errors,
                            r.id,
                            "Rule references a field without a matching physical mapping",
                        )
                if (
                    r.constraint_type == "business_rule"
                    and r.verification_status == "verified"
                    and not r.reviewed_by
                ):
                    issue(
                        errors,
                        r.id,
                        "Business rule has no factual verification decision",
                    )
            if family == "relations" and r.source_term_id == r.target_term_id:
                issue(errors, r.id, "Self relation requires distinct endpoints")
            if r.review_status != "rejected":
                if r.metadata.get("conflict"):
                    issue(
                        warnings, r.id, "Conflicting definitions require interpretation"
                    )
                if r.review_status == "pending":
                    issue(warnings, r.id, "Awaiting human review")
                if r.verification_status in {"proposed", "inferred"}:
                    issue(warnings, r.id, "Meaning has not been factually verified")
    from backend.ontology.verification.rules import sample_checks

    checks = (
        sample_checks(by["constraints"], by["mappings"], by["terms"], inputs)
        if not errors
        else []
    )
    for row in checks:
        if row["measure"] == "violations" and row["count"]:
            issue(
                warnings,
                row["constraint_id"],
                f"{row['count']} violation(s) in the bounded source sample",
            )
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "sample_checks": checks,
    }
