from time import time, monotonic
import re
from backend.agent.planner import Clarify, parse_question, choose_term, make_plan
from backend.agent.data_access import retrieve
from backend.connectors.policy import InputError
from backend.ontology.verification.evidence import passage
from backend.database.models import Snapshot
from backend.trajectories.store import preferences, expire, persist
from backend.reasoning.inference import infer


def run_task(
    t, question, allow_proposed=False, term_id=None, mapping_id=None, *, evaluation=None
):
    pref = preferences(t.db, t.v.workspace_id)
    if evaluation is None:
        expire(t.db, t.v.workspace_id, pref.retention_days)
    start = monotonic()
    started = time()
    deadline = start + (
        evaluation["timeout_seconds"] if evaluation else pref.timeout_seconds
    )
    steps = []
    r = {
        "question": question,
        "version_id": t.v.id,
        "ontology_id": t.v.ontology_id,
        "status": "completed",
        "term_ids": [],
        "mapping_ids": [],
        "constraint_ids": [],
        "evidence": [],
        "plans": [],
        "results": [],
        "connections": [],
        "errors": [],
        "answer": "",
        "task_id": None,
    }

    def call(name, params, fn):
        if (
            len(steps) >= (evaluation["max_steps"] if evaluation else pref.max_steps)
            or monotonic() >= deadline
        ):
            raise InputError("Task exceeded its step or time budget.")
        entry = {"tool": name, "parameters": params, "outcome": "started"}
        steps.append(entry)
        try:
            out = fn()
        except Exception:
            entry["outcome"] = "error"
            raise
        entry["outcome"] = "returned"
        if name == "browse_semantics":
            entry["matches"] = out["total"]
        elif name == "resolve_semantics":
            entry["records_returned"] = sum(map(len, out["records"].values()))
        elif name == "get_semantic_evidence":
            entry["matched"] = bool(out and out["matches_captured_source"])
        elif name == "read_source":
            entry["rows_returned"] = len(out["rows"])
        if monotonic() > deadline:
            raise InputError("Task time budget reached.")
        return out

    answers = []
    try:
        manifest = call("get_semantic_manifest", {}, t.get_semantic_manifest)
        r["ontology_version"] = manifest["version"]
        questions = [question]
        if question.lower().startswith("compare "):
            questions = re.split(r"\s+and\s+", question[8:], maxsplit=1, flags=re.I)
            if len(questions) != 2:
                raise Clarify(
                    "Use ‘compare Concept A and Concept B’ for independent source results."
                )
        for part in questions:
            intent, subject, extra, month = parse_question(part)
            matches = call(
                "browse_semantics",
                {"family": "terms", "limit": 35},
                lambda: t.browse_semantics(subject, "terms", limit=35),
            )
            r["suggestions"] = matches["items"][:8]
            term = choose_term(t, subject, matches, term_id)
            r["term_ids"].append(term["id"])
            resolved = call(
                "resolve_semantics",
                {"ids": [term["id"]], "depth": 1, "limit": 200},
                lambda: t.resolve_semantics([term["id"]], 1, 200),
            )
            if resolved["truncated"]:
                raise Clarify(
                    "The semantic neighborhood exceeds the planning budget. Narrow the ontology or mapping."
                )
            ctx = resolved["records"]
            relevant_mappings = [
                m["id"]
                for m in ctx["mappings"]
                if m["term_id"] == term["id"]
                and (not mapping_id or m["id"] == mapping_id)
            ]
            if relevant_mappings and intent != "definition":
                neighborhood = call(
                    "resolve_semantics",
                    {"ids": relevant_mappings, "depth": 1, "limit": 200},
                    lambda: t.resolve_semantics(relevant_mappings, 1, 200),
                )
                if neighborhood["truncated"]:
                    raise Clarify(
                        "The mapping neighborhood exceeds the retrieval budget."
                    )
                rules = {
                    c["id"]: c
                    for c in ctx["constraints"] + neighborhood["records"]["constraints"]
                }
                ctx["constraints"] = list(rules.values())
            inherited = infer(t.graph, term["id"])
            for link in inherited:
                if link["predicate"] == "constrained_by":
                    rule = t.by[link["object"]][1]
                    ctx["constraints"].append(
                        {
                            **rule,
                            "evidence_ids": link["evidence_ids"],
                            "inheritance_premises": link["premises"],
                            "applicable_term_ids": [
                                *rule["applicable_term_ids"],
                                term["id"],
                            ],
                        }
                    )
            r["connections"] += [
                {
                    "from": x["source_term_id"],
                    "to": x["target_term_id"],
                    "relation": x["relation_type"],
                }
                for x in ctx["relations"]
            ][:10]
            plan = make_plan(
                t, term, ctx, intent, extra, month, allow_proposed, mapping_id
            )
            mids = plan["mapping_ids"]
            rules = plan["constraints"]
            applied = plan.get("applied", [])
            ids = list(
                dict.fromkeys(
                    term["evidence_ids"]
                    + [e for mid in mids for e in t.by[mid][1]["evidence_ids"]]
                    + [e for rule in rules for e in rule["evidence_ids"]]
                )
            )
            proofs = []
            for eid in ids:
                cached = next((e for e in r["evidence"] if e["id"] == eid), None)
                if cached:
                    proofs.append(cached)
                    continue
                ev = call(
                    "get_semantic_evidence",
                    {"id": eid},
                    lambda: t.get_semantic_evidence(eid),
                )
                if not ev or not ev["matches_captured_source"]:
                    raise InputError("Supporting evidence failed verification.")
                rec = ev["record"]
                info = {
                    k: rec[k]
                    for k in (
                        "id",
                        "source_id",
                        "source_type",
                        "source_locator",
                        "excerpt",
                    )
                }
                info["current_source"] = ev["current_source"]
                proofs.append(info)
                r["evidence"].append(info)
            q = plan["query"]
            r["plans"].append(
                {
                    "term": term["name"],
                    "term_id": term["id"],
                    "definition": term["definition"],
                    "verification_status": term["verification_status"],
                    "expected_result": plan["kind"],
                    "validation": "validated",
                    "mapping_ids": mids,
                    "applicable_constraints": [c["id"] for c in rules],
                    "applied_constraints": applied,
                    "inherited_from": {
                        rule["id"]: rule["inheritance_premises"]
                        for rule in rules
                        if "inheritance_premises" in rule
                    },
                    "source_query": q.model_dump() if q else None,
                    "evidence_ids": ids,
                }
            )
            r["mapping_ids"] += mids
            r["constraint_ids"] += applied
            if any(e["current_source"] != "matches" for e in proofs):
                raise InputError(
                    "A supporting source changed or is unavailable. Refresh and review this ontology before using the result."
                )
            if q:
                result = call(
                    "read_source",
                    {"source_id": q.source_id, "mapping_ids": mids},
                    lambda: retrieve(t.db, t.v, q, deadline),
                )
                r["results"].append(result)
                if result["truncated"]:
                    r["status"] = "partial"
                msg = (
                    str(result["rows"][0]["value"])
                    if q.aggregate
                    else f"{len(result['rows'])} live rows returned"
                )
                answers.append(
                    term["name"]
                    + " — "
                    + msg
                    + (" (bounded result)" if result["truncated"] else "")
                )
            else:
                rows = []
                for ev in proofs:
                    if ev["source_type"] != "document":
                        continue
                    captured = t.v.inputs[ev["source_id"]]
                    loc = dict(ev["source_locator"])
                    if loc["kind"] in {"record", "chunk"}:
                        loc["index"] = captured[
                            "text_chunks"
                            if loc["kind"] == "chunk"
                            else "structured_records"
                        ][loc["index"]]["original_index"]
                    current = t.db.get(Snapshot, ev["source_id"])
                    rows.append(
                        {
                            "passage": passage(current.payload, loc)[:2000],
                            "source_id": ev["source_id"],
                            "reference": loc,
                        }
                    )
                if rows:
                    r["results"].append(
                        {
                            "query": "Authorized document passage lookup",
                            "rows": rows,
                            "source_id": rows[0]["source_id"],
                            "coverage": "cited passages",
                            "truncated": False,
                        }
                    )
                answers.append(term["name"] + " — " + term["definition"])
    except Clarify as exc:
        r["status"] = "clarification"
        r["errors"].append(str(exc))
    except InputError as exc:
        r["status"] = "incomplete"
        r["errors"].append(str(exc))
    except Exception:
        r["status"] = "incomplete"
        r["errors"].append(
            "The query could not be completed with the selected source and mappings."
        )
    r["answer"] = " ".join(answers + r["errors"])
    r["duration"] = round(monotonic() - start, 3)
    r["tool_count"] = len(steps)
    if evaluation is not None:
        return r
    r["task_id"] = persist(t.db, t.v, pref, r, steps, started, r["duration"])
    return r
