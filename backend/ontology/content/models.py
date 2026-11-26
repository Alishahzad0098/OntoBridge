"""Canonical semantic record contract. Only the builder mints identifiers and evidence."""

from datetime import datetime, timezone
from typing import Literal, Annotated
from uuid import NAMESPACE_URL, uuid5
from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Status = Literal["direct", "structural", "verified", "proposed", "inferred", "rejected"]
Review = Literal["pending", "approved", "rejected", "unreviewed"]
Scalar = str | int | float | bool | None


def now():
    return datetime.now(timezone.utc).isoformat()


def stable_id(ontology, family, *parts):
    import json

    return (
        family
        + "_"
        + uuid5(
            NAMESPACE_URL, json.dumps([ontology, family, *parts], ensure_ascii=False)
        ).hex
    )


class Typed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Filter(Typed):
    field: Text
    operator: Literal["eq", "ne", "gt", "ge", "lt", "le", "present", "unique"]
    value: Scalar = None


class Aggregate(Typed):
    function: Literal["count", "sum", "avg", "min", "max", "count_distinct"]
    field: str | None = None


class Join(Typed):
    left_table: Text
    left_columns: list[Text] = Field(min_length=1)
    right_table: Text
    right_columns: list[Text] = Field(min_length=1)


class Assertion(Typed):
    id: Text
    workspace_id: Text
    name: Text
    description: str = ""
    domain: str = ""
    verification_status: Status = "proposed"
    review_status: Review = "unreviewed"
    confidence: Literal[
        "direct observation",
        "structural inference",
        "lexical match",
        "AI estimate",
        "human assessment",
        "unspecified",
    ] = "unspecified"
    evidence_ids: list[Text] = Field(default_factory=list)
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
    created_at: Text = Field(default_factory=now)
    created_by: Text = "offline builder"
    reviewed_by: str | None = None
    reviewed_at: str | None = None


class Term(Assertion):
    canonical_name: Text
    aliases: list[Text] = Field(default_factory=list)
    definition: Text
    semantic_type: Text
    category: str = ""
    properties: dict[str, JsonValue] = Field(default_factory=dict)


class Mapping(Assertion):
    term_id: Text
    target_term_id: str | None = None
    source_id: Text
    source_type: Literal["database", "document"]
    database_name: str | None = None
    schema_name: str | None = None
    document_id: str | None = None
    page_number: int | None = None
    chunk_id: int | None = None
    mapping_type: Literal[
        "table",
        "column",
        "collection",
        "field",
        "document",
        "derived_metric",
        "cross_source",
    ]
    table_name: str | None = None
    collection_name: str | None = None
    column_names: list[Text] = Field(default_factory=list)
    field_paths: list[Text] = Field(default_factory=list)
    source_locator: dict[str, JsonValue] = Field(default_factory=dict)
    join_specification: list[Join] = Field(default_factory=list)
    aggregation: Aggregate | None = None
    filter_conditions: list[Filter] = Field(default_factory=list)


class Relation(Assertion):
    source_term_id: Text
    target_term_id: Text
    relation_type: Text
    direction: Literal["directed", "symmetric"] = "directed"
    cardinality: str | None = None
    mapping_ids: list[Text] = Field(default_factory=list)


class Rule(Typed):
    operation: Literal[
        "interpret",
        "filter",
        "aggregate",
        "unique",
        "required",
        "cardinality",
        "allowed_values",
        "temporal",
        "unit",
    ]
    field: str | None = None
    conditions: list[Filter] = Field(default_factory=list)
    aggregate: Aggregate | None = None
    allowed_values: list[Scalar] = Field(default_factory=list)
    unit: str | None = None
    temporal_scope: str | None = None
    min_count: int | None = Field(default=None, ge=0)
    max_count: int | None = Field(default=None, ge=0)


class Constraint(Assertion):
    constraint_type: Text
    applicable_term_ids: list[Text] = Field(min_length=1)
    applicable_mapping_ids: list[Text] = Field(default_factory=list)
    structured_rule: Rule
    severity: Literal["information", "warning", "error"] = "information"


class Evidence(Assertion):
    source_id: Text
    source_type: Literal["database", "document"]
    source_locator: dict[str, JsonValue]
    excerpt: Text
    content_hash: Text
    verification_method: Literal["schema lookup", "chunk lookup", "record lookup"]
    snapshot_time: Text


FAMILIES = {
    "terms": Term,
    "mappings": Mapping,
    "relations": Relation,
    "constraints": Constraint,
    "evidence": Evidence,
}
SCHEMA_VERSION = "1.0.0"
