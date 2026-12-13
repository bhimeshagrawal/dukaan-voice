"""Voice-first WhatsApp bills: "Riya ko bill bhejo", the number said aloud, read back once, then saved."""
import unittest

from backend import app, bills, commands, local_rules
from backend.errors import UserError
from backend.tests import ledger_schema

SCOPE = "account:" + "a" * 32


class VoiceShareTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(ledger_schema())
        app.initialize()
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'aloo', 'Aloo', 'kg', 500, '2026-01-01')", (SCOPE,))
        self.interpreter = commands.CommandInterpreter(model=None)  # every phrase here must resolve locally

    def say(self, transcript):
        with app.database() as conn:
            draft = app.get_draft(conn, SCOPE)
            intent, customer, value = self.interpreter.interpret(transcript, draft, ["Riya", "Ramesh"], ["Aloo"])
            result = app.apply_command(conn, SCOPE, draft, intent, customer, value)
            return result, app.snapshot(conn, SCOPE)

    def saved_number(self, key):
        with app.database() as conn:
            return app.saved_phone(conn, SCOPE, key)

    def test_first_share_asks_for_the_number_reads_it_back_and_opens_whatsapp(self):
        _, ledger = self.say("Riya ko 5 kilo aloo diya")
        bill = ledger["entries"][0]["id"]
        result, ledger = self.say("Riya ko bill bhejo")
        self.assertEqual((result["kind"], ledger["draft"]["kind"], ledger["draft"]["phone"]), ("phone_needed", "phone", None))
        result, ledger = self.say("नौ आठ सात छह पाँच चार तीन दो एक शून्य")
        self.assertEqual((result["kind"], ledger["draft"]["phone"]), ("phone_readback", "919876543210"))
        result, ledger = self.say("haan")
        self.assertEqual(result, {"kind": "share", "entry_id": bill, "phone": "919876543210", "remember": True})
        self.assertIsNone(ledger["draft"])
        self.assertEqual(self.saved_number("riya"), "919876543210")

    def test_saved_number_opens_whatsapp_straight_away(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.say("Riya ko bill bhejo"); self.say("98765 43210"); self.say("haan")
        result, ledger = self.say("रियाको बिल भेज दो")  # name and को joined, as speech-to-text writes it
        self.assertEqual((result["kind"], result["phone"], ledger["draft"]), ("share", "919876543210", None))

    def test_longer_yes_confirms_the_number(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.say("Riya ko bill bhejo"); self.say("98765 43210")
        result, _ = self.say("हाँ ये सही है")
        self.assertEqual((result["kind"], result["phone"]), ("share", "919876543210"))

    def test_longer_yes_and_no_on_any_read_back(self):
        for phrase in ("हाँ ये सही है", "haan bilkul theek hai", "ji haan sahi hai", "हां सही है भाई", "yes correct"):
            with self.subTest(phrase=phrase):
                self.assertEqual(local_rules.interpret_locally(phrase, {"kind": "phone", "correcting": 0})[0], "yes")
        self.assertEqual(local_rules.interpret_locally("नहीं ये गलत है", {"kind": "phone", "correcting": 0})[0], "no")
        # A yes that carries a new value is not a plain yes.
        self.assertNotEqual((local_rules.interpret_locally("haan 98765 43210", {"kind": "phone", "correcting": 0})
                             or ("",))[0], "yes")

    def test_misheard_number_can_be_said_again_before_saving(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.say("Riya ko bill bhejo"); self.say("98765 43211")
        result, ledger = self.say("nahi")
        self.assertEqual((result["kind"], ledger["draft"]["phone"]), ("phone_needed", None))
        self.say("98765 43210"); self.say("haan")
        self.assertEqual(self.saved_number("riya"), "919876543210")

    def test_not_a_number_and_cancel(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.say("Riya ko bill bhejo")
        with self.assertRaisesRegex(UserError, "couldn't catch the number"):
            self.say("pata nahi")
        with self.assertRaisesRegex(UserError, "mobile number"):
            self.say("1 2 3 4 5 6 7")
        self.assertEqual(self.say("cancel")[0]["kind"], "cancelled")
        self.assertIsNone(self.saved_number("riya"))

    def test_change_a_saved_number_by_voice(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.say("Riya ko bill bhejo"); self.say("98765 43210"); self.say("haan")
        result, _ = self.say("Riya ka naya number 91234 56789 hai")
        self.assertEqual(result["kind"], "phone_readback")
        self.assertEqual(self.say("haan")[0], {"kind": "phone_saved", "customer": "Riya", "phone": "919123456789"})
        self.assertEqual(self.say("Riya ko bill bhejo")[0]["phone"], "919123456789")

    def test_bill_bhejo_without_a_name_sends_the_latest_bill(self):
        self.say("Ramesh ko 2 kilo aloo diya")
        self.say("Riya ko 5 kilo aloo diya")
        self.assertEqual(self.say("bill whatsapp kar do")[1]["draft"]["customer"], "Riya")

    def test_walk_in_cash_sale_number_is_used_once_but_not_saved(self):
        self.say("2 kilo aloo, cash mein")
        self.say("bill bhejo"); self.say("98765 43210")
        result, _ = self.say("haan")
        self.assertEqual((result["kind"], result["remember"]), ("share", False))
        self.assertIsNone(self.saved_number(app.customer_key(bills.WALK_IN)))

    def test_no_bill_to_send(self):
        with self.assertRaisesRegex(UserError, "no bill for Riya"):
            self.say("Riya ko bill bhejo")

    def test_removed_bills_are_not_sent(self):
        self.say("Riya ko 5 kilo aloo diya")
        self.say("pichli entry hatao")
        with self.assertRaisesRegex(UserError, "no bill for Riya"):
            self.say("Riya ko bill bhejo")

    def test_order_and_send_in_one_sentence_asks_for_the_number_after_saving(self):
        result, ledger = self.say("रिया को पांच किलो आलू दिया और बिल व्हाट्सएप पर भेज दो")
        self.assertEqual((result["kind"], result["saved"]["kind"]), ("phone_needed", "saved"))
        self.assertEqual((ledger["entries"][0]["paise"], ledger["draft"]["kind"]), (2500, "phone"))
        self.say("तिरसठ तिरानवे सत्तानवे छब्बीस सतहत्तर")
        result, _ = self.say("haan")
        self.assertEqual((result["kind"], result["phone"], result["entry_id"]),
                         ("share", "916393972677", ledger["entries"][0]["id"]))

    def test_order_and_send_opens_whatsapp_when_the_number_is_known(self):
        self.say("Riya ko 5 kilo aloo diya"); self.say("Riya ko bill bhejo"); self.say("98765 43210"); self.say("haan")
        result, ledger = self.say("Riya ko 2 kilo aloo diya aur WhatsApp kar do")
        self.assertEqual((result["kind"], result["entry_id"], ledger["draft"]),
                         ("share", ledger["entries"][0]["id"], None))
        self.assertEqual(ledger["entries"][0]["paise"], 1000)

    def test_order_with_an_unknown_rate_asks_the_rate_then_shares(self):
        result, ledger = self.say("Riya 1 sabun le gayi aur bill bhej do")
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))
        result, ledger = self.say("40")
        self.assertEqual((result["kind"], result["saved"]["kind"], ledger["entries"][0]["paise"]),
                         ("phone_needed", "saved", 4000))

    def test_misheard_whatsapp_after_the_word_bill_still_shares(self):
        for heard in ("अनुराग को पांच किलो आलू दिया और बिल भात सैद पर भेज दो", "रिया को बिल भात सहित पर भेज दो"):
            with self.subTest(heard=heard):
                self.assertIsNotNone(local_rules.split_share_request(heard) or
                                     local_rules.interpret_locally(heard, None, ["Riya"], [])[0] == "share")
        self.assertIsNone(local_rules.split_share_request("Riya ko 5 kilo aloo diya aur ghar par bhej do"))

    def test_payment_with_send_is_saved_but_not_shared(self):
        result, _ = self.say("Ramesh 500 de gaya aur bill bhej do")
        self.assertEqual(result["kind"], "saved")

    def test_spoken_numbers(self):
        for text, digits in [("98765 43210", "9876543210"), ("अट्ठानवे सत्तासी पैंसठ तैंतालीस इक्कीस", "9887654321"),
                             ("nine eight double seven six five four three two one", "9877654321"),
                             ("plus nine one nine eight seven six five four three two one zero", "+919876543210"),
                             ("तिरसठ तिरानवे सत्तानवे छब्बीस सतहत्तर", "6393972677"),
                             ("तिरेसठ तिरानबे सत्तानबे छबीस सत्हत्तर", "6393972677"),
                             ("चौसठ अठानवे पैसठ छियालीस इक्कीस", "6498654621"),
                             ("तिरसठ तिरानवे सतानवे छब्बीस सत्तेहत्तर", "6393972677"),
                             ("तिरसठ तिरानबे सत्तानवे छब्बीस सतत्तर", "6393972677"),  # 77 without the ह
                             ("haan", None)]:
            with self.subTest(text=text):
                self.assertEqual(bills.spoken_phone(text), digits)


if __name__ == "__main__":
    unittest.main()
