from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from backend.config import DB_URL

engine = create_engine(DB_URL, pool_pre_ping=True)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def configure_sqlite(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")


Session = sessionmaker(engine, expire_on_commit=False)


def database():
    with Session() as session:
        yield session
