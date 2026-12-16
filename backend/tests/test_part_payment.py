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


class SpokenShareAndPaymentTests(unittest.TestCase):
    """Phrases from a live test on 13 Dec 2026 that the rules missed."""

    def test_share_kar_do_and_whatsapp_spellings(self):
        for phrase, customer in (("तरुण को व्हाट्सएप पर शेयर करो", "Tarun"), ("सुनीता को व्हाट्सऐप पर शेयर कर दो", "Sunita"),
                                 ("वॉट्सऐप पर शेयर कर दो", None)):
            with self.subTest(phrase=phrase):
                self.assertEqual(local_rules.interpret_locally(phrase, None, ["Tarun", "Sunita"], []), ("share", customer, None))

    def test_whatsapp_in_the_middle_of_the_order(self):
        rest = local_rules.split_share_request(
            "तरुण दुकान पे आया है और पाँच किलो चावल लेकर गया है उसको व्हाट्सएप कर दो उसने उधार पे लिया है")
        self.assertEqual(rest, "तरुण दुकान पे आया है और पाँच किलो चावल लेकर गया है उसने उधार पे लिया है")

    def test_but_spoken_in_hindi_with_fillers(self):
        self.assertEqual(local_rules.split_payment_tail(
            "अनुराग पांच किलो चावल और दो किलो गेहूं लेकर गया है बट वो अभी इस समय सौ रुपए ही दे सकता है"),
            ("अनुराग पांच किलो चावल और दो किलो गेहूं लेकर गया है", 10000))


class MessageWordTests(unittest.TestCase):
    def test_whatsapp_message_kar_do_shares(self):
        for phrase in ("सुनीता को व्हाट्सएप पर मैसेज कर दो", "सुनीता को व्हाट्सएप पर मैसेज करो", "Sunita ko WhatsApp pe message kar do"):
            with self.subTest(phrase=phrase):
                self.assertEqual(local_rules.interpret_locally(phrase, None, ["Sunita"], []), ("share", "Sunita", None))


class PaymentInsideTheSentenceTests(unittest.TestCase):
    """Sentences from a live test on 13 Dec 2026: the payment is told in the middle, with talk around it."""

    def test_payment_in_the_middle_with_commentary(self):
        cases = [
            ("अनुराग दुकान आया है और पाँच किलो चीनी और पाँच किलो चावल लेकर गया है और पूरा पैसा तो नहीं दे पाया "
             "उसने मुझे बीस रुपये दिए हैं अभी बाकी उसने उधार पर छोड़ दिया है",
             "अनुराग दुकान आया है और पाँच किलो चीनी और पाँच किलो चावल लेकर गया है"),
            ("अनुराग दुकान आया है और पाँच किलो चावल और दो किलो चीनी लेकर गया है उसके पास पैसे तो नहीं थे तो "
             "उसने भी बीस रुपये दे दिए हैं बाकी का वो बोला है बाद में देखा तो उधार पे लेकर गया है",
             "अनुराग दुकान आया है और पाँच किलो चावल और दो किलो चीनी लेकर गया है"),
        ]
        for phrase, order in cases:
            with self.subTest(phrase=phrase):
                self.assertEqual(local_rules.split_payment_tail(phrase), (order, 2000))

    def test_payment_alone_or_credit_is_not_split(self):
        for phrase in ("उसने 500 दिए", "रमेश ने 500 का उधार लिया", "रमेश 200 दे गया"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(local_rules.split_payment_tail(phrase))
