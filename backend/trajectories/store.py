import re
from time import time
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    select,
    delete,
)
from sqlalchemy.exc import IntegrityError
from backend.database.models import Base, workspace_fk, identity
from backend.ontology.storage.repository import Missing


class Preferences(Base):
    __tablename__ = "agent_preferences"
    workspace_id = Column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    logging = Column(Boolean, nullable=False, default=True)
    record_text = Column(Boolean, nullable=False, default=False)
    retention_days = Column(Integer, nullable=False, default=30)
    max_steps = Column(Integer, nullable=False, default=24)
    timeout_seconds = Column(Integer, nullable=False, default=20)


class Task(Base):
    __tablename__ = "agent_tasks"
    id = identity()
    workspace_id = workspace_fk()
    ontology_id = Column(String(36), nullable=False)
    version_id = Column(String(36), nullable=False)
    started = Column(Float, nullable=False, index=True)
    duration = Column(Float, nullable=False)
    status = Column(String(20), nullable=False)
    trace = Column(JSON, nullable=False)


class Feedback(Base):
    __tablename__ = "agent_feedback"
    id = identity()
    workspace_id = workspace_fk()
    task_id = Column(
        ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating = Column(String(30), nullable=False)
    details = Column(JSON, nullable=False)
    created = Column(Float, nullable=False, default=time)


def preferences(db, wid):
    p = db.get(Preferences, wid)
    if not p:
        p = Preferences(workspace_id=wid)
        db.add(p)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            p = db.get(Preferences, wid)
    return p


def settings(p):
    return {
        k: getattr(p, k)
        for k in (
            "logging",
            "record_text",
            "retention_days",
            "max_steps",
            "timeout_seconds",
        )
    }


def expire(db, wid, days):
    db.execute(
        delete(Task).where(
            Task.workspace_id == wid, Task.started < time() - days * 86400
        )
    )
    db.commit()


def redact(text):
    text = re.sub(
        r"(?i)(?:https?|mongodb|postgres(?:ql)?|mysql)://[^\s]+", "[address]", text
    )
    text = re.sub(
        r"(?i)(?:bearer\s+|(?:password|secret|token|api[_ -]?key)\s*[:=]\s*)[^\s,;]+",
        "[secret]",
        text,
    )
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", text)
    return re.sub(r"\b\d[\d -]{7,}\d\b", "[number]", text)[:1600]


def question_key(wid, text):
    import hmac
    from backend.config import secret_key

    normalized = " ".join(re.findall(r"[^\W_]+", text.casefold()))
    return hmac.digest(
        secret_key(), ("question-v1/" + wid + "/" + normalized).encode(), "sha256"
    ).hex()


def persist(db, v, p, result, steps, started, duration):
    if not p.logging:
        return None
    task = Task(
        workspace_id=v.workspace_id,
        ontology_id=v.ontology_id,
        version_id=v.id,
        started=started,
        duration=duration,
        status=result["status"],
        trace={
            "question_key": question_key(v.workspace_id, result["question"]),
            "question": redact(result["question"]) if p.record_text else None,
            "tools": steps,
            "term_ids": result["term_ids"],
            "mapping_ids": result["mapping_ids"],
            "constraint_ids": result["constraint_ids"],
            "evidence_ids": [e["id"] for e in result["evidence"]],
            "source_queries": [
                {
                    "source_id": r["source_id"],
                    "table": r.get("table"),
                    "statement": r["query"],
                    "rows_returned": len(r["rows"]),
                }
                for r in result["results"]
            ],
            "summary": result["status"]
            + " · "
            + str(len(result["results"]))
            + " result sets",
            "errors": [redact(e) for e in result["errors"]],
        },
    )
    db.add(task)
    db.commit()
    return task.id


def task(db, wid, tid):
    t = db.scalar(select(Task).where(Task.workspace_id == wid, Task.id == tid))
    if not t:
        raise Missing("Task not found.")
    return t


def task_view(t):
    return {
        k: getattr(t, k)
        for k in (
            "id",
            "ontology_id",
            "version_id",
            "started",
            "duration",
            "status",
            "trace",
        )
    }
