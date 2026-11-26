import { useRef, useState } from "react";
import { CloudUpload, FileText, RotateCw, Trash2 } from "lucide-react";
import { Button } from "../components/ui/button";
import {
  Heading,
  QueryStatus,
  Empty,
  State,
  useAction,
  useData,
} from "../components/shared";
import { Preview } from "../components/Preview";
import { accept, api, date, jobLabel, type Job, type Source } from "../lib/api";
export function Documents({ base }: { base: string }) {
  const q = useData<Source[]>(base + "/sources"),
    a = useAction(),
    input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false),
    [selected, setSelected] = useState<Source | null>(null),
    [results, setResults] = useState<Job[]>([]);
  function upload(files: FileList | null) {
    if (!files?.length || a.busy) return;
    const body = new FormData();
    Array.from(files).forEach((file) => body.append("files", file));
    void a.run(async () => {
      setResults([]);
      setResults(await api<Job[]>(base + "/documents", "POST", body));
      if (input.current) input.current.value = "";
    });
  }
  const docs = q.data?.filter((s) => s.kind === "document");
  return (
    <>
      <Heading eyebrow="INGESTION" title="Documents" />
      <button
        className={"drop " + (drag ? "active" : "")}
        disabled={a.busy}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          upload(e.dataTransfer.files);
        }}
      >
        <span className="tile violet">
          <CloudUpload />
        </span>
        <strong>{a.busy ? "Processing…" : "Drop files here or browse"}</strong>
        <span>
          PDF, Office, text, structured data and images · 8 MiB per file
        </span>
      </button>
      <input
        type="file"
        hidden
        multiple
        ref={input}
        accept={accept}
        onChange={(e) => upload(e.target.files)}
      />
      {a.feedback}
      {results.length > 0 && (
        <div className="panel pad" role="status">
          {results.map((r, i) => (
            <p key={i}>
              {r.name} · {jobLabel(r.status)} {r.error}
            </p>
          ))}
        </div>
      )}
      <section className="panel">
        <div className="panelhead">
          <h2>Document library</h2>
          <span>{docs?.length ?? "…"} files</span>
        </div>
        <QueryStatus q={q} />
        {docs?.length === 0 && (
          <Empty>
            Upload your first document to inspect its text and records.
          </Empty>
        )}
        {docs?.map((s) => (
          <div className="source-row" key={s.id}>
            <span className="tile blue">
              <FileText />
            </span>
            <div>
              <strong>{s.name}</strong>
              <p>
                {s.adapter.toUpperCase()} · {date(s.created)}
              </p>
            </div>
            <State status={s.status} />
            <div className="row-actions">
              <Button variant="outline" onClick={() => setSelected(s)}>
                Preview
              </Button>
              <Button
                variant="ghost"
                aria-label={"Retry " + s.name}
                disabled={a.busy}
                onClick={() =>
                  void a.run(async () => {
                    setResults([
                      await api<Job>(
                        base + "/documents/" + s.id + "/extract",
                        "POST",
                      ),
                    ]);
                  })
                }
              >
                <RotateCw size={16} />
              </Button>
              <Button
                variant="ghost"
                aria-label={"Delete " + s.name}
                disabled={a.busy}
                onClick={() => {
                  if (
                    confirm(
                      "Delete this document and its extracted data? Existing ontology versions retain their captured evidence.",
                    )
                  )
                    void a.run(async () => {
                      await api(base + "/sources/" + s.id, "DELETE");
                      if (selected?.id === s.id) setSelected(null);
                    });
                }}
              >
                <Trash2 size={16} />
              </Button>
            </div>
          </div>
        ))}
      </section>
      {selected && (
        <Preview
          key={selected.id}
          s={selected}
          base={base}
          close={() => setSelected(null)}
        />
      )}
    </>
  );
}
