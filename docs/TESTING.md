# Verification

Tests run on Linux with Python 3.12 and headless Chromium. Phase 4’s baseline was 59 passing backend tests with six optional external fixtures skipped. The full release suite with local PostgreSQL and Neo4j enabled passed **68 backend tests**, with four unconfigured live sources skipped. The dependency stack emitted FastAPI TestClient and RDFLib/pyparsing deprecation warnings. An extracted base installation passed 66 backend tests with six optional fixtures skipped, and pip check reported no broken requirements. Six frontend unit tests passed. TypeScript and Vite produced the production bundle.

Two Chromium workflows covered registration, isolation, upload, SQLite, settings, Studio publication and rollback, graph exploration, the editor, the data agent, feedback, SPARQL, the MCP playground and the evolution wizard. The separate command-line demonstration ran the full evolution lifecycle against a real local HTTP service. An external MCP SDK client retrieved the accepted rule over TCP.

The Phase 4 suite checks official SDK discovery, real STDIO, Streamable HTTP, scopes, tenant denial, revocation, protected resources, prompt discovery, explicit task reports, split overlap, frozen budgets, targeted repair, fail-closed publication, zero-gain rejection, cancellation, interrupted evaluation recovery, rollback, and a mocked OAuth introspection contract. In the OAuth transport test, the actual SDK emitted a protected-resource challenge and enforced access scopes. The identity provider was mocked. Provider extraction tests use bounded mock responses. The offline demonstration requires no model.

## Reproduce

Use the backend environment’s Python from the root.

```bash
python -m pip install -r tests/requirements.txt
python -m pytest -q tests
python -m pytest -q tests/test_phase4.py
cd frontend
npm ci
npm test
npm run build
```

For Chromium tests, install tests/browser-requirements.txt and start both app services. Run `python tests/browser_smoke.py` and `python tests/browser_ontology.py` in a separate terminal. The tests select installed Chrome or use the Chromium binary identified by CHROME_PATH.

PostgreSQL, MySQL, SQL Server, MongoDB and Firestore opt-in tests read an operator-provided ConnectionSpec JSON file from ONTO_TEST_POSTGRESQL, ONTO_TEST_MYSQL, ONTO_TEST_MSSQL, ONTO_TEST_MONGODB and ONTO_TEST_FIRESTORE respectively. Use authorized read-only disposable fixtures and configure destination allowlists. The optional Neo4j test requires ONTO_TEST_NEO4J=1, the Neo4j driver and the connection settings in the graph guide. Without external fixtures those tests skip. Windows, actual Docker startup, live external model APIs, interactive Codex/Claude sessions and a production OAuth issuer were not exercised here.
