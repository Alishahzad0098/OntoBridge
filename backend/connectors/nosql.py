import ipaddress
from backend.connectors.base import BaseConnector
from backend.connectors.policy import destination, InputError


class DocumentStore(BaseConnector):
    client = None

    def describe(self, name):
        fields = {}
        hints = set()

        def inspect_value(path, val):
            fields.setdefault(path, set()).add(type(val).__name__)
            if path.endswith(("_id", "Id")) or hasattr(val, "path"):
                hints.add(path)
            if isinstance(val, dict):
                for key, value in val.items():
                    inspect_value(f"{path}.{key}", value)
            if isinstance(val, list):
                for child in val[:10]:
                    inspect_value(path + "[]", child)

        count = 0
        for row, _ in self.fetch(name, 25, 0):
            count += 1
            for key, val in row.items():
                inspect_value(key, val)
        return {
            "sample_size": count,
            "fields": {k: sorted(v) for k, v in fields.items()},
            "possible_reference_fields": sorted(hints - {"_id"}),
        }

    def disconnect(self):
        if self.client is not None:
            self.client.close()


class Mongo(DocumentStore):
    def connect(self):
        from pymongo import MongoClient

        s = self.spec
        host = destination(s)
        self.client = MongoClient(
            host=host,
            port=s.port,
            username=s.username or None,
            password=s.password or None,
            authSource=s.database,
            directConnection=True,
            tls=not ipaddress.ip_address(host).is_loopback,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=15000,
        )
        self.db = self.client[s.database]

    def test(self):
        self.db.command("ping")

    def tables(self):
        return sorted(self.db.list_collection_names())

    def fetch(self, name, limit, offset):
        if name not in self.tables():
            raise InputError("Unknown collection.")
        with (
            self.db[name]
            .find({})
            .sort("_id", 1)
            .skip(offset)
            .limit(limit)
            .max_time_ms(15000) as cursor
        ):
            for row in cursor:
                yield row, {"collection": name, "record_id": str(row["_id"])}


class Firestore(DocumentStore):
    def connect(self):
        from google.cloud import firestore

        self.client = firestore.Client(project=destination(self.spec))

    def test(self):
        next(self.client.collections(retry=None, timeout=10), None)

    def tables(self):
        return sorted(c.id for c in self.client.collections(retry=None, timeout=10))

    def fetch(self, name, limit, offset):
        if name not in self.tables():
            raise InputError("Unknown collection.")
        query = (
            self.client.collection(name)
            .order_by("__name__")
            .offset(offset)
            .limit(limit)
        )
        for doc in query.stream(retry=None, timeout=15):
            yield (
                doc.to_dict(),
                {"collection": name, "record_id": doc.id, "path": doc.reference.path},
            )
