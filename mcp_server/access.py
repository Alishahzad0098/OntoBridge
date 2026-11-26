"""Expiring, revocable capabilities issued by the workspace owner."""

import hashlib
import secrets
import time
import threading
from collections import deque
from sqlalchemy import Column, String, Float, Boolean, ForeignKey
from backend.database.models import Base, workspace_fk
from backend.connectors.policy import InputError


class Grant(Base):
    __tablename__ = "mcp_grants"
    digest = Column(String(64), primary_key=True)
    workspace_id = workspace_fk()
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    ontology_id = Column(
        ForeignKey("semantic_projects.id", ondelete="CASCADE"), nullable=False
    )
    data = Column(Boolean, nullable=False)
    historical = Column(Boolean, nullable=False)
    expires = Column(Float, nullable=False)


class RemoteBinding(Base):
    __tablename__ = "mcp_remote_bindings"
    grant_id = Column(
        ForeignKey("mcp_grants.digest", ondelete="CASCADE"), primary_key=True
    )
    subject = Column(String(250), nullable=False)
    issuer = Column(String(500), nullable=False)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db, p, user, data=False, historical=False, seconds=86400):
    token = secrets.token_urlsafe(36)
    db.add(
        Grant(
            digest=digest(token),
            workspace_id=p.workspace_id,
            user_id=user,
            ontology_id=p.id,
            data=data,
            historical=historical,
            expires=time.time() + seconds,
        )
    )
    db.commit()
    return token


lock = threading.Lock()
windows = {}


def authorize(db, token, consume=False):
    return by_digest(db, digest(token), consume)


def by_digest(db, key, consume=False):
    g = db.get(Grant, key)
    if not g or g.expires <= time.time():
        raise InputError("MCP grant is missing, expired or revoked.")
    if consume:
        with lock:
            now = time.monotonic()
            for key in [k for k, q in windows.items() if not q or q[-1] <= now - 60]:
                del windows[key]
            q = windows.setdefault(g.digest, deque())
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) >= 120:
                raise InputError("MCP rate limit reached.")
            q.append(now)
    return g
