import contextlib
import json
import logging
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from .commands import CommandInterpreter, OllamaCommandModel, customer_key
    from .errors import UserError
    from .voice import Voice
else:
    from commands import CommandInterpreter, OllamaCommandModel, customer_key
    from errors import UserError
    from voice import Voice


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend" / "dist"
DB = Path(os.getenv("DB_PATH", ROOT / "data/ledger.sqlite3"))
LOGGER = logging.getLogger("dukaanvoice")

VOICE = Voice()
COMMAND_INTERPRETER = CommandInterpreter(OllamaCommandModel())


ASSET_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
}


@contextlib.contextmanager
def database():
    with contextlib.closing(sqlite3.connect(DB)) as conn, conn:
        conn.row_factory = sqlite3.Row
        yield conn


def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with database() as conn:
        conn.executescript("""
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
        """)


def snapshot(conn, scope):
    return {
        # Each entry carries the customer's running balance after it was saved.
        "entries": [dict(row) for row in conn.execute("""
            SELECT id, kind, customer, paise, created_at, balance FROM (
                SELECT rowid AS position, id, kind, customer, paise, created_at,
                       SUM(CASE WHEN kind='credit' THEN paise ELSE -paise END) OVER (PARTITION BY customer_key ORDER BY rowid) AS balance
                FROM entries WHERE scope=?
            ) ORDER BY position DESC LIMIT 50
        """, (scope,))],
        # One row per customer, using the latest spelling of the name. Largest dues first.
        "balances": [dict(row) for row in conn.execute("""
            SELECT customer, SUM(CASE WHEN kind='credit' THEN paise ELSE -paise END) AS paise, MAX(rowid) AS latest
            FROM entries WHERE scope=? GROUP BY customer_key ORDER BY paise DESC, latest DESC LIMIT 100
        """, (scope,))],
        "draft": get_draft(conn, scope),
    }


def outstanding(conn, scope, customer):
    row = conn.execute(f"""
        SELECT COUNT(*) AS count, COALESCE(SUM(CASE WHEN kind='credit' THEN paise ELSE -paise END), 0) AS paise
        FROM entries WHERE scope=? AND customer_key=?
    """, (scope, customer_key(customer))).fetchone()
    return row["paise"], bool(row["count"])


def get_draft(conn, scope):
    row = conn.execute("SELECT id, kind, customer, paise, correcting FROM drafts WHERE scope=?", (scope,)).fetchone()
    return dict(row) if row else None


def run_command(conn, scope, draft, intent, customer, paise):
    if draft:
        if intent in {"credit", "payment"}:
            if customer_key(customer) != customer_key(draft["customer"]):
                raise UserError(f"I heard {customer}. {draft['customer']} already has a pending entry. Say cancel to start over.")
            if not draft["correcting"] and (intent, paise) == (draft["kind"], draft["paise"]):
                return {"kind": "readback"}
            if not draft["correcting"]:
                raise UserError("An entry is waiting for confirmation. Confirm or cancel it before starting another.")
        if intent == "cancel":
            conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
            return {"kind": "cancelled"}
        if intent == "no":
            conn.execute(
                "UPDATE drafts SET correcting=1, id=? WHERE scope=?",
                (uuid.uuid4().hex, scope),
            )
            return {"kind": "correction"}
        if intent in {"amount", "customer"}:
            field = "paise" if intent == "amount" else "customer"
            value = paise if intent == "amount" else customer
            conn.execute(
                f"UPDATE drafts SET {field}=?, correcting=0, id=? WHERE scope=?",
                (value, uuid.uuid4().hex, scope),
            )
            return {"kind": "readback"}
        if intent == "yes" and not draft["correcting"]:
            conn.execute("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?, ?)", (
                draft["id"], scope, draft["kind"], draft["customer"], customer_key(draft["customer"]),
                draft["paise"], datetime.now(timezone.utc).isoformat(),
            ))
            conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
            return {"kind": "saved"}
        raise UserError("Say yes (haan) to confirm, no (nahi) to correct, or cancel." if not draft["correcting"]
                        else "Say the corrected amount or customer name, or say cancel.")
    if intent in {"credit", "payment"}:
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise) VALUES (?, ?, ?, ?, ?)",
            (scope, uuid.uuid4().hex, intent, customer, paise),
        )
        return {"kind": "readback"}
    if intent == "settle":
        # "Paid in full": the amount comes from the ledger, never from the model.
        due, known = outstanding(conn, scope, customer)
        if not known:
            raise UserError(f"No confirmed entries for {customer}, so there is nothing to clear.")
        if due <= 0:
            raise UserError(f"{customer} has nothing outstanding.")
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise) VALUES (?, ?, 'payment', ?, ?)",
            (scope, uuid.uuid4().hex, customer, due),
        )
        return {"kind": "readback"}
    if intent == "balance":
        due, known = outstanding(conn, scope, customer)
        return {"kind": "balance", "customer": customer, "paise": due, "known": known}
    raise UserError("Try a credit sale, a payment received, or a customer balance question.")


class Handler(BaseHTTPRequestHandler):
    def send_data(self, status, payload, content_type="application/json; charset=utf-8"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def scope(self):
        client = self.headers.get("X-Ledger-Id", "")
        if not re.fullmatch(r"[a-f0-9]{32}", client):
            raise UserError("Reload the page to open your ledger.")
        return f"live:{client}"

    def do_GET(self):
        if self.path == "/":
            index = FRONTEND / "index.html"
            if not index.is_file():
                return self.send_data(503, {"error": "Build the frontend with npm --prefix frontend run build."})
            return self.send_data(200, index.read_bytes(), ASSET_TYPES[".html"])
        if self.path == "/dukaan-voice-icon.png" or re.fullmatch(r"/assets/[A-Za-z0-9_-]+\.(?:css|js)", self.path):
            asset = FRONTEND / self.path[1:]
            if asset.is_file():
                return self.send_data(200, asset.read_bytes(), ASSET_TYPES[asset.suffix])
        if self.path == "/api/ledger":
            try:
                with database() as conn:
                    return self.send_data(200, snapshot(conn, self.scope()))
            except UserError as exc:
                return self.send_data(400, {"error": str(exc)})
        self.send_data(404, {"error": "Page not found."})

    def send_speech(self):
        try:
            self.scope()
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("speech size")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError("speech payload")
            text, voice = payload.get("text"), payload.get("voice")
            if not isinstance(text, str) or not text.strip() or len(text) > 600 or voice not in ("hi", "en"):
                raise ValueError("speech text or voice")
        except (UserError, ValueError):
            return self.send_data(400, {"error": "Invalid speaker request."})

        try:
            audio = VOICE.speech.synthesize(text, voice)
        except UserError:
            LOGGER.warning("Could not synthesize a spoken reply")
            return self.send_data(503, {"error": "Local speaker audio is unavailable."})
        return self.send_data(200, audio, "audio/wav")

    def do_POST(self):
        if self.path == "/api/speech":
            return self.send_speech()
        transcript = ""
        language = None
        try:
            if self.path != "/api/command":
                return self.send_data(404, {"error": "Page not found."})
            scope = self.scope()
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1_300_000:
                raise UserError("That recording is too large or empty.")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise UserError("Invalid command.")
            with database() as conn:
                draft = get_draft(conn, scope)
                names = [row["customer"] for row in conn.execute(
                    "SELECT DISTINCT customer FROM entries WHERE scope=? LIMIT 30", (scope,),
                )]
            expected = draft["id"] if draft else None
            if payload.get("draftId") != expected:
                raise UserError("Your pending entry changed. Review the current ledger and try again.")
            transcript, language = VOICE.transcribe(payload.get("audio"))
            intent, customer, paise = COMMAND_INTERPRETER.interpret(transcript, draft, names)

            with database() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if get_draft(conn, scope) != draft:
                    raise UserError("Your pending entry changed. Review the current ledger and try again.")
                result = run_command(conn, scope, draft, intent, customer, paise)
                data = {**snapshot(conn, scope), "transcript": transcript, "language": language, "result": result}
            self.send_data(200, data)
        except UserError as exc:
            self.send_data(400, {"error": str(exc), "transcript": transcript, "language": language})
        except (ValueError, TypeError):
            self.send_data(400, {"error": "Invalid command. Please try again."})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        VOICE.speech.start()
        initialize()
        LOGGER.info("SraVaani-1.0 and Indic Parler-TTS are ready")
        ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
    except UserError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        VOICE.speech.close()
