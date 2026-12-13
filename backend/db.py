"""PostgreSQL transactions and ledger schema."""
import contextlib
import os

if __package__:
    from .languages import REGISTRY
else:
    from languages import REGISTRY

ACCOUNT_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY, username TEXT NOT NULL, username_key TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL, language TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id),
    expires_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_expires_at ON sessions(expires_at);
"""

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    seq BIGSERIAL UNIQUE, id TEXT PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL,
    customer TEXT NOT NULL, customer_key TEXT NOT NULL, paise BIGINT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS entries_scope_customer ON entries(scope, customer_key);
CREATE TABLE IF NOT EXISTS customer_whatsapp_numbers (
    scope TEXT NOT NULL, customer_key TEXT NOT NULL,
    phone TEXT NOT NULL CHECK (phone ~ '^[1-9][0-9]{6,14}$'),
    PRIMARY KEY (scope, customer_key)
);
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
CREATE TABLE IF NOT EXISTS stock_received (
    scope TEXT NOT NULL, item_key TEXT NOT NULL, name TEXT NOT NULL,
    unit TEXT NOT NULL CHECK (unit IN ('kg','l','pc')),
    quantity_milli BIGINT NOT NULL CHECK (quantity_milli > 0),
    PRIMARY KEY (scope, item_key, unit)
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
CREATE TABLE IF NOT EXISTS voice_requests (
    scope TEXT NOT NULL, id TEXT NOT NULL, payload_hash TEXT NOT NULL,
    response JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (scope, id)
);
CREATE INDEX IF NOT EXISTS voice_requests_created_at ON voice_requests(created_at);
"""

# Columns added after the first release, created on start for existing databases (P7).
DRAFT_COLUMNS = {"items": "TEXT", "pricing": "INTEGER", "rate_unit": "TEXT", "command_ids": "TEXT",
                 # Voice WhatsApp sharing: the bill to send and the number being confirmed.
                 "target_id": "TEXT", "phone": "TEXT",
                 # "… aur bill bhej do": share the bill as soon as it's saved (after any rate question).
                 "share_after": "INTEGER",
                 # "… par 200 hi diye": a part payment to record once the bill is saved.
                 "pay_after": "BIGINT"}
# Undo marks an entry removed instead of deleting it (spec 02, P8).
ENTRY_COLUMNS = {"removed_at": "TEXT"}


class Connection:
    """Execute ledger queries and hold locks for one PostgreSQL transaction."""

    def __init__(self, raw):
        self.raw = raw

    @staticmethod
    def sql(statement):
        # The ledger queries use ? placeholders. Escape literal % for psycopg.
        return statement.replace("%", "%%").replace("?", "%s")

    def execute(self, statement, params=()):
        return self.raw.execute(self.sql(statement), params)

    def executemany(self, statement, rows):
        with self.raw.cursor() as cursor:
            cursor.executemany(self.sql(statement), rows)

    def lock(self, scope):
        """Serialize commands for one ledger so a draft can't change between read and write."""
        self.raw.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (scope,))

    def create_schema(self):
        from psycopg import sql

        self.lock("dukaanvoice:schema")
        self.raw.execute(POSTGRES_SCHEMA + ACCOUNT_SCHEMA)
        if not self.raw.execute(
            "SELECT 1 FROM pg_constraint WHERE conrelid = 'accounts'::regclass AND conname = 'accounts_language_v3_check'"
        ).fetchone():
            choices = sql.SQL(", ").join(map(sql.Literal, REGISTRY))
            self.raw.execute("ALTER TABLE accounts DROP CONSTRAINT IF EXISTS accounts_language_check")
            self.raw.execute("ALTER TABLE accounts DROP CONSTRAINT IF EXISTS accounts_language_v2_check")
            self.raw.execute(sql.SQL("UPDATE accounts SET language = 'en' WHERE language NOT IN ({})").format(choices))
            self.raw.execute(sql.SQL("ALTER TABLE accounts ADD CONSTRAINT accounts_language_v3_check "
                                     "CHECK (language IN ({}))").format(choices))
        for table, columns in (("drafts", DRAFT_COLUMNS), ("entries", ENTRY_COLUMNS)):
            for name, kind in columns.items():
                self.raw.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {kind}")


@contextlib.contextmanager
def connect(url=None):
    """Open a transaction: commit on success, roll back on error, always close."""
    url = (os.getenv("DATABASE_URL", "") if url is None else url).strip()
    if not url.startswith(("postgres://", "postgresql://")):
        raise RuntimeError("Set DATABASE_URL to a PostgreSQL connection URL.")

    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(url, row_factory=dict_row) as raw:
        yield Connection(raw)
