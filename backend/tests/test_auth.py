import json
import threading
import unittest
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from backend import app, auth, recordings
from backend.tests import ledger_schema

PASSWORD = "a long shop password"
LEGACY = "a" * 32


class CredentialTests(unittest.TestCase):
    def test_signup_keeps_password_bounds_and_signin_can_check_older_passwords(self):
        for password in ("a", "अ" * 129):
            with self.subTest(length=len(password)):
                payload = {"username": "Ramesh", "password": password}
                with self.assertRaisesRegex(auth.AuthError, "invalidPassword"):
                    auth.credentials(payload, signup=True)
                self.assertEqual(auth.credentials(payload, signup=False), ("Ramesh", password.encode("utf-8")))

    def test_empty_passwords_are_rejected(self):
        for signup, error, status in ((True, "invalidPassword", 400), (False, "invalidCredentials", 401)):
            with self.subTest(signup=signup):
                with self.assertRaisesRegex(auth.AuthError, error) as failure:
                    auth.credentials({"username": "Ramesh", "password": ""}, signup)
                self.assertEqual(failure.exception.status, status)


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(ledger_schema())
        self.enterContext(patch.dict(auth.ATTEMPTS, clear=True))
        app.initialize()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, path, payload=None, cookie=None, headers=None):
        headers = dict(headers or {})
        if cookie:
            headers["Cookie"] = cookie
        body = None
        if payload is not None:
            body = json.dumps(payload)
            headers.setdefault("Content-Type", "application/json")
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request("GET" if body is None else "POST", path, body, headers)
            response = connection.getresponse()
            body = response.read()
            if response.getheader("Content-Type", "").startswith("application/json"):
                body = json.loads(body)
            return response.status, body, response.getheader("Set-Cookie")
        finally:
            connection.close()

    def session_cookie(self, header):
        return SimpleCookie(header)[auth.COOKIE_NAME].OutputString(attrs=[])

    def signup(self, username, **kwargs):
        return self.request("/api/auth/signup", {"username": username, "password": PASSWORD, "language": "hi", **kwargs})

    def test_session_lifecycle_and_language_follow_the_account(self):
        self.assertEqual(self.request("/api/auth/session")[1], {"account": None})
        status, body, cookie = self.signup("Ramesh")
        self.assertEqual(status, 201)
        account = body["account"]
        self.assertEqual(account, {"id": account["id"], "username": "Ramesh", "language": "hi"})
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        token = self.session_cookie(cookie)
        with app.database() as conn:
            stored = conn.execute("SELECT password_hash FROM accounts WHERE id=?", (account["id"],)).fetchone()
            self.assertNotEqual(stored["password_hash"], PASSWORD)
        self.assertEqual(self.signup("rAmEsH")[0], 409)
        self.assertEqual(self.request("/api/auth/language", {"language": []}, token)[0], 400)
        self.assertEqual(self.request("/api/auth/language", {"language": "ta"}, token)[1]["account"]["language"], "ta")
        self.assertEqual(self.request("/api/auth/signout", {}, token)[0], 200)
        self.assertEqual(self.request("/api/ledger", cookie=token)[0], 401)
        self.assertEqual(self.request("/api/auth/session", cookie=token)[1], {"account": None})
        self.assertEqual(self.request("/api/auth/signin", {"username": "ramesh", "password": "the wrong password"})[0], 401)
        status, body, cookie = self.request("/api/auth/signin", {"username": "ramesh", "password": PASSWORD})
        self.assertEqual((status, body["account"]["language"]), (200, "ta"))
        token = self.session_cookie(cookie)
        with app.database() as conn:
            conn.execute("UPDATE sessions SET expires_at=0")
        self.assertEqual(self.request("/api/ledger", cookie=token)[0], 401)

    def test_existing_ledger_moves_to_one_account_and_all_ledger_routes_require_sessions(self):
        scope = "live:" + LEGACY
        entry_id, clip_id = "b" * 32, "c" * 32
        now = datetime.now(timezone.utc).isoformat()
        with app.database() as conn:
            conn.execute("INSERT INTO entries (id,scope,kind,customer,customer_key,paise,created_at) VALUES (?,?,?,?,?,?,?)",
                         (entry_id, scope, "credit", "Ramesh", "ramesh", 500, now))
            conn.execute("INSERT INTO prices VALUES (?, 'rice', 'Rice', 'kg', 500, ?)", (scope, now))
            app.run_command(conn, scope, None, "credit", "Meera", 300)
            recordings.record(conn, scope, clip_id, b"clip", "audio/webm", "Ramesh", None, None, {"kind": "saved", "entry_id": entry_id})
        remove_path = f"/api/entries/{entry_id}/remove"
        clip_path = f"/api/recordings/{clip_id}"
        for path, payload in (("/api/ledger", None), (clip_path, None), ("/api/command", {}),
                              ("/api/speech", {}), (remove_path, {}), ("/api/entries/manual", {}),
                              ("/api/draft/decision", {}), ("/api/auth/language", {"language": "te"})):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, payload, headers={"X-Ledger-Id": LEGACY})[0], 401)
        self.assertEqual(self.request("/api/auth/signup", {}, headers={"Content-Type": "text/plain"})[0], 415)
        status, body, cookie = self.signup("first-shop", legacyId=LEGACY)
        self.assertEqual(status, 201)
        first = self.session_cookie(cookie)
        ledger = self.request("/api/ledger", cookie=first)[1]
        self.assertEqual((ledger["entries"][0]["id"], ledger["prices"][0]["name"], ledger["draft"]["customer"]),
                         (entry_id, "Rice", "Meera"))
        self.assertEqual(ledger["entries"][0]["recordings"][0]["id"], clip_id)
        self.assertEqual(self.request(clip_path, cookie=first)[:2], (200, b"clip"))

        status, _, cookie = self.signup("second-shop", legacyId=LEGACY, language="te")
        self.assertEqual(status, 201)
        second = self.session_cookie(cookie)
        self.assertEqual(self.request("/api/ledger", cookie=second)[1], {
            "entries": [], "balances": [], "prices": [], "draft": None,
        })
        self.assertEqual(self.request(clip_path, cookie=second)[0], 404)
        self.assertEqual(self.request(remove_path, {}, second)[0], 400)
        self.assertEqual(self.request("/api/ledger", cookie=second, headers={"X-Account-Id": body["account"]["id"]})[0], 401)
        self.assertEqual(self.request(remove_path, {}, first)[0], 200)

    def test_existing_four_language_constraint_is_upgraded_without_losing_sessions(self):
        _, body, cookie = self.signup("existing-shop")
        token = self.session_cookie(cookie)
        with app.database() as conn:
            conn.execute("ALTER TABLE accounts DROP CONSTRAINT accounts_language_v3_check")
            conn.execute("ALTER TABLE accounts ADD CHECK (language IN ('en','hi','ta','te'))")
        app.initialize()
        app.initialize()
        for language in auth.LANGUAGES:
            with self.subTest(language=language):
                status, result, _ = self.request("/api/auth/language", {"language": language}, token)
                self.assertEqual((status, result["account"]["id"], result["account"]["language"]),
                                 (200, body["account"]["id"], language))

    def test_removed_language_preferences_migrate_without_losing_sessions_or_entries(self):
        accounts = []
        for language in ("mai", "sd", "ta"):
            status, body, cookie = self.signup(f"old-{language}")
            self.assertEqual(status, 201)
            accounts.append((language, body["account"]["id"], self.session_cookie(cookie)))

        with app.database() as conn:
            conn.execute("ALTER TABLE accounts DROP CONSTRAINT accounts_language_v3_check")
            conn.execute("""
                ALTER TABLE accounts ADD CONSTRAINT accounts_language_v2_check
                CHECK (language IN ('en','hi','as','bn','gu','kn','mai','ml','mr','ne','or','pa','sa','sd','ta','te'))
            """)
            for language, account_id, _ in accounts:
                conn.execute("UPDATE accounts SET language=? WHERE id=?", (language, account_id))
                app.save_entry(conn, auth.ledger_scope(account_id), {
                    "id": account_id, "kind": "credit", "customer": "Riya", "paise": 25000,
                })

        app.initialize()
        app.initialize()
        for language, account_id, cookie in accounts:
            with self.subTest(language=language):
                status, session, _ = self.request("/api/auth/session", cookie=cookie)
                expected = "ta" if language == "ta" else "en"
                self.assertEqual((status, session["account"]["id"], session["account"]["language"]),
                                 (200, account_id, expected))
                status, ledger, _ = self.request("/api/ledger", cookie=cookie)
                self.assertEqual((status, ledger["entries"][0]["id"], ledger["balances"][0]["paise"]),
                                 (200, account_id, 25000))
                if language != "ta":
                    status, payload, _ = self.request("/api/auth/language", {"language": language}, cookie)
                    self.assertEqual((status, payload["errorKey"]), (400, "invalidLanguage"))

    def test_bill_sharing_remembers_numbers_only_for_the_owning_shops_customer(self):
        _, shop, cookie = self.signup("first-shop")
        first = self.session_cookie(cookie)
        _, other_shop, cookie = self.signup("second-shop")
        second = self.session_cookie(cookie)
        scope = auth.ledger_scope(shop["account"]["id"])
        other_scope = auth.ledger_scope(other_shop["account"]["id"])
        sale, next_sale, other_sale, walk_in, payment = (digit * 32 for digit in "12345")
        now = datetime.now(timezone.utc).isoformat()
        with app.database() as conn:
            conn.executemany("""
                INSERT INTO entries (id, scope, kind, customer, customer_key, paise, created_at)
                VALUES (?, ?, ?, ?, ?, 500, ?)
            """, [
                (sale, scope, "credit", "Meera", "meera", now),
                (next_sale, scope, "cash_sale", "MEERA", "meera", now),
                (other_sale, other_scope, "credit", "Meera", "meera", now),
                (walk_in, scope, "cash_sale", "Walk-in", "walk-in", now),
                (payment, scope, "payment", "Meera", "meera", now),
            ])

        def share(entry_id, cookie, **payload):
            return self.request(f"/api/entries/{entry_id}/whatsapp", payload, cookie)[:2]

        missing = {"phone": None, "remember": True}
        saved = {"phone": "12025550147", "remember": True}
        self.assertEqual(share(sale, None)[0], 401)
        self.assertEqual(share(sale, second)[0], 404)
        self.assertEqual(share(sale, first), (200, missing))
        self.assertEqual(share(sale, first, phone="123"), (400, {"errorKey": "invalidWhatsAppNumber"}))
        self.assertEqual(share(sale, first, phone="+1 (202) 555-0147"), (200, saved))
        self.assertEqual(share(sale, first, phone="+12025550147"), (200, saved))
        self.assertEqual(share(next_sale, first), (200, saved))
        self.assertEqual(share(next_sale, first, phone="+12025550148")[0], 409)
        self.assertEqual(share(other_sale, second), (200, missing))
        self.assertEqual(share(payment, first)[0], 404)
        self.assertEqual(share(walk_in, first, phone="+12025550148"),
                         (200, {"phone": "12025550148", "remember": False}))
        self.assertEqual(share(walk_in, first), (200, {"phone": None, "remember": False}))
        self.assertNotIn(saved["phone"], json.dumps(self.request("/api/ledger", cookie=first)[1]))
        self.assertEqual(self.request(f"/api/entries/{sale}/remove", {}, first)[0], 200)
        self.assertEqual(share(sale, first)[0], 404)
        self.assertEqual(share(next_sale, first), (200, saved))


class WhatsAppNumberTests(unittest.TestCase):
    def test_accepts_local_and_explicit_international_numbers(self):
        for value in ("98765 43210", "919876543210", "+91 (98765) 43210", "0091-98765-43210",
                      "९८७६५४३२१०", "௯௮௭௬௫௪௩௨௧௦", "౯౮౭౬౫౪౩౨౧౦"):
            with self.subTest(value=value):
                self.assertEqual(app.whatsapp_number(value), "919876543210")
        self.assertEqual(app.whatsapp_number("+1 (202) 555-0147"), "12025550147")

    def test_rejects_bad_types_and_malformed_destinations(self):
        for value in (None, 9876543210, "", "123", "++919876543210", "+0123456789",
                      "+1234567890123456", "+12025550147?text=other", "⁹⁸⁷⁶⁵⁴³²¹⁰"):
            with self.subTest(value=value), self.assertRaises(auth.AuthError):
                app.whatsapp_number(value)
