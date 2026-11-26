# Semantic records · schema 1.0.0

The public schema registry produces a JSON Schema Draft 2020-12 document for the entire graph, per-family definitions, and a machine-readable table of reference targets. The canonical graph has five required arrays. Each ID is globally unique within a version. IDs are stable across builds of the same ontology when the defining source keys and record identity remain the same.

| Family | Question it answers | Principal references |
| --- | --- | --- |
| Term | What is this concept called, and what meaning does the source support? | Aliases, definition, open semantic type, domain, extensible properties and evidence |
| Mapping | Where is the concept represented, and how should an agent access it? | Term, source, table/collection, fields, document location, optional target concept, joins, filters, aggregation and evidence |
| Relation | Which concepts are connected and in what direction? | Source and target terms, extensible relation type, optional cardinality, mappings and evidence |
| Constraint | Which rule governs interpretation or use? | Applicable terms/mappings, typed rule specification, severity and evidence |
| Evidence | Which source material can be inspected? | Source ID/type, source snapshot time, chunk/table/row locator, excerpt, content hash and verification method |

A workspace ID, creation time, creator, verification status, confidence basis, review status and optional reviewer/time accompany each record. Domain-specific information belongs in metadata and properties. Semantic types and relation names can extend beyond the examples. Executable-shaped fields use enumerated operations and literal values. They cannot hold executable Python or SQL. Database names and schema names are populated when available from an import. Older Phase 1 snapshots retain their source ID, connection label and captured table names.

## Verification semantics

| Status | Meaning |
| --- | --- |
| direct | A text, mapping location or explicit definition was directly extracted. |
| structural | A physical mapping or relationship follows from the captured catalog. |
| verified | The stated verification operation succeeded. For evidence this is an exact locator/content check. For a live-checked physical mapping the verified scope is the physical location. |
| inferred | The builder assigned an interpretation from source structure. |
| proposed | The meaning, alignment, model output or rule needs judgment. |
| rejected | A reviewer declined the assertion. |

Review approval is recorded separately from verification. Approval does not automatically elevate an inferred business definition to verified. Confidence is a descriptive basis such as “AI estimate” or “lexical match”. The application does not report calibrated probabilities.

Schema validation checks required fields, allowed values and operations, workspace ownership, identifier uniqueness, reference families, relationship endpoints, physical mapping details, rule structure and source evidence. The validation report also identifies proposal review, uncertainty and competing definitions. Sample checks count observable violations for applicable uniqueness, required-field and allowed-value rules. A filter reports matching rows. Missing/unsupported comparisons are recorded as undetermined. A check on a bounded sample cannot establish a global business fact.

## Worked example from the bundled sources

Import the `orders` table from `sample_data/ecommerce/ecommerce.sqlite` and upload `sample_data/ecommerce/order-policy.md`. The policy supplies the term **Order volume**, its alias **Ordered units**, its aggregation and its positive-quantity rule. These names appear only in fixtures and tests.

| Produced record | Inspectable result |
| --- | --- |
| Term | The definition is grounded in the policy’s first sentence. |
| Mapping | A proposed derived metric identifies table `orders`, column `quantity`, function `sum` and a `gt 0` predicate. |
| Relation | The catalog-derived `quantity` attribute belongs to the table concept through `part_of`. If the referenced tables are also imported, FK edges include join column pairs. |
| Constraint | The inclusion rule points to the term and applicable mapping. |
| Evidence | Separate records contain the policy passage and a reference to the captured database catalog. The version retains both. |

The builder also creates a cross-source alignment proposal. A reviewer can inspect its two endpoints, edit or reject it, or approve the proposed association. The original term IDs and evidence survive every decision.


## Evolution patches

A targeted patch names its family, operation, target, proposed values and supporting evidence. Identity, audit and verification fields are server-controlled. The five canonical families retain their Phase 2 meanings. Experimental versions, trajectory corrections, evaluation scores and client reports are separate metadata.

The MCP manifest and browse operations expose compact metadata before resolving full records. Semantic IDs remain stable across publication of an accepted patch.
