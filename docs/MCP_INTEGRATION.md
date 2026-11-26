# Connect an MCP client

Start the API and publish an ontology. In **MCP Integration**, select it and create a grant. Copy the token before dismissing the field. The default grant permits semantic retrieval on this ontology’s active version. Live source reads and historical access require separate selections. Revoke a grant from the same page. The server stores its SHA-256 digest and expiry.

## Local Streamable HTTP

The FastAPI process also serves MCP at **http://127.0.0.1:8000/mcp/**. The trailing slash matters. Programs send the grant as an Authorization Bearer header. The browser playground initializes a real SDK client using the same ASGI transport handler and a temporary scoped grant. The demonstration script connects over an actual TCP socket.

Set the client environment variable in the terminal that launches the client. On PowerShell use `$env:ONTO_MCP_TOKEN = Read-Host 'MCP token' -MaskInput` with PowerShell 7 or set it through your preferred secret manager. On Bash use `read -rs -p 'MCP token: ' ONTO_MCP_TOKEN; export ONTO_MCP_TOKEN`.

Codex can read the bearer from its environment. Add this server to the client’s trusted configuration.

```toml
[mcp_servers.ontobridge]
url = "http://127.0.0.1:8000/mcp/"
bearer_token_env_var = "ONTO_MCP_TOKEN"
```

## STDIO

From the project folder, run `python -m mcp_server.server` with the backend virtual environment and the grant in the process environment. The client owns stdin/stdout. Diagnostic logging uses stderr. Use the exact same database and encryption-key configuration as the API. From other working directories, use the absolute path to the supplied launcher.

```bash
claude mcp add --transport stdio --scope local ontobridge -- /absolute/path/to/OntoBridge/scripts/mcp.sh
```

For Windows, supply the absolute backend python.exe and launch Claude from the extracted project directory. A generic SDK-compatible client can use this JSON, substituting its actual interpreter path and providing the token through its secret environment mechanism.

```json
{"mcpServers":{"ontobridge":{"command":"/absolute/path/to/OntoBridge/.venv/bin/python","args":["-m","mcp_server.server"],"cwd":"/absolute/path/to/OntoBridge"}}}
```

Test from the virtual environment with `python -m mcp_server.client --term "Order volume"`. Add `--stdio` to use a child process, or `--ask "What is order volume?" --allow-proposed` with a live-data grant. SDK discovery returns 23 tools, five static resources, one parameterized semantic-record resource and six prompts. Start with the manifest, browse terms, resolve their neighborhoods and inspect evidence. Supplementary navigation, graph, version and source tools are available by name. `execute_readonly_query` accepts a typed catalog specification. `report_task` groups same-grant interactions and submits an explicitly client-reported outcome. Discovery alone does not establish that an agent answered a question successfully.

## Remote OAuth deployment

Use a dedicated HTTPS origin and an operator-managed authorization server supporting MCP-compatible client authorization, discovery, resource indicators and token introspection. Run `python -m mcp_server.remote` with the OAuth settings in .env.example and forward the origin to its loopback port 8765, preserving the Host and path. Expose only this dedicated MCP service and its protected-resource metadata. The SDK handles Bearer challenges and resource metadata. Use `https://your-mcp-host/mcp` as the protected resource and token audience. Configure the issuer to return its own issuer identifier, audience, expiration, subject, client identifier, scopes and an administrator-controlled ontobridge_grant claim in the authenticated introspection response.

Set the same issuer in the web API, bind an expiring grant to the user’s external subject when issuing it, and provision its full grant ID at the authorization server. The claim must be assigned server-side. The issuer identity and user subject must match the stored binding. All requests require ontobridge.read. Live reads also require ontobridge.data and a data-enabled local grant. Historical requests also require ontobridge.history and a history-enabled grant. Token introspection uses an operator-configured HTTPS endpoint with confidential client credentials. An unavailable issuer denies access. Local bearer grants are for the laptop service only. Never forward the laptop API or its opaque-token MCP route as the public OAuth resource.

OAuth validation was tested with a mocked introspection service. The included laptop clients and live HTTP demonstration use local grants. External identity-provider deployment and interactive OAuth login require verification in the operator’s environment.

[Official Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [MCP authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization) · [Codex MCP configuration](https://developers.openai.com/codex/mcp/) · [Claude Code configuration](https://code.claude.com/docs/en/mcp)
