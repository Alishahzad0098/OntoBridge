# Project status

**Phases 1–4 implemented · 25 November 2026**

## Phase 4 delivery

Official Python MCP SDK 1.30.0 serves STDIO and Streamable HTTP through scoped grants. Core and supplementary tools, resources, prompts, explicit outcome reporting, a web playground and an example client share the existing services. A separate remote OAuth resource integrates with an external authorization server. The evolution engine freezes its parent, diagnosis pool, independent cases, request budget and acceptance criteria. It persists experiment versions, paired measurements, cancellation, rejection, checkpointed resumption and atomic reviewed publication.

The live laptop demonstration built the controlled ledger and policy, published an intentionally incomplete parent, repaired its missing rule and evaluated two independent customer totals. Parent 0/2, candidate 2/2, zero regressions. An external SDK client discovered 23 tools over TCP and retrieved the restored constraint from ontology_v1. See [testing results](docs/TESTING.md) for suite counts and unverified deployments.

## Phase 3 delivery

Implemented version-scoped NetworkX and optional Neo4j projections, four Cytoscape explorer views, a draft editor for all five semantic families, field-level version comparison, bounded reasoning with inspectable premises, and an offline semantic data agent. The query playground exposes real live reads, evidence, semantic search and restricted SPARQL/Cypher. Trajectories and feedback are workspace-isolated and have separate retention controls from ontology knowledge.

| Verification | Observed result |
| --- | --- |
| Phase 2 baseline in this environment | 46 backend tests passed with five external fixtures skipped. Six frontend unit tests passed. |
| Full backend suite | 61 passed, four skipped with PostgreSQL and Neo4j enabled. Upstream RDFLib/pyparsing and FastAPI TestClient deprecation warnings remain. |
| Extracted release, base installation | 59 backend tests passed, six optional live fixtures skipped. The base environment passed pip check. A fresh npm ci and production build from the extracted source both succeeded. |
| Frontend | Six Vitest tests passed. TypeScript and Vite production build succeeded with the graph explorer in a separate lazy-loaded bundle. |
| Chrome-family end-to-end tests on Linux | Two Playwright workflows exercised ingestion, authentication, Studio review/publication/rollback, four graph modes, inspection, editing, asking a live question, feedback, SPARQL and unavailable Cypher. |
| Real integrations | SQLite source query, restricted PostgreSQL connector, Tesseract OCR and Neo4j Community 5.26.0 with official driver. Repeated sync preserved graph counts. Scoped Cypher read, mirror deletion and local fallback passed. |
| Policy-grounded answer | E-commerce test compared 10 unfiltered live units with 12 policy-compliant units after an upstream post-publication insert. The bundled unmodified sample returns 5. |

### Operational limits

Run a single FastAPI worker for local deployment. The explorer pages the displayed graph and materializes the selected edition in server memory. Ask Data uses a bounded deterministic grammar. SQL supports approved catalog fields, declared foreign-key joins and selected aggregates. NoSQL has a 100-document scan budget; its adapter contract was exercised with an in-process fixture. MySQL, SQL Server, MongoDB, Firestore and external LLM services were not live-tested in this phase. Cypher and SPARQL implement documented read-only subsets. Reasoning follows explicit relations with bounded depth. Windows and Docker startup instructions are included; verification used Linux.

## Phase 2 delivery

Ontology Studio builds and reviews a five-family semantic graph from workspace-authorized Phase 1 inputs. Frozen source locators ground terms, physical mappings, relationships and constraints. A versioned schema registry, structural validator, bounded sample checks and evidence service make the verification basis inspectable.

Offline discovery supports relational/NoSQL structure, key constraints, descriptive statistics, explicit document definitions and policies, tabular glossaries, aliases, catalog mentions and sampled record identifiers. Alignment creates editable proposals. OpenAI-compatible and Ollama adapters accept structured, quote-grounded proposals with per-build consent. The internal semantic services support manifest, ranked browse, bounded resolution, evidence retrieval, validation and comparison.

The metadata database owns atomic publication, immutable editions, parent lineage, stable numbering and active-version rollback. JSON, per-family JSON ZIP, Turtle, RDF/XML, OWL-compatible and JSON-LD exports share semantic IDs. Selected SHACL shapes validate the RDF projection.

### Phase 2 verification

| Check | Observed result |
| --- | --- |
| Existing suite before Phase 2 | 22 backend tests passed, five live fixtures skipped; four frontend tests passed. |
| Full backend suite with a live PostgreSQL fixture | 47 passed, four skipped (MySQL, SQL Server, MongoDB, Firestore). |
| Base dependency environment without external services | 46 passed, five skipped. Two dependency deprecation warnings were reported by Starlette TestClient and RDFLib. |
| Metadata compatibility | Started with existing Phase 1 SQLite state. Also upgraded an existing PostgreSQL 16.2 metadata database and published a semantic version from a separate read-only PostgreSQL source. |
| Frontend | Clean npm install, six Vitest tests passed, TypeScript check and Vite production build passed. |
| Browser | Linux headless Chromium 158 passed both the original console workflow and the Studio workflow including generation, alias search, linked evidence, validation, publication, export, review, comparison and rollback. |
| Semantic coverage | All five models, formal JSON Schema, invalid and foreign references, tampered evidence, all three sample domains, structured document definitions, NoSQL snapshot fixture, alignment/conflicts, grounded rules, sample predicates, immutable publication, stale-parent rejection and all export formats. |
| Provider coverage | Mock HTTP contracts for both providers, quote/slot verification, rejection of invented evidence IDs, retries, provider-failure isolation and a successful mocked proposal pipeline. No live cloud or Ollama inference was run. |

### Phase 2 boundaries

- Offline text extraction uses English phrasing and metadata patterns. It can miss implicit meanings, synonyms, cross-chunk definitions and complex policies. Similarity uses explicit aliases, lexical overlap and grounded source references. There is no trained embedding index. Instance matches anchor references to reusable concepts without creating an instance graph.
- Publication requires an explicit human review action and a structurally valid candidate. Proposed meanings may remain in a published version, visibly labeled. The application does not certify them as business facts.
- Live source checks are optional. Source catalogs without a live check describe an imported snapshot. Sample statistics and constraint checks cover bounded captured records. The Studio reports whether evidence still matches the current stored source.
- Version payloads and evidence captures reside in the metadata database. The server reads an edition into memory for retrieval. Builds use a single-process background task, support polling and report interrupted work as failed. There is no distributed task queue.
- RDF exports preserve traceability and declarative rule data. SHACL covers selected projection invariants. A general SQL executor, full OWL reasoning and automatic evolution are outside this phase.
- Windows startup commands and Docker definitions are supplied. This verification ran on Linux. Live tests for other vendors require operator-provided services and credentials.

## Phase 1 functionality

| Area | Delivered |
| --- | --- |
| Accounts and tenancy | Registration, Argon2id password hashes, revocable 24-hour HttpOnly cookie sessions, profile, workspace creation/selection/rename/delete, owner-scoped source and job access. |
| Database ingestion | Six adapters, endpoint policy, encrypted connection configuration, connection tests, schema and row previews, selected-table imports, page size and offset, persistent snapshots. |
| Documents | Multi-file picker and drag/drop, validation, original storage/download, deduplication, twelve extensions, structured tables, OCR, safe previews, failed-job retry and deletion. PDF previews rasterize a page before display. |
| Preprocessing | Version 1 JSON contract, normalized text, bounded chunks, type conversion, deduplicated records and preserved provenance. |
| Console | Responsive React/TypeScript SaaS console, theme preference, collapsible navigation, actual metrics and job history, per-workspace import and chunk settings. |
| Distribution | Pinned direct dependencies, npm lockfile, manual Windows/Linux commands, optional container definitions, fifteen sample files across three domains, generator, tests and Swagger. |

## Architecture decisions

A laptop runs one FastAPI process alongside the Vite console. Development and container frontends proxy the API on the same origin. SQLite stores local application state and originals atomically. PostgreSQL is an alternative metadata store. Source databases are read through separate connections.

Each source has one latest successful snapshot. Database users explicitly choose the imported table set and page. A failed refresh leaves the previous snapshot available. A server restart marks interrupted processing attempts as failed so users can retry. Document extraction invokes a separate Python process with a time budget. Phase 2 can consume the persisted data through workspace-scoped endpoints.

## Phase 1 verification history

| Check | Result |
| --- | --- |
| Clean Python 3.12 base installation | Installed pinned requirements and test dependencies in a new virtual environment. `pip check` reported no broken requirements. |
| Backend automated suite | **23 passed, 4 skipped** with a live PostgreSQL fixture and local Tesseract. One upstream TestClient deprecation warning about its HTTP client. |
| Authentication and isolation | Session creation and revocation, duplicate registration, denial across accounts and workspaces, workspace settings and deletion. |
| SQLite API round trip | Read-only access, schema, primary/foreign/unique keys, selected-table import, bounded page, record provenance, encrypted stored configuration and preservation of a prior snapshot after failure. |
| PostgreSQL 16.2 | Tested a real local service. A SELECT-only account enumerated, introspected and fetched records. A separate full API run registered an account, saved connection settings and imported a PostgreSQL source while using PostgreSQL for application metadata. |
| Documents | PDF and DOCX upload → extraction → persisted text/tables/references → preview/download → retry/delete. Tests also cover text and structured formats, image OCR, scanned-PDF OCR, duplicate files, unsafe XML, invalid/empty/oversized content and missing Tesseract. |
| Frontend | Clean `npm ci`, **4 Vitest tests passed**, TypeScript check and Vite production build succeeded. |
| Browser | Playwright with headless Chromium 158 on Linux passed registration, SQLite test/schema/import, PDF and DOCX upload and content preview, PDF page image preview, history, independent workspace totals, settings persistence, theme switching, mobile navigation, sign-out and sign-in. |

MySQL, Microsoft SQL Server, MongoDB and Firestore adapters have opt-in live tests. No corresponding running service or project credentials were available for this verification. The Windows instructions and Docker definitions were supplied. Execution took place on Linux, with no Docker daemon available.

## Phase 1 operational boundaries

- Intended for a local laptop and a single API worker. Jobs run during the HTTP request. A durable background queue, multi-worker recovery and large-scale storage are future work. SQLite originals count toward application database size.
- A workspace has a single owner. All users of one server can select administrator-approved source destinations if they have the required credentials. Firestore uses the server’s fixed read identity and approved projects.
- Upload limits are 8 MiB per file, 12 files and 32 MiB combined request size. Individual parser jobs have a 100-second timeout. Office expansion, image dimensions, page counts and extracted output are bounded. Linux also limits extra parser address space. This worker is not a full operating-system sandbox.
- OCR defaults to English. Printed tables, merged cells, unusual PDF layouts and OCR accuracy depend on source quality. Ordinary PDF text and vector tables are extracted separately. Scanned page OCR supplies text without reconstructing image-only table grids. DOCX uses paragraph/table references because page breaks depend on layout.
- Database schema discovery covers the default relational schema and top-level NoSQL collections. Relationships inferred from NoSQL field names are candidates. Unkeyed table pagination depends on the source’s row ordering. See [connector setup](docs/CONNECTORS.md).
- UI previews bound how much extracted content is rendered. The authorized processed-source endpoint returns the full saved snapshot. Switching a metadata backend does not automatically migrate prior data.

## Deployment follow-up

All four phases have implementations. External identity-provider deployments, Windows, Docker and service-specific live integrations remain operator verification items.

See [research reference](docs/RESEARCH_REFERENCE.md), [ontology architecture](docs/ONTOLOGY_ARCHITECTURE.md) and [semantic records](docs/SEMANTIC_RECORDS.md).

## Final verification

The full release run passed 68 backend tests with live PostgreSQL and Neo4j. Four live connector fixtures were unavailable. Six frontend unit tests and both Chromium workflows passed. The TypeScript/Vite production build succeeded. The official SDK client verified the accepted demo version through both protocol discovery and semantic resolution. See docs/TESTING.md for fixtures and test commands.
