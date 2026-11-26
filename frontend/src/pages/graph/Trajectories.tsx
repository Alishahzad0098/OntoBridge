import { useState } from "react";
import { Button } from "../../components/ui/button";
import {
  Heading,
  QueryStatus,
  useAction,
  useData,
} from "../../components/shared";
import { api } from "../../lib/api";

type Config = {
  logging: boolean;
  record_text: boolean;
  retention_days: number;
  max_steps: number;
  timeout_seconds: number;
};
export function AgentSettings({ base }: { base: string }) {
  const path = base + "/agent-settings",
    q = useData<Config>(path),
    a = useAction();
  return (
    <section className="panel pad">
      <h2>Data agent and privacy</h2>
      <QueryStatus q={q} />
      {q.data && (
        <form
          key={JSON.stringify(q.data)}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            void a.run(async () => {
              await api(path, "PUT", {
                logging: f.has("logging"),
                record_text: f.has("record_text"),
                retention_days: Number(f.get("retention_days")),
                max_steps: Number(f.get("max_steps")),
                timeout_seconds: Number(f.get("timeout_seconds")),
              });
              return "Workspace settings saved.";
            });
          }}
        >
          <label className="check">
            <input
              name="logging"
              type="checkbox"
              defaultChecked={q.data.logging}
            />
            Record task trajectories
          </label>
          <label className="check">
            <input
              name="record_text"
              type="checkbox"
              defaultChecked={q.data.record_text}
            />
            Include redacted question text in new trajectories
          </label>
          {(
            [
              ["retention_days", "Retention in days", 1, 365],
              ["max_steps", "Maximum retrieval steps", 4, 64],
              ["timeout_seconds", "Task timeout in seconds", 1, 60],
            ] as const
          ).map(([k, l, min, max]) => (
            <label key={k}>
              {l}
              <input
                required
                type="number"
                name={k}
                defaultValue={q.data![k]}
                min={min}
                max={max}
              />
            </label>
          ))}
          <Button disabled={a.busy}>Save agent settings</Button>
        </form>
      )}
      {a.feedback}
    </section>
  );
}

export function Feedback({ base, id }: { base: string; id: string }) {
  const path = base + "/tasks/" + id + "/feedback",
    q =
      useData<
        { id: string; rating: string; details: Record<string, string> }[]
      >(path),
    a = useAction();
  return (
    <details className="panel pad">
      <summary>Task feedback · {q.data?.length ?? 0}</summary>
      <QueryStatus q={q} />
      {q.data?.map((f) => (
        <div className="pad" key={f.id}>
          <strong>{f.rating}</strong>
          {Object.entries(f.details).map(([k, v]) => (
            <p key={k}>
              {k.replaceAll("_", " ")} · {v}
            </p>
          ))}
        </div>
      ))}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const f = Object.fromEntries(new FormData(form));
          void a.run(async () => {
            await api(path, "POST", f);
            form.reset();
            return "Feedback recorded.";
          });
        }}
      >
        <label>
          Answer assessment
          <select name="rating">
            {[
              "correct",
              "incorrect",
              "partially correct",
              "missing information",
            ].map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
        {[
          "correction",
          "explanation",
          "missing_definition",
          "incorrect_mapping",
          "incorrect_constraint",
          "source_reference",
        ].map((k) => (
          <label className="capitalize" key={k}>
            {k.replaceAll("_", " ")}
            <input name={k} maxLength={600} />
          </label>
        ))}
        <Button disabled={a.busy}>Save feedback</Button>
      </form>
      {a.feedback}
    </details>
  );
}
type Task = {
  id: string;
  version_id: string;
  started: number;
  duration: number;
  status: string;
  trace: {
    summary: string;
    question: string | null;
    tools: { tool: string; outcome: string }[];
  };
};
export function Trajectories({
  base,
  compact = false,
}: {
  base: string;
  compact?: boolean;
}) {
  const [page, setPage] = useState(0),
    limit = compact ? 5 : 20,
    q = useData<Task[]>(
      base + "/tasks?limit=" + limit + "&offset=" + page * limit,
    ),
    a = useAction();
  return (
    <>
      {!compact && (
        <Heading eyebrow="OBSERVABLE TOOL HISTORY" title="Task trajectories" />
      )}
      <section className="panel pad">
        <h2>{compact ? "Recent agent activity" : "Retained tasks"}</h2>
        <QueryStatus q={q} />
        {q.data?.length === 0 && <p>No retained tasks in this workspace.</p>}
        {q.data?.map((t) => (
          <details key={t.id}>
            <summary>
              {new Date(t.started * 1000).toLocaleString()} · {t.status} ·{" "}
              {t.duration}s
            </summary>
            <p>{t.trace.question || t.trace.summary}</p>
            <ol>
              {t.trace.tools.map((s, i) => (
                <li key={i}>
                  {s.tool} · {s.outcome}
                </li>
              ))}
            </ol>
            <details>
              <summary>Trace and source references</summary>
              <pre>{JSON.stringify(t, null, 2)}</pre>
            </details>
            <Feedback base={base} id={t.id} />
            <Button
              variant="outline"
              disabled={a.busy}
              onClick={() => {
                if (confirm("Delete this task and its feedback?"))
                  void a.run(async () => {
                    await api(base + "/tasks/" + t.id, "DELETE");
                    return "Task deleted.";
                  });
              }}
            >
              Delete trajectory
            </Button>
          </details>
        ))}
        {!compact && (
          <div className="actions">
            <Button
              variant="ghost"
              disabled={!page}
              onClick={() => setPage(page - 1)}
            >
              Previous tasks
            </Button>
            <Button
              variant="ghost"
              disabled={q.data?.length !== limit}
              onClick={() => setPage(page + 1)}
            >
              Next tasks
            </Button>
          </div>
        )}
        {a.feedback}
      </section>
    </>
  );
}
export function SemanticStats({ base }: { base: string }) {
  const q = useData<{
    counts: Record<string, number>;
    verified: number;
    pending: number;
    published: number;
    tasks: number;
    feedback: number;
    completion_rate: number | null;
  }>(base + "/semantic-stats");
  return (
    <section className="panel pad">
      <h2>Semantic workspace</h2>
      <QueryStatus q={q} />
      {q.data && (
        <div className="stat-grid">
          {Object.entries({
            ...q.data.counts,
            verified: q.data.verified,
            "Pending review": q.data.pending,
            "Published versions": q.data.published,
            "Retained tasks": q.data.tasks,
            "Feedback entries": q.data.feedback,
            "Task completion":
              q.data.completion_rate === null
                ? "—"
                : Math.round(q.data.completion_rate * 100) + "%",
          }).map(([k, v]) => (
            <div key={k}>
              <strong>{v}</strong>
              <span>{k}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
