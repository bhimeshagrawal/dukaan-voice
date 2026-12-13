"""Auto-save flow: entries are saved as soon as they are understood, checked by ear, and undone if wrong."""
import io
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from unittest.mock import patch

from backend import app, bills, commands, local_rules, recordings
from backend.errors import UserError
from backend.tests import ledger_schema

SCOPE = "account:" + "f" * 32


class AutoSaveTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(ledger_schema())
        app.initialize()
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'aloo', 'Aloo', 'kg', 500, '2026-01-01')", (SCOPE,))

    def say(self, transcript, command_id=None):
        """Local rules + apply_command, as the /api/command handler runs them."""
        with app.database() as conn:
            draft = app.get_draft(conn, SCOPE)
            intent, customer, value = local_rules.interpret_locally(transcript, draft, ["Ramesh", "Riya"], ["Aloo"])
            result = app.apply_command(conn, SCOPE, draft, intent, customer, value)
            if command_id:
                recordings.record(conn, SCOPE, command_id, b"audio", "audio/webm", transcript, draft,
                                  app.get_draft(conn, SCOPE), result)
            return result, app.snapshot(conn, SCOPE)

    def test_order_is_saved_without_a_yes(self):
        result, ledger = self.say("Riya ko 5 kilo aloo diya")
        self.assertEqual((result["kind"], result["auto"], ledger["draft"]), ("saved", True, None))
        self.assertEqual((ledger["entries"][0]["paise"], ledger["balances"][0]["paise"]), (2500, 2500))

    def test_payment_and_rate_are_saved_without_a_yes(self):
        self.assertEqual(self.say("Ramesh 500 de gaya")[0]["kind"], "saved")
        self.assertEqual(self.say("aaj aloo 6 rupaye kilo")[0]["kind"], "rate_saved")

    def test_english_auto_save_and_balance_work_without_the_model(self):
        self.enterContext(patch.dict(os.environ, {"AUTO_SAVE": "on"}))
        credit, _ = self.say("Ramesh bought on credit for three hundred rupees.")
        payment, ledger = self.say("Ramesh paid one hundred rupees.")
        self.assertEqual((credit["kind"], payment["kind"], ledger["draft"]), ("saved", "saved", None))
        self.assertEqual([entry["kind"] for entry in ledger["entries"]], ["payment", "credit"])
        for question in ("How much does Ramesh still owe?", "What's Ramesh’s balance?", "what is rameshs balance"):
            with self.subTest(question=question):
                result, after = self.say(question)
                self.assertEqual((result["kind"], after["balances"][0]["paise"], after["entries"]),
                                 ("balance", 20000, ledger["entries"]))

    def test_noisy_receiver_or_missing_receiver_preserves_english_payment_direction(self):
        self.enterContext(patch.dict(os.environ, {"AUTO_SAVE": "on"}))
        self.say("Sam took three hundred rupees")
        for transcript, balance in (("Sam gave may one hundred rupees", 20000), ("Sam gave one hundred rupees", 10000)):
            with self.subTest(transcript=transcript):
                _, ledger = self.say(transcript)
                self.assertEqual((ledger["entries"][0]["kind"], ledger["balances"][0]["paise"]), ("payment", balance))

    def test_voice_transaction_increases_due_then_repayment_restores_it(self):
        self.enterContext(patch.dict(os.environ, {"AUTO_SAVE": "on"}))
        self.say("Bhimesh 30 le gaya")
        for transcript, kind, expected in (
            ("भीमेश तीन सौ रुपए वापस ले गया यार", "credit", 33000),
            ("भीमेश तीन सौ रुपए वापस दे गया यार", "payment", 3000),
        ):
            with self.subTest(kind=kind):
                handler = app.Handler.__new__(app.Handler)
                handler.path = "/api/command"
                body = json.dumps({"audio": "fixture", "draftId": None}).encode()
                handler.headers = Message()
                handler.headers["Content-Type"] = "application/json"
                handler.headers["Content-Length"] = str(len(body))
                handler.rfile = io.BytesIO(body)
                with patch.object(handler, "account", return_value={"id": "f" * 32, "language": "hi"}), \
                        patch.object(app.VOICE, "transcribe", return_value=(transcript, "hi")), \
                        patch.object(commands.OllamaCommandModel, "extract") as extract, \
                        patch.object(handler, "send_data") as sent:
                    handler.do_POST()
                extract.assert_not_called()
                status, payload = sent.call_args.args
                self.assertEqual(status, 200, payload)
                self.assertEqual(payload["result"]["kind"], "saved")
                self.assertEqual((payload["entries"][0]["kind"], payload["entries"][0]["paise"]), (kind, 30000))
                self.assertEqual((payload["balances"][0]["customer"], payload["balances"][0]["paise"]),
                                 ("Bhimesh", expected))

    def test_unknown_rate_is_still_asked_then_saved(self):
        result, ledger = self.say("Riya 1 sabun le gayi")
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))
        result, ledger = self.say("40")
        self.assertEqual((result["kind"], ledger["entries"][0]["paise"]), ("saved", 4000))

    def test_voice_undo_removes_the_last_entry_and_its_balance(self):
        self.say("Riya ko 5 kilo aloo diya")
        result, ledger = self.say("pichli entry hatao")
        self.assertEqual((result["kind"], result["entry"]["customer"]), ("removed", "Riya"))
        self.assertIsNotNone(ledger["entries"][0]["removed_at"])
        self.assertEqual((ledger["balances"], ledger["entries"][0]["balance"]), ([], 0))

    def test_undo_phrases_including_common_mishearings(self):
        for phrase in ("pichli entry hatao", "पिछली एंट्री हटाओ", "पिछली एंट्री हताओ", "पिछली एन्ट्री हटा दो",
                       "last entry cancel karo", "galti ho gayi", "undo"):
            with self.subTest(phrase=phrase):
                self.assertEqual(local_rules.interpret_locally(phrase, None)[0], "undo")

    def test_nahi_right_after_saving_removes_it_but_not_an_old_entry(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.assertEqual(self.say("नहीं ये गलत है")[0]["kind"], "removed")
        self.say("Ramesh 500 lekar gaya")
        with app.database() as conn:
            old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            conn.execute("UPDATE entries SET created_at=? WHERE removed_at IS NULL", (old,))
        with self.assertRaisesRegex(UserError, "pichli entry hatao"):
            self.say("nahi")
        self.assertEqual(self.say("pichli entry hatao")[0]["kind"], "removed")

    def test_removed_entries_do_not_count_toward_paid_in_full(self):
        self.say("Ramesh 500 lekar gaya")
        self.say("Ramesh 200 lekar gaya")
        self.say("pichli entry hatao")
        with app.database() as conn:
            self.assertEqual(app.outstanding(conn, SCOPE, "Ramesh"), (50000, True))

    def test_recording_links_to_the_auto_saved_entry(self):
        _, ledger = self.say("Riya ko 5 kilo aloo diya", command_id="a" * 32)
        self.assertEqual([r["id"] for r in ledger["entries"][0]["recordings"]], ["a" * 32])

    def test_remove_by_tap_is_scoped_to_the_ledger(self):
        _, ledger = self.say("Riya ko 5 kilo aloo diya")
        entry = ledger["entries"][0]["id"]
        self.assertEqual(self.post(f"/api/entries/{entry}/remove", "e" * 32)[0], 400)  # another ledger
        status, payload = self.post(f"/api/entries/{entry}/remove", "f" * 32)
        self.assertEqual((status, payload["result"]["kind"], payload["balances"]), (200, "removed", []))
        self.assertEqual(self.post(f"/api/entries/{entry}/remove", "f" * 32)[0], 400)  # already removed

    def test_auto_save_off_keeps_the_read_back(self):
        with patch.dict(os.environ, {"AUTO_SAVE": "off"}):
            result, ledger = self.say("Riya ko 5 kilo aloo diya")
        self.assertEqual((result["kind"], ledger["draft"]["paise"]), ("readback", 2500))

    def test_manual_entry_is_idempotent_and_undo_restores_the_balance(self):
        ledger = "f" * 32
        entry = {"id": "b" * 32, "kind": "credit", "customer": "Ramesh", "amount": "250.50"}
        for _ in range(2):
            status, payload = self.post("/api/entries/manual", ledger, entry)
            self.assertEqual((status, len(payload["entries"]), payload["balances"][0]["paise"]), (200, 1, 25050))
        saved_id = payload["result"]["entry_id"]
        status, payload = self.post("/api/entries/manual", ledger, {**entry, "amount": "100"})
        self.assertEqual((status, payload["errorKey"]), (409, "manualEntryChanged"))
        status, payload = self.post("/api/entries/manual", ledger, {**entry, "amount": "1e2"})
        self.assertEqual((status, payload["errorKey"]), (400, "invalidManualEntry"))
        status, payload = self.post(f"/api/entries/{saved_id}/remove", ledger)
        self.assertEqual((status, payload["result"]["entry"]["balance"], payload["balances"]), (200, 0, []))

    def test_model_parsed_voice_credit_auto_saves_without_a_tap(self):
        transcript = "Please record that Ramesh now owes 250 rupees for the loan."
        model_reply = json.dumps({
            "intent": "credit", "customer_text": "Ramesh", "customer": "Ramesh", "rupees": "250",
        })
        with patch.dict(os.environ, {"AUTO_SAVE": "on"}), \
                patch.object(app.VOICE, "transcribe", return_value=(transcript, "en")), \
                patch.object(commands.OllamaCommandModel, "extract", return_value=model_reply) as extract:
            status, payload = self.post("/api/command", "f" * 32, {"audio": "YXVkaW8=", "draftId": None})
        extract.assert_called_once()
        self.assertEqual(status, 200, payload)
        self.assertEqual((payload["result"]["kind"], payload["result"]["auto"], payload["draft"]), ("saved", True, None))
        self.assertEqual(payload["balances"][0]["paise"], 25000)

    def test_retry_of_a_committed_voice_request_returns_the_same_entry(self):
        ledger = "f" * 32
        payload = {"audio": "YXVkaW8=", "draftId": None, "requestId": "b" * 32}
        with patch.dict(os.environ, {"AUTO_SAVE": "on", "SAVE_RECORDINGS": "off"}), \
                patch.object(app.VOICE, "transcribe", return_value=("Ramesh 250 lekar gaya", "hi")) as transcribe:
            first_status, first = self.post("/api/command", ledger, payload)
            retry_status, retry = self.post("/api/command", ledger, payload)
            changed_status, _ = self.post("/api/command", ledger, {**payload, "audio": "YQ=="})
        transcribe.assert_called_once()
        self.assertEqual((first_status, retry_status, changed_status), (200, 200, 409))
        self.assertEqual(retry["result"], first["result"])
        self.assertEqual((len(retry["entries"]), retry["balances"][0]["paise"]), (1, 25000))

    def test_tap_save_links_recording_when_auto_save_is_off(self):
        self.enterContext(patch.dict(os.environ, {"AUTO_SAVE": "off"}))
        with app.database() as conn:
            result = app.apply_command(conn, SCOPE, None, "credit", "Ramesh", 25000)
            draft = app.get_draft(conn, SCOPE)
            recordings.record(conn, SCOPE, "a" * 32, b"audio", "audio/webm", "Ramesh 250", None, draft, result)
            result = app.apply_command(conn, SCOPE, draft, "credit", "Ramesh", 25000)
            self.assertEqual((result["kind"], app.snapshot(conn, SCOPE)["entries"]), ("readback", []))
        ledger = "f" * 32
        status, payload = self.post("/api/entries/manual", ledger, {
            "id": "b" * 32, "kind": "credit", "customer": "Ramesh", "amount": "250",
        })
        self.assertEqual((status, payload["errorKey"]), (409, "resolveDraftFirst"))
        status, payload = self.post("/api/draft/decision", ledger, {"draftId": "stale", "decision": "yes"})
        self.assertEqual((status, payload["errorKey"]), (409, "draftChanged"))
        status, payload = self.post("/api/draft/decision", ledger, {"draftId": draft["id"], "decision": "yes"})
        self.assertEqual((status, payload["draft"], payload["balances"][0]["paise"]), (200, None, 25000))
        self.assertEqual(payload["entries"][0]["recordings"][0]["id"], "a" * 32)

    def post(self, path, ledger, payload=None):
        handler = app.Handler.__new__(app.Handler)
        handler.path = path
        handler.headers = Message()
        handler.headers["Content-Type"] = "application/json"
        body = json.dumps(payload or {}).encode()
        handler.headers["Content-Length"] = str(len(body))
        handler.rfile = io.BytesIO(body)
        with patch.object(handler, "account", return_value={"id": ledger}), \
                patch.object(handler, "send_data") as sent:
            handler.do_POST()
        return sent.call_args.args[:2]


if __name__ == "__main__":
    unittest.main()
