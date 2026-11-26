from sqlalchemy import event, inspect
from time import time
from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import deferred
from backend.database.models import Base, identity, workspace_fk


class Ontology(Base):
    __tablename__ = "semantic_projects"
    id = identity()
    workspace_id = workspace_fk()
    name = Column(String(150), nullable=False)
    description = Column(String(2000), nullable=False, default="")
    active = Column(String(36))
    next_number = Column(Integer, nullable=False, default=0)
    revision = Column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": revision}


class Edition(Base):
    __tablename__ = "semantic_versions"
    __table_args__ = (UniqueConstraint("ontology_id", "number"),)
    id = identity()
    ontology_id = Column(
        ForeignKey("semantic_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id = workspace_fk()
    parent_id = Column(String(36))
    number = Column(Integer)
    status = Column(String(16), nullable=False, default="draft")
    created = Column(Float, nullable=False, default=time)
    published_by = Column(String(36))
    published_at = Column(Float)
    config = Column(JSON, nullable=False)
    progress = Column(JSON, nullable=False, default=list)
    error = Column(String(400))
    inputs = deferred(Column(JSON, nullable=False, default=dict))
    graph = deferred(Column(JSON, nullable=False, default=dict))
    schema_snapshot = deferred(Column(JSON))
    schema_version = Column(String(16), nullable=False, default="1.0.0")
    digest = Column(String(64))
    revision = Column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": revision}


# Guard the storage boundary as well as HTTP transitions. Rollback changes the project pointer.


@event.listens_for(Edition, "before_update")
def protect_publication(mapper, connection, version):
    state = inspect(version).attrs.status.history
    if "published" in state.deleted or (
        version.status == "published" and not state.has_changes()
    ):
        raise ValueError("Published ontology versions are immutable.")
