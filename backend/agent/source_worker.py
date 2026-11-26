import json
import sys
from backend.connectors.base import ConnectionSpec
from backend.connectors.registry import connector
from backend.agent.data_access import SourceQuery, sql_read, nosql_read
from backend.connectors.policy import InputError


def main():
    data = json.load(sys.stdin)
    spec = ConnectionSpec.model_validate(data["spec"])
    q = SourceQuery.model_validate(data["query"])
    try:
        with connector(spec) as c:
            action = nosql_read if spec.kind in {"mongodb", "firestore"} else sql_read
            result = action(c, q, data["catalog"])
        payload = json.dumps(result, ensure_ascii=False)
        if len(payload) > 2_000_000:
            raise InputError("Result exceeds the response size limit.")
    except InputError as exc:
        payload = json.dumps({"error": str(exc)})
    except Exception:
        payload = json.dumps(
            {
                "error": "Live query failed. Check the source, schema, field types and read permissions."
            }
        )
    sys.stdout.buffer.write(payload.encode())


if __name__ == "__main__":
    main()
