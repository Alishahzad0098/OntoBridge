"""Build a single parameterized SELECT from typed catalog references. No free-form source SQL."""

import json
import subprocess
import sys
from time import monotonic
from datetime import date, datetime
from sqlalchemy import Date, DateTime
from sqlalchemy import MetaData, Table, select, func, and_, distinct
from sqlalchemy.dialects import sqlite
import sqlglot
from sqlglot import exp
from pydantic import Field
from backend.config import ROOT, cipher
from backend.connectors.policy import InputError
from backend.database.models import Source
from backend.ontology.content.models import Typed, Filter, Aggregate, Join
from backend.ontology.schema.validation import fields
from backend.preprocessing.contract import json_value


class SourceQuery(Typed):
    source_id: str
    table: str
    columns: list[str] = Field(default_factory=list, max_length=15)
    filters: list[Filter] = Field(default_factory=list, max_length=12)
    joins: list[Join] = Field(default_factory=list, max_length=3)
    aggregate: Aggregate | None = None
    limit: int = Field(default=25, ge=1, le=100)


def validate_spec(q, catalog):
    if q.table not in catalog:
        raise InputError("Table outside the selected source catalog.")
    allowed = {q.table}
    for j in q.joins:
        if (
            j.left_table not in allowed
            or j.right_table in allowed
            or j.right_table not in catalog
        ):
            raise InputError("Invalid join chain.")
        fk = next(
            (
                f
                for f in catalog[j.left_table].get("foreign_keys", [])
                if f["referred_table"] == j.right_table
                and f["referred_columns"] == j.right_columns
                and f["constrained_columns"] == j.left_columns
            ),
            None,
        )
        if not fk:
            raise InputError("Join must match a captured foreign key.")
        allowed.add(j.right_table)

    def resolve(field):
        if field in fields(catalog[q.table]):
            return q.table, field
        for table in allowed:
            if field.startswith(table + ".") and field[len(table) + 1 :] in fields(
                catalog[table]
            ):
                return table, field[len(table) + 1 :]
        raise InputError("Field outside the authorized query catalog.")

    for f in [*q.columns, *(p.field for p in q.filters)]:
        resolve(f)
    if q.aggregate:
        if q.aggregate.field:
            resolve(q.aggregate.field)
        elif q.aggregate.function != "count":
            raise InputError("Aggregation requires a field.")
    if any(f.operator == "unique" for f in q.filters):
        raise InputError("Uniqueness is a constraint, not a row predicate.")
    return resolve


def validate_select(sql, tables):
    statements = sqlglot.parse(sql, read="sqlite")
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise InputError("Expected one SELECT.")
    allowed = {
        "Select",
        "Column",
        "Star",
        "Identifier",
        "Alias",
        "From",
        "Table",
        "Where",
        "Join",
        "And",
        "EQ",
        "NEQ",
        "GT",
        "GTE",
        "LT",
        "LTE",
        "Not",
        "Is",
        "Null",
        "Literal",
        "Offset",
        "Limit",
        "Count",
        "Sum",
        "Avg",
        "Min",
        "Max",
        "Distinct",
        "Neg",
        "Boolean",
        "Paren",
    }
    if any(type(x).__name__ not in allowed for x in statements[0].walk()):
        raise InputError("Query outside supported read operations.")
    if any(
        t.name not in tables or t.db or t.catalog
        for t in statements[0].find_all(exp.Table)
    ):
        raise InputError("Query outside authorized catalog.")


def sql_read(c, q, catalog):
    resolve = validate_spec(q, catalog)
    tables = {}
    for name in [q.table, *[j.right_table for j in q.joins]]:
        if name not in c.tables():
            raise InputError("A mapped source table is unavailable.")
        tables[name] = Table(
            name, MetaData(), autoload_with=c.connection, resolve_fks=False
        )

    def col(name):
        t, f = resolve(name)
        if f not in tables[t].c:
            raise InputError("Mapped column no longer exists.")
        return tables[t].c[f]

    root = tables[q.table]
    for j in q.joins:
        root = root.join(
            tables[j.right_table],
            and_(
                *(
                    tables[j.left_table].c[a] == tables[j.right_table].c[b]
                    for a, b in zip(j.left_columns, j.right_columns)
                )
            ),
        )
    if q.aggregate:
        agg = q.aggregate
        fn = {
            "count": func.count,
            "sum": func.sum,
            "avg": func.avg,
            "min": func.min,
            "max": func.max,
            "count_distinct": func.count,
        }[agg.function]
        expression = (
            fn(distinct(col(agg.field)))
            if agg.function == "count_distinct"
            else fn(col(agg.field))
            if agg.field
            else fn()
        )
        selected = [expression.label("value")]
    else:
        if not q.columns:
            raise InputError("Choose at least one permitted field.")
        selected = [col(f).label(f) for f in q.columns]
    stmt = select(*selected).select_from(root)
    for p in q.filters:
        a = col(p.field)
        value = p.value
        if isinstance(value, str) and isinstance(a.type, (Date, DateTime)):
            try:
                value = (
                    datetime.fromisoformat(value)
                    if isinstance(a.type, DateTime)
                    else date.fromisoformat(value)
                )
            except ValueError:
                raise InputError("Use an ISO date for the mapped date field.")
        condition = (
            a.is_not(None)
            if p.operator == "present"
            else {
                "eq": a.__eq__,
                "ne": a.__ne__,
                "gt": a.__gt__,
                "ge": a.__ge__,
                "lt": a.__lt__,
                "le": a.__le__,
            }[p.operator](value)
        )
        stmt = stmt.where(condition)
    stmt = stmt.limit(q.limit + 1)
    validate_select(
        str(
            stmt.compile(
                dialect=sqlite.dialect(), compile_kwargs={"literal_binds": True}
            )
        ),
        set(tables),
    )
    rows = [json_value(dict(row)) for row in c.connection.execute(stmt).mappings()]
    return {
        "rows": rows[: q.limit],
        "truncated": len(rows) > q.limit,
        "query": str(stmt.compile(c.engine)),
        "coverage": "complete aggregate" if q.aggregate else "bounded live rows",
        "source_id": q.source_id,
        "table": q.table,
    }


def nosql_read(c, q, catalog):
    validate_spec(q, catalog)
    if q.joins:
        raise InputError("Cross-collection joins are unsupported.")
    live = list(c.fetch(q.table, 101, 0))
    if len(live) > 100 and q.aggregate:
        raise InputError(
            "Collection exceeds the 100-document scan budget. Aggregate is incomplete."
        )

    def value(doc, key):
        if key in doc:
            return doc[key]
        for part in key.split("."):
            if not isinstance(doc, dict):
                return None
            doc = doc.get(part)
        return doc

    from backend.ontology.verification.rules import matches

    rows = []
    for doc, ref in live[:100]:
        checks = [matches({p.field: value(doc, p.field)}, p) for p in q.filters]
        if None in checks:
            raise InputError("Incompatible or missing field in the collection filter.")
        if not all(checks):
            continue
        item = {f: value(doc, f) for f in q.columns}
        if q.aggregate and q.aggregate.field:
            item[q.aggregate.field] = value(doc, q.aggregate.field)
        rows.append(item)
    if q.aggregate:
        agg = q.aggregate
        vals = [
            r[agg.field] for r in rows if agg.field and r.get(agg.field) is not None
        ]
        if agg.function == "count":
            n = len(vals) if agg.field else len(rows)
        elif agg.function == "count_distinct":
            n = len({json.dumps(json_value(x), sort_keys=True) for x in vals})
        else:
            n = (
                {"avg": lambda x: sum(x) / len(x), "min": min, "max": max, "sum": sum}[
                    agg.function
                ](vals)
                if vals
                else None
            )
        rows = [{"value": n}]
    return {
        "rows": json_value(rows[: q.limit]),
        "truncated": len(live) > 100 or len(rows) > q.limit,
        "source_id": q.source_id,
        "table": q.table,
        "query": "Bounded collection scan",
        "coverage": "complete aggregate" if q.aggregate else "bounded live documents",
    }


def retrieve(db, v, q, deadline):
    source = db.get(Source, q.source_id)
    if (
        not source
        or source.workspace_id != v.workspace_id
        or source.kind != "database"
        or source.id not in v.inputs
    ):
        raise InputError("Live source is unavailable in this workspace.")
    catalog = v.inputs[q.source_id]["schema_info"]
    validate_spec(q, catalog)
    payload = {
        "spec": json.loads(cipher().decrypt(source.secret)),
        "query": q.model_dump(),
        "catalog": catalog,
    }
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "backend.agent.source_worker"],
            input=json.dumps(payload).encode(),
            capture_output=True,
            cwd=ROOT,
            timeout=max(0.01, deadline - monotonic()),
        )
    except subprocess.TimeoutExpired:
        raise InputError("Live source exceeded the task time budget.")
    if proc.returncode:
        raise InputError(
            "Source unavailable, changed, or query outside its supported limits."
        )
    result = json.loads(proc.stdout)
    if "error" in result:
        raise InputError(result["error"])
    return result
