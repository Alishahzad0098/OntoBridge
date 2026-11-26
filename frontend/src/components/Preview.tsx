import { useEffect, useState } from "react";
import { Download, X } from "lucide-react";
import { Button } from "./ui/button";
import { QueryStatus, useData } from "./shared";
import { type Snapshot, type Source } from "../lib/api";

function Original({ path, adapter }: { path: string; adapter: string }) {
  const [url, setUrl] = useState(""),
    [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = "";
    async function load() {
      try {
        const target =
          adapter === "pdf" ? path.replace(/original$/, "preview") : path;
        const r = await fetch("/api" + target, { signal: controller.signal });
        if (!r.ok) throw Error("Cannot load original.");
        const bytes = await r.arrayBuffer();
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(
          new Blob([bytes], {
            type:
              adapter === "pdf"
                ? "image/png"
                : "image/" + (adapter === "png" ? "png" : "jpeg"),
          }),
        );
        setUrl(objectUrl);
      } catch (e) {
        if (!controller.signal.aborted) setError(String(e));
      }
    }
    void load();
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path, adapter]);
  if (error) return <p className="alert">{error}</p>;
  if (!url) return <p>Loading preview…</p>;
  return (
    <figure>
      <img
        className="original"
        alt={adapter === "pdf" ? "First page of the PDF" : "Uploaded document"}
        src={url}
      />
      {adapter === "pdf" && <figcaption>Page 1</figcaption>}
    </figure>
  );
}
export function Preview({
  s,
  base,
  close,
}: {
  s: Source;
  base: string;
  close: () => void;
}) {
  const q = useData<Snapshot>(base + "/sources/" + s.id + "/processed"),
    [tab, setTab] = useState("Content");
  const data = q.data,
    path = base + "/documents/" + s.id + "/original",
    isDoc = s.kind === "document";
  return (
    <section className="panel preview">
      <div className="panelhead">
        <div>
          <small>SOURCE PREVIEW</small>
          <h2>{s.name}</h2>
        </div>
        <Button variant="ghost" aria-label="Close preview" onClick={close}>
          <X size={18} />
        </Button>
      </div>
      <div className="tabs">
        {[
          "Content",
          "Records",
          "Metadata",
          ...(isDoc && ["pdf", "jpg", "png", "jpeg"].includes(s.adapter)
            ? ["Original"]
            : []),
        ].map((t) => (
          <button key={t} aria-pressed={t === tab} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
        {isDoc && (
          <a href={"/api" + path} download>
            <Download size={15} />
            Original file
          </a>
        )}
      </div>
      <div className="pad">
        {tab === "Original" ? (
          <Original path={path} adapter={s.adapter} />
        ) : (
          <>
            <QueryStatus q={q} />
            {data &&
              (tab === "Content" ? (
                <>
                  {data.text_chunks.slice(0, 30).map((c, i) => (
                    <div className="chunk" key={i}>
                      <small>{JSON.stringify(c.references[0])}</small>
                      <p>{c.text}</p>
                    </div>
                  ))}
                  {!data.text_chunks.length && (
                    <p>Structured content is available in Records.</p>
                  )}
                </>
              ) : tab === "Records" ? (
                <>
                  <p>
                    {data.structured_records.length} normalized records ·
                    showing up to 50
                  </p>
                  <pre>
                    {JSON.stringify(
                      data.structured_records.slice(0, 50),
                      null,
                      2,
                    )}
                  </pre>
                </>
              ) : (
                <pre>
                  {JSON.stringify(
                    {
                      processed_at: data.processed_at,
                      schema: data.schema_info,
                      metadata: data.metadata,
                    },
                    null,
                    2,
                  )}
                </pre>
              ))}
          </>
        )}
      </div>
    </section>
  );
}
