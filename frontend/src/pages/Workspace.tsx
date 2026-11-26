import { useState } from "react";
import { Folder, Plus, Save, Trash2 } from "lucide-react";
import { Button } from "../components/ui/button";
import { Heading, useAction } from "../components/shared";
import { api, type Workspace, type User } from "../lib/api";

export function Workspaces({
  all,
  current,
  choose,
}: {
  all: Workspace[];
  current?: string;
  choose: (id: string) => void;
}) {
  const a = useAction(),
    [name, setName] = useState(""),
    [edit, setEdit] = useState(""),
    [rename, setRename] = useState("");
  return (
    <>
      <Heading eyebrow="PROJECT MANAGEMENT" title="Workspaces" />
      <section className="panel pad">
        <h2>Create workspace</h2>
        <form
          className="inline"
          onSubmit={(e) => {
            e.preventDefault();
            void a.run(async () => {
              const w = await api<Workspace>("/workspaces", "POST", { name });
              choose(w.id);
              setName("");
              return "Workspace created.";
            });
          }}
        >
          <label>
            Workspace name
            <input
              required
              maxLength={100}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <Button disabled={a.busy}>
            <Plus size={16} />
            Create
          </Button>
        </form>
      </section>
      {a.feedback}
      <section className="panel">
        <div className="panelhead">
          <h2>Your workspaces</h2>
        </div>
        {all.map((w) => (
          <div className="source-row" key={w.id}>
            <span className="tile violet">
              <Folder />
            </span>
            {edit === w.id ? (
              <form
                className="inline"
                onSubmit={(e) => {
                  e.preventDefault();
                  void a.run(async () => {
                    await api("/workspaces/" + w.id, "PATCH", { name: rename });
                    setEdit("");
                  });
                }}
              >
                <input
                  aria-label="New name"
                  required
                  value={rename}
                  onChange={(e) => setRename(e.target.value)}
                />
                <Button disabled={a.busy}>Save</Button>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => setEdit("")}
                >
                  Cancel
                </Button>
              </form>
            ) : (
              <>
                <strong>{w.name}</strong>
                <div className="row-actions">
                  <Button
                    variant="outline"
                    disabled={current === w.id}
                    onClick={() => choose(w.id)}
                  >
                    {current === w.id ? "Selected" : "Select"}
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setEdit(w.id);
                      setRename(w.name);
                    }}
                  >
                    Rename
                  </Button>
                  <Button
                    variant="ghost"
                    aria-label={"Delete " + w.name}
                    disabled={a.busy}
                    onClick={() => {
                      if (
                        confirm(
                          "Delete " + w.name + " and all its imported data?",
                        )
                      )
                        void a.run(async () => {
                          await api("/workspaces/" + w.id, "DELETE");
                        });
                    }}
                  >
                    <Trash2 size={16} />
                  </Button>
                </div>
              </>
            )}
          </div>
        ))}
      </section>
    </>
  );
}
export function Settings({
  ws,
  user,
  theme,
  toggle,
}: {
  ws: Workspace;
  user: User;
  theme: string;
  toggle: () => void;
}) {
  const a = useAction(),
    [limit, setLimit] = useState(ws.record_limit),
    [chunk, setChunk] = useState(ws.chunk_size);
  return (
    <>
      <Heading eyebrow="PREFERENCES" title="Settings" />
      <section className="panel pad">
        <h2>User profile</h2>
        <p>
          {user.name} · {user.email}
        </p>
        <h3>Appearance</h3>
        <Button variant="outline" onClick={toggle}>
          Switch to {theme === "dark" ? "light" : "dark"} theme
        </Button>
      </section>
      <section className="panel pad">
        <h2>Processing defaults</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void a.run(async () => {
              await api("/workspaces/" + ws.id + "/settings", "PUT", {
                record_limit: limit,
                chunk_size: chunk,
              });
              return "Processing defaults saved.";
            });
          }}
        >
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
            Characters per text chunk
            <input
              type="number"
              required
              min={100}
              max={4000}
              value={chunk}
              onChange={(e) => setChunk(+e.target.value)}
            />
          </label>
          {a.feedback}
          <Button disabled={a.busy}>
            <Save size={16} />
            Save defaults
          </Button>
        </form>
      </section>
    </>
  );
}
