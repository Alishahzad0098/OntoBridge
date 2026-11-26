# Database connectors

Install optional drivers with the backend virtual environment:

```bash
python -m pip install -r backend/requirements-external.txt
```

Configure the server first, then enter a connection in **Data sources**. Saved connection responses contain the label, adapter, source ID, workspace ID, status and creation time. The full configuration is Fernet-encrypted with the server key. Testing a form before saving does not persist the credentials.

| Source | Required configuration | Discovery and limits |
| --- | --- | --- |
| SQLite | File inside `ONTO_SQLITE_ROOT`, default `sample_data`. Example `education/education.sqlite`. Keep private application databases outside this root. | Physical tables, keys, constraints and unique indexes. URI read-only mode, query-only connection, 5-second lock timeout and 30-second SQL progress budget. |
| MySQL | Allowlisted IP and port, database and SELECT-only account. Default UI port 3306. | SQLAlchemy/PyMySQL. Uses a read-only transaction setting and timeouts. Remote endpoints use a verified TLS context. |
| PostgreSQL | Allowlisted IP and port, database and dedicated reader. Default 5432. | SQLAlchemy/psycopg. Read-only transactions and a 15-second statement timeout. Remote TLS uses verify-full. |
| Microsoft SQL Server | Allowlisted IP and port, database and login granted only read access. Install ODBC Driver 18. Default 1433. | SQLAlchemy/pyodbc. Encrypted connection, certificate validation and read intent. Grant metadata visibility needed for discovery. |
| MongoDB | Allowlisted IP, port, database and a read role. The selected database is also the authentication database. Default 27017. | Direct connection to one node, TLS off-loopback. Samples 25 documents per collection and inspects nested fields and representative array elements. |
| Firebase Firestore | Set `ONTO_FIRESTORE_PROJECTS` to a comma-separated list of Google Cloud project IDs. Configure server-side Application Default Credentials, e.g. set `GOOGLE_APPLICATION_CREDENTIALS` to a private service-account file outside the repo. Grant the required read-only Datastore/Firestore permissions. Enter the project ID in the form. | Default Firestore database, top-level collections and document ID pagination. Discovers nested fields, Firestore references and possible ID-based links by sampling. |

To allow local development databases, set for example:

```dotenv
ONTO_ENDPOINTS=127.0.0.1:5432,127.0.0.1:3306,127.0.0.1:1433,127.0.0.1:27017
ONTO_FIRESTORE_PROJECTS=your-demo-project
```

Restart the API after changing configuration. A blank endpoint list denies network database destinations. Use exact IP/port pairs under your control. Hostnames, arbitrary DSNs and client-provided Firestore credential files are unsupported. Remote SQL/Mongo servers need certificates trusted by the client for the configured address. SQL Server validates certificates for local connections too.

The default SQL schema is discovered. Views, cross-schema traversal, Mongo replica-set discovery, Firestore subcollections, named Firestore databases and emulator routing are outside Phase 1. NoSQL ID-name matches are hints, not asserted relationships. Relational tables with primary keys page in primary-key order. Without a key, source offsets are positional and can change between reads. Firestore offsets incur document reads. Use a stable source for multi-page inspections.

### PostgreSQL application metadata

Create an empty database for OntoBridge and a dedicated application role with permission to create and update its tables. Set `ONTO_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/ontobridge`. URL-encode special characters in credentials. This operator-managed database is separate from read-only source connections. Set `ONTO_KEY` or persist the generated key across restarts. Switching the URL creates/opens another metadata store. It does not migrate prior SQLite data.

### Live verification

The suite provides opt-in fixtures for each external adapter. Set `ONTO_TEST_POSTGRESQL`, `ONTO_TEST_MYSQL`, `ONTO_TEST_MSSQL`, `ONTO_TEST_MONGODB` or `ONTO_TEST_FIRESTORE` to a private JSON file outside the repository. Set the corresponding server allowlist and install drivers. Run `python -m pytest -q tests/test_external.py`. The fixture must contain at least one populated table or collection.

```json
{"kind":"postgresql","name":"Campus test","host":"127.0.0.1","port":5432,"database":"campus","username":"campus_reader","password":"replace-locally"}
```

The test exercises connect/test, enumeration, schema discovery, record references and close against the configured service. [PROJECT_STATUS.md](../PROJECT_STATUS.md) records which services actually ran.

