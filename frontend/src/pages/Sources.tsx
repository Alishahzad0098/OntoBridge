import { useState } from "react";
import {
  Braces,
  Cable,
  Database,
  Flame,
  Layers3,
  Leaf,
  Plus,
  Server,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "../components/ui/button";
import {
  Empty,
  Heading,
  QueryStatus,
  State,
  useAction,
  useData,
} from "../components/shared";
import { Preview } from "../components/Preview";
import { api, type Source, type Job } from "../lib/api";

const adapters = [
  ["sqlite", "SQLite", Database, 0],
  ["postgresql", "PostgreSQL", Layers3, 5432],
  ["mysql", "MySQL", Server, 3306],
  ["mssql", "SQL Server", Braces, 1433],
  ["mongodb", "MongoDB", Leaf, 27017],
  ["firestore", "Firestore", Flame, 0],
] as const;
type Adapter = (typeof adapters)[number];
function Connect({
  adapter,
  base,
  close,
}: {
  adapter: Adapter;
  base: string;
  close: () => void;
}) {
  const [kind, label, , port] = adapter,
    a = useAction();
  const [form, setForm] = useState({
    kind,
    name: "",
    path: "",
    host: "127.0.0.1",
    port: Number(port) || 5432,
    database: "",
    username: "",
    password: "",
  });
  function field(
    key: "name" | "path" | "host" | "database" | "username" | "password",
    label: string,
    required = true,
    placeholder = "",
  ) {
    return (
      <label>
        {label}
        <input
          type={key === "password" ? "password" : "text"}
          value={form[key]}
          required={required}
          placeholder={placeholder}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        />
      </label>
    );
  }
  return (
    <section className="panel pad">
      <div className="split">
        <h2>Connect {label}</h2>
        <Button variant="ghost" aria-label="Close form" onClick={close}>
          <X size={16} />
        </Button>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void a.run(async () => {
            await api(base + "/connections", "POST", form);
            close();
          });
        }}
      >
        {field("name", "Connection name")}
        {kind === "sqlite" ? (
          field(
            "path",
            "SQLite file under configured source folder",
            true,
            "education/education.sqlite",
          )
        ) : kind === "firestore" ? (
          <>
            {field("database", "Allowed Google Cloud project ID")}
            <p>Uses the server’s application default credentials.</p>
          </>
        ) : (
          <>
            <div className="formgrid">
              {field("host", "Allowed IP address")}
              <label>
                Port
                <input
                  type="number"
                  required
                  min={1}
                  max={65535}
                  value={form.port}
                  onChange={(e) => setForm({ ...form, port: +e.target.value })}
                />
              </label>
            </div>
            {field("database", "Database name")}
            <div className="formgrid">
              {field("username", "Read-only username", false)}
              {field("password", "Password", false)}
            </div>
          </>
        )}
        {a.feedback}
        <div className="actions">
          <Button disabled={a.busy}>
            <Plus size={16} />
            Save connection
          </Button>
          <Button
            variant="outline"
            disabled={a.busy}
            type="button"
            onClick={() =>
              void a.run(async () => {
                await api(base + "/connections/test", "POST", form);
                return "Connection successful.";
              })
            }
          >
            <Cable size={16} />
            Test connection
          </Button>
        </div>
      </form>
    </section>
  );
}
function Importer({
  s,
  base,
  defaultLimit,
  close,
}: {
  s: Source;
  base: string;
  defaultLimit: number;
  close: () => void;
}) {
  const path = base + "/connections/" + s.id,
    q = useData<Record<string, object>>(path + "/schema"),
    a = useAction();
  const [tables, setTables] = useState<string[]>([]),
    [limit, setLimit] = useState(defaultLimit),
    [offset, setOffset] = useState(0),
    [preview, setPreview] = useState<unknown>(null);
  return (
    <section className="panel pad">
      <div className="split">
        <h2>Import from {s.name}</h2>
        <Button variant="ghost" onClick={close} aria-label="Close import">
          <X size={16} />
        </Button>
      </div>
      <QueryStatus q={q} />
      {q.data && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void a.run(async () => {
              const j = await api<Job>(path + "/import", "POST", {
                tables,
                limit,
                offset,
              });
              if (j.status === "failed") throw Error(j.error);
              return "Snapshot saved.";
            });
          }}
        >
          <h3>Tables or collections</h3>
          {Object.entries(q.data).map(([name, data]) => (
            <div className="schemarow" key={name}>
              <label className="check">
                <input
                  type="checkbox"
                  checked={tables.includes(name)}
                  onChange={(e) =>
                    setTables(
                      e.target.checked
                        ? [...tables, name]
                        : tables.filter((n) => n !== name),
                    )
                  }
                />
                {name}
              </label>
              <details>
                <summary>Schema</summary>
                <pre>{JSON.stringify(data, null, 2)}</pre>
              </details>
              <Button
                type="button"
                variant="ghost"
                disabled={a.busy}
                onClick={() =>
                  void a.run(async () => {
                    setPreview(
                      await api(
                        path +
                          "/records?table=" +
                          encodeURIComponent(name) +
                          "&limit=" +
                          Math.min(limit, 100) +
                          "&offset=" +
                          offset,
                      ),
                    );
                  })
                }
              >
                Preview rows
              </Button>
            </div>
          ))}
          <div className="formgrid">
            <label>
              Records per table
              <input
                type="number"
                required
                min={1}
                max={1000}
                value={limit}
                onChange={(e) => setLimit(+e.target.value)}
              />
            </label>
            <label>
              Starting offset
              <input
                type="number"
                required
                min={0}
                max={1000000}
                value={offset}
                onChange={(e) => setOffset(+e.target.value)}
              />
            </label>
          </div>
          <p>
            Each successful import replaces this connection’s saved snapshot.
          </p>
          <Button disabled={a.busy || !tables.length}>Import selection</Button>
        </form>
      )}
      {a.feedback}
      {preview !== null && <pre>{JSON.stringify(preview, null, 2)}</pre>}
    </section>
  );
}
export function Sources({ base, limit }: { base: string; limit: number }) {
  const q = useData<Source[]>(base + "/sources"),
    a = useAction(),
    [adapter, setAdapter] = useState<Adapter | null>(null),
    [inspect, setInspect] = useState<Source | null>(null),
    [preview, setPreview] = useState<Source | null>(null);
  const sources = q.data?.filter((s) => s.kind === "database");
  return (
    <>
      <Heading eyebrow="INGESTION" title="Data sources" />
      <div className="sectionhead">
        <h2>Connect a database</h2>
      </div>
      <div className="adapters">
        {adapters.map((item, i) => {
          const [key, label, Icon] = item;
          return (
            <button
              key={key}
              onClick={() => setAdapter(item)}
              className={adapter?.[0] === key ? "chosen" : ""}
            >
              <span
                className={
                  "tile " +
                  ["violet", "blue", "amber", "violet", "teal", "amber"][i]
                }
              >
                <Icon />
              </span>
              <strong>{label}</strong>
              <Plus size={16} />
            </button>
          );
        })}
      </div>
      {adapter && (
        <Connect
          key={adapter[0]}
          base={base}
          adapter={adapter}
          close={() => setAdapter(null)}
        />
      )}
      <section className="panel">
        <div className="panelhead">
          <h2>Saved connections</h2>
        </div>
        <QueryStatus q={q} />
        {sources?.length === 0 && (
          <Empty>Select a connector above to add a data source.</Empty>
        )}
        {sources?.map((s) => (
          <div className="source-row" key={s.id}>
            <span className="tile violet">
              <Database />
            </span>
            <div>
              <strong>{s.name}</strong>
              <p>{s.adapter}</p>
            </div>
            <State status={s.status} />
            <div className="row-actions">
              <Button
                variant="ghost"
                disabled={a.busy}
                onClick={() =>
                  void a.run(async () => {
                    await api(base + "/connections/" + s.id + "/test", "POST");
                    return "Connection successful.";
                  })
                }
              >
                Test
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  setInspect(s);
                  setPreview(null);
                }}
              >
                Schema & import
              </Button>
              {s.status !== "ready" && (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setPreview(s);
                    setInspect(null);
                  }}
                >
                  Snapshot
                </Button>
              )}
              <Button
                variant="ghost"
                disabled={a.busy}
                aria-label={"Delete " + s.name}
                onClick={() => {
                  if (
                    confirm(
                      "Remove connection and saved snapshot? Existing ontology versions retain their captured evidence.",
                    )
                  )
                    void a.run(async () => {
                      await api(base + "/sources/" + s.id, "DELETE");
                      setInspect(null);
                      setPreview(null);
                    });
                }}
              >
                <Trash2 size={16} />
              </Button>
            </div>
          </div>
        ))}
      </section>
      {a.feedback}
      {inspect && (
        <Importer
          key={inspect.id}
          s={inspect}
          base={base}
          defaultLimit={limit}
          close={() => setInspect(null)}
        />
      )}
      {preview && (
        <Preview
          key={preview.id}
          base={base}
          s={preview}
          close={() => setPreview(null)}
        />
      )}
    </>
  );
}
