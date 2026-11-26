import { useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Box, Database, FileText, Network } from "lucide-react";
import { api, date, jobLabel, type Job } from "../lib/api";

export function useData<T>(path: string) {
  return useQuery({
    queryKey: [path],
    queryFn: () => api<T>(path),
    refetchInterval: /\/(jobs|stats|sources)(\?|$)/.test(path) ? 15000 : false,
  });
}
export function useAction() {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false),
    [message, setMessage] = useState(""),
    [error, setError] = useState("");
  async function run(fn: () => Promise<string | void>) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const msg = await fn();
      setMessage(msg || "");
      await client.invalidateQueries();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed.");
    } finally {
      setBusy(false);
    }
  }
  return {
    run,
    busy,
    feedback: (
      <>
        {error && (
          <p className="alert" role="alert">
            {error}
          </p>
        )}
        {message && (
          <p className="notice" role="status">
            {message}
          </p>
        )}
      </>
    ),
  };
}
export function Brand() {
  return (
    <div className="brand">
      <span className="logo">
        <Network size={21} />
      </span>
      <strong>
        Onto<span>Bridge</span>
      </strong>
    </div>
  );
}
export function Orbit() {
  return (
    <div className="orbit" aria-hidden>
      <i />
      <i />
      <i />
      <span className="sat sat-a">
        <Database />
      </span>
      <span className="sat sat-b">
        <FileText />
      </span>
      <span className="sat sat-c">
        <Network />
      </span>
      <b>
        <Box size={44} strokeWidth={1.4} />
      </b>
    </div>
  );
}
export function Heading({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className="heading">
      <div>
        <small>{eyebrow}</small>
        <h1>{title}</h1>
      </div>
      {children}
    </header>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Activity size={22} />
      <span>{children}</span>
    </div>
  );
}
export function State({ status }: { status: string }) {
  return (
    <span className={"state " + status}>
      <i />
      {jobLabel(status)}
    </span>
  );
}
export function History({ jobs }: { jobs: Job[] }) {
  return jobs.length ? (
    <div className="history">
      {jobs.map((j) => (
        <div key={j.id} className="event">
          <span
            className={
              "tile " + (j.action.includes("import") ? "violet" : "blue")
            }
          >
            {j.action.includes("import") ? <Database /> : <FileText />}
          </span>
          <div>
            <strong>{j.name}</strong>
            <p>
              {j.action} · {date(j.started)}
            </p>
            {j.error && <p className="error-text">{j.error}</p>}
          </div>
          <State status={j.status} />
        </div>
      ))}
    </div>
  ) : (
    <Empty>Imports and extractions will appear here.</Empty>
  );
}
export function QueryStatus({
  q,
}: {
  q: { isPending: boolean; error: Error | null };
}) {
  return q.error ? (
    <p className="alert" role="alert">
      {q.error.message}
    </p>
  ) : q.isPending ? (
    <p role="status">Loading…</p>
  ) : null;
}
