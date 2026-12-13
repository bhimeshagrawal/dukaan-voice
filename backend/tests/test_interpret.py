import io
import json
import unittest
from fractions import Fraction
from unittest.mock import Mock, patch

from backend import commands
from backend.errors import UserError


class InterpretationTests(unittest.TestCase):
    def setUp(self):
        local = patch.object(commands.local_rules, "interpret_locally", return_value=None)
        local.start()
        self.addCleanup(local.stop)
        self.model = Mock()
        self.interpreter = commands.CommandInterpreter(self.model)
        self.draft = {"correcting": 0}

    def parse(self, transcript, intent, customer=None, rupees=None, draft=None, names=(), customer_text=None):
        self.model.extract.return_value = json.dumps({
            "intent": intent, "customer_text": customer_text or customer, "customer": customer, "rupees": rupees,
        })
        return self.interpreter.interpret(transcript, draft, names)

    def test_only_transcript_passes_to_model_as_data(self):
        transcript = "रमेश 500 का सामान ले गया।"
        self.assertEqual(
            self.parse(transcript, "credit", "ramesh", "500", names=["Ramesh"], customer_text="रमेश"),
            ("credit", "Ramesh", 50000),
        )
        self.model.extract.assert_called_once()
        messages, schema = self.model.extract.call_args.args
        self.assertEqual(json.loads(messages[1]["content"]), {
            "transcript": transcript, "known_items": [],
        })
        self.assertIn("credit", schema["properties"]["intent"]["enum"])
        self.assertNotIn("yes", schema["properties"]["intent"]["enum"])

    def test_draft_item_names_and_rate_target_stay_in_the_input_json(self):
        draft = {"correcting": 0, "pricing": 1, "items": [
            commands.bills.new_line("Ragi biscuits", 1, "pc"),
            commands.bills.new_line("Neem soap", 2, "pc"),
        ]}
        self.assertEqual(self.parse("It costs fifty rupees per piece", "set_price", rupees="50", draft=draft),
                         ("set_price", None, {"paise": 5000, "unit": None, "index": 1}))
        messages, _ = self.model.extract.call_args.args
        self.assertNotIn("Neem soap", messages[0]["content"])
        self.assertEqual(json.loads(messages[1]["content"])["bill_draft"], {
            "items": ["Ragi biscuits", "Neem soap"], "waiting_for_rate": "Neem soap",
        })

    def test_model_cannot_supply_a_confirmation_the_user_did_not_say(self):
        self.model.extract.return_value = json.dumps({
            "intent": "yes", "customer_text": None, "customer": None, "rupees": None,
        })
        self.assertEqual(
            self.interpreter.interpret("Ramesh 250?", self.draft),
            ("unknown", None, None),
        )

    def test_amount_is_converted_exactly(self):
        for transcript, name in (
            ("आज सीमा ने 875 रुपये 50 पैसे जमा किए।", "सीमा"),
            ("Seema deposited eight hundred and seventy-five rupees and fifty paise against the account.", "Seema"),
        ):
            with self.subTest(transcript=transcript):
                self.assertEqual(self.parse(transcript, "payment", "Seema", "875.50", customer_text=name),
                                 ("payment", "Seema", 87550))
                with self.assertRaisesRegex(UserError, "match to what you said"):
                    self.parse(transcript, "payment", "Seema", "875", customer_text=name)

    def test_amount_must_be_positive_bounded_decimal_rupees(self):
        for amount in (None, 500, True, "0", "-10", "1e3", "1.001", "100000000.01"):
            with self.subTest(amount=amount), self.assertRaisesRegex(UserError, "rupee amount"):
                self.parse("Ramesh paid me", "payment", "Ramesh", amount)

    def test_name_required_for_balance(self):
        with self.assertRaisesRegex(UserError, "customer name"):
            self.parse("Kitna baaki hai?", "balance")

    def test_settle_uses_ledger_amount(self):
        self.assertEqual(
            self.parse("Anurag ne pura hisaab clear kar diya", "settle", "Anurag"),
            ("settle", "Anurag", None),
        )
        with self.assertRaises(UserError):
            self.parse("Anurag ne pura ₹2000 clear kar diya", "settle", "Anurag", "2000")

    def test_standalone_replies_skip_the_model(self):
        replies = [
            ("जी हाँ।", "yes"), ("  THEEK   HAI! ", "yes"), ("હા", "yes"),
            ("नहीं।", "no"), ("Cancel.", "cancel"), ("रद्द करो।", "cancel"),
        ]
        for transcript, intent in replies:
            with self.subTest(transcript=transcript):
                self.assertEqual(self.interpreter.interpret(transcript, self.draft), (intent, None, None))
        self.model.extract.assert_not_called()

    def test_reply_with_details_goes_to_model(self):
        self.assertEqual(
            self.parse("नहीं, ढाई सौ रुपये", "amount", rupees="250", draft=self.draft), ("amount", None, 25000),
        )
        self.model.extract.assert_called_once()

    def test_disallows_confirmation_after_rejection(self):
        with self.assertRaisesRegex(UserError, "corrected amount"):
            self.parse("yes", "yes", draft={"correcting": 1})
        self.assertEqual(
            self.interpreter.interpret("cancel", {"correcting": 1}), ("cancel", None, None),
        )
        self.model.extract.assert_not_called()

    def test_extracts_full_transaction_while_waiting_for_confirmation(self):
        self.assertEqual(
            self.parse("अनुराग को पाँच हजार रुपये दिए", "credit", "Anurag", "5000", draft=self.draft, customer_text="अनुराग"),
            ("credit", "Anurag", 500000),
        )

    def test_does_not_treat_transaction_fields_as_confirmation(self):
        self.assertEqual(
            self.parse("अनुराग को पाँच हजार रुपये दिए", "yes", "Anurag", "5000", draft=self.draft),
            ("unknown", None, None),
        )

    def test_spoken_latin_name_wins_over_a_model_substitution(self):
        self.assertEqual(
            self.parse("Tarun gave me 5000", "payment", "Anurag", "5000", names=["Anurag"], customer_text="Tarun"),
            ("payment", "Tarun", 500000),
        )

    def test_regional_number_grounding_accepts_spoken_not_invented_rates(self):
        self.assertTrue(commands.numbers_match([Fraction(20)], "அரிசி இருபது ரூபாய்", "ta"))
        self.assertFalse(commands.numbers_match([Fraction(30)], "அரிசி இருபது ரூபாய்", "ta"))
        self.assertTrue(commands.numbers_match([Fraction(250)], "ਚੌਲ ੨੫੦ ਰੁਪਏ", "pa"))

    def test_regional_payment_rejects_a_model_amount_that_was_not_spoken(self):
        cases = (("bn", "রমেশ কুড়ি তা কা দিজেছেন", "রমেশ", "100"),
                 ("te", "రమేష్ ఇరబై రూపాయలు ఇచ్చాడు", "రమేష్", "180"))
        for language, transcript, name, wrong in cases:
            with self.subTest(language=language):
                payment = {"intent": "payment", "customer_text": name, "customer": "Ramesh", "rupees": wrong}
                self.model.extract.return_value = json.dumps(payment)
                with self.assertRaisesRegex(UserError, "match to what you said"):
                    self.interpreter.interpret(transcript, None, language=language)
                self.model.extract.return_value = json.dumps({**payment, "rupees": "20"})
                self.assertEqual(self.interpreter.interpret(transcript, None, language=language),
                                 ("payment", "Ramesh", 2000))

    def test_primary_language_credit_rejects_a_model_amount_that_was_not_spoken(self):
        cases = (
            ("en", "Ramesh", "Please record that Ramesh now owes 250 rupees for the loan."),
            ("hi", "रमेश", "बही में लिख दीजिए कि रमेश पर इस उधार के लिए ढाई सौ रुपये बकाया हैं।"),
            ("hi", "रमेश", "Please note कर लो कि रमेश के account में इस loan के लिए 250 rupees outstanding हैं।"),
        )
        for language, name, transcript in cases:
            with self.subTest(transcript=transcript):
                credit = {"intent": "credit", "customer_text": name, "customer": "Ramesh", "rupees": "750"}
                self.model.extract.return_value = json.dumps(credit)
                with self.assertRaisesRegex(UserError, "match to what you said"):
                    self.interpreter.interpret(transcript, None, language=language)
                self.model.extract.return_value = json.dumps({**credit, "rupees": "250"})
                self.assertEqual(self.interpreter.interpret(transcript, None, language=language),
                                 ("credit", "Ramesh", 25000))

    def test_customer_and_amount_without_direction_are_not_an_entry(self):
        for phrase, name in (("Sam three hundred rupees", "Sam"), ("रमेश ने तीन सौ रुपये", "रमेश")):
            with self.subTest(phrase=phrase), self.assertRaisesRegex(UserError, "took it on credit or paid"):
                self.parse(phrase, "credit", "Sam", "300", customer_text=name)

    def test_complete_kullu_spelling_wins_over_truncated_model_output(self):
        names = ["Kullu", "Kul"]
        for spoken in ("कुल्लू", "कुल्लु", "कुलू", "कुलु"):
            with self.subTest(spoken=spoken):
                transcript = f"{spoken} ने 500 दिए"
                self.assertEqual(
                    self.parse(transcript, "payment", "Kul", "500", names=names, customer_text=spoken),
                    ("payment", "Kullu", 50000),
                )
                self.assertEqual(commands.local_rules.resolve_customer(spoken, names), "Kullu")
        self.assertEqual(commands.local_rules.resolve_customer("कुल", names), "Kul")
        self.assertEqual(
            self.parse("Kul paid 500", "payment", "Kullu", "500", names=names, customer_text="Kul"),
            ("payment", "Kul", 50000),
        )

    def test_rejects_absent_or_partial_customer_name(self):
        for name in ("Anurag", "Arun"):
            with self.subTest(name=name), self.assertRaisesRegex(UserError, "verify the customer name"):
                self.parse("Tarun gave me 5000", "payment", name, "5000", names=["Anurag"])

    def test_complete_payment_stays_a_transaction_during_correction(self):
        self.assertEqual(
            self.parse("Tarun gave me 5000", "payment", "Tarun", "5000", draft={"correcting": 1}),
            ("payment", "Tarun", 500000),
        )

    def test_rejects_invalid_model_responses(self):
        for output in ("invalid JSON", "null", "[]", '{"intent":"unknown"}'):
            with self.subTest(output=output), self.assertRaises(UserError):
                self.model.extract.return_value = output
                self.interpreter.interpret("test", None)


class OllamaCommandTests(unittest.TestCase):
    # These tests cover the command model, so the instant local rules are off.
    def setUp(self):
        local = patch.object(commands.local_rules, "interpret_locally", return_value=None)
        local.start()
        self.addCleanup(local.stop)

    def test_model_receives_schema(self):
        content = '{"intent":"payment","customer_text":"सीमा","customer":"Seema","rupees":"875"}'
        for model, endpoint, output in (
            (commands.PARAM_MODEL, "generate", {"response": content}),
            ("custom-model", "chat", {"message": {"content": content}}),
        ):
            with self.subTest(model=model), patch.dict(commands.os.environ, {"OLLAMA_MODEL": model}):
                reply = {"done": True, "done_reason": "stop", **output}
                interpreter = commands.CommandInterpreter(commands.OllamaCommandModel())
                with patch.object(commands.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(reply).encode())) as urlopen:
                    result = interpreter.interpret("आज सीमा ने आठ सौ पचहत्तर रुपये जमा किए।", None)
                self.assertEqual(result, ("payment", "Seema", 87500))
                request = urlopen.call_args.args[0]
                self.assertTrue(request.full_url.endswith(f"/api/{endpoint}"))
                payload = json.loads(request.data)
                self.assertEqual(payload["format"]["required"], [
                    "intent", "customer_text", "customer", "rupees", "items", "item_text", "item", "quantity", "unit",
                ])
                if endpoint == "generate":
                    self.assertTrue(payload["raw"])
                    self.assertIn('"transcript": "आज सीमा ने आठ सौ पचहत्तर रुपये जमा किए।"', payload["prompt"])
