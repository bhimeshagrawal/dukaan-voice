import base64
import binascii
import contextlib
import io
import json
import logging
import os
import re
import socket
import sqlite3
import ssl
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
import wave
from datetime import datetime, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("DB_PATH", ROOT / "data/ledger.sqlite3"))
GROQ_KEY = os.getenv("GROQ_API_KEY", "").strip().removeprefix("your_groq_api_key_here")
LIVE = bool(GROQ_KEY)
LOGGER = logging.getLogger("dukaanvoice")
GROQ_TIMEOUT = 12
GROQ_ATTEMPTS = 2

SAMPLES = {
    "credit": ("Ramesh ko paanch hazaar ka udhaar diya.", "credit", "Ramesh", 500000),
    "payment": ("Ramesh ne paanch sau rupaye diye.", "payment", "Ramesh", 50000),
    "balance": ("Ramesh ka kitna baaki hai?", "balance", "Ramesh", None),
    "correct": ("Teen hazaar rupaye.", "amount", None, 300000),
    "customer": ("Naam Ramesh hai.", "customer", "Ramesh", None),
    "yes": ("Haan.", "yes", None, None),
    "no": ("Nahi.", "no", None, None),
    "cancel": ("Cancel.", "cancel", None, None),
}
YES = {
    "haan", "han", "ha", "yes", "confirm", "हाँ", "हां", "हा", "सही है", "sahi hai",
    "haan ji", "हाँ जी", "हां जी", "yes correct", "haan sahi hai", "han sahi hai", "हाँ सही है", "हां सही है",
}
NO = {
    "nahi", "nahin", "no", "नहीं", "नही", "galat hai", "गलत है", "nahi ji", "नहीं जी",
    "nahi galat hai", "नहीं गलत है", "नही गलत है",
}
DEMO_NAMES = {"रमेश": "Ramesh", "रामेश": "Ramesh", "ramesh": "Ramesh", "raamesh": "Ramesh"}
CANCEL = {"cancel", "radd karo", "रद्द करो", "छोड़ो", "chhodo"}
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
SCHEMA = {
    "type": "object",
    "properties": {
        "customer": {"type": ["string", "null"]},
        "paise": {"type": ["integer", "null"]},
    },
    "required": ["intent", "customer", "paise"],
    "additionalProperties": False,
}


class UserError(Exception):
    pass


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


def customer_key(name):
    return unicodedata.normalize("NFKC", name).casefold()


def normalize_customer(customer):
    customer = " ".join(customer.split())
    alternate = re.fullmatch(r"(.+?)\s*\(([^()]+)\)", customer)
    if alternate:
        customer = next((name.strip() for name in alternate.groups() if name.isascii()), customer)
    return DEMO_NAMES.get(customer_key(customer), customer)


def validate(intent, customer, paise):
    if intent in {"credit", "payment", "balance", "customer"}:
        if not isinstance(customer, str):
            raise UserError("I missed the customer name. Please say it again.")
        customer = normalize_customer(customer)
        if not customer or len(customer) > 64 or not any(c.isalpha() for c in customer):
            raise UserError("I missed the customer name. Please say it again.")
    if intent in {"credit", "payment", "amount"}:
        if type(paise) is not int or not 0 < paise <= 10_000_000_000:
            raise UserError("I missed the rupee amount. Please say it again.")
    return intent, customer, paise


def send_groq(path, body, content_type="application/json"):
    stage = "transcription" if path == "audio/transcriptions" else "command interpretation"
    request = urllib.request.Request(f"https://api.groq.com/openai/v1/{path}", body, {
        "Authorization": f"Bearer {GROQ_KEY}", "Content-Type": content_type,
        "User-Agent": "DukaanVoice/1.0",
    })
    for attempt in range(1, GROQ_ATTEMPTS + 1):
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=GROQ_TIMEOUT) as response:
                result = json.load(response)
                LOGGER.info(
                    "groq stage=%s attempt=%s status=%s seconds=%.2f request_id=%s",
                    path, attempt, response.status, time.monotonic() - started,
                    response.headers.get("x-request-id", "-"),
                )
                return result
        except urllib.error.HTTPError as exc:
            status = exc.code
            LOGGER.warning(
                "groq stage=%s attempt=%s status=%s seconds=%.2f request_id=%s",
                path, attempt, status, time.monotonic() - started,
                exc.headers.get("x-request-id", "-") if exc.headers else "-",
            )
            exc.close()
            if status == 401:
                raise UserError("Groq rejected the API key. Check GROQ_API_KEY on the server.") from exc
            if status == 403:
                raise UserError(f"Groq denied {stage}. Check project permissions or network access.") from exc
            if status == 429:
                raise UserError(f"Groq {stage} reached its rate limit. Wait a moment, then try again.") from exc
            if status not in {408, 500, 502, 503, 504}:
                raise UserError(f"Groq {stage} returned HTTP {status}. Please try again.") from exc
            failure = f"Groq {stage} returned HTTP {status}. Please try again."
        except OSError as exc:
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            LOGGER.warning(
                "groq stage=%s attempt=%s error=%s seconds=%.2f",
                path, attempt, type(reason).__name__, time.monotonic() - started,
            )
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise UserError(
                    f"Groq {stage} failed HTTPS certificate verification. Check the server's trusted CA bundle."
                ) from exc
            if isinstance(reason, (TimeoutError, socket.timeout)):
                failure = f"Groq {stage} timed out. Please try again."
            else:
                failure = f"Could not connect to Groq for {stage}. Please try again."
        except ValueError as exc:
            LOGGER.warning("groq stage=%s attempt=%s error=invalid_json", path, attempt)
            failure = f"Groq {stage} returned an unreadable response. Please try again."
        # Upstream calls only extract data. Ledger writes happen after interpretation,
        # so retrying here cannot save or duplicate a transaction.
        if attempt == GROQ_ATTEMPTS:
            raise UserError(failure)
        time.sleep(0.5)


def transcribe(encoded, names):
    try:
        wav = base64.b64decode(encoded, validate=True)
        with wave.open(io.BytesIO(wav)) as clip:
            if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (16000, 1, 2):
                raise ValueError("wrong format")
            if not 1600 <= clip.getnframes() <= 480000:
                raise ValueError("outside clip limits")
    except (TypeError, binascii.Error, wave.Error, EOFError, ValueError) as exc:
        raise UserError("Record between a moment and 30 seconds, then try again.") from exc
    boundary = uuid.uuid4().hex
    prompt = "हिंदी और Hinglish में किराना बहीखाता। शब्दावली: उधार, बाकी, रुपये, भुगतान।"
    if names:
        prompt += " ग्राहकों के नाम: " + json.dumps(list(names)[:12], ensure_ascii=False)
    fields = [
        ("model", "whisper-large-v3"),
        ("response_format", "json"),
        ("prompt", prompt),
    ]
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n'.encode()
        for field, value in fields
    ]
    parts.extend([
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="recording.wav"\r\n'
        'Content-Type: audio/wav\r\n\r\n'.encode(),
        wav,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    result = send_groq("audio/transcriptions", b"".join(parts), f"multipart/form-data; boundary={boundary}")
    transcript = result.get("text", "") if isinstance(result, dict) else ""
    if not isinstance(transcript, str) or not any(c.isalnum() for c in transcript):
        raise UserError("Samajh nahi aaya. Please repeat the command.")
    return transcript.strip()[:600]


SMALL_NUMBERS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5,
}
AMOUNT_UNITS = {"sau": 100, "सौ": 100, "hazaar": 1000, "hazar": 1000, "हजार": 1000, "हज़ार": 1000}
RUPEE_NUMBER = r"[0-9][0-9,]*(?:\.[0-9]{1,2})?"
RUPEE_WORD = r"rupees?|rupaye|rupay|रुपये|रुपए|रुपया|रुपय|રૂપે|રૂપિયા|રુપિયા"
EXPLICIT_RUPEES = re.compile(
    rf"(?:₹|\b(?:rs|inr)\.?)\s*(?P<prefix>{RUPEE_NUMBER})"
    rf"|(?P<suffix>{RUPEE_NUMBER})\s*(?:{RUPEE_WORD})",
    re.IGNORECASE,
)
GUJARATI_PAYMENT = re.compile(r"\sને\s+.+\s+(?:દે\s+દીએ|દઈ\s+દીધા|આપી\s+દીધા|આપ્યા)$")
CUSTOMER_PHRASE = r"(?P<customer>[^\d₹,.!?;:।]+?)"
DIRECT_COMMANDS = (
    ("credit", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ko|को) (?P<amount>.+?) (?:ka|का) (?:udhaar|udhar|उधार) (?:diya|दिया)",
        re.IGNORECASE,
    )),
    ("payment", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ne|ने) (?P<amount>(?:₹|rs\.?\s+).+?|.+? (?:{RUPEE_WORD})) (?:de |दे )?(?:diye|दिए|दिये)",
        re.IGNORECASE,
    )),
    ("balance", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ka|का) (?:kitna|कितना) (?:baaki|baki|बाकी) (?:hai|है)",
        re.IGNORECASE,
    )),
)


def amount_only(phrase):
    number = re.fullmatch(
        r"(?:₹|rs\.?\s*)?\s*(\d+(?:\.\d{1,2})?|\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d{1,2})?)"
        r"\s*(?:rupees?|rupaye|रुपये|रुपए)?", phrase,
    )
    if number:
        return int(Decimal(number[1].replace(",", "")) * 100)
    tokens = phrase.split()
    if tokens and tokens[-1] in {"rupees", "rupaye", "रुपये", "रुपए"}:
        tokens.pop()
    if len(tokens) == 2 and tokens[1] in AMOUNT_UNITS:
        count = int(tokens[0]) if re.fullmatch(r"\d{1,2}", tokens[0]) else SMALL_NUMBERS.get(tokens[0])
        if count is not None:
            return 100 * count * AMOUNT_UNITS[tokens[1]]
    return None


def explicit_rupees(phrase):
    normalized = "".join(
        str(unicodedata.decimal(char)) if char.isdecimal() else char
        for char in unicodedata.normalize("NFKC", phrase)
    )
    amounts = {
        int(Decimal((match["prefix"] or match["suffix"]).replace(",", "")) * 100)
        for match in EXPLICIT_RUPEES.finditer(normalized)
    }
    if len(amounts) > 1:
        raise UserError("I heard more than one rupee amount. Please repeat the command.")
    return next(iter(amounts), None)


def interpret(transcript, draft, names=()):
    phrase = " ".join(unicodedata.normalize("NFKC", transcript).split()).strip(" .!?।,")
    local_command = None
    if draft:
        reply = " ".join(phrase.casefold().replace(",", " ").split())
        for words, intent in ((YES, "yes"), (NO, "no"), (CANCEL, "cancel")):
            if reply in words:
                return intent, None, None
        correction = amount_only(phrase.casefold())
        if correction is not None:
            return validate("amount", None, correction)
    else:
        for intent, pattern in DIRECT_COMMANDS:
            match = pattern.fullmatch(phrase)
            if not match:
                continue
            key = customer_key(match["customer"])
            customer = next((name for name in names if customer_key(name) == key), DEMO_NAMES.get(key))
            if not customer and match["customer"].isascii():
                customer = normalize_customer(match["customer"])
            amount = match.groupdict().get("amount", "")
            paise = amount_only(amount.casefold()) if amount else None
            if amount and paise is None:
                break
            if not customer:
                # The sentence already supplies the financial fields. Ask the model
                # to normalize the name, preserving literal fields if it omits them.
                local_command = validate(intent, match["customer"], paise)
                break
            return validate(intent, customer, paise)
    instructions = (
        "Extract a kirana credit ledger command in Hindi, Hinglish, Gujarati or English, including Devanagari and Gujarati script. "
        "credit means goods or money given on credit, payment means money received, balance means "
        "customer balance inquiry. Express rupees as integer paise, e.g. paanch hazaar rupees = 500000, "
        "teen hazaar = 300000, paanch sau = 50000. Use null for missing values. "
        "Return unknown for ambiguous input, two conflicting amounts, or unclear credit vs payment. "
        "A visible number followed by a rupee word is the amount: 500 rupees means 50000 paise, never 500000. "
        "The user message is JSON data. Interpret only the transcript. Use a known customer spelling "
        "only when that name matches what was said. Never fabricate a name or amount. Never infer a confirmation. "
        "Output one spelling for the customer in Latin script. Copy Latin names exactly. "
        "Transliterate names in Devanagari or Gujarati, e.g. रमेश -> Ramesh, અનુરાગ -> Anurag. "
        "Never include parentheticals or alternate spellings. "
    )
    if draft:
        allowed_intents = ["amount", "customer", "unknown"]
        instructions += (
            "A pending entry exists. Classify only an explicit single-field correction. "
            "Return amount for an amount-only update, customer for a name-only update. "
            "Return unknown for a new entry, a confirmation, or a correction of two fields. "
            "Return amount for 'three thousand rupees', 'teen hazaar rupaye', 'तीन हज़ार रुपये', or 'nahi, teen hazaar'. For 'naam Ramesh hai' return customer. "
        )
    else:
        allowed_intents = ["credit", "payment", "balance", "unknown"]
        instructions += (
            "Convert these examples as shown: "
            "'Ramesh ko paanch hazaar ka udhaar diya' -> credit, Ramesh, 500000; "
            "'रमेश ने पाँच सौ रुपये दिए' -> payment, Ramesh, 50000; "
            "'Ramesh ka kitna baaki hai' -> balance, Ramesh, null; "
            "'અનુરાગ ને 500 રૂપે દે દીએ' -> payment, Anurag, 50000."
        )
    schema = {
        **SCHEMA,
        "properties": {
            "intent": {"type": "string", "enum": allowed_intents},
            **SCHEMA["properties"],
        },
    }
    payload = {
        "model": "openai/gpt-oss-20b",
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps(
                {"transcript": transcript, "known_customers": list(names)}, ensure_ascii=False,
            )},
        ],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "ledger_command", "strict": True, "schema": schema,
        }},
    }
    result = send_groq("chat/completions", json.dumps(payload).encode())
    try:
        choice = result["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("incomplete response")
        output_text = choice["message"]["content"]
        command = json.loads(output_text)
        intent = command["intent"]
        if intent not in allowed_intents:
            raise ValueError("invalid intent")
        if local_command:
            intent, heard_customer, heard_paise = local_command
            customer = command["customer"]
            if not isinstance(customer, str) or not customer.strip():
                customer = heard_customer
            return validate(intent, customer, heard_paise)
        if not draft and GUJARATI_PAYMENT.search(phrase):
            intent = "payment"
        paise = command["paise"] if intent in {"credit", "payment", "amount"} else None
        if intent in {"credit", "payment", "amount"}:
            heard_paise = explicit_rupees(phrase)
            if heard_paise is not None:
                paise = heard_paise
        return validate(intent, command["customer"], paise)
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        raise UserError("I couldn’t read that command. Please repeat it.") from exc


def snapshot(conn, scope):
    return {
        "entries": [dict(row) for row in conn.execute(
            "SELECT id, kind, customer, paise, created_at FROM entries WHERE scope=? ORDER BY rowid DESC LIMIT 50",
            (scope,),
        )],
        "draft": get_draft(conn, scope),
    }


def get_draft(conn, scope):
    row = conn.execute("SELECT id, kind, customer, paise, correcting FROM drafts WHERE scope=?", (scope,)).fetchone()
    return dict(row) if row else None


def run_command(conn, scope, draft, intent, customer, paise):
    if draft:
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
        raise UserError("Say haan to confirm, give one corrected field, or say cancel." if not draft["correcting"]
                        else "Say the corrected amount or customer name, or say cancel.")
    if intent in {"credit", "payment"}:
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise) VALUES (?, ?, ?, ?, ?)",
            (scope, uuid.uuid4().hex, intent, customer, paise),
        )
        return {"kind": "readback"}
    if intent == "balance":
        result = conn.execute("""
            SELECT COUNT(*) AS count, COALESCE(SUM(CASE WHEN kind='credit' THEN paise ELSE -paise END), 0) AS paise
            FROM entries WHERE scope=? AND customer_key=?
        """, (scope, customer_key(customer))).fetchone()
        return {"kind": "balance", "customer": customer, "paise": result["paise"], "known": bool(result["count"])}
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
        mode = self.headers.get("X-Ledger-Mode", "")
        if not re.fullmatch(r"[a-f0-9]{32}", client) or mode not in {"live", "sample"}:
            raise UserError("Reload the page to open your ledger.")
        return f"{mode}:{client}"

    def do_GET(self):
        asset = ASSETS.get(self.path)
        if asset:
            name, mime = asset
            return self.send_data(200, (ROOT / "public" / name).read_bytes(), mime)
        if self.path == "/api/config":
            return self.send_data(200, {"live": LIVE})
        if self.path == "/api/ledger":
            try:
                with database() as conn:
                    return self.send_data(200, snapshot(conn, self.scope()))
            except UserError as exc:
                return self.send_data(400, {"error": str(exc)})
        self.send_data(404, {"error": "Page not found."})

    def do_POST(self):
        transcript = ""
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
            if scope.startswith("sample:"):
                sample = payload.get("sample")
                if not isinstance(sample, str) or sample not in SAMPLES:
                    raise UserError("Choose a sample command.")
                transcript, intent, customer, paise = SAMPLES[sample]
            else:
                if not LIVE:
                    raise UserError("Set GROQ_API_KEY to enable live voice. Sample mode is available.")
                transcript = transcribe(payload.get("audio"), names)
                intent, customer, paise = interpret(transcript, draft, names)

            with database() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if get_draft(conn, scope) != draft:
                    raise UserError("Your pending entry changed. Review the current ledger and try again.")
                result = run_command(conn, scope, draft, intent, customer, paise)
                data = {**snapshot(conn, scope), "transcript": transcript, "result": result}
            self.send_data(200, data)
        except UserError as exc:
            self.send_data(400, {"error": str(exc), "transcript": transcript})
        except (ValueError, TypeError):
            self.send_data(400, {"error": "Invalid command. Please try again."})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    initialize()
    ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
