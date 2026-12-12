"""Run the suite on PostgreSQL by setting TEST_DATABASE_URL (default: SQLite temp files).

Each test uses its own temporary ledger file; on PostgreSQL that path maps to its own schema,
so tests stay isolated. Schemas are dropped when the test run ends.
"""
import atexit
import contextlib
import hashlib
import os

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()

if TEST_DATABASE_URL:
    import psycopg
    from psycopg.rows import dict_row

    from backend import db

    schemas = set()

    @contextlib.contextmanager
    def connect(sqlite_path):
        schema = "test_" + hashlib.sha256(str(sqlite_path).encode()).hexdigest()[:16]
        with psycopg.connect(TEST_DATABASE_URL, row_factory=dict_row) as raw:
            raw.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            raw.execute(f"SET search_path TO {schema}")
            schemas.add(schema)
            yield db.Connection(raw, postgres=True)

    def drop_schemas():
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as raw:
            for schema in schemas:
                raw.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")

    db.connect = connect
    db.database_url = lambda: TEST_DATABASE_URL
    atexit.register(drop_schemas)
