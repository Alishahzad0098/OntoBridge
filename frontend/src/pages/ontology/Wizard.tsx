import { useState } from "react";
import { Database, FileText, Play, X } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "../../components/ui/button";
import { QueryStatus, useAction, useData } from "../../components/shared";
import { api, type Source } from "../../lib/api";
import { type Build, type Project, type Version } from "./types";

export function Wizard({
  base,
  workspace,
  project,
  defaults,
  done,
  close,
}: {
  base: string;
  workspace: string;
  project?: Project;
  defaults?: Build;
  done: (oid: string, vid: string) => void;
  close: () => void;
}) {
  const sources = useData<Source[]>(base + "/sources"),
    processed = useData<string[]>(base + "/processed"),
    a = useAction();
  const [name, setName] = useState(project?.name || ""),
    [description, setDescription] = useState(""),
    [work, setWork] = useState(defaults?.workload.join("\n") || "");
  const [form, set] = useState<Build>({
    source_ids: [],
    domain: "",
    provider: "offline",
    live_probe: false,
    workload: [],
    chunk_limit: 24,
    sample_limit: 30,
    ...defaults,
    share_passages: false,
  });
  const setField = <K extends keyof Build>(k: K, v: Build[K]) =>
    set((old) => ({ ...old, [k]: v }));
  const available = new Set(processed.data || []);
  const ids = form.source_ids.filter((id) => available.has(id));
  return (
    <section className="panel pad wizard">
      <div className="split">
        <div>
          <small>{workspace}</small>
          <h2>{project ? "Build a new candidate" : "Create an ontology"}</h2>
        </div>
        <Button variant="ghost" aria-label="Close wizard" onClick={close}>
          <X size={17} />
        </Button>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void a.run(async () => {
            const body: Build = {
              source_ids: ids,
              domain: form.domain,
              provider: form.provider,
              share_passages: form.share_passages,
              live_probe: form.live_probe,
              chunk_limit: form.chunk_limit,
              sample_limit: form.sample_limit,
              workload: work
                .split("\n")
                .map((q) => q.trim())
                .filter(Boolean),
            };
            if (project) {
              const v = await api<Version>(
                base + "/ontologies/" + project.id + "/build",
                "POST",
                body,
              );
              done(project.id, v.id);
            } else {
              const result = await api<{ project: Project; version: Version }>(
                base + "/ontologies",
                "POST",
                { ...body, name, description },
              );
              done(result.project.id, result.version.id);
            }
          });
        }}
      >
        {!project && (
          <div className="formgrid">
            <label>
              Ontology name
              <input
                required
                maxLength={150}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label>
              Description
              <input
                maxLength={2000}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </label>
          </div>
        )}
        <fieldset>
          <legend>Source selection</legend>
          <QueryStatus q={sources} />
          <QueryStatus q={processed} />
          {sources.data?.map((s) => (
            <label className="check source-choice" key={s.id}>
              <input
                type="checkbox"
                checked={ids.includes(s.id)}
                disabled={!available.has(s.id)}
                onChange={(e) =>
                  setField(
                    "source_ids",
                    e.target.checked
                      ? [...ids, s.id]
                      : ids.filter((i) => i !== s.id),
                  )
                }
              />
              {s.kind === "database" ? (
                <Database size={16} />
              ) : (
                <FileText size={16} />
              )}{" "}
              {s.name}{" "}
              <span>
                {available.has(s.id)
                  ? s.adapter
                  : "Requires import or extraction"}
              </span>
            </label>
          ))}
          {!available.size && (
            <p>
              Import a table in <Link to="/sources">Data sources</Link> or
              upload a file in <Link to="/documents">Documents</Link>.
            </p>
          )}
        </fieldset>
        <label>
          Workload questions · optional
          <textarea
            rows={3}
            value={work}
            onChange={(e) => setWork(e.target.value)}
            placeholder="One question per line. Leave blank to generate provisional questions."
          />
        </label>
        <div className="formgrid">
          <label>
            Domain label · optional
            <input
              maxLength={100}
              value={form.domain}
              onChange={(e) => setField("domain", e.target.value)}
            />
          </label>
          <label>
            Extraction provider
            <select
              value={form.provider}
              onChange={(e) =>
                set({
                  ...form,
                  provider: e.target.value,
                  share_passages: false,
                })
              }
            >
              <option value="offline">Deterministic offline</option>
              <option value="ollama">Ollama</option>
              <option value="openai">OpenAI-compatible</option>
            </select>
          </label>
        </div>
        {form.provider !== "offline" && (
          <label className="check">
            <input
              required
              type="checkbox"
              checked={form.share_passages}
              onChange={(e) => setField("share_passages", e.target.checked)}
            />
            Share selected passage excerpts, schema labels and workload
            questions with the configured provider.
          </label>
        )}
        <details>
          <summary>Generation settings</summary>
          <div className="formgrid">
            <label>
              Chunks per document
              <input
                type="number"
                min={1}
                max={80}
                value={form.chunk_limit}
                onChange={(e) => setField("chunk_limit", +e.target.value)}
              />
            </label>
            <label>
              Sample records per table
              <input
                type="number"
                min={1}
                max={100}
                value={form.sample_limit}
                onChange={(e) => setField("sample_limit", +e.target.value)}
              />
            </label>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={form.live_probe}
              onChange={(e) => setField("live_probe", e.target.checked)}
            />
            Recheck selected database schemas and sample one live record per
            table
          </label>
        </details>
        {a.feedback}
        <Button disabled={a.busy || !ids.length}>
          <Play size={15} />
          Start generation
        </Button>
      </form>
    </section>
  );
}
