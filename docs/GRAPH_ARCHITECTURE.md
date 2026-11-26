# Graph projection and exploration

Select a workspace, ontology and edition in **Ontology Explorer**. NetworkX works with the base installation. Each Term, Mapping, Relation, Constraint and Evidence retains its canonical ID. The projection adds physical sources and locations derived from actual source references. A relation has both a record node for inspecting its evidence and a directed edge carrying its domain-specific predicate. Each edge carries the originating record ID, review status, evidence IDs and edition scope.

| View | Contents |
| --- | --- |
| Semantic | All five record families and physical locations |
| Concept | Terms linked by stored relation predicates |
| Source mapping | Terms, mappings, tables, fields, documents and passages |
| Evidence | Assertions, applicable constraints, cited evidence and its origin |

Search and select a node, choose **Expand neighborhood**, or choose a destination to display a shortest connection in the filtered view. Paths and neighborhoods use undirected connectivity. Arrows preserve the direction of the assertion. Load additional pages for larger displays. Select an edge to inspect its originating record. Dashed lines identify proposed or inferred relationships. Layouts, filters and graph export apply to the selected edition. JSON download includes the complete projection. The backend materializes the bounded edition in memory before paging results.

## Optional Neo4j

Install the additional driver in the backend environment.

```bash
python -m pip install -r backend/requirements-neo4j.txt
```

Use an existing Neo4j service or create a local one. Set a private password in place of the example placeholder.

```bash
docker run --name ontobridge-neo4j -p 127.0.0.1:7687:7687 -v ontobridge-neo4j:/data -e NEO4J_AUTH=neo4j/REPLACE_WITH_PRIVATE_PASSWORD neo4j:5.26-community
```

Set the following in the application’s root `.env` and restart the API.

```dotenv
ONTO_NEO4J_URI=bolt://127.0.0.1:7687
ONTO_NEO4J_USER=neo4j
ONTO_NEO4J_PASSWORD=REPLACE_WITH_PRIVATE_PASSWORD
ONTO_NEO4J_DATABASE=neo4j
```

Open **Ontology Explorer → Graph synchronization → Synchronize / retry**. Use a dedicated database or service account with permissions to create the uniqueness constraint and manage the projection. Synchronization uses one write transaction per edition and namespaced keys. A retry replaces the scoped projection, including obsolete nodes. Reads check the remote revision. The explorer displays the active adapter and falls back to local records when the mirror is unavailable or stale. **Delete projection** removes the selected mirror. Remove external mirrors before deleting the owning workspace if remote data must also be erased.

Cypher executes server-compiled node and one-hop queries against Neo4j. Both endpoints are bound to the authorized workspace and edition. For example, `MATCH (n:Term)-[r:SEMANTIC]->(m) RETURN n.name,r.label,m.name LIMIT 20`. SPARQL runs through RDFLib on the selected edition’s RDF projection. Its grammar accepts up to three connected triple patterns and a limit of 1–100.

## Editing and reasoning

Ontology Editor validates creates, edits and deletions across all five families. Saving against a published version or candidate creates a draft. Evidence is minted from a captured source anchor and exact passage. Replace evidence by reattaching its citations before removing it. In the Studio review panel, changing a candidate’s content reopens it as a draft for validation. Version history compares field-level before/after values, validates candidates before publication and switches the active pointer for rollback.

The reasoning endpoint returns direct assertions, formal inferences and dependency paths with premise and evidence IDs. It handles explicit class ancestry, approved or verified equivalence, declared inverse predicates, declared transitive predicates and inherited constraints. The bounded traversal defaults to depth three and 80 results. It implements a documented subset of rules. Full OWL classification and automatic discovery of new axioms are outside its scope.
