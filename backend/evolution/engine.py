"""Persistent, owner-triggered rounds over immutable source inputs and frozen evaluation cases."""

from copy import deepcopy
from collections import Counter
from time import time
from typing import Literal
from pydantic import Field, JsonValue
from sqlalchemy import Column, ForeignKey, Float, Integer, String, JSON, select
from backend.database.models import Base, identity, workspace_fk, Source, Snapshot
from backend.ontology.content.models import Typed, FAMILIES, stable_id
from backend.ontology.storage.models import Edition
from backend.ontology.storage import repository as repo
from backend.ontology.tools.retrieval import SemanticTools, compare_ontology_versions
from backend.ontology.schema.validation import validate_semantics
from backend.ontology.verification.evidence import hash_value
from backend.ontology.builder.explore import BuildSettings
from backend.ontology.builder.pipeline import Construction
from backend.connectors.policy import InputError
from backend.trajectories import store
from backend.agent.task_runner import run_task


class TriggerSettings(Base):
    __tablename__ = "evolution_trigger_settings"
    ontology_id = Column(
        ForeignKey("semantic_projects.id", ondelete="CASCADE"), primary_key=True
    )
    threshold = Column(Integer, nullable=False, default=2)


class Evolution(Base):
    __tablename__ = "evolution_sessions"
    id = identity()
    workspace_id = workspace_fk()
    ontology_id = Column(
        ForeignKey("semantic_projects.id", ondelete="CASCADE"), nullable=False
    )
    parent = Column(String(36), nullable=False)
    candidate = Column(String(36))
    published = Column(String(36))
    mode = Column(String(15), nullable=False)
    status = Column(String(20), nullable=False, default="created")
    created = Column(Float, default=time, nullable=False)
    finished = Column(Float)
    config = Column(JSON, nullable=False)
    diagnosis = Column(JSON, nullable=False)
    reserve = Column(JSON, nullable=False)
    history = Column(JSON, default=list, nullable=False)
    round = Column(Integer, default=0, nullable=False)
    revision = Column(Integer, default=1, nullable=False)
    __mapper_args__ = {"version_id_col": revision}


class Case(Typed):
    question: str = Field(default="", max_length=700)
    task_id: str | None = None
    expected: str | int | float
    kind: Literal["value", "definition"] = "value"
    evidence_ids: list[str] = Field(default_factory=list, max_length=10)
    mapping_ids: list[str] = Field(default_factory=list, max_length=10)
    constraint_ids: list[str] = Field(default_factory=list, max_length=10)
    term_ids: list[str] = Field(default_factory=list, max_length=10)
    expected_table: str | None = Field(default=None, max_length=150)
    expected_aggregate: (
        Literal["count", "count_distinct", "sum", "avg", "min", "max"] | None
    ) = None


class Start(Typed):
    mode: Literal["fixed", "rolling"] = "fixed"
    diagnosis_ids: list[str] = Field(min_length=1, max_length=40)
    reserve: list[Case] = Field(min_length=2, max_length=12)
    rounds: int = Field(default=2, ge=1, le=5)
    time_minutes: int = Field(default=60, ge=1, le=1440)
    minimum_gain: float = Field(default=0.01, gt=0, le=1)
    minimum_accuracy: float = Field(default=0.5, ge=0, le=1)
    approved_expectations: bool = False
    allow_proposed: bool = False
    provider: Literal["offline", "openai", "ollama"] = "offline"
    share_passages: bool = False
    model_batches: int = Field(default=0, ge=0, le=5)


class Patch(Typed):
    operation: Literal[
        "model_alias",
        "restore_rule",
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
    ] = "restore_rule"
    target_id: str = ""
    family: Literal["terms", "mappings", "relations", "constraints"] = "terms"
    hypothesis: str = Field(default="", max_length=800)
    values: dict[str, JsonValue] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


def view(s):
    return {
        **{
            k: getattr(s, k)
            for k in (
                "id",
                "parent",
                "candidate",
                "published",
                "mode",
                "status",
                "created",
                "finished",
                "round",
                "revision",
                "diagnosis",
                "history",
                "config",
            )
        },
        "reserve_count": len(s.reserve),
    }


def owned(db, p, sid):
    s = db.get(Evolution, sid)
    if not s or s.workspace_id != p.workspace_id or s.ontology_id != p.id:
        raise repo.Missing("Evolution session not found.")
    return s


def tasks(db, p):
    return list(
        db.scalars(
            select(store.Task)
            .where(
                store.Task.workspace_id == p.workspace_id,
                store.Task.ontology_id == p.id,
                store.Task.version_id == p.active,
            )
            .order_by(store.Task.started.desc())
            .limit(300)
        )
    )


def diagnose(db, t):
    reviews = list(
        db.scalars(
            select(store.Feedback).where(
                store.Feedback.workspace_id == t.workspace_id,
                store.Feedback.task_id == t.id,
            )
        )
    )
    details = [f.details for f in reviews]
    errors = " ".join(t.trace.get("errors", [])).lower()
    if any(d.get("incorrect_constraint") for d in details):
        kind = "incorrect constraint"
        layer = "content"
    elif any(d.get("incorrect_mapping") for d in details):
        kind = "incorrect mapping"
        layer = "content"
    elif any(d.get("missing_definition") for d in details):
        kind = "missing term"
        layer = "content"
    elif any(
        w in errors
        for w in (
            "unavailable",
            "source changed",
            "permissions",
            "time budget",
            "could not be completed",
        )
    ):
        kind = "source or execution failure"
        layer = "external"
    elif (
        t.trace.get("channel") == "mcp"
        and t.trace.get("returned_ids") == []
        or "exact concept" in errors
    ):
        kind = "failed semantic retrieval"
        layer = "tool"
    elif "exceeds the" in errors and "budget" in errors:
        kind = "excessive semantic context"
        layer = "tool"
    elif "supporting evidence failed" in errors:
        kind = "missing or changed evidence"
        layer = "content"
    elif "reference" in errors or "schema" in errors:
        kind = "schema mismatch"
        layer = "schema"
    elif "mapping" in errors:
        kind = "ambiguous mapping"
        layer = "content"
    elif any(f.rating != "correct" for f in reviews):
        kind = "reported incorrect answer"
        layer = "unattributed"
    elif t.status == "clarification":
        kind = "task ambiguity"
        layer = "external"
    else:
        kind = "no diagnosed deficiency"
        layer = "unattributed"
    return {
        "task_id": t.id,
        "layer": layer,
        "issue": kind,
        "status": t.status,
        "term_ids": t.trace.get("term_ids", []),
        "mapping_ids": t.trace.get("mapping_ids", []),
        "feedback_ids": [f.id for f in reviews],
        "question_key": t.trace.get("question_key"),
        "recommendation": {
            "schema": "Review the application schema with engineering",
            "tool": "Review retrieval behavior with engineering",
            "external": "Investigate upstream execution before changing the ontology",
        }.get(layer, "Review the cited source evidence"),
    }


def overview(db, p, threshold=None):
    saved = db.get(TriggerSettings, p.id)
    threshold = threshold or (saved.threshold if saved else 2)
    store.expire(
        db, p.workspace_id, store.preferences(db, p.workspace_id).retention_days
    )
    rows = tasks(db, p)
    diag = [diagnose(db, t) for t in rows]
    counts = Counter(
        d["issue"] for d in diag if d["issue"] != "no diagnosed deficiency"
    )
    rec = [f"{k} ({n})" for k, n in counts.items() if n >= threshold]
    done = sum(t.status == "completed" for t in rows)
    if done >= threshold:
        rec.append("Completed-task threshold reached")
    if sum(bool(d["feedback_ids"]) for d in diag) >= threshold:
        rec.append("Repeated feedback")
    parent = db.get(Edition, p.active) if p.active else None
    if parent:
        for sid, src in parent.inputs.items():
            current = db.get(Snapshot, sid)
            if current and current.payload.get("schema_info") != src["schema_info"]:
                rec.append("Source schema changed")
                break
        if db.scalar(
            select(Source.id)
            .where(
                Source.workspace_id == p.workspace_id,
                Source.kind == "document",
                Source.created > parent.created,
            )
            .limit(1)
        ):
            rec.append("New document available")
    consumed = {
        fid
        for previous in db.scalars(
            select(Evolution.diagnosis).where(
                Evolution.ontology_id == p.id, Evolution.status == "accepted"
            )
        )
        for item in previous
        for fid in item["feedback_ids"]
    }
    pending = sum(fid not in consumed for d in diag for fid in d["feedback_ids"])
    return {
        "pending_feedback": pending,
        "active": p.active,
        "published_versions": p.next_number,
        "completed": done,
        "feedback": sum(len(d["feedback_ids"]) for d in diag),
        "diagnoses": diag,
        "recommendations": rec,
        "threshold": threshold,
    }


def start(db, p, body):
    if not p.active or not body.approved_expectations:
        raise InputError(
            "Publish a parent and approve independent expected outcomes first."
        )
    available = {t.id: t for t in tasks(db, p)}
    if set(body.diagnosis_ids) - available.keys():
        raise InputError("Diagnosis tasks must belong to the active parent.")
    diagnosis = [diagnose(db, available[i]) for i in dict.fromkeys(body.diagnosis_ids)]
    used = {
        " ".join((available[i].trace.get("question") or "").lower().split())
        for i in body.diagnosis_ids
    }
    used_keys = {d["question_key"] for d in diagnosis if d["question_key"]}
    parent = repo.edition(db, p, p.active)
    construction_questions = parent.config.get("effective_workload", {}).get(
        "questions", []
    )
    used_keys.update(
        store.question_key(p.workspace_id, q) for q in construction_questions
    )
    reserve = []
    for case in body.reserve:
        c = case.model_dump()
        if body.mode == "rolling" and not case.task_id:
            raise InputError(
                "Rolling reserves require a separate retained task for each case."
            )
        if case.task_id:
            if case.task_id not in available or case.task_id in body.diagnosis_ids:
                raise InputError(
                    "Diagnosis and reserve tasks must be disjoint and authorized."
                )
            c["question"] = available[case.task_id].trace.get("question") or ""
        q = " ".join(c["question"].lower().split())
        key = store.question_key(p.workspace_id, q)
        if not q or q in used or key in used_keys:
            raise InputError(
                "Each reserve question must be present, independent and unique."
            )
        if case.kind == "definition" and (
            not case.evidence_ids
            or not isinstance(case.expected, str)
            or not case.expected.strip()
        ):
            raise InputError(
                "Document cases require an expected fact and supporting evidence IDs."
            )
        used_keys.add(key)
        used.add(q)
        reserve.append(c)
    if body.provider != "offline":
        from backend.ai.providers import provider

        if not body.share_passages or not body.model_batches:
            raise InputError(
                "A model requires explicit sharing consent and an authorized batch budget."
            )
        provider(body.provider, True)
    prefs = store.preferences(db, p.workspace_id)
    s = Evolution(
        workspace_id=p.workspace_id,
        ontology_id=p.id,
        parent=p.active,
        mode=body.mode,
        diagnosis=diagnosis,
        reserve=reserve,
        config={
            "rounds": body.rounds,
            "time_minutes": body.time_minutes,
            "minimum_gain": body.minimum_gain,
            "minimum_accuracy": body.minimum_accuracy,
            "allow_proposed": body.allow_proposed,
            "max_steps": prefs.max_steps,
            "timeout_seconds": prefs.timeout_seconds,
            "provider": body.provider,
            "share_passages": body.share_passages,
            "model_batches": body.model_batches if body.provider != "offline" else 0,
            "max_output_tokens_per_attempt": 1500,
            "approval": "owner",
            "reserve_hash": hash_value(reserve),
            "checkpoint": max(available[i].started for i in body.diagnosis_ids),
        },
    )
    db.add(s)
    db.commit()
    return s


def proposed(parent, diagnosis, patch, actor, model_proposed):
    graph = deepcopy(parent.graph)
    if patch.operation == "restore_rule":
        mids = {
            i
            for d in diagnosis
            if d["issue"] == "incorrect constraint"
            for i in d["mapping_ids"]
        }
        if not mids:
            raise InputError(
                "Automatic rule repair needs a diagnosis identifying a questioned constraint and its mapping."
            )
        settings = BuildSettings.model_validate(
            {k: v for k, v in parent.config.items() if k in BuildSettings.model_fields}
            | {"provider": "offline"}
        )
        reconstructed = Construction(
            parent.ontology_id,
            parent.workspace_id,
            deepcopy(parent.inputs),
            settings,
            lambda *_: None,
        ).build()
        old = {r["id"]: r for r in graph["constraints"]}
        for rule in reconstructed["constraints"]:
            if rule["structured_rule"][
                "operation"
            ] != "filter" or not mids.intersection(rule["applicable_mapping_ids"]):
                continue
            if patch.target_id and rule["id"] != patch.target_id:
                continue
            if (
                rule["id"] in old
                and old[rule["id"]]["structured_rule"] == rule["structured_rule"]
            ):
                continue
            if rule["id"] in old:
                graph["constraints"].remove(old[rule["id"]])
            graph["constraints"].append(rule)
            return graph, rule["id"], rule["evidence_ids"]
        raise InputError(
            "No missing evidence-backed rule matched the diagnosed mapping."
        )
    families = {
        "add_term": "terms",
        "modify_term": "terms",
        "add_alias": "terms",
        "modify_mapping": "mappings",
        "add_relation": "relations",
        "modify_relation": "relations",
        "add_constraint": "constraints",
        "modify_constraint": "constraints",
    }
    family = families.get(patch.operation, patch.family)
    if not patch.hypothesis.strip() or not patch.evidence_ids:
        raise InputError("Provide a hypothesis and evidence IDs.")
    if set(patch.evidence_ids) - {e["id"] for e in graph["evidence"]}:
        raise InputError("Evidence must belong to the frozen parent.")
    vals = patch.values.copy()
    if vals.keys() & {
        "id",
        "workspace_id",
        "review_status",
        "verification_status",
        "created_by",
        "confidence",
        "reviewed_by",
        "reviewed_at",
        "evidence_ids",
        "created_at",
    }:
        raise InputError("Identity, evidence and audit fields are server controlled.")
    add = patch.operation in {"add_term", "add_relation", "add_constraint"}
    rec = next((r for r in graph[family] if r["id"] == patch.target_id), None)
    if add:
        rec = {
            "id": stable_id(parent.ontology_id, family, patch.operation, vals),
            "created_by": actor,
            "workspace_id": parent.workspace_id,
            "evidence_ids": [],
        }
        graph[family].append(rec)
    elif not rec:
        raise InputError("Target record does not exist.")
    if patch.operation == "add_alias":
        alias = vals.get("alias")
        if not isinstance(alias, str) or not alias.strip():
            raise InputError("Enter an alias.")
        rec["aliases"] = list(dict.fromkeys(rec["aliases"] + [alias]))
    elif patch.operation not in {"deprecate", "attach_evidence"}:
        rec.update(vals)
    from backend.ontology.content.models import now

    rec.update(
        reviewed_by=actor,
        reviewed_at=now(),
        confidence="AI estimate" if model_proposed else "human assessment",
        review_status="rejected" if patch.operation == "deprecate" else "pending",
        verification_status="rejected"
        if patch.operation == "deprecate"
        else "proposed",
        evidence_ids=list(dict.fromkeys(rec["evidence_ids"] + patch.evidence_ids)),
    )
    if family == "terms":
        rec["canonical_name"] = str(rec.get("name", "")).casefold()
    try:
        normalized = FAMILIES[family].model_validate(rec).model_dump()
    except ValueError:
        raise InputError("Patch violates the typed record schema.")
    rec.update(normalized)
    return graph, rec["id"], patch.evidence_ids


def stop(db, s, status, detail):
    s.status = status
    s.finished = time()
    s.reserve = [{"case": i + 1} for i in range(len(s.reserve))]
    s.history = [*s.history, {"stage": status, "detail": detail, "at": time()}]
    db.commit()
    return s


def check(db, p, s, revision):
    if revision != s.revision:
        raise repo.Conflict("Session changed. Refresh.")
    if s.status in {"accepted", "cancelled", "incomplete"}:
        raise repo.Conflict("Session is terminal.")
    if time() > s.created + s.config["time_minutes"] * 60:
        return stop(db, s, "incomplete", "Frozen time budget expired")
    if p.active != s.parent:
        return stop(db, s, "incomplete", "Parent is no longer active")


def generate(db, p, s, patch, actor):
    model_proposed = patch.operation == "model_alias"
    if s.status not in {"created", "running"} or s.round >= s.config["rounds"]:
        raise repo.Conflict("Round unavailable.")
    parent = repo.edition(db, p, s.parent)
    if s.status == "created":
        s.status = "running"
        s.history = [
            *s.history,
            {
                "stage": "diagnosis and attribution",
                "at": time(),
                "findings": [
                    {"layer": d["layer"], "issue": d["issue"], "task_id": d["task_id"]}
                    for d in s.diagnosis
                ],
            },
        ]
        db.commit()
    if patch.operation == "model_alias":
        from backend.ai.providers import provider

        if s.config["provider"] == "offline" or not s.config["share_passages"]:
            raise InputError("Model proposals were not authorized for this session.")
        used = sum(x["stage"] == "model batch reserved" for x in s.history)
        if used >= s.config["model_batches"]:
            raise InputError("Model request budget exhausted.")
        term = next(
            (t for t in parent.graph["terms"] if t["id"] == patch.target_id), None
        )
        evidence = [
            e for e in parent.graph["evidence"] if e["id"] in patch.evidence_ids
        ][:4]
        if not term or not evidence:
            raise InputError("Choose a target term and up to four captured passages.")
        s.history = [*s.history, {"stage": "model batch reserved", "at": time()}]
        db.commit()
        proposals = provider(s.config["provider"], True).propose(
            [e["excerpt"] for e in evidence],
            ["Identify an explicit alias for " + term["name"]],
        )
        proposal = next(
            (
                x
                for x in proposals
                if x.kind == "alias"
                and x.name.casefold() == term["name"].casefold()
                and x.target
                and x.target.casefold() in x.quote.casefold()
            ),
            None,
        )
        if not proposal:
            raise InputError("No grounded alias proposal was returned.")
        patch = Patch(
            operation="add_alias",
            target_id=term["id"],
            values={"alias": proposal.target},
            hypothesis="Model-proposed alias from an exact source quotation",
            evidence_ids=[evidence[proposal.slot]["id"]],
        )
    graph, target, ev = proposed(parent, s.diagnosis, patch, actor, model_proposed)
    if graph == parent.graph:
        raise InputError("The patch did not change semantic content.")
    report = validate_semantics(graph, parent.inputs, p.workspace_id)
    if not report["valid"]:
        raise InputError(report["errors"][0]["message"])
    cand = Edition(
        workspace_id=p.workspace_id,
        ontology_id=p.id,
        parent_id=parent.id,
        status="experiment",
        config=parent.config,
        inputs=parent.inputs,
        graph=graph,
        progress=[],
    )
    db.add(cand)
    db.flush()
    s.round += 1
    s.candidate = cand.id
    s.status = "evaluating"
    diff = compare_ontology_versions(parent, cand)
    changes = [
        {
            "family": family,
            "before": next(
                (r for r in parent.graph[family] if r["id"] == target), None
            ),
            "after": next((r for r in graph[family] if r["id"] == target), None),
        }
        for family in FAMILIES
        if any(r["id"] == target for r in graph[family])
    ]
    s.history = [
        *s.history,
        {
            "round": s.round,
            "changes": changes,
            "stage": "candidate validated",
            "initiated_by": actor,
            "proposal_provider": s.config["provider"] if model_proposed else "offline",
            "candidate": cand.id,
            "label": f"v{parent.number}-c{s.round}",
            "target": target,
            "evidence_ids": ev,
            "hypothesis": patch.hypothesis
            or "Restore the source-backed rule on the diagnosed mapping.",
            "operation": patch.operation,
            "expected_improvement": "Correct the diagnosed semantic behavior on independent tasks",
            "risk": "The proposed change could alter previously correct answers.",
            "diff": diff,
            "digest": hash_value(graph),
            "at": time(),
        },
    ]
    db.commit()
    return s


def score(db, p, v, case, limits):
    t = SemanticTools(v, p.active, db)
    r = run_task(
        t,
        case["question"],
        allow_proposed=limits.get("allow_proposed", False),
        evaluation=limits,
    )
    rows = [row for result in r["results"] for row in result["rows"]]
    value = rows[0].get("value") if len(rows) == 1 else None
    ids = {e["id"] for e in r["evidence"]}
    coverage = bool(ids) and set(case["evidence_ids"]) <= ids
    mapped = set(case["mapping_ids"]) <= set(r["mapping_ids"])
    applied = set(case["constraint_ids"]) <= set(r["constraint_ids"])
    terms = set(case.get("term_ids", [])) <= set(r["term_ids"])
    plans = [p["source_query"] for p in r["plans"] if p["source_query"]]
    table = case.get("expected_table")
    aggregate = case.get("expected_aggregate")
    query_ok = not (table or aggregate) or any(
        (not table or q["table"] == table)
        and (not aggregate or (q["aggregate"] or {}).get("function") == aggregate)
        for q in plans
    )
    fact = str(case["expected"]).casefold()
    match = (
        (value == case["expected"])
        if case["kind"] == "value"
        else fact in r["answer"].casefold()
        and any(
            e["id"] in case["evidence_ids"] and fact in e["excerpt"].casefold()
            for e in r["evidence"]
        )
    )
    return {
        "correct": bool(
            r["status"] == "completed"
            and match
            and coverage
            and mapped
            and applied
            and terms
            and query_ok
        ),
        "status": r["status"],
        "answer_match": match,
        "evidence": coverage,
        "mapping": mapped if case["mapping_ids"] else None,
        "constraints": applied if case["constraint_ids"] else None,
        "term_retrieval": terms if case.get("term_ids") else None,
        "query_shape": query_ok if table or aggregate else None,
        "latency": r["duration"],
        "calls": r["tool_count"],
        "fingerprint": hash_value([r["status"], rows, r["answer"]]),
    }


def evaluate(db, p, s):
    if s.status != "evaluating":
        raise repo.Conflict("Generate a candidate before evaluating.")
    parent = repo.edition(db, p, s.parent)
    candidate = repo.edition(db, p, s.candidate)
    valid = validate_semantics(candidate.graph, candidate.inputs, p.workspace_id)[
        "valid"
    ]
    cases = [
        event["measurement"]
        for event in s.history
        if event["stage"] == "case evaluated" and event["round"] == s.round
    ]
    reliable = all(x["stable"] for x in cases)
    for i, case in enumerate(s.reserve):
        if i < len(cases):
            continue

        def execute(v):
            remain = s.created + s.config["time_minutes"] * 60 - time()
            if remain <= 0:
                raise TimeoutError()
            return score(
                db,
                p,
                v,
                case,
                {
                    **s.config,
                    "timeout_seconds": min(s.config["timeout_seconds"], remain),
                },
            )

        try:
            a = execute(parent)
            b = execute(candidate)
            repeat = execute(parent)
        except TimeoutError:
            return stop(db, s, "incomplete", "Evaluation deadline reached")
        stable = a["fingerprint"] == repeat["fingerprint"] and "incomplete" not in {
            a["status"],
            b["status"],
        }
        reliable &= stable
        cases.append({"case": i + 1, "parent": a, "candidate": b, "stable": stable})
        s.history = [
            *s.history,
            {
                "stage": "case evaluated",
                "round": s.round,
                "at": time(),
                "measurement": cases[-1],
            },
        ]
        db.commit()
    n = len(cases)
    pa = sum(x["parent"]["correct"] for x in cases) / n
    ca = sum(x["candidate"]["correct"] for x in cases) / n
    regressions = sum(
        x["parent"]["correct"] and not x["candidate"]["correct"] for x in cases
    )
    passed = (
        valid
        and reliable
        and not regressions
        and ca - pa >= s.config["minimum_gain"]
        and ca >= s.config["minimum_accuracy"]
        and all(x["candidate"]["evidence"] for x in cases)
    )
    s.history = [
        *s.history,
        {
            "stage": "evaluation",
            "round": s.round,
            "cases": cases,
            "parent_accuracy": pa,
            "candidate_accuracy": ca,
            "regressions": regressions,
            "reliable": reliable,
            "valid": valid,
            "passed": bool(passed),
            "at": time(),
        },
    ]
    s.status = "awaiting review"
    db.commit()
    return s


def advance(db, p, s, action, revision, user, patch):
    ended = check(db, p, s, revision)
    if ended:
        return ended
    if action == "cancel":
        return stop(db, s, "cancelled", "Owner cancelled")
    if action == "generate":
        return generate(db, p, s, patch, user)
    if action == "evaluate":
        return evaluate(db, p, s)
    if s.status != "awaiting review":
        raise repo.Conflict("Evaluate the round first.")
    if action == "reject":
        if s.round >= s.config["rounds"]:
            return stop(db, s, "incomplete", "Round budget exhausted")
        s.status = "running"
        s.history = [*s.history, {"stage": "rejected", "round": s.round, "at": time()}]
        db.commit()
        return s
    if not s.history[-1].get("passed"):
        raise repo.Conflict("Evaluation gate did not pass.")
    cand = repo.edition(db, p, s.candidate)
    if hash_value(cand.graph) != next(
        x["digest"] for x in reversed(s.history) if x["stage"] == "candidate validated"
    ):
        raise repo.Conflict("Candidate changed after validation.")
    v = Edition(
        workspace_id=p.workspace_id,
        ontology_id=p.id,
        parent_id=s.parent,
        status="candidate",
        inputs=cand.inputs,
        graph=deepcopy(cand.graph),
        config=cand.config,
        progress=[],
    )
    db.add(v)
    db.flush()
    s.status = "accepted"
    s.finished = time()
    s.published = v.id
    s.reserve = [{"case": i + 1} for i in range(len(s.reserve))]
    s.history = [
        *s.history,
        {
            "stage": "published",
            "at": time(),
            "owner": user,
            "checkpoint": s.config["checkpoint"],
        },
    ]
    repo.publish(db, p, v, v.revision, user)
    from backend.graph import neo4j_adapter as neo

    if neo.configured():
        from backend.graph.projection import project

        neo.sync(db, v, project(v))
    return s


def expire_sessions(db):
    for s in db.scalars(
        select(Evolution).where(
            Evolution.status.in_(
                ["created", "running", "evaluating", "awaiting review"]
            )
        )
    ):
        if time() > s.created + s.config["time_minutes"] * 60:
            stop(db, s, "incomplete", "Frozen session expired")
