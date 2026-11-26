# OntoBridge engineering guide

## Package ownership

- `backend/main.py` composes FastAPI, middleware, initialization and single-process interrupted-job recovery.
- `backend/auth`, `backend/workspaces` and `backend/api/accounts.py` own opaque session tokens, account lifecycle and workspace ownership.
- `backend/database` defines SQLAlchemy models, transaction sessions and cascade behavior. SQLite is the default. A PostgreSQL metadata URL is supported.
- `backend/connectors` owns destination policy, connection settings, the BaseConnector interface, adapter registry and implementations.
- `backend/parsers` owns BaseParser, format routing, limits and isolated parser execution. Parser workers communicate through standard input/output.
- `backend/preprocessing` owns the unified data contract. `backend/services/processing.py` claims a source, records a job and publishes its snapshot.
- `frontend/src/pages` contains routed workflows. `components/ui` contains the local shadcn-style primitives. `lib/api.ts` centralizes credentialed same-origin requests and shared response types. TanStack Query keys include the workspace path.
- `backend/ontology/content` owns the typed semantic contract. `schema` owns JSON Schema and reference validation. `builder` handles scoped snapshots, deterministic discovery and alignment. `verification` anchors evidence and checks sample rules.
- `backend/ai/providers.py` accepts grounded proposals through a narrow, validated provider contract. A provider cannot assign evidence identifiers or verification outcomes.
- `backend/ontology/storage` owns project and edition transactions. `tools` serves manifest, browse, resolve, evidence, validation and diff operations independently of transport. `interoperability` handles exports and SHACL. `backend/api/ontology.py` handles authenticated REST transport.
- `frontend/src/pages/ontology` implements the generation wizard, reviewable content, validation and version management. The graph and query pages live in `frontend/src/pages/graph`. `mcp_server` owns the official SDK transport and grant boundary.
- `sample_data` contains reproducible fixtures. `tests` covers APIs and ingestion. Frontend unit tests sit beside their code.

## Conventions

Resolve the current user, workspace and source through shared dependencies before accessing tenant data. Never trust a workspace ID provided inside an uploaded document or source record. Return explicit response fields. Keep credentials, original bytes and password hashes out of response serialization and logs.

A connector implements connect, test, tables, describe, fetch and disconnect. Register it in the connector registry. Enforce destination policy on each new connection. Use a read-only upstream identity, catalog-derived objects and bounded result pages. Restrict dynamic identifiers to objects discovered from the catalog.

A parser accepts bytes and a validated format and returns an Extraction. Include a reference for every row or text section. Preserve records and literal identifiers. Treat all content as data. A document parser must run in the time-limited worker. Add a fixture that exercises its normal route as well as invalid input.

Keep transformations in preprocessing. Publish the new snapshot and successful terminal job status in one transaction. Keep the previous snapshot on failure. Update the contract version and document compatibility when changing field meanings.

Keep the console connected to API state. Invalidate scoped queries after mutations. Upcoming features have disabled navigation until their backend exists. Follow the existing React/TypeScript components, theme variables and keyboard-accessible controls.

Before delivery run the backend suite, frontend tests, TypeScript/Vite build and Chrome-family browser smoke workflow. Record services actually tested in PROJECT_STATUS.md. Never commit state directories, keys, credentials, build caches or browser profiles.


## Semantic development rules

Keep source claims traceable to verified locators. Derive identity from semantic and physical source keys. Preserve distinct meanings when labels overlap. An exact quote establishes that a passage exists. Human or model interpretation still needs an explicit status.

Capture tenant-authorized inputs before starting a build. Keep candidates inactive and use expected revisions for updates. Once published, freeze the payload and schema. Rollback switches the active pointer in the same store. Future transports must reuse the authorized semantic services.

Add provider contract tests using bounded fixtures. Record mock and live results separately. Exercise the e-commerce policy demo and the original browser smoke test when changing the build or publication workflow.

## Graph, agent and trajectory development

- Build every projection in `backend/graph/projection.py` from a single authorized edition. The canonical semantic ID survives export. Physical location IDs derive from source and locator. Neo4j keys additionally include workspace, ontology and edition.
- Use `graph/editor.py` for standalone edits. Check revisions, references and evidence before commit. The selected published edition must remain byte-for-byte reproducible.
- In `backend/agent`, keep natural language interpretation separate from typed query planning, source authorization and read-only execution. Respect both wall-clock and step budgets. Include the applied constraints and proof references in the response. Incomplete retrieval must remain visible.
- In `backend/reasoning`, carry premise IDs and evidence through bounded traversal. Never turn proposed relationships into formal premises. Keep operational filters and aggregations in the query planner.
- Store retained task summaries and user feedback in `backend/trajectories`. Changing retention, correcting an answer or deleting a trace must never publish an ontology. New trace fields require a privacy review and an isolation test.
- The REST boundary lives in `backend/api/explorer.py`. Reuse the underlying Python services for future MCP tools. Exercise the Phase 3 policy fixture and both browser workflows before shipping.


## MCP and evaluation conventions

Keep semantic reads on SemanticTools and restrict data reads to explicit scoped grants. Look up the active version on each call. Preserve STDIO stdout for protocol traffic. Use revocable opaque tokens locally and the dedicated OAuth resource for remote clients. Client-reported outcomes are attributed observations.

Keep the frozen reserve out of candidate generation, prompt context, task trajectories and proposal explanations. Every experimental record change requires structural checks and existing evidence. Never publish via the ordinary candidate endpoint from an experiment. Preserve session revisions, checkpoint each paired case and commit publication and acceptance together. Tests should exercise protocol discovery with an actual SDK client, a no-gain rejection, a successful independent comparison, interruption and rollback.
