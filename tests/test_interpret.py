import json
import unittest
from unittest.mock import patch

import app


def parser_reply(intent, customer, paise):
    return {
        "choices": [{
            "finish_reason": "stop",
            "message": {"content": json.dumps({
                "intent": intent, "customer": customer, "paise": paise,
            })},
        }],
    }


class MoneyEvidenceTests(unittest.TestCase):
    def test_new_latin_customer_payment_uses_local_parser(self):
        with patch.object(app, "send_groq") as upstream:
            command = app.interpret("Anurag ne 500 rupees de diye", None)
        self.assertEqual(command, ("payment", "Anurag", 50000))
        upstream.assert_not_called()

    def test_hindi_transcript_is_payment_with_matching_amount(self):
        with patch.object(app, "send_groq", return_value=parser_reply("payment", "Anurag", 50000)):
            command = app.interpret("अनुराग ने 500 रुपये दिये।", None)
        self.assertEqual(command, ("payment", "Anurag", 50000))

    def test_hindi_payment_preserves_financial_fields_if_model_disagrees(self):
        with patch.object(app, "send_groq", return_value=parser_reply("credit", "Anurag", 500000)):
            command = app.interpret("अनुराग ने 500 रुपये दिये।", None)
        self.assertEqual(command, ("payment", "Anurag", 50000))

    def test_hindi_payment_preserves_heard_customer_if_model_omits_it(self):
        with patch.object(app, "send_groq", return_value=parser_reply("unknown", None, None)):
            command = app.interpret("अनुराग ने 500 रुपये दिये।", None)
        self.assertEqual(command, ("payment", "अनुराग", 50000))

    def test_gujarati_payment_overrides_wrong_intent_and_amount(self):
        with patch.object(app, "send_groq", return_value=parser_reply("credit", "Anurag", 500000)):
            command = app.interpret("અનુરાગ ને 500 રૂપે દે દીએ", None)
        self.assertEqual(command, ("payment", "Anurag", 50000))

    def test_visible_rupee_amount_overrides_model_amount(self):
        with patch.object(app, "send_groq", return_value=parser_reply("credit", "Anurag", 500000)):
            command = app.interpret("Anurag ko ₹500 ka udhaar diya", None)
        self.assertEqual(command, ("credit", "Anurag", 50000))

    def test_gujarati_digits_are_read_as_rupees(self):
        self.assertEqual(app.explicit_rupees("૫૦૦ રૂપે"), 50000)

    def test_conflicting_rupee_amounts_are_rejected(self):
        with patch.object(app, "send_groq", return_value=parser_reply("payment", "Anurag", 500000)):
            with self.assertRaisesRegex(app.UserError, "more than one rupee amount"):
                app.interpret("Anurag ne ₹500 aur ₹5,000 diye", None)

    def test_zero_rupees_cannot_be_replaced_by_model_amount(self):
        with patch.object(app, "send_groq", return_value=parser_reply("payment", "Anurag", 50000)):
            with self.assertRaisesRegex(app.UserError, "rupee amount"):
                app.interpret("Anurag ne ₹0 diye", None)


class CustomerVerbTests(unittest.TestCase):
    """Phrases where the customer is the subject must not reach the model."""

    CASES = [
        # Customer took goods or money: credit.
        ("ramesh 500 lekr gaya", "credit", 50000),
        ("Ramesh 500 lekar gaya", "credit", 50000),
        ("Ramesh 500rs le kar gaya", "credit", 50000),
        ("Ramesh 500 rupaye leke gaya", "credit", 50000),
        ("Ramesh 500 le gaya", "credit", 50000),
        ("Ramesh ₹500 ka saamaan le gaya", "credit", 50000),
        ("Ramesh paanch sau ka udhaar le gaya", "credit", 50000),
        ("Ramesh ne 500 ka udhaar liya", "credit", 50000),
        ("Ramesh ne 500 liye", "credit", 50000),
        ("रमेश 500 लेकर गया", "credit", 50000),
        ("रमेश 200 का सामान ले गया", "credit", 20000),
        # Customer paid: payment.
        ("Ramesh 500 de gaya", "payment", 50000),
        ("Ramesh 500 dekar gaya", "payment", 50000),
        ("Ramesh 500 de diye", "payment", 50000),
        ("Ramesh ne 500 diye", "payment", 50000),
        ("Ramesh ne 500 jama kiye", "payment", 50000),
        ("Ramesh ne 500 chuka diye", "payment", 50000),
        ("रमेश 500 दे गया", "payment", 50000),
        ("रमेश ने 500 जमा किए", "payment", 50000),
        # Shopkeeper received from the customer: payment.
        ("Ramesh se 500 liye", "payment", 50000),
        ("Ramesh se 1000 rupaye mile", "payment", 100000),
        ("रमेश से 500 मिले", "payment", 50000),
    ]

    def test_customer_verbs_resolve_locally(self):
        for transcript, intent, paise in self.CASES:
            with self.subTest(transcript=transcript), patch.object(app, "send_groq") as upstream:
                self.assertEqual(app.interpret(transcript, None, ["Ramesh"]), (intent, "Ramesh", paise))
                upstream.assert_not_called()

    def test_existing_udhaar_diya_is_still_credit(self):
        with patch.object(app, "send_groq") as upstream:
            self.assertEqual(app.interpret("Ramesh ko 500 ka udhaar diya", None, ["Ramesh"]),
                             ("credit", "Ramesh", 50000))
            upstream.assert_not_called()

    def test_amount_correction_accepts_rs_suffix(self):
        self.assertEqual(app.amount_only("500rs"), 50000)
        self.assertEqual(app.amount_only("500 rupaye"), 50000)


class ConfirmationTests(unittest.TestCase):
    DRAFT = {"id": "x", "kind": "credit", "customer": "Ramesh", "paise": 50000, "correcting": 0}

    def reply(self, transcript, model=None):
        with patch.object(app, "send_groq", return_value=model) as upstream:
            return app.interpret(transcript, self.DRAFT, ["Ramesh"]), upstream.called

    def test_yes_in_any_script_resolves_locally(self):
        for word in ["Haan.", "haan haan", "Yes!", "ok", "Theek hai", "जी हाँ", "ہاں۔", "جی ہاں",
                     "હા", "ਹਾਂ ਜੀ", "হ্যাঁ", "சரி", "అవును", "ಹೌದು", "ശരി"]:
            with self.subTest(word=word):
                self.assertEqual(self.reply(word), (("yes", None, None), False))

    def test_no_and_cancel_in_any_script_resolve_locally(self):
        for word, intent in [("Nahi.", "no"), ("نہیں", "no"), ("ના", "no"), ("இல்லை", "no"),
                             ("rehne do", "cancel"), ("رہنے دو", "cancel"), ("રદ કરો", "cancel")]:
            with self.subTest(word=word):
                self.assertEqual(self.reply(word), ((intent, None, None), False))

    def test_model_can_confirm_an_unlisted_short_reply(self):
        self.assertEqual(self.reply("haan bhai sahi", parser_reply("yes", None, None)), (("yes", None, None), True))

    def test_model_cannot_confirm_a_reply_with_figures(self):
        with self.assertRaises(app.UserError):
            self.reply("haan 500 sahi", parser_reply("yes", None, None))


if __name__ == "__main__":
    unittest.main()
