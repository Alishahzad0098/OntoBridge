# Reproduce the complete evolution demonstration

Start the API with the normal sample_data source root. From the project folder, use the backend virtual environment.

```bash
python scripts/demo_evolution.py
```

The script creates a separate disposable account and imports the synthetic ledger at sample_data/evolution/ledger.sqlite and the reporting policy at sample_data/ecommerce/order-policy.md. To inspect the run afterwards, set ONTO_DEMO_PASSWORD to a private password before launching. The script prints the new account’s email. With the default random password the demonstration account is suitable for a disposable local instance. The provided ledger can be recreated with scripts/generate_evolution_sample.py.

The source contains two positive quantities (2 and 3) and two adjustments (−2 and −1). The document requires positive quantities for order volume. The script first constructs the complete ontology using actual source inputs. To create an explicitly experimental parent, it removes the filter constraint and its duplicate mapped predicate through the versioned editor, validates the draft and publishes ontology_v0. A live query returns 2 units. Reviewer feedback attributes the discrepancy to the missing constraint. Ordinary production builds never insert this defect.

For the evaluation reserve, a separate read-only SQL query computes the two expected customer totals from the ledger. Diagnosis uses the overall question. The evolution service reconstructs the source-backed rule from the policy evidence and the diagnosed mapping. The paired evaluation measured 0/2 correct on the parent and 2/2 on the candidate, with zero regressions. The application publishes ontology_v1 only after gate success and explicit approval. An independent official SDK client connects over TCP, discovers the tools and verifies the restored constraint in the active edition. Its temporary grant is revoked afterwards.

For a Chrome walkthrough, open the demo account, choose **Evolution Center**, inspect the candidate change and paired scores, then open **MCP Integration → Tool playground** and resolve the restored constraint ID printed by the script.
