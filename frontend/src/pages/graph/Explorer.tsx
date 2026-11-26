import { useEffect, useRef, useState } from "react";
import cytoscape, { type Core, type LayoutOptions } from "cytoscape";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import {
  Download,
  Expand,
  Focus,
  GitFork,
  Minus,
  Plus,
  RotateCcw,
} from "lucide-react";
import { api } from "../../lib/api";
import { Button } from "../../components/ui/button";
import { QueryStatus, useAction } from "../../components/shared";
import { Inspector } from "../ontology/Content";
import { type Version, versionName } from "../ontology/types";

const palette: Record<string, [string, cytoscape.Css.NodeShape]> = {
  Term: ["#669dff", "ellipse"],
  Mapping: ["#a68bef", "round-rectangle"],
  Relation: ["#83cde8", "diamond"],
  Constraint: ["#eea864", "hexagon"],
  Evidence: ["#5bceab", "round-triangle"],
  Source: ["#9caac1", "barrel"],
  Location: ["#a7b7cc", "rectangle"],
};
const modes = [
  ["semantic", "Semantic graph"],
  ["concept", "Concept graph"],
  ["mapping", "Source mapping"],
  ["evidence", "Evidence graph"],
];
type Element = {
  id: string;
  label: string;
  kind: string;
  verification_status: string;
  confidence: string;
  source_ids: string[];
  location?: object;
  source?: string;
  target?: string;
  record_id?: string;
};
export type GraphPage = {
  nodes: Element[];
  edges: Element[];
  total: number;
  next: number | null;
  adapter: string;
  sync_status: string;
  neo4j_configured: boolean;
  notice: string | null;
  sources: Record<string, string>;
  stats: { nodes: number; edges: number };
};
function arrange(c: Core, layout: string) {
  c.layout({
    name: layout,
    animate: false,
    padding: 38,
    ...(layout === "cose"
      ? {
          nodeRepulsion: () => 125000,
          idealEdgeLength: () => 90,
          numIter: 330,
          randomize: true,
        }
      : {}),
    ...(layout === "breadthfirst"
      ? { directed: true, spacingFactor: 1.25 }
      : {}),
  } as LayoutOptions).run();
}
export function Explorer({ url, v }: { url: string; v: Version }) {
  const [mode, setMode] = useState("semantic"),
    [search, setSearch] = useState(""),
    [focus, setFocus] = useState(""),
    [target, setTarget] = useState(""),
    [kind, setKind] = useState(""),
    [source, setSource] = useState(""),
    [status, setStatus] = useState(""),
    [confidence, setConfidence] = useState(""),
    [layout, setLayout] = useState("cose"),
    [labels, setLabels] = useState(false),
    [selected, setSelected] = useState("");
  const host = useRef<HTMLDivElement>(null),
    shell = useRef<HTMLDivElement>(null),
    cy = useRef<Core | null>(null),
    a = useAction();
  const params = new URLSearchParams({
    mode,
    kinds: kind,
    source,
    verification: status,
    confidence,
    focus,
    target,
    limit: "60",
  });
  const q = useInfiniteQuery({
    queryKey: [url, "graph", params.toString(), v.revision],
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      api<GraphPage>(url + "/graph?" + params + "&offset=" + pageParam),
    getNextPageParam: (last) => last.next ?? undefined,
  });
  const found = useQuery({
    queryKey: [url, "nodeSearch", search, mode],
    enabled: search.trim().length > 0,
    queryFn: () =>
      api<GraphPage>(
        url +
          "/graph?mode=" +
          mode +
          "&q=" +
          encodeURIComponent(search) +
          "&limit=10",
      ),
  });
  const first = q.data?.pages[0],
    pages = q.data?.pages;
  const nodes = pages?.flatMap((x) => x.nodes) || [],
    node = nodes.find((x) => x.id === selected);
  const derived = useQuery({
    queryKey: [url, "reason", selected, v.revision],
    enabled: node?.kind === "Term",
    queryFn: () =>
      api<object[]>(url + "/reasoning?term=" + encodeURIComponent(selected)),
  });
  useEffect(() => {
    if (!host.current) return;
    const c = cytoscape({
      container: host.current,
      elements: [],
      minZoom: 0.08,
      maxZoom: 4,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            color: "#dbe8fc",
            "font-size": 10,
            "text-margin-y": 4,
            "text-valign": "bottom",
            "text-wrap": "ellipsis",
            "text-max-width": "105px",
            "border-color": "#d7e2ff",
            "border-width": 1,
            width: 20,
            height: 20,
            "text-background-color": "#141d32",
            "text-background-opacity": 0.84,
            "text-background-padding": "2px",
          },
        },
        ...Object.entries(palette).map(([k, [color, shape]]) => ({
          selector: 'node[kind = "' + k + '"]',
          style: { "background-color": color, shape },
        })),
        {
          selector: "edge",
          style: {
            width: 1.3,
            "line-color": "#586780",
            "target-arrow-color": "#70809d",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            "font-size": 9,
            color: "#b8c4d8",
            "text-rotation": "autorotate",
            "text-background-color": "#11182a",
            "text-background-opacity": 0.9,
          },
        },
        {
          selector:
            'edge[verification_status = "proposed"],edge[verification_status = "inferred"]',
          style: { "line-style": "dashed", "line-color": "#a58bcb" },
        },
        {
          selector: ":selected",
          style: {
            "border-color": "#fff",
            "border-width": 4,
            "line-color": "#e2cbff",
            "target-arrow-color": "#e2cbff",
          },
        },
      ],
    });
    cy.current = c;
    c.on("tap", "node", (e) => setSelected(e.target.id()));
    c.on("tap", "edge", (e) => setSelected(e.target.data("record_id")));
    const resize = new ResizeObserver(() => c.resize());
    resize.observe(host.current);
    return () => {
      resize.disconnect();
      c.destroy();
      cy.current = null;
    };
  }, []);
  useEffect(() => {
    const c = cy.current;
    if (!c) return;
    const elements = (pages || [])
      .flatMap((p) => [...p.nodes, ...p.edges])
      .map((data) => ({ data }));
    c.batch(() => {
      c.elements().remove();
      c.add(elements);
    });
    if (elements.length) arrange(c, layout);
  }, [pages, layout]);
  useEffect(() => {
    cy.current
      ?.style()
      .selector("edge")
      .style("label", labels ? "data(label)" : "")
      .update();
  }, [labels, pages]);
  function reset() {
    setFocus("");
    setTarget("");
    setKind("");
    setSource("");
    setStatus("");
    setConfidence("");
    setSearch("");
    setSelected("");
    setLayout("cose");
    cy.current?.fit(undefined, 40);
  }
  function select(id: string) {
    setSelected(id);
    setFocus(id);
    setTarget("");
    setSearch("");
  }
  return (
    <>
      <div className="studio-tabs graph-modes">
        {modes.map(([k, label]) => (
          <button
            key={k}
            aria-pressed={mode === k}
            onClick={() => {
              setMode(k);
              reset();
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <section className="panel graph-shell" ref={shell}>
        <div className="graphbar">
          <span className="tile violet">
            <GitFork />
          </span>
          <div>
            <h2>{modes.find((x) => x[0] === mode)?.[1]}</h2>
            <p>
              {versionName(v)} · {first?.adapter || "Loading graph"}
            </p>
          </div>
          <div className="row-actions">
            <select
              aria-label="Graph layout"
              value={layout}
              onChange={(e) => setLayout(e.target.value)}
            >
              <option value="cose">Force-directed</option>
              <option value="breadthfirst">Hierarchical</option>
              <option value="circle">Circular</option>
            </select>
            <button
              className="icon"
              title="Fullscreen"
              aria-label="Fullscreen"
              onClick={() => {
                if (document.fullscreenElement) void document.exitFullscreen();
                else void shell.current?.requestFullscreen();
              }}
            >
              <Expand size={17} />
            </button>
            <a
              className="icon"
              href={"/api" + url + "/graph/export"}
              download
              title="Export full graph JSON"
            >
              <Download size={17} />
            </a>
          </div>
        </div>
        <div className="graph-controls">
          <label>
            Find a node
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Name or semantic ID"
            />
          </label>
          <label>
            Record type
            <select value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">All types</option>
              {Object.keys(palette).map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            Source
            <select value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">All sources</option>
              {Object.entries(first?.sources || {}).map(([id, name]) => (
                <option value={id} key={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <details>
            <summary>More filters</summary>
            <label>
              Verification
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                {[
                  "",
                  "direct",
                  "structural",
                  "verified",
                  "proposed",
                  "inferred",
                  "rejected",
                ].map((x) => (
                  <option key={x} value={x}>
                    {x || "Any"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Confidence
              <select
                value={confidence}
                onChange={(e) => setConfidence(e.target.value)}
              >
                {[
                  "",
                  "direct observation",
                  "structural inference",
                  "lexical match",
                  "AI estimate",
                  "human assessment",
                  "unspecified",
                ].map((x) => (
                  <option key={x} value={x}>
                    {x || "Any"}
                  </option>
                ))}
              </select>
            </label>
          </details>
        </div>
        {search && (
          <div className="graph-results">
            {found.data?.nodes.map((n) => (
              <button key={n.id} onClick={() => select(n.id)}>
                {n.label} · {n.kind}
              </button>
            ))}
            {found.data && !found.data.nodes.length && (
              <p>No matching nodes.</p>
            )}
          </div>
        )}
        <QueryStatus q={q} />
        <div className="graph-surface">
          <div
            className="cy-host"
            ref={host}
            aria-label="Interactive ontology graph"
          />
          {first && !nodes.length && (
            <span className="graph-empty">
              No connected records match this view.
            </span>
          )}
          <div className="graph-tools">
            {[
              [
                Plus,
                "Zoom in",
                () => cy.current?.zoom((cy.current?.zoom() || 1) * 1.2),
              ],
              [
                Minus,
                "Zoom out",
                () => cy.current?.zoom((cy.current?.zoom() || 1) / 1.2),
              ],
              [Focus, "Fit graph", () => cy.current?.fit(undefined, 35)],
              [RotateCcw, "Reset graph", reset],
            ].map(([Icon, label, fn]) => {
              const I = Icon as typeof Plus;
              return (
                <button
                  key={String(label)}
                  className="icon"
                  title={String(label)}
                  aria-label={String(label)}
                  onClick={fn as () => void}
                >
                  <I size={16} />
                </button>
              );
            })}
          </div>
        </div>
        <div className="graph-footer">
          {Object.entries(palette).map(([k, [c]]) => (
            <span key={k}>
              <i style={{ background: c }} />
              {k}
            </span>
          ))}
          <label className="check">
            <input
              type="checkbox"
              checked={labels}
              onChange={(e) => setLabels(e.target.checked)}
            />
            Edge labels
          </label>
        </div>
      </section>
      {first && (
        <section className="panel pad">
          <div className="split">
            <p>
              {nodes.length} of {first.total} nodes · {first.stats.edges} edges
              in view
            </p>
            {q.hasNextPage && (
              <Button variant="outline" onClick={() => q.fetchNextPage()}>
                Load more nodes
              </Button>
            )}
          </div>
          <label>
            Inspect a loaded node
            <select
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
            >
              <option value="">Choose a record</option>
              {nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.label} · {n.kind}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <div className="actions">
              <Button variant="outline" onClick={() => select(selected)}>
                Expand neighborhood
              </Button>
              <label>
                Path to node
                <select
                  value={target}
                  onChange={(e) => {
                    setFocus(selected);
                    setTarget(e.target.value);
                  }}
                >
                  <option value="">Choose destination</option>
                  {nodes
                    .filter((n) => n.id !== selected)
                    .map((n) => (
                      <option key={n.id} value={n.id}>
                        {n.label}
                      </option>
                    ))}
                </select>
              </label>
            </div>
          )}
          <details>
            <summary>Graph synchronization · {first.sync_status}</summary>
            <p>
              {first.notice ||
                (first.neo4j_configured
                  ? "Synchronize this version to use Neo4j."
                  : "Local NetworkX projection. Neo4j is optional.")}
            </p>
            {first.neo4j_configured && (
              <div className="actions">
                <Button
                  disabled={a.busy}
                  onClick={() =>
                    void a.run(async () => {
                      const r = await api<{
                        status: string;
                        error: string | null;
                      }>(url + "/graph/sync", "POST");
                      return r.error || r.status;
                    })
                  }
                >
                  Synchronize / retry
                </Button>
                <Button
                  variant="outline"
                  disabled={a.busy}
                  onClick={() => {
                    if (confirm("Delete only this version’s Neo4j projection?"))
                      void a.run(async () => {
                        const r = await api<{
                          status: string;
                          error: string | null;
                        }>(url + "/graph/sync", "DELETE");
                        return r.error || r.status;
                      });
                  }}
                >
                  Delete projection
                </Button>
              </div>
            )}
            {a.feedback}
          </details>
        </section>
      )}
      {selected &&
        (node?.kind === "Source" || node?.kind === "Location" ? (
          <section className="panel pad">
            <h2>{node.label}</h2>
            <pre>{JSON.stringify(node.location, null, 2)}</pre>
          </section>
        ) : (
          <Inspector
            readOnly
            key={selected}
            id={selected}
            v={v}
            url={url}
            close={() => setSelected("")}
            open={setSelected}
          />
        ))}
      {derived.data && node?.kind === "Term" && (
        <details className="panel pad">
          <summary>
            Reasoning and supporting premises ({derived.data.length})
          </summary>
          <pre>{JSON.stringify(derived.data, null, 2)}</pre>
        </details>
      )}
    </>
  );
}
