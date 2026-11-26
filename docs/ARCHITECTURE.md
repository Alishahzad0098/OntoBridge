# Application architecture

OntoBridge runs as a single-worker FastAPI service with a React/TypeScript browser client. SQLite stores accounts, workspace metadata, processed sources, typed ontology editions, tasks, grants and evolution sessions. PostgreSQL can store the same application metadata. External source databases are read through connector-specific adapters.

| Boundary | Responsibility |
| --- | --- |
| Ingestion and preprocessing | Validate files, read explicitly selected sources, normalize values and preserve physical locations. |
| Content and Schema Layers | Store five typed record families, evidence anchors, identity and validation rules. |
| Semantic Tool Layer | Browse and resolve bounded semantic context inside an authorized workspace and edition. |
| Graph and data agent | Project the selected edition to NetworkX or Neo4j. Compile structured plans and read the original sources. |
| MCP | The official Python SDK serves STDIO and Streamable HTTP. Session cookies manage the web application. Separate expiring grants authorize agent reads. |
| Evolution | Freeze a parent and evaluation conditions, propose a targeted change, checkpoint paired measurements and publish after the gate and review. |

External MCP clients invoke the same Python services as the web console. A new publication changes the active edition through a metadata transaction. Historical snapshots and experimental candidates keep their own identities. A graph mirror can be refreshed independently.

[Ontology architecture](ONTOLOGY_ARCHITECTURE.md) · [Graph architecture](GRAPH_ARCHITECTURE.md) · [MCP integration](MCP_INTEGRATION.md) · [Evolution engine](EVOLUTION_ENGINE.md)
