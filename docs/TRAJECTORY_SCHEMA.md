# Agent trajectories and feedback

Each recorded task has a server-assigned ID, workspace, ontology, version, start timestamp (Unix seconds), elapsed seconds, terminal status and JSON trace. A trace stores selected semantic tools in call order, scoped retrieval parameters, outcomes, retrieved term IDs, mapping IDs, applied constraint IDs, evidence IDs, source query templates, numbers of rows returned, a bounded summary and errors. Raw query result rows and evidence excerpts are excluded from retained traces.

The default workspace settings enable logging, omit question text, retain records for 30 days and allow up to 24 retrieval steps within 20 seconds. Settings allow logging to be disabled and redacted question text to be explicitly included for subsequent requests. Template-based redaction handles recognized credentials, addresses, email addresses and long numbers. Free text can contain other sensitive material. Use minimal logging for sensitive workspaces.

Feedback is a separate table linked to the task and workspace. Ratings are correct, incorrect, partially correct and missing information. Optional fields hold the correction, explanation, missing definition, incorrect mapping, incorrect constraint and source reference. Feedback is a reviewer observation. Only an explicit versioned edit and publication can change canonical knowledge.

**Task trajectories** shows retained summaries, observable calls and feedback. Deleting a task also deletes its feedback. Expiry runs on access, on retention changes, at application startup and hourly while the server runs. Statistics reflect retained tasks. Completion rate uses completed tasks divided by all retained tasks. An empty denominator displays a dash. This measure describes execution status and does not measure factual accuracy.

Authenticated endpoints under `/api/workspaces/{workspace_id}` include `/agent-settings`, `/tasks`, `/tasks/{id}/feedback` and `/semantic-stats`. The selected edition’s `/ask` endpoint returns a task ID when logging is enabled.

## External interactions

MCP interactions use status observed, a grant fingerprint, tool identity, outcome and a bounded summary. Completion-rate calculations exclude observed-only calls. Clients explicitly group interactions and submit a reported outcome. Corrections remain feedback. A keyed workspace-scoped digest of the normalized question supports split checks without retaining raw text. Freeze approved evaluation cases separately; evaluation runs do not write new agent trajectories.
