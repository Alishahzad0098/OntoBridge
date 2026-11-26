import { useState } from "react";
import { Waypoints, GitBranch, Copy, Activity } from "lucide-react";
import { Button } from "../../components/ui/button";
import {
  Heading,
  QueryStatus,
  useAction,
  useData,
} from "../../components/shared";
import { api } from "../../lib/api";
import { EvolutionCenter } from "./Evolution";
type Project = { id: string; name: string; active: string | null };
export function Integration({
  base,
  evolution = false,
}: {
  base: string;
  evolution?: boolean;
}) {
  const q = useData<Project[]>(base + "/ontologies"),
    [chosen, setChosen] = useState("");
  const p = q.data?.find((x) => x.id === chosen) || q.data?.[0];
  return (
    <>
      <Heading
        eyebrow={evolution ? "ONTOLOGY LIFECYCLE" : "EXTERNAL AGENTS"}
        title={evolution ? "Evolution Center" : "MCP Integration"}
      />
      <QueryStatus q={q} />
      {!p && q.data && (
        <section className="panel pad">
          <h2>Build an ontology first</h2>
          <a href="/studio">Open Ontology Studio</a>
        </section>
      )}
      {p && (
        <>
          <section className="panel project-bar">
            <span className="tile violet">
              {evolution ? <GitBranch /> : <Waypoints />}
            </span>
            <label>
              Ontology
              <select value={p.id} onChange={(e) => setChosen(e.target.value)}>
                {q.data?.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </select>
            </label>
            <span className="state">
              {p.active ? "Published" : "Awaiting publication"}
            </span>
          </section>
          {evolution ? (
            <EvolutionCenter
              key={p.id}
              path={base + "/ontologies/" + p.id}
              active={p.active}
            />
          ) : (
            <MCP key={p.id} base={base} path={base + "/ontologies/" + p.id} />
          )}
        </>
      )}
    </>
  );
}
type Status = {
  status: string;
  workspace_id: string;
  active: string | null;
  endpoint: string;
  transports: string[];
  tools: { name: string; description: string; inputSchema: object }[];
  resources: string[];
  templates: string[];
  prompts: string[];
  grants: { id: string; expires: number; data: boolean; historical: boolean }[];
};
function MCP({ base, path }: { base: string; path: string }) {
  const q = useData<Status>(path + "/mcp"),
    logs = useData<
      {
        id: string;
        started: number;
        ontology_id: string;
        trace: { channel?: string; summary?: string };
      }[]
    >(base + "/tasks?limit=60"),
    a = useAction();
  const [tab, setTab] = useState("Connect"),
    [data, setData] = useState(false),
    [hist, setHist] = useState(false),
    [token, setToken] = useState(""),
    [hours, setHours] = useState(24),
    [remoteSub, setRemoteSub] = useState(""),
    [tool, setTool] = useState("browse_semantics"),
    [arg, setArg] = useState(""),
    [output, setOutput] = useState<object | null>(null);
  const endpoint = "http://127.0.0.1:8000/mcp/",
    codex =
      '[mcp_servers.ontobridge]\nurl = "' +
      endpoint +
      '"\nbearer_token_env_var = "ONTO_MCP_TOKEN"',
    claude =
      "claude mcp add --transport stdio --scope local ontobridge -- /absolute/path/to/venv/python -m mcp_server.server";
  return (
    <>
      <QueryStatus q={q} />
      {q.data && (
        <>
          <div className="stat-grid panel pad">
            {[
              ["Server", q.data.status],
              ["Tools", q.data.tools.length],
              ["Prompts", q.data.prompts.length],
              ["Transports", q.data.transports.join(" · ")],
            ].map(([k, v]) => (
              <div key={k}>
                <span>{k}</span>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          <div className="studio-tabs">
            {["Connect", "Catalog", "Tool playground", "Request logs"].map(
              (x) => (
                <button
                  key={x}
                  aria-pressed={tab === x}
                  onClick={() => setTab(x)}
                >
                  {x}
                </button>
              ),
            )}
          </div>
          {tab === "Connect" && (
            <>
              <section className="panel pad">
                <h2>Connect a client</h2>
                <p>
                  Workspace · {q.data.workspace_id}
                  <br />
                  Active version · {q.data.active || "None"}
                </p>
                <p>
                  Run the client on the same laptop. Set ONTO_MCP_TOKEN in its
                  environment. For STDIO, launch from the project folder with
                  the backend interpreter.
                </p>
                {[
                  ["Codex · config.toml", codex],
                  ["Claude Code · STDIO", claude],
                  ["Streamable HTTP endpoint", endpoint],
                ].map(([k, value]) => (
                  <div key={k}>
                    <h3>{k}</h3>
                    <pre>{value}</pre>
                    <Button
                      variant="outline"
                      onClick={() =>
                        void a.run(async () => {
                          await navigator.clipboard.writeText(value);
                          return "Copied.";
                        })
                      }
                    >
                      <Copy size={14} />
                      Copy
                    </Button>
                  </div>
                ))}
              </section>
              <section className="panel pad">
                <h2>Issue a client grant</h2>
                <label>
                  Lifetime in hours
                  <input
                    type="number"
                    min={1}
                    max={168}
                    value={hours}
                    onChange={(e) => setHours(+e.target.value)}
                  />
                </label>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={data}
                    onChange={(e) => setData(e.target.checked)}
                  />
                  Allow live source reads
                </label>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={hist}
                    onChange={(e) => setHist(e.target.checked)}
                  />
                  Allow earlier published versions
                </label>
                <details>
                  <summary>Remote OAuth binding</summary>
                  <label>
                    Authorized subject (optional)
                    <input
                      value={remoteSub}
                      onChange={(e) => setRemoteSub(e.target.value)}
                    />
                  </label>
                </details>
                <Button
                  disabled={a.busy || !q.data.active}
                  onClick={() =>
                    void a.run(async () =>
                      setToken(
                        (
                          await api<{ token: string }>(
                            path + "/mcp/grants",
                            "POST",
                            {
                              data,
                              historical: hist,
                              hours,
                              remote_subject: remoteSub,
                            },
                          )
                        ).token,
                      ),
                    )
                  }
                >
                  Create grant
                </Button>
                {token && (
                  <div>
                    <label>
                      Token shown once
                      <input readOnly type="password" value={token} />
                    </label>
                    <Button
                      variant="outline"
                      onClick={() =>
                        void a.run(async () => {
                          await navigator.clipboard.writeText(token);
                          return "Token copied.";
                        })
                      }
                    >
                      Copy token
                    </Button>
                    <Button variant="ghost" onClick={() => setToken("")}>
                      Dismiss
                    </Button>
                  </div>
                )}
                {q.data.grants.map((g) => (
                  <div className="sem-row" key={g.id}>
                    <span>
                      <button
                        title="Copy OAuth grant identifier"
                        onClick={() =>
                          void a.run(async () => {
                            await navigator.clipboard.writeText(g.id);
                            return "Grant ID copied.";
                          })
                        }
                      >
                        {g.id.slice(0, 10)}
                      </button>{" "}
                      · {g.data ? "Live access" : "Semantic access"} · Expires{" "}
                      {new Date(g.expires * 1000).toLocaleString()}
                    </span>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        void a.run(async () => {
                          await api(path + "/mcp/grants/" + g.id, "DELETE");
                          setToken("");
                          return "Grant revoked.";
                        })
                      }
                    >
                      Revoke
                    </Button>
                  </div>
                ))}
              </section>
            </>
          )}
          {tab === "Catalog" && (
            <section className="panel pad">
              <h2>Discovered tools</h2>
              {q.data.tools.map((t) => (
                <details key={t.name}>
                  <summary>{t.name}</summary>
                  <p>{t.description}</p>
                  <pre>{JSON.stringify(t.inputSchema, null, 2)}</pre>
                </details>
              ))}
              <h3>Resources</h3>
              {[...q.data.resources, ...q.data.templates].map((r) => (
                <p key={r}>{r}</p>
              ))}
              <h3>Prompts</h3>
              {q.data.prompts.map((r) => (
                <p key={r}>{r}</p>
              ))}
            </section>
          )}
          {tab === "Tool playground" && (
            <section className="panel pad">
              <h2>Run an MCP tool</h2>
              <label>
                Tool
                <select
                  value={tool}
                  onChange={(e) => {
                    setTool(e.target.value);
                    setOutput(null);
                  }}
                >
                  {[
                    "browse_semantics",
                    "resolve_semantics",
                    "get_semantic_manifest",
                  ].map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
              {tool !== "get_semantic_manifest" && (
                <label>
                  {tool === "browse_semantics"
                    ? "Search query"
                    : "Semantic IDs, comma separated"}
                  <input value={arg} onChange={(e) => setArg(e.target.value)} />
                </label>
              )}
              <Button
                disabled={a.busy || !q.data.active}
                onClick={() =>
                  void a.run(async () =>
                    setOutput(
                      await api(path + "/mcp/play", "POST", {
                        name: tool,
                        arguments:
                          tool === "get_semantic_manifest"
                            ? {}
                            : tool === "browse_semantics"
                              ? { query: arg }
                              : { ids: arg.split(",").map((x) => x.trim()) },
                      }),
                    ),
                  )
                }
              >
                Invoke tool
              </Button>
              {output && <pre>{JSON.stringify(output, null, 2)}</pre>}
            </section>
          )}
          {tab === "Request logs" && (
            <section className="panel pad">
              <h2>
                <Activity size={17} /> Recent MCP interactions
              </h2>
              <QueryStatus q={logs} />
              {(logs.data || [])
                .filter(
                  (t) =>
                    t.trace.channel === "mcp" && path.endsWith(t.ontology_id),
                )
                .map((t) => (
                  <p key={t.id}>
                    {new Date(t.started * 1000).toLocaleString()} ·{" "}
                    {t.trace.summary}
                  </p>
                ))}
              <a href="/trajectories">Open retained trajectories</a>
            </section>
          )}
        </>
      )}
      {a.feedback}
    </>
  );
}
