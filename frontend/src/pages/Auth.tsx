import { useState, type FormEvent } from "react";
import { ArrowRight, Layers3, LockKeyhole } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Brand, Orbit, useAction } from "../components/shared";
import { Button } from "../components/ui/button";
import { api, type User } from "../lib/api";

export function Auth({ register }: { register: boolean }) {
  const nav = useNavigate(),
    client = useQueryClient(),
    action = useAction();
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [name, setName] = useState("");
  function submit(e: FormEvent) {
    e.preventDefault();
    void action.run(async () => {
      const u = await api<User>(
        "/auth/" + (register ? "register" : "login"),
        "POST",
        register ? { name, email, password } : { email, password },
      );
      client.setQueryData(["/users/me"], u);
      nav("/", { replace: true });
    });
  }
  return (
    <div className="auth">
      <aside>
        <Brand />
        <div className="authintro">
          <small>WORKSPACE CONSOLE</small>
          <h1>
            One workspace for
            <br />
            your source data.
          </h1>
          <p>
            Bring databases and documents together in a structured, traceable
            collection.
          </p>
          <Orbit />
        </div>
        <div className="authfoot">
          <Layers3 size={16} /> Universal ontology layer
        </div>
      </aside>
      <main>
        <div className="sign">
          <div className="tile violet">
            <LockKeyhole />
          </div>
          <h1>{register ? "Create your account" : "Welcome back"}</h1>
          <p>
            {register
              ? "Set up your first OntoBridge workspace."
              : "Sign in to your OntoBridge workspace."}
          </p>
          <form onSubmit={submit}>
            {register && (
              <label>
                Full name
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                  maxLength={100}
                  autoComplete="name"
                />
              </label>
            )}
            <label>
              Email address
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                required
                minLength={register ? 10 : 1}
                maxLength={256}
                placeholder={register ? "At least 10 characters" : ""}
                autoComplete={register ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            {action.feedback}
            <Button disabled={action.busy}>
              {register ? "Create account" : "Sign in"}
              <ArrowRight size={16} />
            </Button>
          </form>
          <p>
            {register ? "Already registered? " : "New to OntoBridge? "}
            <Link to={register ? "/login" : "/register"}>
              {register ? "Sign in" : "Create an account"}
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
