# Processed source contract v1

The metadata database persists each successful result in a snapshot keyed by source ID and workspace ID. An authorized client can enumerate source IDs with `GET /api/workspaces/{wid}/processed`, then load each complete payload using `GET /api/workspaces/{wid}/sources/{sid}/processed`.

| Field | Semantics |
| --- | --- |
| format_version | Integer contract version, currently 1. |
| source_id, workspace_id | Persistent UUID strings. Use both for downstream access control. |
| source_type, source_name | Database or document, plus the human-readable label. |
| schema_info | Relational constraints and column definitions, NoSQL sample descriptions or document table headers/inferred sample fields. |
| structured_records | List of objects with `values` and `references`. Duplicate values share one entry while retaining each occurrence’s location. |
| extracted_text | Normalized document sections joined with blank lines. Tabular/SQL inputs can contain only structured records. |
| text_chunks | Bounded text spans with character offset `start` within the normalized source section and a references list. |
| source_references | Locations of represented records and text sections in the source. |
| metadata | Adapter or format, size, page count, OCR pages, import selection bounds or document properties where available. |
| processed_at | UTC ISO-8601 completion timestamp. Job start/end times are separately available as Unix seconds. |

An education database record in a snapshot might look like this:

```json
{
  "values": {"id":"S001","name":"Ari Reed","department_id":"DEP01"},
  "references": [{"table":"students","record_id":{"id":"S001"},"offset":0}]
}
```

A document chunk from the bundled brief contains the same IDs, with `{"page":1}` for PDF or a paragraph index for DOCX. Spreadsheet references use sheet and row. PDF and DOCX tables have distinct table labels. Firestore references include collection, ID and document path. JSON references use pointers. Source references describe original locations, while text offsets refer to normalized text.

Native booleans, integers, finite floats and nulls remain JSON values. Dates use ISO strings, exact decimals use strings, bytes use base64 objects and native document references use paths. Free text receives Unicode NFC normalization and whitespace cleaning. Textual IDs and literal source fields retain their spelling and leading zeros.

The API publishes one **current snapshot per source**. Each successful import replaces it with the selected tables and requested page. A failed retry preserves the last successful snapshot. Jobs form a separate attempt history. Phase 2 should read both job status and snapshot timestamp when deciding whether to regenerate an ontology. Deleting a source deletes its snapshot and original while preserving its workspace activity entries. Deleting a workspace removes all of its owned data.

