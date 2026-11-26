# Universal semantic ontology layer

## Data flow

1. The workspace owner selects imported database sources and extracted documents. Phase 2 resolves them through Phase 1’s workspace-scoped Snapshot table. The build captures selected catalogs, ranked document chunks, row samples, locators and source timestamps.
2. User-supplied questions guide passage selection. With no questions, the builder creates provisional questions from available schema or source labels. The version records their origin. Matching terms are prioritized during browsing.
3. A background task runs with a fresh database session. Each progress entry is committed as a stage starts or a passage batch finishes. An optional live check uses the existing read-only connector to compare field names and fetch at most one row per selected table. A schema change fails that build.
4. The deterministic engine derives table, field and collection concepts, mappings, key constraints and FK relations. Available column comments supply descriptions. Bounded profiles summarize frequency, distinct values and missing values. Rows supply evidence or instance anchors. A row does not automatically become an ontology term.
5. Document analysis reads normalized chunks and sampled structured rows. Explicit definitions, alias statements, policy phrases and glossary columns can produce terms and constraints. A source passage or tabular field still gets an inspectable mapping when no business meaning can be inferred. Optional provider batches add grounded proposals.
6. Fusion compares normalized labels, explicit aliases, multiword token overlap, schema mentions and observed identifiers. It creates reviewable cross-source mappings with evidence from both endpoints. Conflicting definitions retain distinct term IDs. Human approval records a decision on the proposal and preserves the contributing objects.
7. An inactive candidate passes through structural validation and human review. Source evidence can be compared against the frozen capture and the currently available Phase 1 snapshot. A reviewer can edit proposed fields, reject an assertion or approve it. Edits reset the affected assertion’s factual status to proposed.
8. Publication checks structural integrity and parent freshness. It stores the schema and content digest, assigns the next `ontology_vN` and updates the active pointer in one transaction.

## Storage and lifecycle

`semantic_projects` belongs to a workspace. It stores the active edition ID and next official number. `semantic_versions` stores source selection, effective workload, frozen inputs, progress, canonical typed graph, schema version, parent ID and publication metadata. Phase 1 databases acquire the new tables at startup through existing metadata initialization.

Build states are queued → building → candidate, or failed. A published version can be forked into a draft, edited and submitted as a candidate. A failed worker or application restart leaves the previous active version available. An ORM guard protects published rows. Optimistic revision checks protect concurrent review and publication. A stale candidate whose parent is no longer active must be rebuilt or based on an appropriate active parent. Rollback changes only the project pointer. Version numbering continues forward after rollback.

The SHA-256 digest covers the canonical graph and frozen schema, using sorted JSON keys, UTF-8 and compact separators. Exports also provide hashes of the individual record families. Historical evidence remains inspectable after an import refresh or source deletion. Deleting the owning workspace cascades to its ontologies and frozen inputs. Backups therefore contain copies of source excerpts and samples as well as metadata.

## Retrieval and API

The authenticated base path is `/api/workspaces/{wid}/ontologies`. Create a build with `POST` on that path. Supply a name and selected source IDs. Poll `/{oid}/versions` for progress. Use an explicit edition ID during review and `active` for normal retrieval.

| Internal service | REST route beneath `/{oid}/versions/{vid}` | Result |
| --- | --- | --- |
| get_semantic_manifest | GET /manifest | Edition, active pointer, counts, schema, domains and supported tools |
| browse_semantics | GET /browse | Ranked summaries, family/domain/type filters, offset and limit |
| resolve_semantics | POST /resolve | Requested objects plus bounded links, supporting evidence and related term endpoints |
| validate_semantics | GET /validate | Structural errors, review warnings and supported sample checks |
| get_semantic_evidence | GET /evidence/{id} | Evidence excerpt, references, captured-source check and current-source availability |
| compare_ontology_versions | GET `/{oid}/compare?left=…&right=…` at the ontology root | Added/removed IDs and changed record fields |

The resolve body accepts `ids`, `depth` from 0 to 3 and `limit` up to 200. Rejected records are hidden by default. A reviewer can include them. Graph neighborhoods use bidirectional typed references. Clients can request more detail by opening individual identifiers. The server currently reads the selected JSON edition in memory. Larger deployments would need indexed record storage.

The schema is available at `GET /api/workspaces/{wid}/ontologies/schema`. Other version actions are `PATCH /review`, `POST /fork`, `POST /candidate`, `POST /publish`, `POST /activate`, `GET /shacl` and `GET /export`. Swagger documents request and response routes. The MCP server opens `SemanticTools.for_user(db, user_id, workspace_id, ontology_id)` and calls the same retrieval methods.

## Provider configuration

Offline construction is the default. It needs no model, API key or network connection. For a model-backed build, configure the backend environment and explicitly allow sending source excerpts in the wizard. The server controls the destination.

| Provider | Environment | Behavior |
| --- | --- | --- |
| OpenAI-compatible | `ONTO_OPENAI_URL` ending in the compatible API base, `ONTO_OPENAI_MODEL`, optional `ONTO_OPENAI_KEY` | POST to /chat/completions with JSON object response mode |
| Ollama | `ONTO_OLLAMA_URL` (default http://127.0.0.1:11434), `ONTO_OLLAMA_MODEL` | POST to /api/chat with a structured response schema. Install and pull the selected model separately. |

Provider inputs contain up to four passages or catalog descriptors per batch and up to six bounded workload questions. Each passage is capped at 1,200 characters. Raw database rows, complete files and connection credentials are excluded from provider requests. Email addresses and common credential patterns are redacted. Other sensitive prose can remain, so choose offline mode for sources that cannot be shared. Loopback HTTP is supported. Remote endpoints require HTTPS.

The provider has no tools, source credentials, write privilege or execution API. Its output is parsed with strict Pydantic models. The backend checks the passage slot and verbatim quote against both the submitted and original text before minting evidence. IDs and verification results are outside the proposal schema. A model may still misinterpret a genuine quote. Such claims remain proposals. A failed response has one retry; the build records failure without substituting invented model output.

## RDF projection

JSON records are canonical. Turtle, RDF/XML, OWL-compatible RDF/XML and JSON-LD use the same identifiers and graph. SKOS represents term definitions and aliases. PROV links assertions to evidence and primary sources. Semantic relations are reified records so their direction, provenance and status remain inspectable. Structured rules remain data. SHACL checks selected projection invariants, including term definitions, evidence classes and mapping endpoints.

A filter, SQL-style join, aggregate, sample statistic or temporal business policy has application semantics. Exporting it as RDF preserves its specification. An OWL reasoner does not thereby execute it, prove the policy or infer a complete business ontology.


## Phase 4 consumers

External MCP clients enter through an ontology-scoped grant and the same SemanticTools authorization boundary. Evolution uses separate experiment editions, frozen source inputs and a fail-closed gate. Only an accepted, owner-approved experiment produces a published edition. The active pointer is resolved per semantic request.
