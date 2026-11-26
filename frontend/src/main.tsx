import { Integration } from "./pages/final/Integration";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Activity,
  Boxes,
  ChevronDown,
  ChevronRight,
  Database,
  FileStack,
  FolderKanban,
  GitFork,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  PencilRuler,
  Settings2,
  ShieldCheck,
  Sun,
  Waypoints,
  X,
} from "lucide-react";
import { AgentSettings, Trajectories } from "./pages/graph/Trajectories";
import { Studio } from "./pages/ontology/Studio";
import { Auth } from "./pages/Auth";
import { Dashboard } from "./pages/Dashboard";
import { Documents } from "./pages/Documents";
import { Sources } from "./pages/Sources";
import { Settings, Workspaces } from "./pages/Workspace";
import {
  Brand,
  Heading,
  History,
  QueryStatus,
  useAction,
  useData,
} from "./components/shared";
import { Button } from "./components/ui/button";
import { ApiError, api, type Job, type User, type Workspace } from "./lib/api";
import "./style.css";

document.documentElement.dataset.theme =
  localStorage.getItem("theme") || "dark";

const client = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 15000, refetchOnWindowFocus: false },
  },
});
const nav = [
  ["/", "Dashboard", LayoutDashboard],
  ["/workspaces", "Workspaces", FolderKanban],
  ["/sources", "Data sources", Database],
  ["/documents", "Documents", FileStack],
  ["/studio", "Ontology Studio", Boxes],
  ["/explorer", "Ontology Explorer", GitFork],
  ["/editor", "Ontology Editor", PencilRuler],
  ["/playground", "Query Playground", MessageSquare],
  ["/versions", "Version history", Boxes],
  ["/trajectories", "Task trajectories", Activity],
  ["/evolution", "Evolution Center", GitFork],
  ["/mcp", "MCP Integration", Waypoints],
  ["/validation", "Validation Center", ShieldCheck],
  ["/activity", "Activity logs", Activity],
  ["/settings", "Settings", Settings2],
] as const;

function ActivityPage({ base }: { base: string }) {
  const [page, setPage] = useState(0),
    q = useData<Job[]>(base + "/jobs?limit=25&offset=" + page * 25);
  return (
    <>
      <Heading eyebrow="PROCESSING HISTORY" title="Activity logs" />
      <section className="panel">
        <div className="panelhead">
          <h2>Processing jobs</h2>
        </div>
        <QueryStatus q={q} />
        {q.data && <History jobs={q.data} />}
      </section>
      <Trajectories base={base} compact />
      <div className="actions">
        <Button
          variant="outline"
          disabled={!page}
          onClick={() => setPage(page - 1)}
        >
          Previous
        </Button>
        <Button
          variant="outline"
          disabled={(q.data?.length ?? 0) < 25}
          onClick={() => setPage(page + 1)}
        >
          Next
        </Button>
      </div>
    </>
  );
}
function Console({ user }: { user: User }) {
  const q = useData<Workspace[]>("/workspaces"),
    location = useLocation(),
    a = useAction();
  const [selected, setSelected] = useState(
      localStorage.getItem("ws:" + user.id) || "",
    ),
    [collapse, setCollapse] = useState(false),
    [mobile, setMobile] = useState(false),
    [theme, setTheme] = useState(localStorage.getItem("theme") || "dark");
  const ws = q.data?.find((w) => w.id === selected) || q.data?.[0],
    base = "/workspaces/" + ws?.id;
  const choose = (id: string) => {
    setSelected(id);
    localStorage.setItem("ws:" + user.id, id);
  };
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("theme", theme);
  }, [theme]);
  useEffect(() => {
    setMobile(false);
  }, [location.pathname]);
  const toggle = () => setTheme(theme === "dark" ? "light" : "dark");
  const workspacePage = (
    <Workspaces all={q.data || []} current={ws?.id} choose={choose} />
  );
  return (
    <div
      className={
        "shell " +
        (collapse ? "collapsed " : "") +
        (mobile ? "mobile-open" : "")
      }
    >
      {mobile && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <aside className="sidebar">
        <Brand />
        <button
          className="mobile-close icon"
          onClick={() => setMobile(false)}
          aria-label="Close sidebar"
        >
          <X />
        </button>
        <div className="workspace-select">
          <span className="tile violet">
            <FolderKanban />
          </span>
          <label>
            <small>WORKSPACE</small>
            <select
              aria-label="Active workspace"
              value={ws?.id || ""}
              onChange={(e) => choose(e.target.value)}
            >
              {q.data?.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </label>
          <ChevronDown size={14} />
        </div>
        <nav>
          <small>WORKSPACE</small>
          {nav.map(([to, label, Icon]) => (
            <NavLink key={to} end to={to} title={label}>
              <Icon size={18} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="account">
          <div className="avatar">{user.name.slice(0, 1).toUpperCase()}</div>
          <span>
            <strong>{user.name}</strong>
            <small>{user.email}</small>
          </span>
          <button
            className="icon"
            aria-label="Sign out"
            onClick={() =>
              void a.run(async () => {
                await api("/auth/logout", "POST");
                window.location.replace("/login");
              })
            }
          >
            <LogOut size={16} />
          </button>
        </div>
      </aside>
      <div className="stage">
        <header className="top">
          <button
            className="icon"
            aria-label="Toggle sidebar"
            onClick={() =>
              window.matchMedia("(max-width:800px)").matches
                ? setMobile(!mobile)
                : setCollapse(!collapse)
            }
          >
            <Menu size={19} />
          </button>
          <span>Workspace</span>
          <ChevronRight size={14} />
          <strong>
            {nav.find((n) => n[0] === location.pathname)?.[1] || "Dashboard"}
          </strong>
          <button
            className="icon theme"
            onClick={toggle}
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </header>
        <main className="content" key={ws?.id}>
          {a.feedback}
          <QueryStatus q={q} />
          {q.data && (
            <Routes>
              <Route path="/workspaces" element={workspacePage} />
              {ws ? (
                <>
                  <Route
                    path="/studio"
                    element={<Studio base={base} workspace={ws.name} />}
                  />
                  <Route
                    path="/validation"
                    element={
                      <Studio base={base} workspace={ws.name} validation />
                    }
                  />
                  {(
                    ["Explorer", "Editor", "Playground", "Versions"] as const
                  ).map((feature) => (
                    <Route
                      key={feature}
                      path={"/" + feature.toLowerCase()}
                      element={
                        <Studio
                          key={feature}
                          base={base}
                          workspace={ws.name}
                          feature={feature}
                        />
                      }
                    />
                  ))}
                  <Route
                    path="/trajectories"
                    element={<Trajectories base={base} />}
                  />
                  <Route
                    path="/evolution"
                    element={<Integration base={base} evolution />}
                  />
                  <Route path="/mcp" element={<Integration base={base} />} />
                  <Route path="/" element={<Dashboard base={base} ws={ws} />} />
                  <Route
                    path="/sources"
                    element={<Sources base={base} limit={ws.record_limit} />}
                  />
                  <Route
                    path="/documents"
                    element={<Documents base={base} />}
                  />
                  <Route
                    path="/activity"
                    element={<ActivityPage base={base} />}
                  />
                  <Route
                    path="/settings"
                    element={
                      <>
                        <Settings
                          ws={ws}
                          user={user}
                          theme={theme}
                          toggle={toggle}
                        />
                        <AgentSettings base={base} />
                      </>
                    }
                  />
                </>
              ) : (
                <Route path="/" element={workspacePage} />
              )}
              <Route
                path="*"
                element={<Navigate to={ws ? "/" : "/workspaces"} replace />}
              />
            </Routes>
          )}
        </main>
      </div>
    </div>
  );
}
function App() {
  const q = useData<User | null>("/users/me");
  useEffect(() => {
    const end = () => window.location.replace("/login");
    window.addEventListener("session-ended", end);
    return () => window.removeEventListener("session-ended", end);
  }, []);
  if (q.isPending) return <main className="pad">Opening OntoBridge…</main>;
  if (q.error && (!(q.error instanceof ApiError) || q.error.status !== 401))
    return (
      <main className="pad">
        <p className="alert">{q.error.message}</p>
        <Button onClick={() => q.refetch()}>Retry</Button>
      </main>
    );
  if (q.data) return <Console user={q.data} />;
  return (
    <Routes>
      <Route path="/login" element={<Auth register={false} key="login" />} />
      <Route path="/register" element={<Auth register key="register" />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
