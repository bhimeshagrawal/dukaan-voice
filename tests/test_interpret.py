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


if __name__ == "__main__":
    unittest.main()
