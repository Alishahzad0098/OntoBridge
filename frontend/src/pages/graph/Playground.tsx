import { useState } from "react";
import { Button } from "../../components/ui/button";
import { useAction, useData } from "../../components/shared";
import { api } from "../../lib/api";
import { Content, Inspector } from "../ontology/Content";
import { type Manifest, type Version, versionName } from "../ontology/types";
import { Feedback } from "./Trajectories";
type Row = Record<string, unknown>;
function Rows({ rows }: { rows: Row[] }) {
  const fields = Array.from(new Set(rows.flatMap((r) => Object.keys(r))));
  return rows.length ? (
    <div className="result-table">
      <table>
        <thead>
          <tr>
            {fields.map((f) => (
              <th key={f}>{f}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {fields.map((k) => (
                <td key={k}>
                  {typeof row[k] === "object"
                    ? JSON.stringify(row[k])
                    : String(row[k] ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <p>No matching rows.</p>
  );
}
type Answer = {
  status: string;
  answer: string;
  task_id: string | null;
  term_ids: string[];
  constraint_ids: string[];
  mapping_ids: string[];
  plans: Row[];
  results: {
    source_id: string;
    query: string;
    coverage: string;
    rows: Row[];
  }[];
  evidence: { id: string; excerpt: string }[];
  connections: Row[];
  suggestions: { id: string; name: string }[];
};
export function Playground({
  base,
  url,
  v,
  manifest,
}: {
  base: string;
  url: string;
  v: Version;
  manifest: Manifest;
}) {
  const [tab, setTab] = useState("Ask Data"),
    [question, ask] = useState(""),
    [allow, setAllow] = useState(false),
    [term, setTerm] = useState(""),
    [mapping, setMapping] = useState(""),
    [selected, select] = useState(""),
    [result, answer] = useState<Answer | null>(null),
    [sparql, setSparql] = useState(
      "SELECT ?term WHERE { ?term a ob:Term } LIMIT 20",
    ),
    [cypher, setCypher] = useState("MATCH (n:Term) RETURN n.name LIMIT 20"),
    [rows, setRows] = useState<Row[] | null>(null);
  const a = useAction(),
    g = useData<{ adapter: string }>(url + "/graph?limit=1"),
    isRdf = tab === "SPARQL",
    available = isRdf || g.data?.adapter === "Neo4j";
  return (
    <>
      <div className="studio-tabs">
        {["Ask Data", "Semantic Search", "SPARQL", "Cypher"].map((t) => (
          <button
            key={t}
            aria-pressed={t === tab}
            onClick={() => {
              setTab(t);
              setRows(null);
              select("");
            }}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Ask Data" ? (
        <>
          <section className="panel pad">
            <h2>Ask your data</h2>
            <p>
              Ask for a definition, a count or an aggregate using a term from{" "}
              {versionName(v)}.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void a.run(async () => {
                  answer(null);
                  answer(
                    await api<Answer>(url + "/ask", "POST", {
                      question,
                      allow_proposed: allow,
                      term_id: term || null,
                      mapping_id: mapping || null,
                    }),
                  );
                });
              }}
            >
              <label>
                Question
                <textarea
                  rows={2}
                  value={question}
                  required
                  maxLength={1000}
                  onChange={(e) => {
                    ask(e.target.value);
                    setTerm("");
                    setMapping("");
                  }}
                  placeholder="What does your policy define?"
                />
              </label>
              <details>
                <summary>Grounding options</summary>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={allow}
                    onChange={(e) => setAllow(e.target.checked)}
                  />
                  Allow proposed interpretations
                </label>
                <label>
                  Resolve a specific term ID
                  <input
                    value={term}
                    onChange={(e) => setTerm(e.target.value)}
                  />
                </label>
                <label>
                  Use a specific mapping ID
                  <input
                    value={mapping}
                    onChange={(e) => setMapping(e.target.value)}
                  />
                </label>
              </details>
              <Button disabled={a.busy || v.status !== "published"}>
                {a.busy ? "Retrieving evidence…" : "Run question"}
              </Button>
              {v.status !== "published" && (
                <p>Select a published version to query live data.</p>
              )}
            </form>
          </section>
          {result && (
            <section className="panel pad">
              <div className="split">
                <h2>Answer</h2>
                <span className="state">{result.status}</span>
              </div>
              <p>{result.answer}</p>
              <small>{versionName(v)}</small>
              {result.status === "clarification" &&
                result.suggestions?.map((x) => (
                  <button
                    className="sem-row"
                    key={x.id}
                    onClick={() => setTerm(x.id)}
                  >
                    {x.name} · {x.id}
                  </button>
                ))}
              {[
                ["Resolved terms", result.term_ids],
                ["Physical mappings", result.mapping_ids],
                ["Applied constraints", result.constraint_ids],
              ].map(
                ([label, ids]) =>
                  (ids as string[]).length > 0 && (
                    <div key={String(label)}>
                      <h3>{label}</h3>
                      {(ids as string[]).map((id) => (
                        <button
                          className="sem-row"
                          key={id}
                          onClick={() => select(id)}
                        >
                          {id}
                        </button>
                      ))}
                    </div>
                  ),
              )}
              {result.results.map((r, i) => (
                <div key={i}>
                  <h3>Source result · {r.coverage}</h3>
                  <pre>{r.query}</pre>
                  <Rows rows={r.rows} />
                </div>
              ))}
              <details>
                <summary>Retrieval plan and graph connections</summary>
                <pre>
                  {JSON.stringify(
                    { plans: result.plans, connections: result.connections },
                    null,
                    2,
                  )}
                </pre>
              </details>
              <h3>Supporting evidence</h3>
              {result.evidence.map((e) => (
                <button
                  key={e.id}
                  className="sem-row"
                  onClick={() => select(e.id)}
                >
                  {e.excerpt}
                </button>
              ))}
              {result.task_id && <Feedback id={result.task_id} base={base} />}
            </section>
          )}
        </>
      ) : tab === "Semantic Search" ? (
        <Content
          v={v}
          url={url}
          manifest={manifest}
          selected={selected}
          select={select}
        />
      ) : (
        <section className="panel pad">
          <h2>{tab} query</h2>
          <p>
            {isRdf
              ? "Query this version’s RDF projection with up to three connected triple patterns and a limit of 1–100."
              : available
                ? "Query this synchronized version by node type or one directed hop."
                : "Cypher requires an available, synchronized Neo4j projection for this version."}
          </p>
          <label>
            Read-only query
            <textarea
              rows={4}
              value={isRdf ? sparql : cypher}
              onChange={(e) => (isRdf ? setSparql : setCypher)(e.target.value)}
            />
          </label>
          <Button
            disabled={!available || a.busy}
            onClick={() =>
              void a.run(async () => {
                setRows(null);
                setRows(
                  (
                    await api<{ rows: Row[] }>(
                      url + (isRdf ? "/sparql" : "/cypher"),
                      "POST",
                      { query: isRdf ? sparql : cypher },
                    )
                  ).rows,
                );
              })
            }
          >
            Execute query
          </Button>
          {rows && <Rows rows={rows} />}
        </section>
      )}
      {a.feedback}
      {selected && tab === "Ask Data" && (
        <Inspector
          readOnly
          v={v}
          url={url}
          id={selected}
          close={() => select("")}
          open={select}
        />
      )}
    </>
  );
}
