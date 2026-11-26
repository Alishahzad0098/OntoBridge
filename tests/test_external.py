"""Opt-in live adapter tests using operator-configured, read-only demonstration sources."""

import os
from pathlib import Path
import pytest
from backend.connectors.base import ConnectionSpec
from backend.connectors.registry import connector


@pytest.mark.parametrize(
    "kind", ["postgresql", "mysql", "mssql", "mongodb", "firestore"]
)
def test_live_source(kind):
    config = os.getenv("ONTO_TEST_" + kind.upper())
    if not config:
        pytest.skip("No live fixture configured for " + kind)
    spec = ConnectionSpec.model_validate_json(Path(config).read_bytes())
    assert spec.kind == kind
    with connector(spec) as c:
        c.test()
        tables = c.tables()
        assert tables, (
            "Use a disposable source with at least one populated table or collection"
        )
        selected = next(name for name in tables if list(c.fetch(name, 1, 0)))
        assert c.describe(selected)
        first = list(c.fetch(selected, 1, 0))
        assert len(first) == 1 and "record_id" in first[0][1]
