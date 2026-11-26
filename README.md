# OntoBridge

AI-Powered Universal Ontology Layer with MCP Integration · Phases 1–4

OntoBridge imports read-only database records and extracts uploaded documents into a workspace-specific, versioned JSON snapshot. The Chrome console shows source schemas, extracted content, provenance and actual processing history. Ontology Studio builds reviewable semantic versions over these sources. Ontology Explorer displays the published graph and its source evidence. Ask Data uses the selected ontology to plan a read against the original database. Offline generation and querying run locally without an AI key.

## Install and start

Use Python **3.12**, Node.js **22 LTS or 24**, npm and Chrome. Extract the project into a writable folder. Run the backend and frontend in separate terminals. Both terminals start in the folder containing this README.

### Terminal 1 on Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Terminal 1 on Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

On Ubuntu, install the venv package corresponding to your Python interpreter if the venv command reports that ensurepip is unavailable.

### Terminal 2 on Windows or Linux

```bash
cd frontend
npm ci
npm run dev
```

PowerShell installations with script execution disabled can use `npm.cmd ci` and `npm.cmd run dev`. Subsequent sessions need only the uvicorn and Vite startup commands. Stop each with Ctrl+C.

| Service | URL |
| --- | --- |
| Chrome console | http://127.0.0.1:5173 |
| Interactive Swagger API | http://127.0.0.1:8000/docs |
| OpenAPI schema | http://127.0.0.1:8000/openapi.json |
| Health | http://127.0.0.1:8000/api/health |

Use the same hostname throughout a session. Swagger uses the session cookie after registering or logging in through its authentication routes.

## MCP and evolution quick start

The API starts a local Streamable HTTP MCP endpoint at **http://127.0.0.1:8000/mcp/**. The Chrome console includes **MCP Integration** and **Evolution Center**. An AI API key, hosted model and Neo4j are optional.

On Linux you can run `bash scripts/setup.sh` once, then `bash scripts/start.sh`. On Windows PowerShell use `.\scripts\setup.ps1` followed by `.\scripts\start.ps1`. The two-terminal manual commands above also work. With Docker Compose installed, use `docker compose up --build` and open the same console URL. Docker should retain its named state volume between runs.

1. Build an ontology and publish it using the walkthroughs below.
2. In **MCP Integration**, create a grant for the selected ontology. The default reads semantic knowledge. Enable live data or historical access only for clients that need them. The page includes actual discovery, a tool playground, and client configuration examples.
3. Set `ONTO_MCP_TOKEN` in the client environment. From the backend environment, run `python -m mcp_server.client --term "Order volume"` for HTTP or append `--stdio` to spawn a local server. To launch a STDIO server directly use `python -m mcp_server.server`.
4. Run `python scripts/demo_evolution.py` against the running API to build an experimental parent, collect feedback, evaluate a targeted repair, publish an accepted version and verify it through an external MCP client.
5. In **Evolution Center**, inspect the diagnosis, frozen budget, changed record and paired case measurements. The owner approves publication or rejects the round. Use **Version history** to roll back.

[Architecture](docs/ARCHITECTURE.md) · [MCP client setup](docs/MCP_INTEGRATION.md) · [Evolution engine](docs/EVOLUTION_ENGINE.md) · [Evaluation methodology](docs/EVALUATION_METHODOLOGY.md) · [Demonstration](docs/DEMONSTRATION.md) · [Verification](docs/TESTING.md)

## Five-minute demonstration

1. Create an account. Registration signs you in and creates **My workspace**.
2. Open **Data sources → SQLite**. Name it **Campus** and enter `education/education.sqlite`. Click **Test connection**, then **Save connection**.
3. Open **Schema & import**. Expand the schema for `enrollments` to see the foreign keys. Select `students`, `courses` and `enrollments`, then click **Import selection**.
4. Open **Documents**. Drop `sample_data/education/source-brief.pdf` and `source-brief.docx` together. Click **Preview**. Both contain IDs **S001** and **CS101**, also present in the database. Use **Records** for extracted tables, **Content** for text and **Metadata** for schema and processing time.
5. Check **Dashboard** and **Activity logs**. Create a second workspace and switch to it to see its independent source counts. Theme is a browser preference. Chunk length and database import size are saved per workspace.

## Phase 2 demonstration

Existing Phase 1 installations use the same startup commands and state directory. Stop the API, install the updated backend requirements, run `npm ci` inside `frontend`, and restart. The application creates two additional metadata tables. Keep your existing database and encryption key.

1. In **Data sources**, connect SQLite at `ecommerce/ecommerce.sqlite` and import the `orders`, `products` and `customers` tables.
2. In **Documents**, upload `sample_data/ecommerce/order-policy.md`.
3. Open **Ontology Studio → New ontology**. Name it **Commerce semantics**, select the two sources and optionally enter “How is order volume calculated?” Keep the deterministic offline provider and start generation.
4. Search for **Ordered units**. Open **Order volume** to inspect the definition, the proposed aggregate over `orders.quantity`, the positive-quantity constraint and the two sources of evidence.
5. Open **Validation**. Review the structural report, sample checks and candidate mappings. Open a mapping to approve, edit or reject it. Approval and factual verification have separate labels.
6. Under **Versions**, acknowledge the review and publish **ontology_v0**. Export JSON, the version ZIP, Turtle, RDF/XML, OWL-compatible RDF/XML or JSON-LD. Create a draft to edit a subsequent version, compare it with the parent and reactivate a previous published version.

**Provider setup.** Offline is ready immediately. Ollama and OpenAI-compatible endpoints are optional. Configure the URL and model in the backend environment, plus the API key if required. A model-backed build requires explicit data-sharing consent. Configuration, sampling limits and the REST/tool interfaces are described in [Ontology architecture](docs/ONTOLOGY_ARCHITECTURE.md).

## Phase 3 walkthrough

Use the published commerce ontology from the Phase 2 demonstration above. Existing installations can keep their state and encryption key. Stop the API, install the updated backend requirements and run `npm ci` in `frontend` before restarting.

1. Open **Ontology Explorer** and search for **Order volume**. Switch between the semantic, concept, source-mapping and evidence views. Select the metric, open its mapping and follow the cited policy passage.
2. Open **Query Playground → Ask Data** and enter **Define order volume**. Then ask **What is order volume?**. For a newly generated candidate, first approve the proposed mapping and rule in Studio or explicitly enable **Allow proposed interpretations** under **Grounding options**. The shipped database returns **5**. Inspect the executed query, filter, evidence and result table.
3. Open **Semantic Search** to browse terms and mappings, or **SPARQL** to run `SELECT ?term WHERE { ?term a ob:Term } LIMIT 20`. Cypher becomes available after synchronizing a real Neo4j projection.
4. Open **Ontology Editor** to save an edit as a draft. **Version history** shows what changed before submission and publication.
5. Rate an answer in **Task feedback** and open **Task trajectories** to inspect tool calls. **Settings** controls question retention and execution budgets.

The default graph works locally with NetworkX. Optional Neo4j installation, synchronization and Cypher examples are in [Graph architecture](docs/GRAPH_ARCHITECTURE.md). See the [data-agent guide](docs/DATA_AGENT.md) for the reproducible live-data comparison and [trajectory schema](docs/TRAJECTORY_SCHEMA.md) for privacy and deletion.

## Supported inputs and setup

The bundled education, healthcare and e-commerce folders each include a SQLite database, PDF, DOCX, CSV and JSON file. All names, IDs and scenarios are synthetic. To regenerate them, run `python scripts/generate_samples.py` with the backend environment. This replaces the named sample files.

- Documents support PDF, DOCX, TXT, CSV, XLSX, JSON, XML, HTML, Markdown, PNG, JPG and JPEG. Text accepts UTF-8 or BOM-marked UTF-16. CSV preserves literal field values, including leading zeros.
- OCR is optional for ordinary PDFs and Office/text formats. On Ubuntu run `sudo apt install tesseract-ocr`. On Windows install Tesseract with English language data, add the folder containing `tesseract.exe` to PATH, reopen the terminal and run `tesseract --version`. Restart the API and retry the failed document from **Documents**. The Python OCR wrapper alone does not install the executable.
- SQLite works with the base installation. For other database engines install `backend/requirements-external.txt` with the backend environment’s Python. SQL Server additionally requires Microsoft ODBC Driver 18 and the platform ODBC runtime. See [connector setup](docs/CONNECTORS.md).
- Environment overrides are optional. Copy `.env.example` to `.env` at the project root to configure allowed endpoints, a different source folder, metadata PostgreSQL or HTTPS cookies.
- Local metadata, original uploads, snapshots, sessions and job history persist in `.ontobridge/metadata.db`. The generated encryption key is in `.ontobridge/key`. Back up the state and key together, restrict access through OS file permissions, and keep them out of source control. Original files and processed records are stored as application data. Credential encryption applies to connection settings.

## Tests and builds

Run Python commands with the virtual environment interpreter used above.

```bash
python -m pip install -r tests/requirements.txt
python -m pytest -q tests
cd frontend
npm ci
npm test
npm run build
```

With both services running and Chrome installed, optionally run the browser workflow from the project root:

```bash
python -m pip install -r tests/browser-requirements.txt
python tests/browser_smoke.py
python tests/browser_ontology.py
```

The browser test creates a disposable user and workspace. Set `CHROME_PATH` to choose a Chromium-family executable. The backend suite uses a temporary metadata database and the bundled samples. Operator-configured external tests and their environment variables are described in [connector setup](docs/CONNECTORS.md). See [verified results and limitations](PROJECT_STATUS.md).

## Optional Docker setup

With Docker Engine and Compose installed, run from the project root:

```bash
docker compose up --build
```

Open the same console and Swagger URLs. Compose builds the production frontend, serves it via nginx and keeps SQLite metadata and its encryption key together in a named volume. Use `docker compose down` to stop it. The supplied image includes English OCR and the SQLite connector. Extend the API image with the external Python and native drivers when using other sources.

## Architecture

[AGENTS.md](AGENTS.md) describes package ownership and coding conventions. [The data contract](docs/DATA_CONTRACT.md) defines Phase 2’s input. See [Semantic records](docs/SEMANTIC_RECORDS.md) for the five record families and confidence semantics, and [Research reference](docs/RESEARCH_REFERENCE.md) for the inspected EvoOntology commit. The graph explorer, standalone editor and query playground use the same semantic versions. MCP clients now consume these services. Evolution sessions evaluate evidence-backed changes and publish accepted editions.

