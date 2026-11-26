import ipaddress
import os
from backend import config


class InputError(ValueError):
    """Text suitable for returning to the authenticated caller."""


def destination(spec):
    if not spec.name.strip():
        raise InputError("Enter a connection name.")
    if spec.kind == "sqlite":
        root = config.SQLITE_ROOT
        path = (root / spec.path).resolve()
        if (
            not path.is_relative_to(root)
            or path.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}
            or not path.is_file()
        ):
            raise InputError("Choose an existing SQLite file inside ONTO_SQLITE_ROOT.")
        return path
    if spec.kind == "firestore":
        if not spec.database or spec.database not in os.getenv(
            "ONTO_FIRESTORE_PROJECTS", ""
        ).split(","):
            raise InputError(
                "Firestore project is outside the configured project list."
            )
        if os.getenv("FIRESTORE_EMULATOR_HOST"):
            raise InputError("Firestore emulator endpoints are disabled.")
        return spec.database
    try:
        address = ipaddress.ip_address(spec.host)
    except ValueError:
        raise InputError("Use an explicitly allowed IP address.")
    endpoint = f"{address}:{spec.port}"
    if (
        endpoint not in os.getenv("ONTO_ENDPOINTS", "").split(",")
        or address.is_multicast
        or address.is_unspecified
        or address.is_link_local
    ):
        raise InputError("Endpoint is outside ONTO_ENDPOINTS.")
    if not spec.database.strip():
        raise InputError("Enter a database name.")
    return str(address)
