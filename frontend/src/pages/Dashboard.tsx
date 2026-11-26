import { SemanticStats } from "./graph/Trajectories";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Database,
  FileStack,
  Layers3,
  Plus,
  Upload,
  Workflow,
} from "lucide-react";
import { Link } from "react-router-dom";
import {
  Heading,
  History,
  Orbit,
  QueryStatus,
  useData,
} from "../components/shared";
import { Button } from "../components/ui/button";
import { type Stats, type Job, type Workspace } from "../lib/api";

export function Dashboard({ base, ws }: { base: string; ws: Workspace }) {
  const stats = useData<Stats>(base + "/stats"),
    jobs = useData<Job[]>(base + "/jobs?limit=5");
  const cards = [
    ["Database sources", "databases", Database, "violet"],
    ["Documents", "documents", FileStack, "blue"],
    ["Processed sources", "snapshots", Layers3, "teal"],
    ["Processing jobs", "jobs", Activity, "amber"],
  ] as const;
  return (
    <>
      <Heading eyebrow="WORKSPACE OVERVIEW" title="Dashboard" />
      <div className="hero">
        <div>
          <span className="hero-label">
            <Workflow size={15} /> Ingestion workspace
          </span>
          <h2>{ws.name}</h2>
          <p>
            Connect a database or upload documents to start building your
            knowledge base.
          </p>
          <div className="actions">
            <Button asChild>
              <Link to="/sources">
                <Plus size={16} />
                Connect database
              </Link>
            </Button>
            <Button variant="outline" asChild>
              <Link to="/documents">
                <Upload size={15} />
                Upload files
              </Link>
            </Button>
          </div>
        </div>
        <Orbit />
      </div>
      <div className="sectionhead">
        <h2>Workspace metrics</h2>
      </div>
      <QueryStatus q={stats} />
      {stats.data && (
        <div className="metrics">
          {cards.map(([label, key, Icon, color]) => (
            <div className="metric" key={key}>
              <span className={"tile " + color}>
                <Icon />
              </span>
              <strong>{stats.data[key]}</strong>
              <span>{label}</span>
            </div>
          ))}
        </div>
      )}
      <div className="dashgrid">
        <section className="panel">
          <div className="panelhead">
            <h2>Recent activity</h2>
            <Link to="/activity">
              View all <ArrowRight size={15} />
            </Link>
          </div>
          <QueryStatus q={jobs} />
          {jobs.data && <History jobs={jobs.data} />}
        </section>
        <section className="panel">
          <div className="panelhead">
            <h2>Processing status</h2>
            <CheckCircle2 size={18} />
          </div>
          {stats.data && (
            <div className="breakdown">
              {(["completed", "processing", "failed"] as const).map((k) => (
                <div key={k}>
                  <div>
                    <span>{k}</span>
                    <b>{stats.data[k]}</b>
                  </div>
                  <progress
                    aria-label={k}
                    max={Math.max(1, stats.data.jobs)}
                    value={stats.data[k]}
                  />
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
      <SemanticStats base={base} />
    </>
  );
}
