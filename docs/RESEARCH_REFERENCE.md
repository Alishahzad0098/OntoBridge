# EvoOntology research reference

The inspected upstream revision was **4c33f9b39a77fdc49391dddaabb299e4de8212f8**, resolved from `master` on 25 November 2026. The inspection used the repository tree at that commit. OntoBridge’s implementation, schemas, UI and tests were written for the existing Phase 1 monorepo. No upstream implementation code, assets or prompts were copied into this distribution. EvoOntology is not installed at runtime. Upstream identifies its license as MIT, copyright 2026 Meiduo Chong. [Pinned repository](https://github.com/ruc-datalab/EvoOntology/tree/4c33f9b39a77fdc49391dddaabb299e4de8212f8) · [License](https://github.com/ruc-datalab/EvoOntology/blob/4c33f9b39a77fdc49391dddaabb299e4de8212f8/LICENSE)

| Inspected upstream files | Architectural finding | OntoBridge decision |
| --- | --- | --- |
| README.md, USAGE.md, docs/architecture.md | Content, schema and retrieval have distinct responsibilities. A workload can guide initial construction. | Keep Phase 1’s authorization and ingestion. Add typed semantic records, a schema registry and transport-independent Python tools over captured source snapshots. |
| evoontology/ontology/models.py | Terms carry meaning, mappings connect meaning to data, relations connect terms, constraints limit interpretation and evidence grounds assertions. | Five strict Pydantic families. Each has a workspace, stable ID, verification basis and audit fields. Physical joins and predicates have declarative types. |
| evoontology/ontology/store.py, plugins/claude-code/docs/versioning.md | A version can be loaded independently. Official publication protects an existing version, and readers follow an active selection. | SQLAlchemy editions store JSON and frozen evidence inputs. The active pointer, monotonic version number and content hash are committed together. A ZIP presents the corresponding directory structure. |
| evoontology/runtime/runtime.py, runtime/tools.py | A small manifest precedes ranked browsing and resolution of individual objects and their context. | Clients receive counts and paginated summaries, then request typed neighborhoods and evidence. The Studio supports bounded empty-query browsing for its tables. |
| plugins/evoontology-codex/skills/build-ontology/SKILL.md | Initial scope and workload are established before probing. Proposed content is grounded, checked and published. | Wizard collects source scope, questions, sampling limits and provider consent. A worker builds an inactive candidate. A person reviews and publishes it. |
| evoontology/validate.py | Checks include reference targets and whether a selected version can be loaded. | Validate models, tenant boundaries, physical fields, joins, rule operators and passage hashes. Report uncertain meanings separately from structural errors. |
| evoontology/evolution/session.py, USAGE.md | Evolution freezes a parent, creates round candidates and gates acceptance using evaluation. | Preserve parent lineage, inactive candidates, diffs and rollback now. Trajectory collection, benchmark splits, automated evaluation gates and self-evolution remain later-phase work. |

The upstream build and evolution skills assume an agent execution environment. OntoBridge can build offline with a Python catalog and document analyzer. Its optional model providers propose quoted assertions through a restricted JSON interface. Publication and evidence identity belong to the application.


## Phase 3 exploration

The exploration skill and runtime tools in the same pinned checkout informed the sequence of manifest lookup, ranked browse, bounded resolution and evidence inspection. OntoBridge implements that sequence with its existing Tool Layer, adds a typed read-only source plan, and records observable tool calls. Graph projection, scoped Neo4j synchronization, Cypher and SPARQL subsets, the deterministic planner, and the Chrome explorer are OntoBridge implementations. The upstream agent environment is optional background reading.

## Phase 4 comparison

The pinned checkout’s runtime/mcp_server.py, runtime operations, evolution/session.py, evaluation/evaluation.py, exploration and evolution skills, and benchmark registry informed this phase. Upstream separates compact semantic discovery from data-agent work and keeps diagnosis input distinct from evaluation. Its session controls round budgets, candidate outcomes and checkpoints. Its benchmark adapters supply independent evaluation tasks and scorers.

OntoBridge independently implements these ideas in its existing web application. Its official-SDK HTTP/STDIO server uses workspace-scoped grants. Its SQLAlchemy state machine stores experiments alongside immutable editions. The evaluator executes the existing source-aware agent on approved tasks and records paired measurements. Human review gates publication. The source construction, Chrome console, feedback permissions and optional graph synchronization remain application services. The controlled SQLite demonstration is an OntoBridge fixture. No EvoOntology benchmark score is attributed to OntoBridge.

Official SDK, MCP authorization and current Codex/Claude Code configuration documentation were also consulted for Phase 4. The configuration examples and links are in [MCP integration](MCP_INTEGRATION.md).
