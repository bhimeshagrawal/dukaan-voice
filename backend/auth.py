"""Shopkeeper credentials, sessions, and account-owned ledger scopes."""
import hashlib
import os
import re
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from http.cookies import CookieError, SimpleCookie

if __package__:
    from .languages import REGISTRY
else:
    from languages import REGISTRY

LANGUAGES = tuple(REGISTRY)
COOKIE_NAME = "dukaan_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
USERNAME = re.compile(r"[A-Za-z0-9_.-]{3,32}")
LEGACY_ID = re.compile(r"[a-f0-9]{32}")
DUMMY_HASH = "00" * 16 + ":" + "00" * 32
HASH_SLOTS = threading.BoundedSemaphore(2)
ATTEMPTS = OrderedDict()
ATTEMPTS_LOCK = threading.Lock()


class AuthError(Exception):
    def __init__(self, key, status=400):
        super().__init__(key)
        self.status = status


def credentials(payload, signup):
    username, password = payload.get("username"), payload.get("password")
    if isinstance(username, str):
        username = username.strip()
    valid_username = isinstance(username, str) and USERNAME.fullmatch(username)
    # Keep the existing signup bounds without locking out accounts created by older clients.
    valid_password = isinstance(password, str) and bool(password) and (not signup or 15 <= len(password) <= 128)
    if valid_password:
        try:
            password = password.encode("utf-8")
        except UnicodeEncodeError:
            valid_password = False
    if not valid_username or not valid_password:
        if signup:
            raise AuthError("invalidUsername" if not valid_username else "invalidPassword")
        raise AuthError("invalidCredentials", 401)
    return username, password


def check_attempt(address, username):
    now = time.monotonic()
    with ATTEMPTS_LOCK:
        for key, limit in ((("ip", address), 60), (("login", username.lower()), 10)):
            expires, used = ATTEMPTS.get(key, (0, 0))
            if expires <= now:
                expires, used = now + 300, 0
            if used >= limit:
                raise AuthError("tooManyAttempts", 429)
            ATTEMPTS[key] = (expires, used + 1)
            ATTEMPTS.move_to_end(key)
        while len(ATTEMPTS) > 4096:
            ATTEMPTS.popitem(last=False)


def password_digest(password, salt):
    if not HASH_SLOTS.acquire(blocking=False):
        raise AuthError("tooManyAttempts", 429)
    try:
        return hashlib.scrypt(password, salt=bytes.fromhex(salt), n=2**17, r=8, p=1,
                              maxmem=256 * 1024**2, dklen=32).hex()
    finally:
        HASH_SLOTS.release()


def hash_password(password):
    salt = secrets.token_hex(16)
    return f"{salt}:{password_digest(password, salt)}"


def verify_password(password, stored):
    salt, expected = stored.split(":")
    return secrets.compare_digest(password_digest(password, salt), expected)


def token_digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def request_token(headers):
    try:
        cookie = SimpleCookie(headers.get("Cookie", "")).get(COOKIE_NAME)
    except CookieError:
        return None
    return cookie.value if cookie and re.fullmatch(r"[A-Za-z0-9_-]{43}", cookie.value) else None


def session_cookie(token=""):
    cookie = SimpleCookie()
    cookie[COOKIE_NAME] = token
    session = cookie[COOKIE_NAME]
    session["path"] = "/"
    session["httponly"] = True
    session["samesite"] = "Strict"
    session["max-age"] = SESSION_SECONDS if token else 0
    if os.getenv("SECURE_SESSION_COOKIE") == "on":
        session["secure"] = True
    return session.OutputString()


def current_account(conn, token):
    if not token:
        return None
    row = conn.execute("""
        SELECT account.id, account.username, account.language
        FROM accounts AS account JOIN sessions ON sessions.account_id=account.id
        WHERE sessions.token_hash=? AND sessions.expires_at>?
    """, (token_digest(token), int(time.time()))).fetchone()
    return dict(row) if row else None


def start_session(conn, account_id, previous_token=None):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
    end_session(conn, previous_token)
    conn.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token_digest(token), account_id, now + SESSION_SECONDS))
    return token


def end_session(conn, token):
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_digest(token),))


def language_from(payload):
    language = payload.get("language")
    if language not in LANGUAGES:
        raise AuthError("invalidLanguage")
    return language


def ledger_scope(account_id):
    return f"account:{account_id}"


def create_account(conn, username, password_hash, language, legacy_id):
    account = {"id": uuid.uuid4().hex, "username": username, "language": language}
    legacy_scope = f"live:{legacy_id}" if isinstance(legacy_id, str) and LEGACY_ID.fullmatch(legacy_id) else None
    if legacy_scope:
        conn.lock(legacy_scope)
    inserted = conn.execute("""
        INSERT INTO accounts (id, username, username_key, password_hash, language)
        VALUES (?, ?, ?, ?, ?) ON CONFLICT (username_key) DO NOTHING
    """, (account["id"], username, username.lower(), password_hash, language))
    if not inserted.rowcount:
        raise AuthError("usernameTaken", 409)
    if legacy_scope:
        # Itemized bill lines follow their entries by ID.
        for table in ("entries", "drafts", "prices", "commands"):
            conn.execute(f"UPDATE {table} SET scope=? WHERE scope=?", (ledger_scope(account["id"]), legacy_scope))
    return account
