from functools import lru_cache
from pydantic import create_model
from backend.ontology.content.models import FAMILIES, SCHEMA_VERSION, Typed

# Each declared reference is checked against a family in the same version and tenant.
REFERENCES = {
    "terms": {"evidence_ids": "evidence"},
    "mappings": {
        "term_id": "terms",
        "target_term_id": "terms",
        "evidence_ids": "evidence",
    },
    "relations": {
        "source_term_id": "terms",
        "target_term_id": "terms",
        "mapping_ids": "mappings",
        "evidence_ids": "evidence",
    },
    "constraints": {
        "applicable_term_ids": "terms",
        "applicable_mapping_ids": "mappings",
        "evidence_ids": "evidence",
    },
    "evidence": {},
}


@lru_cache(maxsize=1)
def export_schema():
    graph_model = create_model(
        "SemanticGraph",
        __base__=Typed,
        **{k: (list[model], ...) for k, model in FAMILIES.items()},
    )
    return {
        **graph_model.model_json_schema(),
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:ontobridge:schema:" + SCHEMA_VERSION,
        "schema_version": SCHEMA_VERSION,
        "dialect": "https://json-schema.org/draft/2020-12/schema",
        "records": {
            kind: model.model_json_schema() for kind, model in FAMILIES.items()
        },
        "references": REFERENCES,
        "extension_fields": [
            "domain",
            "semantic_type",
            "relation_type",
            "constraint_type",
            "properties",
            "metadata",
        ],
    }
