"""A bill and a part payment in one sentence: "Ramesh 5 kilo aloo le gaya, par 10 hi diye"."""
import unittest

from backend import app, commands, local_rules
from backend.tests import ledger_schema

SCOPE = "account:" + "b" * 32


class PartPaymentTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(ledger_schema())
        app.initialize()
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'aloo', 'Aloo', 'kg', 500, '2026-01-01')", (SCOPE,))
            conn.execute("INSERT INTO prices VALUES (?, 'chawal', 'Chawal', 'kg', 6000, '2026-01-01')", (SCOPE,))
        self.interpreter = commands.CommandInterpreter(model=None)  # every phrase here must resolve locally

    def say(self, transcript):
        with app.database() as conn:
            draft = app.get_draft(conn, SCOPE)
            intent, customer, value = self.interpreter.interpret(transcript, draft, ["Ramesh"], ["Aloo", "Chawal"])
            result = app.apply_command(conn, SCOPE, draft, intent, customer, value)
            return result, app.snapshot(conn, SCOPE)

    def test_bill_and_part_payment_in_one_sentence(self):
        for phrase in ("Ramesh 1 kilo chawal aur 5 kilo aloo le gaya, par 50 hi de paya",
                       "रमेश 1 किलो चावल और 5 किलो आलू ले गया लेकिन 50 रुपये ही दिए",
                       "रमेश 1 किलो चावल और 5 किलो आलू ले गया, पचास दे गया"):
            with self.subTest(phrase=phrase):
                with app.database() as conn:
                    conn.execute("DELETE FROM entry_items WHERE entry_id IN (SELECT id FROM entries WHERE scope=?)", (SCOPE,))
                    conn.execute("DELETE FROM entries WHERE scope=?", (SCOPE,))
                result, ledger = self.say(phrase)
                self.assertEqual((result["kind"], result["payment"]["paise"]), ("saved", 5000))
                payment, bill = ledger["entries"][0], ledger["entries"][1]
                self.assertEqual((bill["kind"], bill["paise"]), ("credit", 8500))
                self.assertEqual((payment["kind"], payment["customer"], payment["paise"]), ("payment", "Ramesh", 5000))
                self.assertEqual(payment["balance"], 3500)  # 85 owed, 50 paid now: 35 still due

    def test_unknown_rate_keeps_the_part_payment_until_the_bill_is_saved(self):
        result, ledger = self.say("Ramesh 2 sabun aur 1 kilo chawal le gaya, par 50 hi diye")
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))
        self.assertEqual(ledger["entries"], [])  # nothing saved while the rate is unknown
        result, ledger = self.say("40")  # 40 rupees per sabun
        self.assertEqual((result["kind"], result["payment"]["paise"]), ("saved", 5000))
        payment, bill = ledger["entries"][0], ledger["entries"][1]
        self.assertEqual((bill["paise"], payment["kind"], payment["paise"], payment["balance"]),
                         (14000, "payment", 5000, 9000))

    def test_cancelling_the_bill_drops_the_part_payment(self):
        self.say("Ramesh 2 sabun le gaya, par 50 hi diye")
        result, ledger = self.say("cancel")
        self.assertEqual((result["kind"], ledger["entries"]), ("cancelled", []))

    def test_part_payment_and_share_together(self):
        result, ledger = self.say("Ramesh 5 kilo aloo le gaya, par 10 hi diye aur bill bhej do")
        self.assertEqual((result["kind"], result["saved"]["payment"]["paise"]), ("phone_needed", 1000))
        self.assertEqual([entry["kind"] for entry in ledger["entries"]], ["payment", "credit"])

    def test_plain_sentences_are_not_split(self):
        for phrase in ("रमेश को 5 किलो आलू 200 दिया", "रमेश 200 दे गया", "Ramesh ko 2 kilo chawal 100 rupaye ka diya",
                       "रमेश 1 किलो चावल ले गया", "रमेश को 5 किलो आलू दिया"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(local_rules.split_payment_tail(phrase))


if __name__ == "__main__":
    unittest.main()
