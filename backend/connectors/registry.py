from backend.connectors.relational import Relational
from backend.connectors.nosql import Firestore, Mongo

CONNECTORS = {
    **dict.fromkeys(("sqlite", "postgresql", "mysql", "mssql"), Relational),
    "mongodb": Mongo,
    "firestore": Firestore,
}


def connector(spec):
    return CONNECTORS[spec.kind](spec)
