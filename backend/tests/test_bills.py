"""Acceptance tests for spec 01 (multi-item bills) on the Ollama interpreter. Names carry requirement IDs."""
import json
import unittest
from fractions import Fraction
from unittest.mock import Mock, patch

from backend import app, bills, commands, local_rules
from backend.errors import UserError
from backend.tests import ledger_schema

SCOPE = "live:" + "b" * 32
REAL_LOCAL_RULES = local_rules.interpret_locally  # Most tests switch the rules off; this keeps the real one.
PRICES = (("Chawal", "kg", 6000), ("Arhar dal", "kg", 14000), ("Doodh", "pc", 3000),
          ("Parle-G", "pc", 1000), ("Jeera", "kg", 40000), ("Kele", "pc", 500))


def item(name_text, quantity=None, unit=None, rate=None, amount=None, name=None):
    return {"name_text": name_text, "name": name, "quantity": quantity, "unit": unit,
            "rate_rupees": rate, "amount_rupees": amount}


def reply(intent, customer_text=None, customer=None, rupees=None, items=None, item_text=None, item_name=None,
          quantity=None, unit=None):
    return json.dumps({"intent": intent, "customer_text": customer_text, "customer": customer or customer_text,
                       "rupees": rupees, "items": items, "item_text": item_text, "item": item_name,
                       "quantity": quantity, "unit": unit})


DEMO = "Ramesh 2 kilo chawal, 1 kilo arhar dal, 2 packet doodh aur 1 Parle-G le gaya"
DEMO_REPLY = reply("bill", "Ramesh", items=[
    item("chawal", "2", "kg"), item("arhar dal", "1", "kg"), item("doodh", "2", "pc"), item("Parle-G", "1", "pc")])


class LedgerCase(unittest.TestCase):
    def setUp(self):
        self.enterContext(ledger_schema())
        app.initialize()
        with app.database() as conn:
            conn.executemany("INSERT INTO prices VALUES (?, ?, ?, ?, ?, '2026-01-01')",
                             [(SCOPE, bills.item_key(n), n, u, p) for n, u, p in PRICES])
        self.model = Mock()
        self.interpreter = commands.CommandInterpreter(self.model)
        # These tests cover the model path; LocalRulesTests covers the instant rules.
        local = patch.object(commands.local_rules, "interpret_locally", return_value=None)
        local.start()
        self.addCleanup(local.stop)

    def say(self, transcript, model_reply=None, scope=SCOPE):
        """Run one command: the model (mocked) extracts, the ledger applies."""
        with app.database() as conn:
            draft = app.get_draft(conn, scope)
            names = [r["customer"] for r in conn.execute("SELECT DISTINCT customer FROM entries WHERE scope=?", (scope,))]
            items = [r["name"] for r in conn.execute("SELECT name FROM prices WHERE scope=?", (scope,))]
        self.model.extract.reset_mock()
        self.model.extract.return_value = model_reply
        intent, customer, value = self.interpreter.interpret(transcript, draft, names, items)
        if model_reply is None:
            self.model.extract.assert_not_called()  # Plain yes/no/cancel never reach the model.
        with app.database() as conn:
            result = app.run_command(conn, scope, app.get_draft(conn, scope), intent, customer, value)
            return result, app.snapshot(conn, scope)

    def ledger(self):
        with app.database() as conn:
            return app.snapshot(conn, SCOPE)


class OrderTests(LedgerCase):
    def test_bill_1_2_7_9_order_priced_from_rate_chart(self):
        result, ledger = self.say(DEMO, DEMO_REPLY)
        draft = ledger["draft"]
        self.assertEqual((result["kind"], draft["kind"], draft["customer"], draft["paise"]), ("readback", "credit", "Ramesh", 33000))
        self.assertEqual([(i["name"], i["quantity"], i["unit"], i["paise"]) for i in draft["items"]], [
            ("Chawal", 2, "kg", 12000), ("Arhar dal", 1, "kg", 14000), ("Doodh", 2, "pc", 6000), ("Parle-G", 1, "pc", 1000)])

    def test_bill_6_model_never_sends_totals_server_computes(self):
        _, ledger = self.say("Ramesh 250 gram jeera le gaya", reply("bill", "Ramesh", items=[item("jeera", "250", "g")]))
        self.assertEqual(ledger["draft"]["paise"], 10000)

    def test_bill_3_8_dozen_priced_per_piece(self):
        _, ledger = self.say("Ramesh 1 darjan kele le gaya", reply("bill", "Ramesh", items=[item("kele", "1", "dozen")]))
        self.assertEqual(ledger["draft"]["paise"], 6000)

    def test_bill_2_amount_only_line_and_spoken_rate(self):
        transcript = "Ramesh 1 kilo dal 150 wali aur 50 ka dhaniya le gaya"
        _, ledger = self.say(transcript, reply("bill", "Ramesh", items=[
            item("dal", "1", "kg", rate="150"), item("dhaniya", amount="50")]))
        self.assertEqual([(i["name"], i["paise"]) for i in ledger["draft"]["items"]], [("Dal", 15000), ("Dhaniya", 5000)])

    def test_bill_6_unspoken_quantity_is_refused(self):
        with self.assertRaisesRegex(UserError, "can't match"):
            self.say("Ramesh do kilo chawal le gaya", reply("bill", "Ramesh", items=[item("chawal", "3", "kg")]))

    def test_bill_6_hindi_compound_rate_counts_as_spoken(self):
        transcript = "रमेश एक किलो दाल एक सौ चालीस रुपये वाली ले गया"
        _, ledger = self.say(transcript, reply("bill", "रमेश", "Ramesh", items=[item("दाल", "1", "kg", rate="140")]))
        self.assertEqual(ledger["draft"]["paise"], 14000)

    def test_bill_20_item_name_must_be_in_transcript(self):
        with self.assertRaisesRegex(UserError, "verify an item"):
            self.say("Ramesh 2 kilo chawal le gaya", reply("bill", "Ramesh", items=[item("basmati", "2", "kg")]))

    def test_bill_20_hindi_items_map_to_rate_chart_names(self):
        transcript = "रमेश दो किलो चावल और एक पैकेट दूध ले गया"
        _, ledger = self.say(transcript, reply("bill", "रमेश", "Ramesh", items=[
            item("चावल", "2", "kg"), item("दूध", "1", "pc")]))
        self.assertEqual([(i["name"], i["paise"]) for i in ledger["draft"]["items"]], [("Chawal", 12000), ("Doodh", 3000)])

    def test_english_order_uses_saved_hindi_rates_without_model_aliases(self):
        _, ledger = self.say("Sunita bought two kilos of rice and one packet of milk on credit",
                             reply("bill", "Sunita", items=[item("of rice", "2", "kg"), item("one packet of milk", "1", "pc")]))
        self.assertEqual([(i["name"], i["paise"]) for i in ledger["draft"]["items"]],
                         [("Chawal", 12000), ("Doodh", 3000)])

    def test_localized_item_labels_find_the_same_saved_rate(self):
        examples = (
            ("சுனிதா 2 கிலோ அரிசி கடனாக வாங்கினார்", "சுனிதா", "அரிசி", "Arisi"),
            ("সুনীতা 2 কেজি চাল বাকিতে কিনেছেন", "সুনীতা", "চাল", "Chal"),
            ("సునీత 2 కిలోల బియ్యం అరువుగా తీసుకుంది", "సునీత", "బియ్యం", "Biyyam"),
        )
        for transcript, customer, name, model_name in examples:
            with self.subTest(name=name):
                _, ledger = self.say(transcript, reply("bill", customer, "Sunita",
                                                       items=[item(name, "2", "kg", name=model_name)]))
                line = ledger["draft"]["items"][0]
                self.assertEqual((line["name"], line["paise"]), ("Chawal", 12000))
                self.say("cancel")

    def test_model_cannot_choose_between_two_rates_for_a_shared_regional_label(self):
        with app.database() as conn:
            conn.executemany("INSERT INTO prices VALUES (?, ?, ?, 'kg', ?, '2026-01-01')",
                             [(SCOPE, "cheeni", "Cheeni", 4500), (SCOPE, "shakkar", "Shakkar", 5500)])
        with self.assertRaisesRegex(UserError, "matches more than one item"):
            self.say("சுனிதா 1 கிலோ சர்க்கரை வாங்கினார்", reply("bill", "சுனிதா", "Sunita",
                                                            items=[item("சர்க்கரை", "1", "kg", name="Cheeni")]))
        self.assertIsNone(self.ledger()["draft"])

    def test_marathi_basmati_label_keeps_its_own_rate(self):
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'basmati chawal', 'Basmati Rice', 'kg', 12500, '2026-01-01')", (SCOPE,))
        transcript = "रमेश २ किलो बासमती तांदूळ"
        model_reply = reply("bill", "रमेश", "Ramesh", items=[item("बासमती तांदूळ", "2", "kg", name="Chawal")])
        _, ledger = self.say(transcript, model_reply)
        self.assertEqual((ledger["draft"]["items"][0]["name"], ledger["draft"]["paise"]), ("Basmati Rice", 25000))

    def test_tamil_joined_basmati_label_keeps_its_own_rate(self):
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'basmati chawal', 'Basmati Rice', 'kg', 12500, '2026-01-01')", (SCOPE,))
        transcript = "ரமேஷ் 2 கிலோ பாஸ்மதி அரிசிக் கடனாக வாங்கினார்"
        for spelling in ("பாஸ்மதி அரிசி", "பாஸ்மதி அரிசிக்"):
            with self.subTest(spelling=spelling):
                model_reply = reply("bill", "ரமேஷ்", "Ramesh", items=[item(spelling, "2", "kg", name="Chawal")])
                _, ledger = self.say(transcript, model_reply)
                self.assertEqual((ledger["draft"]["items"][0]["name"], ledger["draft"]["paise"]), ("Basmati Rice", 25000))
                self.say("cancel")

    def test_model_singular_matches_only_the_spoken_battery_variant(self):
        with app.database() as conn:
            conn.executemany("INSERT INTO prices VALUES (?, ?, ?, 'pc', ?, '2026-01-01')",
                             [(SCOPE, "aa batteries", "AA Batteries", 3000), (SCOPE, "aaa batteries", "AAA Batteries", 4000)])
        _, ledger = self.say("Ramesh bought one AA battery and two AAA batteries on credit",
                             reply("bill", "Ramesh", items=[item("AA battery", "one", "pc"), item("AAA battery", "two", "pc")]))
        self.assertEqual([(i["name"], i["paise"]) for i in ledger["draft"]["items"]],
                         [("AA Batteries", 3000), ("AAA Batteries", 8000)])

    def test_alias_evidence_does_not_match_a_generic_item_inside_a_variety(self):
        with self.assertRaisesRegex(UserError, "verify an item"):
            self.say("Ramesh bought 2 kilos of Basmati rice on credit",
                     reply("bill", "Ramesh", items=[item("Chawal", "2", "kg")]))

    def test_exact_english_rate_wins_without_merging_existing_items(self):
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'rice', 'Rice', 'kg', 9000, '2026-01-01')", (SCOPE,))
        _, ledger = self.say("Sunita bought 2 kilos of rice on credit",
                             reply("bill", "Sunita", items=[item("rice", "2", "kg", name="Chawal")]))
        self.assertEqual((ledger["draft"]["items"][0]["name"], ledger["draft"]["paise"]), ("Rice", 18000))

    def test_qualified_english_item_is_not_renamed_by_the_model(self):
        result, ledger = self.say("Sunita bought 2 kilos of basmati rice on credit",
                                   reply("bill", "Sunita", items=[item("basmati rice", "2", "kg", name="Chawal")]))
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Basmati rice"))

    def test_setting_english_rate_updates_existing_alias_and_keeps_its_unit(self):
        self.say("The rate of rice is 65 rupees", reply("set_rate", item_text="rice", rupees="65"))
        _, ledger = self.say("yes")
        self.assertIn({"name": "Chawal", "unit": "kg", "paise": 6500}, ledger["prices"])
        self.assertNotIn("Rice", [price["name"] for price in ledger["prices"]])

    def test_ambiguous_alias_requires_an_exact_name(self):
        with app.database() as conn:
            conn.execute("INSERT INTO prices VALUES (?, 'dhaniya', 'Dhaniya', 'kg', 3000, '2026-01-01')", (SCOPE,))
            conn.execute("INSERT INTO prices VALUES (?, 'coriander', 'Coriander', 'kg', 4500, '2026-01-01')", (SCOPE,))
        with self.assertRaisesRegex(UserError, "matches more than one item"):
            self.say("Sunita bought 1 kilo of dhania on credit", reply("bill", "Sunita", items=[item("dhania", "1", "kg")]))
        self.assertIsNone(self.ledger()["draft"])

    def test_bill_20_model_cannot_rename_latin_item_to_unknown_name(self):
        _, ledger = self.say("Ramesh 1 kilo besan le gaya", reply("bill", "Ramesh", items=[
            item("besan", "1", "kg", name="Gram flour")]))
        self.assertEqual(ledger["draft"]["items"][0]["name"], "Besan")

    def test_bill_1_credit_with_items_becomes_bill(self):
        _, ledger = self.say("Ramesh 2 kilo chawal le gaya", reply("credit", "Ramesh", items=[item("chawal", "2", "kg")]))
        self.assertEqual(ledger["draft"]["paise"], 12000)

    def test_bill_uses_lines_when_model_copies_quantity_to_rupees(self):
        transcript = "சுனிதா 2 கிலோ அரிசி கடனாக வாங்கினார்"
        _, ledger = self.say(transcript, reply("credit", "சுனிதா", "Sunitha", rupees="2",
                                              items=[item("அரிசி", "2", "kg", amount="2", name="Chawal")],
                                              item_text="அரிசி", item_name="Chawal", quantity="2", unit="kg"))
        self.assertEqual(ledger["draft"]["paise"], 12000)
        self.assertEqual(ledger["draft"]["items"][0]["name"], "Chawal")

    def test_missing_bill_lines_do_not_turn_quantity_into_credit(self):
        with self.assertRaisesRegex(UserError, "item quantity"):
            self.say("சுனிதா 2 கிலோ அரிசி கடனாக வாங்கினார்",
                     reply("credit", "சுனிதா", "Sunitha", rupees="2", quantity="2", unit="kg"))
        self.assertIsNone(self.ledger()["draft"])

    def test_bill_5_line_limit(self):
        many = [item(f"item{i}", "1", "pc") for i in range(21)]
        with self.assertRaisesRegex(UserError, "between 1 and 20"):
            self.say(" ".join(f"item{i}" for i in range(21)), reply("bill", "item0", items=many))

    def test_bill_6_unknown_strings_count_as_null_and_quantity_is_stripped_from_names(self):
        raw = json.loads(reply("credit", "Ramesh", rupees="unknown", items=[
            item("2 kilo chawal", "2", "kg", rate="unknown", amount="unknown", name="Chawal"),
            item("1 packet doodh", "1", "pc", rate="unknown", amount="unknown", name="Doodh")]))
        raw.update(item_text="2 kilo chawal aur 1 packet doodh", item="Chawal aur Doodh", quantity="2", unit="kg")
        _, ledger = self.say("Ramesh 2 kilo chawal aur 1 packet doodh le gaya", json.dumps(raw))
        self.assertEqual([(i["name"], i["paise"]) for i in ledger["draft"]["items"]], [("Chawal", 12000), ("Doodh", 3000)])

    def test_bill_6_model_quantities_written_as_words_are_read_and_still_checked(self):
        transcript = "Ramesh do kilo chawal aur paanch kilo aloo le gaya"
        _, ledger = self.say(transcript, reply("bill", "Ramesh", items=[
            item("chawal", "do", "kg"), item("aloo", "paanch kilo", "kg")]))
        self.assertEqual([i["quantity"] for i in ledger["draft"]["items"]], [2, 5])
        self.say("cancel")
        with self.assertRaisesRegex(UserError, "can't match"):
            self.say("Ramesh do kilo chawal le gaya", reply("bill", "Ramesh", items=[item("chawal", "sixty", "kg")]))

    def test_bill_7_rounds_half_up_per_line(self):
        self.assertEqual(bills.line_total(bills.new_line("Jeera", Fraction(1, 3), "kg", 10000)), 3333)
        self.assertEqual(bills.line_total(bills.new_line("Jeera", Fraction(5, 1000), "kg", 10000)), 50)


class PricingTests(LedgerCase):
    def test_bill_10_11_unknown_item_asks_rate_then_remembers_it(self):
        result, ledger = self.say("Ramesh 1 sabun le gaya", reply("bill", "Ramesh", items=[item("sabun", "1", "pc")]))
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))
        result, ledger = self.say("चालीस रुपये", reply("set_price", rupees="40"))
        self.assertEqual((result["kind"], ledger["draft"]["paise"]), ("readback", 4000))
        self.say("haan")
        self.assertIn({"name": "Sabun", "unit": "pc", "paise": 4000}, self.ledger()["prices"])
        _, ledger = self.say("Sunita 2 sabun le gayi", reply("bill", "Sunita", items=[item("sabun", "2", "pc")]))
        self.assertEqual(ledger["draft"]["paise"], 8000)

    def test_bill_10_rate_answer_with_marathi_spelling_and_stray_item_text(self):
        self.say("Ramesh 1 sabun le gaya", reply("bill", "Ramesh", items=[item("sabun", "1", "pc")]))
        _, ledger = self.say("चाळीस रुपये", reply("set_price", rupees="40", item_text="चाळीस"))
        self.assertEqual(ledger["draft"]["paise"], 4000)

    def test_bill_10_prices_multiple_unknown_items_without_dropping_a_line(self):
        result, ledger = self.say(
            "Put two kilos of rice, one packet of ragi biscuits and three pieces of neem soap on Sam's tab",
            reply("bill", "Sam", items=[item("rice", "2", "kg"), item("ragi biscuits", "1", "pc"),
                                       item("neem soap", "3", "pc")]),
        )
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Ragi biscuits"))
        self.assertEqual([line["paise"] for line in ledger["draft"]["items"]], [12000, None, None])

        with self.assertRaisesRegex(UserError, "one item and its rate"):
            self.say("Ragi biscuits are fifty rupees a packet and neem soap is twenty five rupees a piece",
                     reply("set_price", rupees="50", item_text="Ragi biscuits", unit="pc"))
        with self.assertRaisesRegex(UserError, "rate of Ragi biscuits"):
            self.say("haan")
        self.assertEqual(self.ledger()["draft"], ledger["draft"])

        result, ledger = self.say("Neem soap is twenty five rupees a piece", reply("set_price", rupees="25", unit="pc"))
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Ragi biscuits"))
        self.assertEqual([line["paise"] for line in ledger["draft"]["items"]], [12000, None, 7500])
        self.assertFalse(ledger["entries"])
        self.assertEqual(len(ledger["prices"]), len(PRICES))

        result, ledger = self.say("That will be fifty rupees per packet", reply("set_price", rupees="50", unit="pc"))
        self.assertEqual((result["kind"], ledger["draft"]["paise"]), ("readback", 24500))
        self.say("haan")
        ledger = self.ledger()
        self.assertEqual([line["paise"] for line in ledger["entries"][0]["items"]], [12000, 5000, 7500])
        self.assertIn({"name": "Ragi biscuits", "unit": "pc", "paise": 5000}, ledger["prices"])
        self.assertIn({"name": "Neem soap", "unit": "pc", "paise": 2500}, ledger["prices"])

    def test_pending_rate_cannot_be_filled_with_an_unspoken_or_unrelated_price(self):
        self.say("Sam took one packet of ragi biscuits", reply("bill", "Sam", items=[item("ragi biscuits", "1", "pc")]))
        before = self.ledger()["draft"]
        with self.assertRaisesRegex(UserError, "rate for Ragi biscuits"):
            self.say("A bar of neem soap costs fifty", reply("set_price", rupees="50", item_text="neem soap"))
        with self.assertRaisesRegex(UserError, "can't match"):
            self.say("fifty rupees", reply("set_price", rupees="1"))
        self.assertEqual(self.ledger()["draft"], before)

    def test_missing_model_quantity_identifies_the_item_for_a_retry(self):
        with self.assertRaisesRegex(UserError, "missed the quantity for Ragi biscuits"):
            self.say("One packet of ragi biscuits and two pieces of neem soap, paid in cash",
                     reply("cash_sale", items=[item("ragi biscuits", None, "pc"), item("neem soap", "2", "pc")]))
        self.assertIsNone(self.ledger()["draft"])

    def test_bill_17_new_command_during_pending_bill_is_refused_with_hint(self):
        self.say("Ramesh 1 sabun le gaya", reply("bill", "Ramesh", items=[item("sabun", "1", "pc")]))
        with self.assertRaisesRegex(UserError, "waiting for the rate of Sabun"):
            self.say("रमेश का कितना बाकी है", reply("customer", "रमेश", "Ramesh"))

    def test_bill_10_yes_refused_until_priced(self):
        self.say("Ramesh 1 sabun le gaya", reply("bill", "Ramesh", items=[item("sabun", "1", "pc")]))
        with self.assertRaisesRegex(UserError, "rate of Sabun"):
            self.say("haan")

    def test_bill_11_cancelled_bill_learns_nothing(self):
        self.say("Ramesh 1 sabun le gaya", reply("bill", "Ramesh", items=[item("sabun", "1", "pc")]))
        self.say("40", reply("set_price", rupees="40"))
        self.say("cancel")
        self.assertNotIn("Sabun", [p["name"] for p in self.ledger()["prices"]])

    def test_bill_9_11_spoken_rate_replaces_saved_rate_after_confirm(self):
        self.say("Ramesh 1 kilo chawal 70 wala le gaya", reply("bill", "Ramesh", items=[item("chawal", "1", "kg", rate="70")]))
        self.say("haan")
        self.assertIn({"name": "Chawal", "unit": "kg", "paise": 7000}, self.ledger()["prices"])

    def test_bill_19_each_ledger_has_its_own_rates(self):
        other = "live:" + "d" * 32
        result, ledger = self.say("Ramesh 1 kilo chawal le gaya", reply("bill", "Ramesh", items=[item("chawal", "1", "kg")]), other)
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Chawal"))


class EditTests(LedgerCase):
    def setUp(self):
        super().setUp()
        self.say(DEMO, DEMO_REPLY)

    def test_bill_16_change_quantity(self):
        _, ledger = self.say("dal do kilo", reply("edit_item", item_text="dal", item_name="Arhar dal", quantity="2", unit="kg"))
        self.assertEqual(ledger["draft"]["paise"], 47000)

    def test_bill_16_change_rate(self):
        _, ledger = self.say("chawal 65 ka", reply("set_price", rupees="65", item_text="chawal", item_name="Chawal", unit="kg"))
        self.assertEqual(ledger["draft"]["paise"], 34000)

    def test_bill_16_remove_and_add(self):
        _, ledger = self.say("Parle-G hatao", reply("remove_item", item_text="Parle-G", item_name="Parle-G"))
        self.assertEqual(ledger["draft"]["paise"], 32000)
        result, ledger = self.say("aur 1 sabun", reply("add_item", items=[item("sabun", "1", "pc")]))
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))

    def test_bill_18_unknown_item_in_edit_is_refused(self):
        with self.assertRaisesRegex(UserError, "verify an item"):
            self.say("dal do kilo", reply("edit_item", item_text="besan", quantity="2", unit="kg"))

    def test_bill_13_round_off_within_ten_percent(self):
        _, ledger = self.say("320 kar do", reply("round_off", rupees="320"))
        self.assertEqual((ledger["draft"]["paise"], ledger["draft"]["items"][-1]["name"]), (32000, "Round-off"))
        with self.assertRaisesRegex(UserError, "10%"):
            self.say("200 kar do", reply("round_off", rupees="200"))

    def test_bill_28_unrelated_question_is_not_a_cash_credit_switch(self):
        with self.assertRaisesRegex(UserError, "waiting"):
            self.say("भीमेश का कितना बाकी है", reply("to_credit", "भीमेश", "Bhimesh"))

    def test_bill_17_no_and_customer_correction_still_work(self):
        self.assertEqual(self.say("nahi")[0], {"kind": "correction"})
        _, ledger = self.say("naam Suresh hai", reply("customer", "Suresh"))
        self.assertEqual(ledger["draft"]["customer"], "Suresh")

    def test_bill_22_confirmed_bill_is_credit_with_lines(self):
        self.say("haan")
        ledger = self.ledger()
        entry = ledger["entries"][0]
        self.assertEqual((entry["kind"], entry["paise"], len(entry["items"]), ledger["balances"][0]["paise"]),
                         ("credit", 33000, 4, 33000))


class CashSaleTests(LedgerCase):
    def test_bill_24_26_cash_sale_does_not_change_balances(self):
        self.say(DEMO, DEMO_REPLY); self.say("haan")
        self.say("Ramesh 2 kilo chawal le gaya cash mein", reply("cash_sale", "Ramesh", items=[item("chawal", "2", "kg")]))
        self.say("haan")
        ledger = self.ledger()
        self.assertEqual((ledger["entries"][0]["kind"], ledger["balances"][0]["paise"]), ("cash_sale", 33000))

    def test_bill_25_cash_sale_without_name_is_walk_in(self):
        self.say("2 kilo chawal cash mein", reply("cash_sale", items=[item("chawal", "2", "kg")]))
        self.say("haan")
        ledger = self.ledger()
        self.assertEqual((ledger["entries"][0]["customer"], ledger["balances"]), ("Walk-in", []))
        with app.database() as conn, self.assertRaisesRegex(UserError, "don't have a balance"):
            app.run_command(conn, SCOPE, None, "balance", "Walk-in", None)

    def test_bill_28_convert_cash_and_credit(self):
        self.say("Ramesh 2 kilo chawal le gaya", reply("bill", "Ramesh", items=[item("chawal", "2", "kg")]))
        self.assertEqual(self.say("cash mein", reply("to_cash"))[1]["draft"]["kind"], "cash_sale")
        self.assertEqual(self.say("udhaar mein daalo", reply("to_credit"))[1]["draft"]["kind"], "credit")


class RateTests(LedgerCase):
    def test_bill_12_set_rate_needs_confirmation(self):
        result, ledger = self.say("Chawal ka rate 65 rupaye kilo", reply("set_rate", rupees="65", item_text="Chawal", unit="kg"))
        self.assertEqual((ledger["draft"]["kind"], ledger["draft"]["paise"], ledger["draft"]["unit"]), ("rate", 6500, "kg"))
        result, ledger = self.say("haan")
        self.assertEqual(result["kind"], "rate_saved")
        self.assertIn({"name": "Chawal", "unit": "kg", "paise": 6500}, ledger["prices"])
        self.assertEqual(ledger["entries"], [])

    def test_bill_12_hindi_rate_for_new_item(self):
        self.say("साबुन का भाव चालीस रुपये पैकेट", reply("set_rate", rupees="40", item_text="साबुन", item_name="Sabun", unit="pc"))
        self.say("haan")
        self.assertIn({"name": "Sabun", "unit": "pc", "paise": 4000}, self.ledger()["prices"])

    def test_bill_12_announced_rate_is_used_by_the_next_bill(self):
        with patch.object(commands.local_rules, "interpret_locally", REAL_LOCAL_RULES):
            result, ledger = self.say("aloo 5rs kilo k hisab se aaj bechunga")
            self.assertEqual((ledger["draft"]["kind"], ledger["draft"]["paise"]), ("rate", 500))
            self.say("haan")
            _, ledger = self.say("Ramesh 4 kilo aloo le gaya")
        self.assertEqual(ledger["draft"]["paise"], 2000)

    def test_bill_9_conversational_order_is_priced_from_the_rate_chart(self):
        with patch.object(commands.local_rules, "interpret_locally", REAL_LOCAL_RULES):
            self.say("aaj aloo 5 rupaye kilo"); self.say("haan")
            result, ledger = self.say("रिया दुकान पे आई है उसको आलू दिया पांच किलो धार पे")
        draft = ledger["draft"]
        self.assertEqual((result["kind"], draft["customer"], draft["paise"]), ("readback", "Riya", 2500))
        self.assertEqual([(i["name"], i["quantity"], i["unit"]) for i in draft["items"]], [("Aloo", 5, "kg")])
        self.model.extract.assert_not_called()

    def test_bill_12_unspoken_rate_is_refused(self):
        with self.assertRaisesRegex(UserError, "can't match"):
            self.say("Chawal ka rate saath rupaye kilo", reply("set_rate", rupees="70", item_text="Chawal", unit="kg"))


class LocalRulesTests(unittest.TestCase):
    """Common phrases resolve instantly without the model (restored after the Ollama merge)."""

    def setUp(self):
        self.model = Mock()
        self.interpreter = commands.CommandInterpreter(self.model)

    def local(self, transcript, draft=None, names=("Bhimesh", "Ramesh"), items=("Chawal", "Doodh")):
        result = self.interpreter.interpret(transcript, draft, list(names), list(items))
        self.model.extract.assert_not_called()
        return result

    def test_verbs_resolve_locally(self):
        self.assertEqual(self.local("Ramesh 500 lekar gaya"), ("credit", "Ramesh", 50000))
        self.assertEqual(self.local("Ramesh ne 500 jama kiye"), ("payment", "Ramesh", 50000))
        self.assertEqual(self.local("सुनीता ने पाँच सौ रुपये दिए", names=()), ("payment", "Sunita", 50000))
        self.assertEqual(self.local("भीमेश का कितना बाकी है"), ("balance", "Bhimesh", None))
        self.assertEqual(self.local("रिया सौ रुपियाँ वापस दे गयी"), ("payment", "Riya", 10000))
        self.assertEqual(self.local("रिया पचास रुपये वापस दे गई"), ("payment", "Riya", 5000))

    def test_taking_money_and_returning_money_have_opposite_directions(self):
        examples = (
            ("भीमेश तीन सौ रुपए वापस ले गया यार", "credit"),
            ("Bhimesh 300 wapas le gaya yaar", "credit"),
            ("Bhimesh took 300rs", "credit"),
            ("Bhimesh borrowed three hundred rupees from me", "credit"),
            ("भीमेश तीन सौ रुपए वापस दे गया यार", "payment"),
            ("भीमेश से तीन सौ रुपए वापस लिए", "payment"),
            ("Bhimesh paid back three hundred rupees", "payment"),
        )
        for phrase, intent in examples:
            with self.subTest(phrase=phrase):
                self.assertEqual(self.local(phrase), (intent, "Bhimesh", 30000))

    def test_unpunctuated_balance_does_not_guess_between_two_customers(self):
        with self.assertRaisesRegex(UserError, "more than one matching customer"):
            self.local("what is sams balance", names=("Sam", "Sams"))
        self.assertEqual(self.local("How much does Sams owe?", names=("Sam", "Sams")), ("balance", "Sams", None))

    def test_hindi_order_with_rates_before_quantities(self):
        intent, customer, value = self.local(
            "भीमेश साठ रुपये किलो के हिसाब से पाँच किलो चावल और तीस रुपये किलो के हिसाब से चार किलो गेहूं लेकर गया")
        self.assertEqual((intent, customer), ("bill", "Bhimesh"))
        self.assertEqual([(l["name"], l["quantity_milli"], l["unit_paise"]) for l in value["lines"]],
                         [("Chawal", 5_000_000, 6000), ("Gehun", 4_000_000, 3000)])

    def test_order_with_rates_after_items(self):
        _, _, value = self.local("Bhimesh 5 kilo chawal 60 rupaye kilo wala aur 4 kilo gehun 30 rupaye kilo wala le gaya")
        self.assertEqual([(l["name"], l["unit_paise"]) for l in value["lines"]], [("Chawal", 6000), ("Gehun", 3000)])

    def test_quantity_after_the_verb_and_english_numbers_in_hindi_script(self):
        intent, customer, value = self.local(
            "रमेश सिक्स्टी रुपीस किलो में आलू ले गया है पाँच किलो और दस रुपये किलो के हिसाब से मिर्ची ले गया है दो किलो",
            names=("Ramesh",), items=())
        self.assertEqual((intent, customer), ("bill", "Ramesh"))
        self.assertEqual([(l["name"], l["quantity_milli"], l["unit_paise"]) for l in value["lines"]],
                         [("Aloo", 5_000_000, 6000), ("Mirchi", 2_000_000, 1000)])

    def test_visit_lead_pronoun_and_udhaar_tail(self):
        for text in ("रिया दुकान पे आई है उसको आलू दिया पांच किलो धार पे", "Riya ko aloo diya paanch kilo udhaar pe",
                     "रिया को पांच किलो आलू दिया"):
            with self.subTest(text=text):
                intent, customer, value = self.local(text, names=(), items=("Aloo",))
                self.assertEqual((intent, customer, [(l["name"], l["quantity_milli"]) for l in value["lines"]]),
                                 ("bill", "Riya", [("Aloo", 5_000_000)]))
        self.assertEqual(self.local("Ramesh ko 500 ka udhaar diya"), ("credit", "Ramesh", 50000))

    def test_english_number_words(self):
        self.assertEqual(bills.parse_price_answer("sixty rupees kilo"), (6000, "kg"))
        self.assertIn(65, bills.spoken_numbers("sixty five rupees"))

    def test_bill_12_price_announcements_set_the_rate(self):
        for text, name, paise, unit in [
            ("aloo 5rs kilo k hisab se aaj bechunga", "Aloo", 500, "kg"),
            ("आज आलू पाँच रुपये किलो के हिसाब से बेचूंगा", "Aloo", 500, "kg"),
            ("aaj tamatar 40 rupaye kilo", "Tamatar", 4000, "kg"),
            ("pyaz 30 ka kilo chal raha hai", "Pyaz", 3000, "kg"),
            ("aaj se doodh 32 rupaye packet milega", "Doodh", 3200, "pc"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.local(text), ("set_rate", name, {"paise": paise, "unit": unit}))

    def test_bill_12_sales_and_payments_are_not_price_announcements(self):
        self.assertEqual(self.local("Ramesh 5 kilo aloo le gaya")[0], "bill")
        self.assertEqual(self.local("Ramesh 500 de gaya")[0], "payment")

    def test_names_in_hindi_script_get_stable_latin_spelling(self):
        self.assertEqual([local_rules.transliterate(n) for n in ("भीमेश", "रमेश", "सुनीता", "महेश")],
                         ["Bhimesh", "Ramesh", "Sunita", "Mahesh"])

    def test_bill_draft_edits_and_rate_answers_resolve_locally(self):
        draft = {"correcting": 0, "pricing": 1, "items": [bills.new_line("Chawal", 2, "kg"), bills.new_line("Sabun", 1, "pc")]}
        self.assertEqual(self.local("चालीस रुपये", draft)[0:2], ("set_price", None))
        self.assertEqual(self.local("chawal hatao", draft)[0], "remove_item")

    def test_unknown_phrasing_falls_back_to_the_model(self):
        self.model.extract.return_value = reply("unknown")
        try:
            self.interpreter.interpret("kuch samajh nahi aaya bhai", None, [], [])
        except UserError:
            pass  # "unknown" is answered with a please-repeat message.
        self.model.extract.assert_called_once()


class CorrectionReplaceTests(LedgerCase):
    def test_misheard_name_after_nahi_is_replaced_by_the_full_order(self):
        with app.database() as conn:
            app.run_command(conn, SCOPE, None, "credit", "Bhimesh", 6000)
            app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "no", None, None)
            result = app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "bill", "Dhimesh",
                                     {"kind": "credit", "lines": [bills.new_line("Chawal", 5, "kg", 6000)]})
            draft = app.get_draft(conn, SCOPE)
        self.assertEqual((result["kind"], draft["customer"], draft["paise"]), ("readback", "Dhimesh", 30000))

    def test_long_rejection_then_full_order_replaces_a_pending_bill(self):
        self.say(DEMO, DEMO_REPLY)
        with app.database() as conn:
            draft = app.get_draft(conn, SCOPE)
        self.assertEqual(REAL_LOCAL_RULES("नहीं ये तो गलत है", draft), ("no", None, None))
        self.assertIsNone(REAL_LOCAL_RULES("nahi, 5 kilo chawal", draft))
        with app.database() as conn:
            app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "no", None, None)
            result = app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "bill", "Ramesh",
                                     {"kind": "credit", "lines": [bills.new_line("Chawal", 5, "kg", 6200)]})
            draft = app.get_draft(conn, SCOPE)
        self.assertEqual((result["kind"], draft["paise"], len(draft["items"])), ("readback", 31000, 1))

    def test_different_customer_after_nahi_is_still_refused(self):
        with app.database() as conn:
            app.run_command(conn, SCOPE, None, "credit", "Anurag", 6000)
            app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "no", None, None)
            with self.assertRaisesRegex(UserError, "I heard Tarun"):
                app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "payment", "Tarun", 500000)


class NumberTests(unittest.TestCase):
    def test_bill_6_compound_hindi_numbers(self):
        for text, value in [("एक सौ चालीस", 140), ("साढ़े तीन सौ", 350), ("do hazaar paanch sau", 2500),
                            ("dedh sau", 150), ("पैंतीस", 35), ("paav", Fraction(1, 4))]:
            with self.subTest(text=text):
                self.assertIn(value, bills.spoken_numbers(text))

    def test_bill_10_price_answers(self):
        self.assertEqual(bills.parse_price_answer("साठ रुपये"), (6000, None))
        self.assertEqual(bills.parse_price_answer("40 ka ek packet"), (4000, "pc"))


class MigrationTests(unittest.TestCase):
    def test_p7_postgres_adds_missing_draft_columns_and_keeps_rows(self):
        with ledger_schema():
            with app.database() as conn:
                conn.raw.execute("""CREATE TABLE drafts (scope TEXT PRIMARY KEY, id TEXT NOT NULL, kind TEXT NOT NULL,
                    customer TEXT NOT NULL, paise BIGINT NOT NULL, correcting INTEGER NOT NULL DEFAULT 0)""")
                conn.raw.execute("INSERT INTO drafts VALUES ('live:x', 'd1', 'credit', 'Ramesh', 50000, 0)")
            app.initialize()
            with app.database() as conn:
                self.assertEqual(app.get_draft(conn, "live:x")["paise"], 50000)


class ReplyTests(unittest.TestCase):
    def test_yes_no_cancel_in_many_scripts_skip_the_model(self):
        model = Mock()
        interpreter = commands.CommandInterpreter(model)
        draft = {"correcting": 0}
        for word, intent in [("Haan.", "yes"), ("ہاں", "yes"), ("જી હાં", "unknown"), ("हां जी", "yes"), ("சரி", "yes"),
                             ("नहीं", "no"), ("ना", "no"), ("rehne do", "cancel")]:
            if intent == "unknown":
                continue
            with self.subTest(word=word):
                self.assertEqual(interpreter.interpret(word, draft), (intent, None, None))
        model.extract.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class CompoundRateTests(unittest.TestCase):
    def test_rate_announcement_with_a_compound_hindi_number(self):
        for text, paise in [("आज दाल एक सौ चालीस रुपये किलो बिकेगी", 14000), ("aaj dal ek sau chalis rupaye kilo", 14000)]:
            with self.subTest(text=text):
                name, value, unit = bills.parse_rate_command(text)
                self.assertEqual((value, unit), (paise, "kg"))
                self.assertTrue(bills.plausible_name(name))

    def test_number_words_never_become_part_of_an_item_name(self):
        self.assertFalse(bills.plausible_name("Dal Ek Sau"))
        self.assertTrue(bills.plausible_name("Arhar dal"))


class HelperVerbTests(unittest.TestCase):
    def test_trailing_hai_or_tha_does_not_block_a_credit_or_payment(self):
        for phrase, expected in (
            ("तरुण पाँच सौ रुपये उधार लेकर गया है", ("credit", "Tarun", 50000)),
            ("तरुण 500 रुपये उधार ले गया था", ("credit", "Tarun", 50000)),
            ("Tarun 500 lekar gaya hai", ("credit", "Tarun", 50000)),
            ("तरुण 200 दे गया है", ("payment", "Tarun", 20000)),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(REAL_LOCAL_RULES(phrase, None, [], []), expected)

    def test_balance_question_keeps_its_hai(self):
        self.assertEqual(REAL_LOCAL_RULES("तरुण का कितना बाकी है", None, ["Tarun"], [])[0], "balance")
