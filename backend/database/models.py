from uuid import uuid4
from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, deferred
from time import time


class Base(DeclarativeBase):
    pass


def identity():
    return Column(String(36), primary_key=True, default=lambda: str(uuid4()))


def workspace_fk():
    return Column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )


class User(Base):
    __tablename__ = "users"
    id = identity()
    email = Column(String(254), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    password = Column(String(255), nullable=False)


class SessionToken(Base):
    __tablename__ = "sessions"
    digest = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires = Column(Float, nullable=False)


class Workspace(Base):
    __tablename__ = "workspaces"
    id = identity()
    owner = Column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(100), nullable=False)
    record_limit = Column(Integer, nullable=False, default=100)
    chunk_size = Column(Integer, nullable=False, default=800)


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("workspace_id", "fingerprint"),)
    id = identity()
    workspace_id = workspace_fk()
    name = Column(String(255), nullable=False)
    kind = Column(String(30), nullable=False)
    adapter = Column(String(30), nullable=False)
    fingerprint = Column(String(64))
    secret = deferred(Column(LargeBinary))
    original = deferred(Column(LargeBinary))
    status = Column(String(30), nullable=False, default="ready")
    created = Column(Float, nullable=False, default=time)


class Snapshot(Base):
    __tablename__ = "snapshots"
    source_id = Column(ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True)
    workspace_id = workspace_fk()
    payload = Column(JSON, nullable=False)


class Job(Base):
    __tablename__ = "jobs"
    id = identity()
    workspace_id = workspace_fk()
    source_id = Column(ForeignKey("sources.id", ondelete="SET NULL"))
    name = Column(String(255), nullable=False)
    action = Column(String(40), nullable=False)
    status = Column(String(30), nullable=False, default="processing")
    error = Column(String(300))
    started = Column(Float, nullable=False, default=time)
    finished = Column(Float)
