import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, Search, X } from "lucide-react";
import { Button } from "../../components/ui/button";
import { QueryStatus, useAction, useData } from "../../components/shared";
import { api } from "../../lib/api";
import {
  editable,
  families,
  type Family,
  type Manifest,
  type Resolution,
  type Summary,
  type Version,
} from "./types";

export function Inspector({
  url,
  id,
  v,
  close,
  readOnly = false,
  open,
}: {
  url: string;
  id: string;
  v: Version;
  close: () => void;
  readOnly?: boolean;
  open: (id: string) => void;
}) {
  const q = useQuery({
    queryKey: [url, "resolve", id, v.revision],
    queryFn: () =>
      api<Resolution>(url + "/resolve", "POST", {
        ids: [id],
        depth: 1,
        limit: 100,
        include_rejected: true,
      }),
  });
  const a = useAction(),
    [editing, setEditing] = useState(false),
    [patch, setPatch] = useState("");
  const all = q.data ? families.flatMap((k) => q.data!.records[k]) : [],
    r = all.find((x) => x.id === id),
    family = families.find((k) => q.data?.records[k].some((x) => x.id === id));
  function review(action: string, changes: object = {}) {
    void a.run(async () => {
      await api(url + "/review", "PATCH", {
        revision: v.revision,
        record_id: id,
        action,
        patch: changes,
      });
      setEditing(false);
      return "Review saved.";
    });
  }
  const check = useQuery({
    queryKey: [url, "evidence", id],
    enabled: family === "evidence",
    queryFn: () =>
      api<{ matches_captured_source: boolean; current_source: string }>(
        url + "/evidence/" + id,
      ),
  });
  const [showPassage, setShowPassage] = useState(false);
  const passage = useQuery({
    queryKey: [url, id, "passage"],
    enabled: family === "evidence" && showPassage,
    queryFn: () =>
      api<{ text: string; truncated: boolean }>(
        url + "/evidence/" + id + "/passage",
      ),
  });
  return (
    <aside className="panel inspector">
      <div className="panelhead">
        <div>
          <small>SEMANTIC RECORD</small>
          <h2>{r?.name || "Record details"}</h2>
        </div>
        <Button variant="ghost" onClick={close} aria-label="Close detail">
          <X size={17} />
        </Button>
      </div>
      <div className="pad">
        <QueryStatus q={q} />
        {r && (
          <>
            <div className="actions">
              <span className="state">{r.verification_status}</span>
              <span className="state">{r.review_status}</span>
            </div>
            <p>{r.definition || r.excerpt || r.description}</p>
            {r.aliases?.length ? <p>Aliases · {r.aliases.join(", ")}</p> : null}
            <p>
              {v.number === null ? v.status : "ontology_v" + v.number} ·{" "}
              {r.domain} · {r.semantic_type || family}
            </p>
            <p>Confidence basis · {r.confidence}</p>
            {family === "evidence" && (
              <>
                <QueryStatus q={check} />
                <Button
                  variant="outline"
                  onClick={() => setShowPassage(!showPassage)}
                >
                  {showPassage ? "Hide" : "Inspect"} captured passage
                </Button>
                {showPassage && (
                  <>
                    <QueryStatus q={passage} />
                    {passage.data && (
                      <pre>
                        {passage.data.text}
                        {passage.data.truncated ? "…" : ""}
                      </pre>
                    )}
                  </>
                )}
                {check.data && (
                  <p>
                    Captured evidence ·{" "}
                    {check.data.matches_captured_source ? "matches" : "changed"}
                    <br />
                    Current source · {check.data.current_source}
                  </p>
                )}
              </>
            )}
            {family === "mappings" && (
              <div>
                <h3>Physical location</h3>
                <p>
                  {[
                    r.table_name,
                    r.collection_name,
                    ...((r.column_names as string[]) || []),
                    ...((r.field_paths as string[]) || []),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                <code>{String(r.source_id)}</code>
              </div>
            )}
            {family === "constraints" && (
              <div>
                <h3>Rule</h3>
                <pre>{JSON.stringify(r.structured_rule, null, 2)}</pre>
              </div>
            )}
            {families.map((k) => {
              const linked = q.data!.records[k].filter((x) => x.id !== id);
              return (
                linked.length > 0 && (
                  <div className="linked" key={k}>
                    <h3>{k}</h3>
                    {linked.map((x) => (
                      <button key={x.id} onClick={() => open(x.id)}>
                        {x.name}
                        <span>
                          {x.excerpt?.slice(0, 150) ||
                            x.description?.slice(0, 100) ||
                            x.verification_status}
                        </span>
                      </button>
                    ))}
                  </div>
                )
              );
            })}
            {q.data?.truncated && (
              <p>
                Result limit reached. Open a linked record to explore further.
              </p>
            )}
            <details>
              <summary>Full record and provenance</summary>
              <pre>{JSON.stringify(r, null, 2)}</pre>
            </details>
            {!readOnly && editable(v) && family !== "evidence" && (
              <>
                <h3>Review assertion</h3>
                <div className="actions">
                  <Button disabled={a.busy} onClick={() => review("approve")}>
                    <Check size={15} />
                    Approve
                  </Button>
                  <Button
                    variant="outline"
                    disabled={a.busy}
                    onClick={() => review("reject")}
                  >
                    Reject
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      const fields =
                        family === "terms"
                          ? ["definition", "aliases"]
                          : family === "mappings"
                            ? [
                                "description",
                                "target_term_id",
                                "aggregation",
                                "filter_conditions",
                                "join_specification",
                              ]
                            : family === "constraints"
                              ? ["description", "structured_rule"]
                              : [
                                  "description",
                                  "relation_type",
                                  "target_term_id",
                                ];
                      setPatch(
                        JSON.stringify(
                          Object.fromEntries(
                            fields
                              .filter((f) => r[f] !== undefined)
                              .map((f) => [f, r[f]]),
                          ),
                          null,
                          2,
                        ),
                      );
                      setEditing(!editing);
                    }}
                  >
                    Edit
                  </Button>
                </div>
                {editing && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void a.run(async () => {
                        let value;
                        try {
                          value = JSON.parse(patch);
                        } catch {
                          throw Error("Enter valid JSON.");
                        }
                        await api(url + "/review", "PATCH", {
                          revision: v.revision,
                          record_id: id,
                          action: "edit",
                          patch: value,
                        });
                        setEditing(false);
                        return "Edit saved for review.";
                      });
                    }}
                  >
                    <label>
                      Editable fields
                      <textarea
                        rows={8}
                        value={patch}
                        onChange={(e) => setPatch(e.target.value)}
                      />
                    </label>
                    <Button disabled={a.busy}>Save edit</Button>
                  </form>
                )}
              </>
            )}
            {a.feedback}
          </>
        )}
      </div>
    </aside>
  );
}
export function Content({
  url,
  v,
  manifest,
  selected,
  select,
}: {
  url: string;
  v: Version;
  manifest: Manifest;
  selected: string;
  select: (id: string) => void;
}) {
  const [family, setFamily] = useState<Family>("terms"),
    [term, setTerm] = useState(""),
    [page, setPage] = useState(0),
    [domain, setDomain] = useState(""),
    [type, setType] = useState("");
  const params = new URLSearchParams({
    family,
    q: term,
    offset: String(page * 12),
    limit: "12",
    domain,
    semantic_type: type,
    include_rejected: "true",
  });
  const q = useData<{ total: number; items: Summary[] }>(
    url + "/browse?" + params,
  );
  return (
    <>
      <div className="semantic-metrics">
        {families.map((k, i) => (
          <button
            key={k}
            className={family === k ? "chosen" : ""}
            onClick={() => {
              setFamily(k);
              setPage(0);
              setType("");
              select("");
            }}
          >
            <span className={"metric-dot md" + i} />
            <strong>{manifest.counts[k]}</strong>
            <span>{k}</span>
          </button>
        ))}
      </div>
      <div className={selected ? "semantic-grid" : ""}>
        <section className="panel">
          <div className="panelhead">
            <h2 className="capitalize">{family}</h2>
            <span>{q.data?.total ?? 0} results</span>
          </div>
          <div className="filters">
            <label>
              <Search size={14} />
              Search
              <input
                aria-label="Search semantics"
                value={term}
                onChange={(e) => {
                  setTerm(e.target.value);
                  setPage(0);
                }}
              />
            </label>
            <details>
              <summary>Filters</summary>
              <label>
                Domain
                <input
                  value={domain}
                  onChange={(e) => {
                    setDomain(e.target.value);
                    setPage(0);
                  }}
                />
              </label>
              {family === "terms" && (
                <label>
                  Semantic type
                  <input
                    value={type}
                    onChange={(e) => {
                      setType(e.target.value);
                      setPage(0);
                    }}
                  />
                </label>
              )}
            </details>
          </div>
          <QueryStatus q={q} />
          {q.data?.items.map((r) => (
            <button
              className={"sem-row " + (selected === r.id ? "chosen" : "")}
              key={r.id}
              onClick={() => select(r.id)}
            >
              <div>
                <strong>{r.name}</strong>
                <p>{r.summary || r.type}</p>
              </div>
              <span className="state">{r.verification_status}</span>
            </button>
          ))}
          {q.data && !q.data.items.length && (
            <p className="pad">No matching records.</p>
          )}
          <div className="pager">
            <Button
              variant="ghost"
              disabled={!page}
              onClick={() => setPage(page - 1)}
            >
              <ArrowLeft size={15} />
              Previous
            </Button>
            <span>{page + 1}</span>
            <Button
              variant="ghost"
              disabled={!q.data || (page + 1) * 12 >= q.data.total}
              onClick={() => setPage(page + 1)}
            >
              Next
              <ArrowRight size={15} />
            </Button>
          </div>
        </section>
        {selected && (
          <Inspector
            key={selected}
            id={selected}
            v={v}
            url={url}
            close={() => select("")}
            open={select}
          />
        )}
      </div>
    </>
  );
}
