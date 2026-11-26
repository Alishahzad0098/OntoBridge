import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "../../components/ui/button";
import { QueryStatus, useAction, useData } from "../../components/shared";
import { api } from "../../lib/api";
import {
  families,
  type Family,
  type RecordData,
  type Resolution,
  type Summary,
  type Version,
} from "../ontology/types";

const defaults: Record<Family, object> = {
  terms: {
    name: "",
    definition: "",
    semantic_type: "concept",
    aliases: [],
    properties: {},
  },
  mappings: {
    name: "",
    term_id: "",
    source_id: "",
    source_type: "database",
    mapping_type: "table",
    table_name: "",
  },
  relations: {
    name: "",
    source_term_id: "",
    target_term_id: "",
    relation_type: "associated_with",
  },
  constraints: {
    name: "",
    description: "",
    applicable_term_ids: [],
    applicable_mapping_ids: [],
    constraint_type: "business_rule",
    structured_rule: { operation: "interpret" },
  },
  evidence: {},
};
const system = new Set([
  "id",
  "workspace_id",
  "created_at",
  "created_by",
  "reviewed_at",
  "reviewed_by",
  "verification_status",
  "review_status",
  "confidence",
  "evidence_ids",
]);
type Anchor = { source_id: string; label: string; locator: object };
function Form({
  row,
  family,
  url,
  v,
  choose,
}: {
  row?: RecordData;
  family: Family;
  url: string;
  v: Version;
  choose: (id: string) => void;
}) {
  const data = row
    ? Object.fromEntries(Object.entries(row).filter(([k]) => !system.has(k)))
    : defaults[family];
  const [name, setName] = useState(row?.name || ""),
    [desc, setDesc] = useState(
      String(row?.definition || row?.description || ""),
    ),
    [extra, setExtra] = useState(
      JSON.stringify(
        Object.fromEntries(
          Object.entries(data).filter(
            ([k]) => !["name", "description", "definition"].includes(k),
          ),
        ),
        null,
        2,
      ),
    );
  const [ids, setIds] = useState<string[]>(row?.evidence_ids || []),
    [anchor, setAnchor] = useState(0),
    [quote, setQuote] = useState(row?.excerpt || "");
  const [lookup, setLookup] = useState(""),
    [group, setGroup] = useState<Family>("evidence"),
    [field, setField] = useState("");
  const found = useData<{ items: Summary[] }>(
    url +
      "/browse?family=" +
      group +
      "&q=" +
      encodeURIComponent(lookup) +
      "&limit=25",
  );
  const anchors = useQuery({
    queryKey: [url, "anchors"],
    enabled: family === "evidence",
    queryFn: () => api<Anchor[]>(url + "/anchors"),
  });
  const a = useAction();
  function save(action: string) {
    void a.run(async () => {
      let values: object = {};
      if (action !== "delete" && family === "evidence") {
        const at = anchors.data?.[anchor];
        if (!at) throw Error("Choose a captured source anchor.");
        values = {
          source_id: at.source_id,
          locator: at.locator,
          excerpt: quote || undefined,
        };
      } else if (action !== "delete") {
        const info = JSON.parse(extra);
        values = {
          ...info,
          name,
          [family === "terms" ? "definition" : "description"]: desc,
          evidence_ids: ids,
        };
      }
      const result = await api<{ version_id: string }>(url + "/edit", "POST", {
        revision: v.revision,
        record_id: row?.id || "",
        family,
        action,
        values,
      });
      choose(result.version_id);
      return "Draft saved.";
    });
  }
  return (
    <section className="panel pad">
      <h2>{row ? "Edit record" : "Create record"}</h2>
      <p>
        {v.status === "draft"
          ? "Changes are saved to this draft."
          : "Saving creates a separate draft."}
      </p>
      {family === "evidence" ? (
        <>
          <label>
            Captured source anchor
            <select value={anchor} onChange={(e) => setAnchor(+e.target.value)}>
              {anchors.data?.map((x, i) => (
                <option key={i} value={i}>
                  {x.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Exact excerpt
            <textarea
              value={quote}
              onChange={(e) => setQuote(e.target.value)}
              placeholder="Leave blank to use the source excerpt"
            />
          </label>
        </>
      ) : (
        <>
          <label>
            Record name
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label>
            {family === "terms" ? "Definition" : "Description"}
            <textarea value={desc} onChange={(e) => setDesc(e.target.value)} />
          </label>
          <label>
            Typed fields
            <textarea
              rows={8}
              value={extra}
              onChange={(e) => setExtra(e.target.value)}
            />
          </label>
          <details open>
            <summary>Reference picker</summary>
            <div className="formgrid">
              <label>
                Reference family
                <select
                  value={group}
                  onChange={(e) => setGroup(e.target.value as Family)}
                >
                  {families.map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label>
                Find record
                <input
                  value={lookup}
                  onChange={(e) => setLookup(e.target.value)}
                />
              </label>
            </div>
            {group !== "evidence" && (
              <label>
                Target reference field
                <select
                  value={field}
                  onChange={(e) => setField(e.target.value)}
                >
                  <option value="">Choose field</option>
                  {[
                    "term_id",
                    "target_term_id",
                    "source_term_id",
                    "applicable_term_ids",
                    "applicable_mapping_ids",
                    "mapping_ids",
                  ].map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
            )}
            <div className="ref-picker">
              {found.data?.items.map((item) => (
                <button
                  type="button"
                  key={item.id}
                  aria-pressed={ids.includes(item.id)}
                  onClick={() => {
                    if (group === "evidence")
                      setIds(
                        ids.includes(item.id)
                          ? ids.filter((i) => i !== item.id)
                          : [...ids, item.id],
                      );
                    else if (field)
                      void a.run(async () => {
                        const obj = JSON.parse(extra);
                        obj[field] = field.endsWith("_ids")
                          ? Array.from(
                              new Set([...(obj[field] || []), item.id]),
                            )
                          : item.id;
                        setExtra(JSON.stringify(obj, null, 2));
                      });
                  }}
                >
                  {ids.includes(item.id) ? "✓ " : ""}
                  {item.name}
                </button>
              ))}
            </div>
            <p>{ids.length} supporting evidence records selected</p>
          </details>
        </>
      )}
      {a.feedback}
      <div className="actions">
        <Button
          disabled={a.busy}
          onClick={() => save(row ? "update" : "create")}
        >
          Save to draft
        </Button>
        {row && (
          <Button
            variant="outline"
            disabled={a.busy}
            onClick={() => {
              if (confirm("Remove this record from the draft?")) save("delete");
            }}
          >
            Remove from draft
          </Button>
        )}
      </div>
    </section>
  );
}
export function Editor({
  v,
  url,
  choose,
}: {
  v: Version;
  url: string;
  choose: (id: string) => void;
}) {
  const [family, setFamily] = useState<Family>("terms"),
    [id, setId] = useState(""),
    [q, setQ] = useState(""),
    a = useAction();
  const list = useData<{ items: Summary[] }>(
    url +
      "/browse?include_rejected=true&family=" +
      family +
      "&q=" +
      encodeURIComponent(q) +
      "&limit=100",
  );
  const detail = useQuery({
    queryKey: [url, "editor", id, v.revision],
    enabled: !!id,
    queryFn: () =>
      api<Resolution>(url + "/resolve", "POST", {
        ids: [id],
        depth: 0,
        include_rejected: true,
      }),
  });
  const row = detail.data?.records[family].find((r) => r.id === id);
  return (
    <>
      <div className="studio-tabs">
        {families.map((k) => (
          <button
            aria-pressed={family === k}
            key={k}
            onClick={() => {
              setFamily(k);
              setId("");
            }}
          >
            {k}
          </button>
        ))}
      </div>
      <section className="panel pad">
        <div className="formgrid">
          <label>
            Filter records
            <input value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          <label>
            Record
            <select value={id} onChange={(e) => setId(e.target.value)}>
              <option value="">Create new record</option>
              {list.data?.items.map((r) => (
                <option value={r.id} key={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <QueryStatus q={list} />
      </section>
      {(!id || row) && (
        <Form
          key={id + family + url + v.revision}
          row={row}
          family={family}
          url={url}
          v={v}
          choose={choose}
        />
      )}
      {v.status === "draft" && (
        <section className="panel pad">
          <h2>Draft review</h2>
          <div className="actions">
            <Button
              disabled={a.busy}
              onClick={() =>
                void a.run(async () => {
                  await api(url + "/candidate", "POST", {
                    revision: v.revision,
                  });
                  return "Validated. Publish the candidate in Version history.";
                })
              }
            >
              Validate and submit
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                if (confirm("Reject this draft?"))
                  void a.run(async () => {
                    await api(url + "/reject", "POST", {
                      revision: v.revision,
                    });
                    return "Draft rejected.";
                  });
              }}
            >
              Reject draft
            </Button>
          </div>
          {a.feedback}
        </section>
      )}
    </>
  );
}
