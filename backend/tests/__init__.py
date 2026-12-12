"""Create an isolated PostgreSQL schema for each database test."""
import contextlib
import os
import unittest
import uuid
from unittest.mock import patch

from backend import app, db


@contextlib.contextmanager
def ledger_schema():
    url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not url:
        raise unittest.SkipTest("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")

    schema = f"test_{uuid.uuid4().hex}"

    @contextlib.contextmanager
    def connect():
        with db.connect(url) as conn:
            conn.raw.execute(f"SET LOCAL search_path TO {schema}")
            yield conn

    with db.connect(url) as conn:
        conn.raw.execute(f"CREATE SCHEMA {schema}")
    try:
        with patch.object(app, "database", connect):
            yield
    finally:
        with db.connect(url) as conn:
            conn.raw.execute(f"DROP SCHEMA {schema} CASCADE")
