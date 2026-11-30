import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app

SCOPE = "live:" + "0" * 32


class LedgerBalanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = patch.object(app, "DB", Path(self.tmp.name) / "ledger.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        app.initialize()

    def command(self, intent, customer=None, paise=None):
        with app.database() as conn:
            draft = app.get_draft(conn, SCOPE)
            result = app.run_command(conn, SCOPE, draft, intent, customer, paise)
            return result, app.snapshot(conn, SCOPE)

    def save(self, intent, customer, paise=None):
        self.command(intent, customer, paise)
        return self.command("yes")[1]

    def test_payment_reduces_balance_to_zero(self):
        self.save("credit", "Anurag", 500000)
        ledger = self.save("payment", "Anurag", 500000)
        self.assertEqual(ledger["balances"], [{"customer": "Anurag", "paise": 0, "latest": 2}])
        self.assertEqual([entry["balance"] for entry in ledger["entries"]], [0, 500000])

    def test_running_balance_is_per_customer(self):
        self.save("credit", "Anurag", 500000)
        self.save("credit", "Ramesh", 100000)
        ledger = self.save("payment", "Anurag", 200000)
        self.assertEqual({row["customer"]: row["paise"] for row in ledger["balances"]},
                         {"Anurag": 300000, "Ramesh": 100000})
        self.assertEqual([entry["balance"] for entry in ledger["entries"]], [300000, 100000, 500000])

    def test_paid_in_full_drafts_the_outstanding_amount(self):
        self.save("credit", "Anurag", 500000)
        self.save("payment", "Anurag", 150000)
        result, ledger = self.command("settle", "Anurag")
        self.assertEqual(result, {"kind": "readback"})
        self.assertEqual((ledger["draft"]["kind"], ledger["draft"]["paise"]), ("payment", 350000))
        ledger = self.command("yes")[1]
        self.assertEqual(ledger["balances"][0]["paise"], 0)

    def test_paid_in_full_with_nothing_due_is_refused(self):
        self.save("credit", "Anurag", 500000)
        self.save("payment", "Anurag", 500000)
        with self.assertRaisesRegex(app.UserError, "nothing outstanding"):
            self.command("settle", "Anurag")

    def test_paid_in_full_for_unknown_customer_is_refused(self):
        with self.assertRaisesRegex(app.UserError, "No confirmed entries"):
            self.command("settle", "Suresh")


class SettleInterpretTests(unittest.TestCase):
    def reply(self, intent):
        content = json.dumps({"intent": intent, "customer": "Anurag", "paise": None})
        return {"choices": [{"finish_reason": "stop", "message": {"content": content}}]}

    def test_model_settle_has_no_amount(self):
        with patch.object(app, "send_groq", return_value=self.reply("settle")):
            self.assertEqual(app.interpret("Anurag ne pura hisaab clear kar diya", None, ["Anurag"]),
                             ("settle", "Anurag", None))

    def test_named_amount_turns_settle_into_payment(self):
        with patch.object(app, "send_groq", return_value=self.reply("settle")):
            self.assertEqual(app.interpret("Anurag ne pura ₹2000 clear kar diya", None, ["Anurag"]),
                             ("payment", "Anurag", 200000))


if __name__ == "__main__":
    unittest.main()
