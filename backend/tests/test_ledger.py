import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import app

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

    def test_repeating_transaction_reads_back_the_existing_draft(self):
        _, original = self.command("credit", "Anurag", 500000)
        result, repeated = self.command("credit", "anurag", 500000)
        self.assertEqual(result, {"kind": "readback"})
        self.assertEqual(repeated, original)

    def test_different_transaction_leaves_the_pending_draft_intact(self):
        _, original = self.command("credit", "Anurag", 500000)
        with self.assertRaisesRegex(app.UserError, "waiting for confirmation"):
            self.command("payment", "Anurag", 500000)
        with app.database() as conn:
            self.assertEqual(app.snapshot(conn, SCOPE), original)

    def test_payment_for_tarun_leaves_anurags_draft_and_balance_alone(self):
        self.save("credit", "Anurag", 100000)
        self.command("credit", "Anurag", 500000)
        self.command("no")
        with self.assertRaisesRegex(app.UserError, "I heard Tarun. Anurag"):
            self.command("payment", "Tarun", 500000)
        with app.database() as conn:
            ledger = app.snapshot(conn, SCOPE)
        self.assertEqual(ledger["draft"]["customer"], "Anurag")
        self.assertEqual(ledger["draft"]["paise"], 500000)
        self.assertEqual(ledger["balances"][0]["paise"], 100000)
        self.command("cancel")
        ledger = self.save("payment", "Tarun", 500000)
        self.assertEqual({row["customer"]: row["paise"] for row in ledger["balances"]},
                         {"Anurag": 100000, "Tarun": -500000})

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


if __name__ == "__main__":
    unittest.main()
