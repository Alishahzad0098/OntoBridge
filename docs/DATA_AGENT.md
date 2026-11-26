# Querying live sources

**Query Playground → Ask Data** works with an explicitly selected published ontology. The offline agent accepts exact concept names and aliases in supported question forms. It retrieves the semantic manifest, browses terms, resolves their mappings and constraints, checks evidence against both the captured and current Phase 1 inputs, then executes a validated source plan. A matched passage establishes what a document says. Review status determines whether a proposed interpretation may drive a calculation.

| Question form | Behavior |
| --- | --- |
| `Define Order volume` | Cite the policy definition and authorized passages |
| `What is order volume?` | Execute the mapped aggregation with applicable filters |
| `List orders where quantity > 1` | Select authorized fields and apply a parameterized condition |
| `Count orders` | Execute a live count over the mapped table |
| `What is <metric> for 2026-10?` | Apply a half-open monthly range when exactly one date column qualifies |
| `Compare <concept A> and <concept B>` | Resolve and retrieve two independent results, including across sources |

The response includes the ontology version, interpretation status, term and mapping IDs, constraints, retrieval plans, source queries, result tables, evidence and graph connections. An incomplete comparison retains available results and reports the unresolved part. Ambiguous concepts, conflicting aggregate rules, unsupported qualifiers and unapproved proposed interpretations require clarification. The caller may choose a matching term and mapping or explicitly allow proposed knowledge. The source query always comes from the structured plan.

## Boundaries

- SQLAlchemy builds parameterized reads over authorized tables and fields. SQLGlot validates the generated SELECT shape before execution. Joins must follow captured foreign keys. Source connectors enforce administrator destination rules and database-specific restrictions. Provide database accounts with SELECT-only privileges.
- SQL row results return at most 100 rows per plan. Aggregates run in the live database. NoSQL plans read at most 101 documents to detect a 100-document scan boundary. An oversized aggregate returns incomplete. NoSQL filters and aggregates operate on authorized fields. Cross-store comparison returns separately labeled results without joining records across databases.
- Authorized document reads preserve the captured page, sheet, paragraph, chunk or row locator when present. If a required input changed, refresh the ontology before querying. Captured schemas are used for planning, and live reflection checks mapped SQL tables and columns.
- Each live database query runs in a subprocess with a task deadline. Configure the step and time budgets in Settings. Source credentials stay in the server and its worker. The deterministic question parser has a finite grammar. The Phase 2 provider options apply to ontology construction.

## Measured policy example

Run `python -m pytest -q tests/test_phase3.py -k measured_policy`. The test copies the synthetic SQLite source, inserts a −2 adjustment, imports the source and policy, publishes the version, then adds a +7 order upstream. The unfiltered live sum is **10**. The grounded answer is **12**, obtained by applying the policy’s positive-quantity predicate to 2, 3, −2 and 7. The new +7 row demonstrates that the query read the original database after publication. This is one correctness example. It provides no accuracy or latency benchmark for other questions.

## External and evaluation callers

A data-enabled MCP grant can invoke the same agent with ask_ontology or submit a validated SourceQuery to execute_readonly_query. Evaluation calls reuse the agent with frozen limits and suppress ordinary trajectory persistence so held-out tasks do not enter later diagnosis through the task log.
