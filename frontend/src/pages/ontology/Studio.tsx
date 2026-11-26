import { lazy, Suspense } from "react";
const Explorer = lazy(() =>
  import("../graph/Explorer").then((m) => ({ default: m.Explorer })),
);
import { Editor } from "../graph/Editor";
import { Playground } from "../graph/Playground";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Boxes, GitBranch, Layers3, Plus, ScanLine } from "lucide-react";
import { Button } from "../../components/ui/button";
import {
  Heading,
  QueryStatus,
  useAction,
  useData,
} from "../../components/shared";
import { api } from "../../lib/api";
import { Content, Inspector } from "./Content";
import { Wizard } from "./Wizard";
import {
  type Manifest,
  type Project,
  type Report,
  type Version,
  versionName,
} from "./types";

export function Studio({
  base,
  workspace,
  validation = false,
  feature,
}: {
  base: string;
  workspace: string;
  validation?: boolean;
  feature?: "Explorer" | "Editor" | "Playground" | "Versions";
}) {
  const root = base + "/ontologies",
    projects = useData<Project[]>(root);
  const [pid, setPid] = useState(""),
    [vid, setVid] = useState(""),
    [wizard, setWizard] = useState(""),
    [tab, setTab] = useState("Content"),
    [selected, setSelected] = useState("");
  const project =
      projects.data?.find((p) => p.id === pid) || projects.data?.[0],
    path = root + "/" + project?.id;
  const versions = useQuery({
    queryKey: [path + "/versions"],
    enabled: !!project,
    queryFn: () => api<Version[]>(path + "/versions"),
    refetchInterval: (q) =>
      q.state.data?.some((v) => ["building", "queued"].includes(v.status))
        ? 650
        : false,
  });
  const v =
      versions.data?.find((x) => x.id === vid) ||
      versions.data?.find((x) => x.id === project?.active) ||
      versions.data?.[0],
    url = path + "/versions/" + v?.id;
  const ready = !!v && ["draft", "candidate", "published"].includes(v.status);
  const manifest = useQuery({
    queryKey: [url + "/manifest"],
    enabled: ready,
    queryFn: () => api<Manifest>(url + "/manifest"),
  });
  const section = validation ? "Validation" : feature || tab;
  function choose(id: string) {
    setVid(id);
    setSelected("");
  }
  return (
    <>
      <Heading
        eyebrow="SEMANTIC WORKSPACE"
        title={
          validation
            ? "Validation center"
            : feature
              ? {
                  Explorer: "Ontology Explorer",
                  Editor: "Ontology Editor",
                  Playground: "Query Playground",
                  Versions: "Version history",
                }[feature]
              : "Ontology Studio"
        }
      >
        <Button onClick={() => setWizard("new")}>
          <Plus size={16} />
          New ontology
        </Button>
      </Heading>
      <QueryStatus q={projects} />
      {wizard && (
        <Wizard
          key={wizard}
          base={base}
          workspace={workspace}
          project={wizard === "rebuild" ? project : undefined}
          defaults={wizard === "rebuild" ? v?.config : undefined}
          close={() => setWizard("")}
          done={(p, id) => {
            setPid(p);
            choose(id);
            setWizard("");
            setTab("Content");
          }}
        />
      )}
      {projects.data && !project && !wizard && (
        <section className="hero studio-hero">
          <div>
            <span className="hero-label">
              <Layers3 size={16} />
              Ontology Studio
            </span>
            <h2>Build your first ontology</h2>
            <p>
              Select imported tables and documents to connect definitions,
              source mappings and evidence in one reviewable version.
            </p>
            <Button onClick={() => setWizard("new")}>
              <Plus size={15} />
              Create ontology
            </Button>
          </div>
          <Boxes size={90} strokeWidth={1} className="studio-symbol" />
        </section>
      )}
      {project && (
        <>
          <section className="panel project-bar">
            <span className="tile violet">
              <Boxes />
            </span>
            <label>
              Ontology
              <select
                aria-label="Ontology"
                value={project.id}
                onChange={(e) => {
                  setPid(e.target.value);
                  choose("");
                  setWizard("");
                }}
              >
                {projects.data?.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Version
              <select
                aria-label="Ontology version"
                value={v?.id || ""}
                onChange={(e) => choose(e.target.value)}
              >
                {versions.data?.map((x) => (
                  <option key={x.id} value={x.id}>
                    {versionName(x)} {project.active === x.id ? "· Active" : ""}
                  </option>
                ))}
              </select>
            </label>
            <Button variant="outline" onClick={() => setWizard("rebuild")}>
              <GitBranch size={15} />
              Build candidate
            </Button>
          </section>
          {project.description && (
            <p className="studio-description">{project.description}</p>
          )}
          <QueryStatus q={versions} />
          {v && (
            <>
              <details className="panel pad" open={!ready}>
                <summary>Generation pipeline · {v.status}</summary>
                <ol className="pipeline">
                  {v.progress.map((p, i) => (
                    <li key={i}>
                      <strong>{p.stage}</strong>
                      <span>{p.detail}</span>
                    </li>
                  ))}
                </ol>
                {v.error && <p className="alert">{v.error}</p>}
                {v.config.effective_workload && (
                  <div>
                    <h3>
                      {v.config.effective_workload.origin === "user"
                        ? "User-supplied workload"
                        : "Generated workload"}
                    </h3>
                    {v.config.effective_workload.questions.map((q, i) => (
                      <p key={i}>{q}</p>
                    ))}
                  </div>
                )}
              </details>
              {ready && (
                <>
                  {!validation && !feature && (
                    <div className="studio-tabs">
                      {["Content", "Validation", "Versions"].map((t) => (
                        <button
                          aria-pressed={t === tab}
                          onClick={() => {
                            setTab(t);
                            setSelected("");
                          }}
                          key={t}
                        >
                          {t}
                        </button>
                      ))}
                    </div>
                  )}
                  <QueryStatus q={manifest} />
                  {section === "Explorer" && (
                    <Suspense
                      fallback={<p role="status">Loading graph explorer…</p>}
                    >
                      <Explorer key={url} url={url} v={v} />
                    </Suspense>
                  )}
                  {section === "Editor" && (
                    <Editor key={url} url={url} v={v} choose={choose} />
                  )}
                  {section === "Playground" && manifest.data && (
                    <Playground
                      key={url}
                      url={url}
                      base={base}
                      v={v}
                      manifest={manifest.data}
                    />
                  )}
                  {section === "Content" && manifest.data && (
                    <Content
                      key={v.id}
                      url={url}
                      v={v}
                      manifest={manifest.data}
                      selected={selected}
                      select={setSelected}
                    />
                  )}
                  {section === "Validation" && (
                    <Validation key={v.id} v={v} url={url} />
                  )}
                  {section === "Versions" && (
                    <Versions
                      key={v.id}
                      path={path}
                      url={url}
                      v={v}
                      all={versions.data || []}
                      project={project}
                      choose={choose}
                    />
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </>
  );
}

function Validation({ v, url }: { v: Version; url: string }) {
  const report = useData<Report>(url + "/validate"),
    [id, setId] = useState(""),
    [page, setPage] = useState(0);
  const a = useAction();
  const issues = [
    ...(report.data?.errors || []),
    ...(report.data?.warnings || []),
  ];
  return (
    <div className={id ? "semantic-grid" : ""}>
      <section className="panel">
        <div className="panelhead">
          <h2>Validation findings</h2>
          <ScanLine size={18} />
        </div>
        <div className="pad">
          <QueryStatus q={report} />
          {report.data && (
            <>
              <strong>
                {report.data.valid ? "Structure valid" : "Structural errors"}
              </strong>
              <p>
                {report.data.errors.length} errors ·{" "}
                {report.data.warnings.length} review findings. Passage matches
                establish provenance. Review inferred meanings separately.
              </p>
            </>
          )}
          {report.data?.sample_checks.length ? (
            <details>
              <summary>
                Bounded sample checks ({report.data.sample_checks.length})
              </summary>
              <pre>{JSON.stringify(report.data.sample_checks, null, 2)}</pre>
            </details>
          ) : null}
          <Button
            variant="outline"
            disabled={a.busy}
            onClick={() =>
              void a.run(async () => {
                const result = await api<{ conforms: boolean }>(url + "/shacl");
                return result.conforms
                  ? "RDF projection conforms to SHACL shapes."
                  : "RDF projection failed its SHACL checks.";
              })
            }
          >
            Check RDF projection
          </Button>
          {a.feedback}
        </div>
        {issues.slice(page * 12, page * 12 + 12).map((x, i) => (
          <button key={i} className="sem-row" onClick={() => setId(x.id)}>
            <div>
              <strong>{x.message}</strong>
              <p>{x.id}</p>
            </div>
          </button>
        ))}
        <div className="pager">
          <Button
            variant="ghost"
            disabled={!page}
            onClick={() => setPage(page - 1)}
          >
            Previous
          </Button>
          <Button
            variant="ghost"
            disabled={(page + 1) * 12 >= issues.length}
            onClick={() => setPage(page + 1)}
          >
            Next
          </Button>
        </div>
      </section>
      {id && (
        <Inspector
          key={id}
          v={v}
          id={id}
          url={url}
          close={() => setId("")}
          open={setId}
        />
      )}
    </div>
  );
}

function Versions({
  path,
  url,
  v,
  all,
  project,
  choose,
}: {
  path: string;
  url: string;
  v: Version;
  all: Version[];
  project: Project;
  choose: (id: string) => void;
}) {
  const a = useAction(),
    [ack, setAck] = useState(false),
    [left, setLeft] = useState(v.parent_id || ""),
    [diff, setDiff] = useState<Record<
      string,
      {
        added: string[];
        removed: string[];
        modified: {
          id: string;
          changes: Record<string, { before: unknown; after: unknown }>;
        }[];
      }
    > | null>(null);
  const recent = all.filter((x) =>
    ["published", "candidate", "draft"].includes(x.status),
  );
  return (
    <>
      <section className="panel pad">
        <div className="split">
          <h2>{versionName(v)}</h2>
          <span className="state">
            {project.active === v.id ? "Active" : v.status}
          </span>
        </div>
        <p>
          Parent ·{" "}
          {all.find((x) => x.id === v.parent_id)
            ? versionName(all.find((x) => x.id === v.parent_id)!)
            : "Initial version"}
        </p>
        {v.digest && <p className="digest">SHA-256 · {v.digest}</p>}
        {v.status === "candidate" && (
          <>
            <label className="check">
              <input
                type="checkbox"
                checked={ack}
                onChange={(e) => setAck(e.target.checked)}
              />
              I reviewed the evidence, proposals and validation findings.
            </label>
            <Button
              disabled={!ack || a.busy}
              onClick={() =>
                void a.run(async () => {
                  await api(url + "/publish", "POST", {
                    reviewed: true,
                    revision: v.revision,
                  });
                  return "Published and active.";
                })
              }
            >
              Publish version
            </Button>
          </>
        )}
        {v.status === "draft" && (
          <Button
            disabled={a.busy}
            onClick={() =>
              void a.run(async () => {
                await api(url + "/candidate", "POST", { revision: v.revision });
                return "Candidate ready for review.";
              })
            }
          >
            Submit candidate
          </Button>
        )}
        {v.status === "published" && (
          <div className="actions">
            <Button
              disabled={a.busy}
              onClick={() =>
                void a.run(async () => {
                  const n = await api<Version>(url + "/fork", "POST");
                  choose(n.id);
                })
              }
            >
              Create draft
            </Button>
            {v.id !== project.active && (
              <Button
                variant="outline"
                onClick={() => {
                  if (
                    confirm(
                      "Switch the active pointer to this published version?",
                    )
                  )
                    void a.run(async () => {
                      await api(url + "/activate", "POST", {
                        expected_active: project.active,
                      });
                      return "Active version updated.";
                    });
                }}
              >
                Activate this version
              </Button>
            )}
          </div>
        )}
        {v.status === "candidate" && (
          <Button
            variant="outline"
            disabled={a.busy}
            onClick={() => {
              if (confirm("Reject this candidate?"))
                void a.run(async () => {
                  await api(url + "/reject", "POST", { revision: v.revision });
                  choose(project.active || "");
                });
            }}
          >
            Reject candidate
          </Button>
        )}
        {a.feedback}
        <h3>Export selected version</h3>
        <div className="actions">
          {["json", "zip", "ttl", "rdf", "owl", "jsonld"].map((fmt) => (
            <a
              className="btn outline"
              key={fmt}
              href={"/api" + url + "/export?format=" + fmt}
              download
            >
              {fmt.toUpperCase()}
            </a>
          ))}
        </div>
      </section>
      <section className="panel pad">
        <h2>Compare versions</h2>
        <div className="inline">
          <label>
            Compare against
            <select value={left} onChange={(e) => setLeft(e.target.value)}>
              <option value="">Select version</option>
              {recent
                .filter((x) => x.id !== v.id)
                .map((x) => (
                  <option key={x.id} value={x.id}>
                    {versionName(x)}
                  </option>
                ))}
            </select>
          </label>
          <Button
            variant="outline"
            disabled={!left || a.busy}
            onClick={() =>
              void a.run(async () => {
                setDiff(
                  await api(path + "/compare?left=" + left + "&right=" + v.id),
                );
              })
            }
          >
            Compare
          </Button>
        </div>
        {diff && (
          <>
            <div className="diff-grid">
              {Object.entries(diff).map(([family, group]) => (
                <section key={family}>
                  <h3 className="capitalize">{family}</h3>
                  <p>
                    +{group.added.length} added · −{group.removed.length}{" "}
                    removed · {group.modified.length} modified
                  </p>
                  {[
                    ...group.added.map((id) => "Added · " + id),
                    ...group.removed.map((id) => "Removed · " + id),
                  ].map((x) => (
                    <p key={x}>{x}</p>
                  ))}
                  {group.modified.map((r) => (
                    <details key={r.id}>
                      <summary>{r.id}</summary>
                      {Object.entries(r.changes).map(([k, c]) => (
                        <div key={k}>
                          <strong>{k}</strong>
                          <p>
                            <del>{JSON.stringify(c.before)}</del>
                          </p>
                          <p>
                            <ins>{JSON.stringify(c.after)}</ins>
                          </p>
                        </div>
                      ))}
                    </details>
                  ))}
                </section>
              ))}
            </div>
            <details>
              <summary>Full comparison JSON</summary>
              <pre>{JSON.stringify(diff, null, 2)}</pre>
            </details>
          </>
        )}
      </section>
      <section className="panel">
        <div className="panelhead">
          <h2>Version history</h2>
        </div>
        {all.map((x) => (
          <button className="sem-row" key={x.id} onClick={() => choose(x.id)}>
            <strong>{versionName(x)}</strong>
            <span className="state">
              {x.id === project.active ? "Active" : x.status}
            </span>
          </button>
        ))}
      </section>
    </>
  );
}
