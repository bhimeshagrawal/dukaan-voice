"""Database access for PostgreSQL (when DATABASE_URL is set) or SQLite (the zero-setup default).

The app writes its SQL once, with `?` placeholders and the `{SEQ}` marker for insertion order.
This module adapts both to the active database:

- PostgreSQL: `?` becomes `%s`, `{SEQ}` becomes the `seq` BIGSERIAL column, rows are dicts.
- SQLite: SQL runs as written, `{SEQ}` becomes the built-in `rowid`, rows are sqlite3.Row.
"""
import contextlib
import os
import re
import sqlite3

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    seq BIGSERIAL UNIQUE, id TEXT PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL,
    customer TEXT NOT NULL, customer_key TEXT NOT NULL, paise BIGINT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS entries_scope_customer ON entries(scope, customer_key);
CREATE TABLE IF NOT EXISTS drafts (
    scope TEXT PRIMARY KEY, id TEXT NOT NULL, kind TEXT NOT NULL,
    customer TEXT NOT NULL, paise BIGINT NOT NULL, correcting INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS prices (
    scope TEXT NOT NULL, item_key TEXT NOT NULL, name TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (unit IN ('kg','l','pc','dozen')),
    paise BIGINT NOT NULL CHECK (paise > 0), updated_at TEXT NOT NULL,
    PRIMARY KEY (scope, item_key)
);
CREATE TABLE IF NOT EXISTS entry_items (
    entry_id TEXT NOT NULL REFERENCES entries(id), position INTEGER NOT NULL,
    name TEXT NOT NULL, quantity_milli BIGINT, unit TEXT,
    unit_paise BIGINT, price_unit TEXT, line_paise BIGINT NOT NULL,
    PRIMARY KEY (entry_id, position)
);
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, created_at TEXT NOT NULL,
    audio BYTEA, mime TEXT, transcript TEXT, outcome TEXT NOT NULL, error TEXT, entry_id TEXT
);
CREATE INDEX IF NOT EXISTS commands_scope_entry ON commands(scope, entry_id);
"""

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL,
    customer TEXT NOT NULL, customer_key TEXT NOT NULL, paise INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS entries_scope_customer ON entries(scope, customer_key);
CREATE TABLE IF NOT EXISTS drafts (
    scope TEXT PRIMARY KEY, id TEXT NOT NULL, kind TEXT NOT NULL,
    customer TEXT NOT NULL, paise INTEGER NOT NULL, correcting INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS prices (
    scope TEXT NOT NULL, item_key TEXT NOT NULL, name TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (unit IN ('kg','l','pc','dozen')),
    paise INTEGER NOT NULL CHECK (paise > 0), updated_at TEXT NOT NULL,
    PRIMARY KEY (scope, item_key)
);
CREATE TABLE IF NOT EXISTS entry_items (
    entry_id TEXT NOT NULL REFERENCES entries(id), position INTEGER NOT NULL,
    name TEXT NOT NULL, quantity_milli INTEGER, unit TEXT,
    unit_paise INTEGER, price_unit TEXT, line_paise INTEGER NOT NULL,
    PRIMARY KEY (entry_id, position)
);
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY, scope TEXT NOT NULL, created_at TEXT NOT NULL,
    audio BLOB, mime TEXT, transcript TEXT, outcome TEXT NOT NULL, error TEXT, entry_id TEXT
);
CREATE INDEX IF NOT EXISTS commands_scope_entry ON commands(scope, entry_id);
"""

# Columns added after the first release, created on start for existing databases (P7).
DRAFT_COLUMNS = {"items": "TEXT", "pricing": "INTEGER", "rate_unit": "TEXT", "command_ids": "TEXT"}
# Undo marks an entry removed instead of deleting it (spec 02, P8).
ENTRY_COLUMNS = {"removed_at": "TEXT"}


def database_url():
    url = os.getenv("DATABASE_URL", "").strip()
    return url if url.startswith(("postgres://", "postgresql://")) else ""


class Connection:
    """The small subset of the sqlite3 connection API the app uses, for either database."""

    def __init__(self, raw, postgres):
        self.raw = raw
        self.postgres = postgres

    def sql(self, statement):
        statement = statement.replace("{SEQ}", "seq" if self.postgres else "rowid")
        if self.postgres:
            # psycopg uses %s placeholders; a literal % must be doubled.
            statement = re.sub(r"\?", "%s", statement.replace("%", "%%"))
        return statement

    def execute(self, statement, params=()):
        return self.raw.execute(self.sql(statement), params)

    def executemany(self, statement, rows):
        rows = list(rows)
        if not rows:
            return None
        if self.postgres:
            with self.raw.cursor() as cursor:
                cursor.executemany(self.sql(statement), rows)
            return None
        return self.raw.executemany(self.sql(statement), rows)

    def lock(self, scope):
        """Serialize commands for one ledger so a draft can't change between read and write."""
        if self.postgres:
            self.raw.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (scope,))
        else:
            self.raw.execute("BEGIN IMMEDIATE")

    def create_schema(self):
        if self.postgres:
            self.raw.execute(POSTGRES_SCHEMA)
            for table, columns in (("drafts", DRAFT_COLUMNS), ("entries", ENTRY_COLUMNS)):
                for name, kind in columns.items():
                    self.raw.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {kind}")
            return
        self.raw.executescript(SQLITE_SCHEMA)
        for table, columns in (("drafts", DRAFT_COLUMNS), ("entries", ENTRY_COLUMNS)):
            existing = {row["name"] for row in self.raw.execute(f"PRAGMA table_info({table})")}
            for name, kind in columns.items():
                if name not in existing:
                    self.raw.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


@contextlib.contextmanager
def connect(sqlite_path):
    """Open a transaction: commit on success, roll back on error, always close."""
    url = database_url()
    if url:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(url, row_factory=dict_row) as raw:  # commits or rolls back on exit
            yield Connection(raw, postgres=True)
        return
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(sqlite_path)) as raw, raw:
        raw.row_factory = sqlite3.Row
        yield Connection(raw, postgres=False)
