import sqlite3
import ipaddress
import ssl
from time import monotonic
from sqlalchemy import (
    MetaData,
    Table,
    URL,
    create_engine,
    inspect,
    literal_column,
    select,
    text,
)
from sqlalchemy.pool import NullPool
from backend.connectors.base import BaseConnector
from backend.connectors.policy import destination, InputError


class Relational(BaseConnector):
    engine = None
    connection = None

    def connect(self):
        s = self.spec
        target = destination(s)
        if s.kind == "sqlite":
            self.engine = create_engine(
                "sqlite://",
                poolclass=NullPool,
                creator=lambda: sqlite3.connect(
                    target.as_uri() + "?mode=ro", uri=True, timeout=5
                ),
            )
        else:
            drivers = {
                "mysql": "mysql+pymysql",
                "postgresql": "postgresql+psycopg",
                "mssql": "mssql+pyodbc",
            }
            args = {
                "mysql": {"connect_timeout": 5, "read_timeout": 15},
                "postgresql": {
                    "connect_timeout": 5,
                    "options": "-c default_transaction_read_only=on -c statement_timeout=15000",
                },
                "mssql": {"timeout": 5},
            }[s.kind]
            if not ipaddress.ip_address(target).is_loopback:
                if s.kind == "mysql":
                    args["ssl"] = ssl.create_default_context()
                if s.kind == "postgresql":
                    args["sslmode"] = "verify-full"
            if s.kind == "mssql":

                def attr(value):
                    return "{" + value.replace("}", "}}") + "}"

                odbc = (
                    "DRIVER={ODBC Driver 18 for SQL Server};SERVER="
                    + attr(f"{target},{s.port}")
                    + ";DATABASE="
                    + attr(s.database)
                    + ";UID="
                    + attr(s.username)
                    + ";PWD="
                    + attr(s.password)
                    + ";Encrypt=yes;TrustServerCertificate=no;ApplicationIntent=ReadOnly"
                )
                url = URL.create(drivers[s.kind], query={"odbc_connect": odbc})
            else:
                url = URL.create(
                    drivers[s.kind], s.username, s.password, target, s.port, s.database
                )
            self.engine = create_engine(
                url, connect_args=args, poolclass=NullPool, hide_parameters=True
            )
        self.connection = self.engine.connect()
        if s.kind == "sqlite":
            deadline = monotonic() + 30
            self.connection.connection.driver_connection.set_progress_handler(
                lambda: int(monotonic() > deadline), 10000
            )
            self.connection.exec_driver_sql("PRAGMA query_only=ON")
            self.connection.exec_driver_sql("PRAGMA trusted_schema=OFF")
        elif s.kind == "mysql":
            self.connection.exec_driver_sql("SET SESSION TRANSACTION READ ONLY")
        elif s.kind == "mssql":
            self.connection.connection.driver_connection.timeout = 15
        self.inspector = inspect(self.connection)

    def test(self):
        self.connection.execute(text("SELECT 1")).scalar_one()

    def tables(self):
        return sorted(self.inspector.get_table_names())

    def describe(self, name):
        if name not in self.tables():
            raise InputError("Unknown source table.")
        i = self.inspector
        if self.spec.kind == "mssql":
            rows = self.connection.execute(
                text("""
                SELECT tc.CONSTRAINT_NAME, k.COLUMN_NAME
                FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
                JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE k
                ON tc.CONSTRAINT_SCHEMA=k.CONSTRAINT_SCHEMA AND tc.CONSTRAINT_NAME=k.CONSTRAINT_NAME
                WHERE tc.TABLE_SCHEMA=:schema AND tc.TABLE_NAME=:name AND tc.CONSTRAINT_TYPE='UNIQUE'
                ORDER BY tc.CONSTRAINT_NAME, k.ORDINAL_POSITION
            """),
                {"name": name, "schema": i.default_schema_name},
            )
            groups = {}
            for key, column in rows:
                groups.setdefault(key, []).append(column)
            unique = [
                {"name": key, "column_names": cols} for key, cols in groups.items()
            ]
        else:
            unique = i.get_unique_constraints(name)
        return {
            "columns": [
                {
                    "name": c["name"],
                    "type": str(c["type"]),
                    "nullable": c.get("nullable"),
                    "comment": c.get("comment"),
                }
                for c in i.get_columns(name)
            ],
            "primary_key": i.get_pk_constraint(name).get("constrained_columns") or [],
            "foreign_keys": i.get_foreign_keys(name),
            "unique_constraints": unique,
            "unique_indexes": [idx for idx in i.get_indexes(name) if idx.get("unique")],
        }

    def fetch(self, name, limit, offset):
        schema = self.describe(name)
        table = Table(
            name, MetaData(), autoload_with=self.connection, resolve_fks=False
        )
        pk = schema["primary_key"]
        order = [table.c[k] for k in pk] or [literal_column("(SELECT 1)")]
        query = select(table).order_by(*order).limit(limit).offset(offset)
        for index, row in enumerate(
            self.connection.execute(query).mappings(), start=offset
        ):
            yield (
                dict(row),
                {
                    "table": name,
                    "record_id": {k: row[k] for k in pk} if pk else index,
                    "offset": index,
                },
            )

    def disconnect(self):
        try:
            if self.connection is not None:
                self.connection.close()
        finally:
            if self.engine is not None:
                self.engine.dispose()
