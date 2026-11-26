import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "../../components/ui/button";
import { QueryStatus, useAction } from "../../components/shared";
import { api } from "../../lib/api";
type Diagnosis = {
  task_id: string;
  layer: string;
  issue: string;
  status: string;
  feedback_ids: string[];
};
type Stage = {
  changes?: {
    family: string;
    before: Record<string, unknown> | null;
    after: Record<string, unknown> | null;
  }[];
  stage: string;
  round?: number;
  passed?: boolean;
  parent_accuracy?: number;
  candidate_accuracy?: number;
  regressions?: number;
  reliable?: boolean;
  at: number;
  diff?: object;
  cases?: object[];
  hypothesis?: string;
  detail?: string;
};
type Run = {
  id: string;
  status: string;
  round: number;
  revision: number;
  parent: string;
  published: string | null;
  candidate: string | null;
  config: { rounds: number };
  history: Stage[];
  reserve_count: number;
};
type Overview = {
  threshold: number;
  active: string;
  published_versions: number;
  completed: number;
  feedback: number;
  pending_feedback: number;
  recommendations: string[];
  diagnoses: Diagnosis[];
  sessions: Run[];
};
const operations = [
  "restore_rule",
  "model_alias",
  "add_term",
  "modify_term",
  "add_alias",
  "modify_mapping",
  "add_relation",
  "modify_relation",
  "add_constraint",
  "modify_constraint",
  "attach_evidence",
  "deprecate",
];
export function EvolutionCenter({
  path,
  active,
}: {
  path: string;
  active: string | null;
}) {
  const [threshold, setThreshold] = useState<number | null>(null),
    [selected, setSelected] = useState(""),
    [wizard, setWizard] = useState(false),
    [ids, setIds] = useState<string[]>([]),
    [mode, setMode] = useState("fixed"),
    [reserve, setReserve] = useState(
      '[\n  {"question":"","expected":0},\n  {"question":"","expected":0}\n]',
    ),
    [budget, setBudget] = useState(2),
    [minutes, setMinutes] = useState(60),
    [gain, setGain] = useState(0.01),
    [accuracy, setAccuracy] = useState(0.5),
    [approved, setApproved] = useState(false),
    [allowProposed, setAllowProposed] = useState(false),
    [provider, setProvider] = useState("offline"),
    [share, setShare] = useState(false),
    [batches, setBatches] = useState(1),
    [operation, setOp] = useState("restore_rule"),
    [patch, setPatch] = useState("{}");
  const a = useAction(),
    url = path + "/evolution";
  const q = useQuery({
    queryKey: [url],
    queryFn: () => api<Overview>(url),
    refetchInterval: a.busy ? 1500 : false,
  });
  const d = q.data,
    s = d?.sessions.find((x) => x.id === selected) || d?.sessions[0];
  function step(action: string) {
    if (!s) return;
    void a.run(async () => {
      await api(url + "/" + s.id, "POST", {
        action,
        revision: s.revision,
        patch: action === "generate" ? { ...JSON.parse(patch), operation } : {},
      });
      return "Session checkpoint saved.";
    });
  }
  return (
    <>
      <QueryStatus q={q} />
      {d && (
        <>
          <div className="stat-grid panel pad">
            {[
              ["Published editions", d.published_versions],
              ["Completed tasks", d.completed],
              ["Feedback awaiting review", d.pending_feedback],
              ["Latest session", d.sessions[0]?.status || "None"],
            ].map(([k, v]) => (
              <div key={k}>
                <span>{k}</span>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          <section className="panel pad">
            <h2>Failure analysis</h2>
            <label>
              Recommendation threshold
              <input
                value={threshold ?? d.threshold}
                type="number"
                min={1}
                max={100}
                onChange={(e) =>
                  setThreshold(Math.max(1, Math.min(100, +e.target.value)))
                }
              />
            </label>
            <Button
              variant="outline"
              disabled={threshold === null || a.busy}
              onClick={() =>
                void a.run(async () => {
                  await api(path + "/evolution-settings", "PUT", { threshold });
                  setThreshold(null);
                  return "Recommendation threshold saved.";
                })
              }
            >
              Save threshold
            </Button>
            {d.recommendations.map((r) => (
              <p key={r}>{r}</p>
            ))}
            {!d.diagnoses.length && (
              <p>
                Run a question against a published version to collect a
                trajectory.
              </p>
            )}
            {d.diagnoses
              .filter((x) => x.issue !== "no diagnosed deficiency")
              .map((x) => (
                <p key={x.task_id}>
                  <span className="state">{x.layer}</span> {x.issue} ·{" "}
                  {x.task_id}
                </p>
              ))}
            <Button
              disabled={!active || !d.diagnoses.length}
              onClick={() => setWizard(!wizard)}
            >
              {wizard ? "Close wizard" : "Start evolution"}
            </Button>
          </section>
          {wizard && (
            <section className="panel pad">
              <h2>Freeze evaluation conditions</h2>
              <p>
                Parent · {active}. Publication requires owner approval and zero
                regressions.
              </p>
              <label>
                Evaluation mode
                <select
                  value={mode}
                  onChange={(e) => {
                    setMode(e.target.value);
                    setReserve(
                      e.target.value === "rolling"
                        ? '[{"task_id":"","expected":0},{"task_id":"","expected":0}]'
                        : '[{"question":"","expected":0},{"question":"","expected":0}]',
                    );
                  }}
                >
                  <option value="fixed">Fixed protected split</option>
                  <option value="rolling">Rolling retained tasks</option>
                </select>
              </label>
              <label>
                Proposal provider
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                >
                  {["offline", "ollama", "openai"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              {provider !== "offline" && (
                <>
                  <label>
                    Maximum proposal batches
                    <input
                      type="number"
                      min={1}
                      max={5}
                      value={batches}
                      onChange={(e) => setBatches(+e.target.value)}
                    />
                  </label>
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={share}
                      onChange={(e) => setShare(e.target.checked)}
                    />
                    Share selected source excerpts for model alias proposals
                  </label>
                </>
              )}
              <label className="check">
                <input
                  type="checkbox"
                  checked={allowProposed}
                  onChange={(e) => setAllowProposed(e.target.checked)}
                />
                Allow proposed mappings and rules in both evaluation arms
              </label>
              <h3>Diagnosis pool</h3>
              {d.diagnoses.map((t) => (
                <label key={t.task_id} className="check">
                  <input
                    type="checkbox"
                    checked={ids.includes(t.task_id)}
                    onChange={() =>
                      setIds(
                        ids.includes(t.task_id)
                          ? ids.filter((x) => x !== t.task_id)
                          : [...ids, t.task_id],
                      )
                    }
                  />
                  {t.issue} · {t.task_id}
                </label>
              ))}
              <label>
                Protected reserve (JSON)
                <textarea
                  rows={6}
                  value={reserve}
                  onChange={(e) => setReserve(e.target.value)}
                />
              </label>
              <p>
                Provide at least two distinct approved cases. Document cases use
                kind "definition", an expected fact and evidence_ids. Rolling
                cases use retained question IDs from outside the diagnosis pool.
              </p>
              <div className="formgrid">
                {[
                  ["Rounds", budget, setBudget],
                  ["Time budget (minutes)", minutes, setMinutes],
                  ["Minimum accuracy gain", gain, setGain],
                  ["Minimum candidate accuracy", accuracy, setAccuracy],
                ].map(([label, value, set]) => (
                  <label key={String(label)}>
                    {String(label)}
                    <input
                      type="number"
                      step="any"
                      value={Number(value)}
                      onChange={(e) =>
                        (set as (n: number) => void)(+e.target.value)
                      }
                    />
                  </label>
                ))}
              </div>
              <label className="check">
                <input
                  type="checkbox"
                  checked={approved}
                  onChange={(e) => setApproved(e.target.checked)}
                />
                I approved these expected outcomes and reserved the cases
                independently.
              </label>
              <Button
                disabled={a.busy || !approved || !ids.length}
                onClick={() =>
                  void a.run(async () => {
                    const x = await api<Run>(url, "POST", {
                      mode,
                      diagnosis_ids: ids,
                      reserve: JSON.parse(reserve),
                      rounds: budget,
                      time_minutes: minutes,
                      minimum_gain: gain,
                      minimum_accuracy: accuracy,
                      approved_expectations: approved,
                      allow_proposed: allowProposed,
                      provider,
                      share_passages: share,
                      model_batches: provider === "offline" ? 0 : batches,
                    });
                    setSelected(x.id);
                    setWizard(false);
                    return "Session created.";
                  })
                }
              >
                Create session
              </Button>
            </section>
          )}
          {s && (
            <section className="panel pad">
              <div className="split">
                <h2>Evolution rounds</h2>
                <span className="state">{s.status}</span>
              </div>
              <label>
                Session
                <select
                  value={s.id}
                  onChange={(e) => setSelected(e.target.value)}
                >
                  {d.sessions.map((x) => (
                    <option value={x.id} key={x.id}>
                      {x.id.slice(0, 10)} · {x.status}
                    </option>
                  ))}
                </select>
              </label>
              <p>
                Round {s.round} of {s.config.rounds} · {s.reserve_count}{" "}
                held-out cases
              </p>
              {s.history.map((event, i) => (
                <div className="round-event" key={i}>
                  <strong>{event.stage}</strong>
                  <small> · {new Date(event.at * 1000).toLocaleString()}</small>
                  <p>{event.hypothesis || event.detail}</p>
                  {event.diff && (
                    <details>
                      <summary>Inspect semantic changes</summary>
                      {event.changes?.map((change, i) => (
                        <div className="result-table" key={i}>
                          <h3>
                            {String(
                              change.after?.name ||
                                change.before?.name ||
                                change.family,
                            )}
                          </h3>
                          <table>
                            <thead>
                              <tr>
                                <th>Field</th>
                                <th>Parent</th>
                                <th>Candidate</th>
                              </tr>
                            </thead>
                            <tbody>
                              {Array.from(
                                new Set([
                                  ...Object.keys(change.before || {}),
                                  ...Object.keys(change.after || {}),
                                ]),
                              )
                                .filter(
                                  (k) =>
                                    JSON.stringify(change.before?.[k]) !==
                                    JSON.stringify(change.after?.[k]),
                                )
                                .map((k) => (
                                  <tr key={k}>
                                    <th>{k}</th>
                                    <td>
                                      {JSON.stringify(change.before?.[k]) ??
                                        "—"}
                                    </td>
                                    <td>
                                      {JSON.stringify(change.after?.[k]) ?? "—"}
                                    </td>
                                  </tr>
                                ))}
                            </tbody>
                          </table>
                        </div>
                      ))}
                      <details>
                        <summary>Full record diff</summary>
                        <pre>{JSON.stringify(event.diff, null, 2)}</pre>
                      </details>
                    </details>
                  )}
                  {event.cases && (
                    <>
                      <p>
                        Parent {Math.round(100 * Number(event.parent_accuracy))}
                        % · Candidate{" "}
                        {Math.round(100 * Number(event.candidate_accuracy))}% ·{" "}
                        {event.regressions} regressions ·{" "}
                        {event.reliable ? "Repeat check passed" : "Unreliable"}{" "}
                        · Gate {event.passed ? "passed" : "failed"}
                      </p>
                      <details>
                        <summary>Evaluation measurements</summary>
                        <pre>{JSON.stringify(event.cases, null, 2)}</pre>
                      </details>
                    </>
                  )}
                </div>
              ))}
              {["created", "running"].includes(s.status) && (
                <>
                  <label>
                    Patch operation
                    <select
                      value={operation}
                      onChange={(e) => {
                        setOp(e.target.value);
                        setPatch(
                          e.target.value === "restore_rule"
                            ? "{}"
                            : JSON.stringify(
                                {
                                  target_id: "",
                                  hypothesis: "",
                                  evidence_ids: [],
                                  values: {},
                                },
                                null,
                                2,
                              ),
                        );
                      }}
                    >
                      {operations.map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Proposal fields
                    <textarea
                      rows={4}
                      value={patch}
                      onChange={(e) => setPatch(e.target.value)}
                    />
                  </label>
                  <Button disabled={a.busy} onClick={() => step("generate")}>
                    Generate candidate
                  </Button>
                </>
              )}
              {s.status === "evaluating" && (
                <Button disabled={a.busy} onClick={() => step("evaluate")}>
                  Evaluate parent and candidate
                </Button>
              )}
              {s.status === "awaiting review" && (
                <div className="actions">
                  <Button
                    disabled={a.busy || !s.history.at(-1)?.passed}
                    onClick={() => step("approve")}
                  >
                    Approve and publish
                  </Button>
                  <Button
                    variant="outline"
                    disabled={a.busy}
                    onClick={() => step("reject")}
                  >
                    Reject round
                  </Button>
                </div>
              )}
              {!["accepted", "incomplete", "cancelled"].includes(s.status) && (
                <Button
                  variant="ghost"
                  disabled={a.busy}
                  onClick={() => {
                    if (confirm("Cancel this session?")) step("cancel");
                  }}
                >
                  Cancel session
                </Button>
              )}
              {s.published && (
                <a href="/versions">Open version history and rollback</a>
              )}
            </section>
          )}
        </>
      )}
      {a.feedback}
    </>
  );
}
