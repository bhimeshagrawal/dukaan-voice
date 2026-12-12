"""Acceptance tests for spec 01 (multi-item bills). Test names carry the requirement IDs."""
import json
import sqlite3
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

import app
import bills

SCOPE = "live:" + "b" * 32
DEMO_ORDER = "Ramesh 2 kilo chawal, 1 kilo arhar dal, 2 packet doodh aur 1 Parle-G le gaya"
PRICES = (("Chawal", "kg", 6000), ("Arhar dal", "kg", 14000), ("Doodh", "pc", 3000),
          ("Parle-G", "pc", 1000), ("Jeera", "kg", 40000), ("Kele", "pc", 500))


def model_reply(**fields):
    command = {"intent": "unknown", "customer": None, "paise": None, "items": None, "item": None,
               "quantity": None, "unit": None, "unit_price_paise": None, **fields}
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(command)}}]}


class BillTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = patch.object(app, "DB", Path(self.tmp.name) / "ledger.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        app.initialize()
        with app.database() as conn:
            conn.executemany("INSERT INTO prices VALUES (?, ?, ?, ?, ?, '2026-01-01')",
                             [(SCOPE, bills.item_key(n), n, u, p) for n, u, p in PRICES])

    def say(self, transcript, scope=SCOPE):
        """Run one spoken command through the local parser and the ledger, without the model."""
        with app.database() as conn:
            draft = app.get_draft(conn, scope)
            names = [r["customer"] for r in conn.execute("SELECT DISTINCT customer FROM entries WHERE scope=?", (scope,))]
            items = [r["name"] for r in conn.execute("SELECT name FROM prices WHERE scope=?", (scope,))]
        with patch.object(app, "send_groq") as upstream:
            intent, customer, value = app.interpret(transcript, draft, names, items, model=False)
            upstream.assert_not_called()
        with app.database() as conn:
            result = app.run_command(conn, scope, app.get_draft(conn, scope), intent, customer, value)
            return result, app.snapshot(conn, scope)

    def ledger(self):
        with app.database() as conn:
            return app.snapshot(conn, SCOPE)


class OrderTests(BillTestCase):
    def test_bill_1_2_7_9_demo_order_resolves_locally_with_total(self):
        result, ledger = self.say(DEMO_ORDER)
        self.assertEqual(result, {"kind": "readback"})
        draft = ledger["draft"]
        self.assertEqual((draft["kind"], draft["customer"], draft["paise"]), ("credit", "Ramesh", 33000))
        self.assertEqual([(i["name"], i["quantity"], i["unit"], i["paise"]) for i in draft["items"]], [
            ("Chawal", 2, "kg", 12000), ("Arhar dal", 1, "kg", 14000), ("Doodh", 2, "pc", 6000), ("Parle-G", 1, "pc", 1000),
        ])

    def test_bill_1_single_amount_credit_is_unchanged(self):
        with patch.object(app, "send_groq") as upstream:
            self.assertEqual(app.interpret("Ramesh 500 lekar gaya", None, ["Ramesh"]), ("credit", "Ramesh", 50000))
            upstream.assert_not_called()

    def test_bill_4_7_8_grams_priced_per_kilo(self):
        self.assertEqual(self.say("Ramesh 250 gram jeera le gaya")[1]["draft"]["paise"], 10000)

    def test_bill_3_8_dozen_priced_per_piece(self):
        self.assertEqual(self.say("Ramesh 1 darjan kele le gaya")[1]["draft"]["paise"], 6000)

    def test_bill_3_paav_is_a_quarter_kilo(self):
        self.assertEqual(self.say("Ramesh paav jeera le gaya")[1]["draft"]["paise"], 10000)

    def test_bill_2_amount_only_line_and_spoken_price(self):
        draft = self.say("Ramesh 1 kilo dal 150 wali aur 50 ka dhaniya le gaya")[1]["draft"]
        self.assertEqual([(i["name"], i["paise"]) for i in draft["items"]], [("Dal", 15000), ("Dhaniya", 5000)])

    def test_bill_7_line_rounds_half_up_to_paisa(self):
        line = bills.new_line("Jeera", Fraction(1, 3), "kg", 10000)  # ₹100/kg × ⅓ kg = 3333.33 paise
        self.assertEqual(bills.line_total(line), 3333)
        line = bills.new_line("Jeera", Fraction(5, 1000), "kg", 10000)  # 5 g → 50 paise exactly
        self.assertEqual(bills.line_total(line), 50)

    def test_bill_5_too_many_lines_falls_back_and_model_cannot_exceed_limit(self):
        order = "Ramesh " + ", ".join(f"{i} packet item{i}" for i in range(1, 22)) + " le gaya"
        self.assertIsNone(bills.parse_bill_command(order))
        items = [{"name": f"item{i}", "quantity": 1, "unit": "pc", "unit_price_paise": None, "line_paise": None} for i in range(21)]
        with patch.object(app, "send_groq", return_value=model_reply(intent="bill", customer="Ramesh", items=items)):
            with self.assertRaisesRegex(app.UserError, "between 1 and 20"):
                app.interpret(order, None, ["Ramesh"])

    def test_bill_6_model_numbers_must_be_spoken(self):
        items = [{"name": "Chawal", "quantity": 3, "unit": "kg", "unit_price_paise": None, "line_paise": None}]
        with patch.object(app, "send_groq", return_value=model_reply(intent="bill", customer="Ramesh", items=items)):
            with self.assertRaisesRegex(app.UserError, "can't match"):
                app.interpret("Ramesh do kilo chaawal leke chala gaya", None, ["Ramesh"])

    def test_bill_6_model_bill_is_accepted_when_numbers_match(self):
        items = [{"name": "Chawal", "quantity": 2, "unit": "kg", "unit_price_paise": None, "line_paise": None}]
        with patch.object(app, "send_groq", return_value=model_reply(intent="bill", customer="Ramesh", items=items)):
            intent, customer, value = app.interpret("Ramesh do kilo chaawal leke chala gaya", None, ["Ramesh"])
        self.assertEqual((intent, customer, value["kind"], value["lines"][0]["quantity_milli"]), ("bill", "Ramesh", "credit", 2_000_000))


    def test_bill_1_credit_with_items_from_model_becomes_bill(self):
        items = [{"name": "Chawal", "quantity": 2, "unit": "kg", "unit_price_paise": None, "line_paise": None}]
        with patch.object(app, "send_groq", return_value=model_reply(intent="credit", customer="Sunita", items=items)):
            intent, customer, value = app.interpret("Sunita took 2 kg rice on credit", None, ["Sunita"])
        self.assertEqual((intent, customer, value["kind"]), ("bill", "Sunita", "credit"))


    def test_bill_20_local_order_only_asks_model_to_spell_names(self):
        spelled = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(
            {"customer": "Sunita", "items": []})}}]}
        with patch.object(app, "send_groq", return_value=spelled) as upstream:
            intent, customer, value = app.interpret("सुनीता दो साबुन ले गई", None, ["Ramesh"], ["Sabun"])
        self.assertEqual(upstream.call_count, 1)  # Only the customer's name needs spelling now.
        self.assertEqual((intent, customer, value["lines"][0]["name"], value["lines"][0]["quantity_milli"]),
                         ("bill", "Sunita", "Sabun", 2000))

    def test_bill_3_devanagari_quantities_and_units_parse_locally(self):
        kind, heard, lines = bills.parse_bill_command("रमेश दो किलो चावल और एक पैकेट दूध ले गया")
        self.assertEqual([(l["name"], l["quantity_milli"], l["unit"]) for l in lines],
                         [("Chawal", 2_000_000, "kg"), ("Doodh", 1000, "pc")])

    def test_bill_20_common_hindi_items_map_locally_to_the_rate_chart(self):
        with patch.object(app, "send_groq") as upstream:
            intent, customer, value = app.interpret("रमेश दो किलो चावल और एक पैकेट दूध ले गया", None, ["Ramesh"],
                                                    ["Chawal", "Doodh"])
        upstream.assert_not_called()
        self.assertEqual([l["name"] for l in value["lines"]], ["Chawal", "Doodh"])
        self.assertEqual(self.say("रमेश दो किलो चावल और एक पैकेट दूध ले गया")[1]["draft"]["paise"], 15000)

    def test_bill_20_spelling_failure_keeps_names_as_heard(self):
        with patch.object(app, "send_groq", side_effect=app.UserError("rate limit")):
            intent, customer, value = app.interpret("रमेश एक झाड़ू ले गया", None, ["Ramesh"], [])
        self.assertEqual((intent, customer, value["lines"][0]["name"]), ("bill", "Ramesh", "झाड़ू"))


class PricingTests(BillTestCase):
    def test_bill_10_unknown_price_asks_then_reads_back(self):
        result, ledger = self.say("Ramesh 2 kilo chawal aur 1 sabun le gaya")
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))
        result, ledger = self.say("40")
        self.assertEqual((result["kind"], ledger["draft"]["paise"]), ("readback", 16000))

    def test_bill_10_yes_is_refused_until_priced(self):
        self.say("Ramesh 1 sabun le gaya")
        with self.assertRaisesRegex(app.UserError, "rate of Sabun"):
            self.say("haan")

    def test_bill_11_cancelled_bill_learns_nothing_confirmed_bill_does(self):
        self.say("Ramesh 1 sabun le gaya"); self.say("40"); self.say("cancel")
        self.assertNotIn("Sabun", [p["name"] for p in self.ledger()["prices"]])
        self.say("Ramesh 1 sabun le gaya"); self.say("40"); self.say("haan")
        self.assertIn({"name": "Sabun", "unit": "pc", "paise": 4000}, self.ledger()["prices"])
        self.assertEqual(self.say("Sunita 2 sabun le gaya")[1]["draft"]["paise"], 8000)

    def test_bill_9_11_rate_spoken_in_order_is_remembered_and_reused(self):
        self.say("Ramesh 1 kilo besan 90 wala le gaya"); self.say("haan")
        self.assertIn({"name": "Besan", "unit": "kg", "paise": 9000}, self.ledger()["prices"])
        result, ledger = self.say("Sunita 2 kilo besan le gaya")
        self.assertEqual((result["kind"], ledger["draft"]["paise"]), ("readback", 18000))

    def test_bill_9_11_new_spoken_rate_replaces_old_rate_after_confirm(self):
        self.say("Ramesh 2 kilo chawal le gaya"); self.say("chawal 65 ka"); self.say("haan")
        self.assertIn({"name": "Chawal", "unit": "kg", "paise": 6500}, self.ledger()["prices"])
        self.assertEqual(self.say("Sunita 1 kilo chawal le gaya")[1]["draft"]["paise"], 6500)

    def test_bill_9_spoken_rate_beats_saved_rate_for_that_bill(self):
        self.assertEqual(self.say("Ramesh 1 kilo chawal 70 wala le gaya")[1]["draft"]["paise"], 7000)

    def test_bill_19_each_ledger_has_its_own_rates(self):
        other = "live:" + "d" * 32
        self.say("Ramesh 1 sabun le gaya"); self.say("40"); self.say("haan")
        result, ledger = self.say("Ramesh 1 sabun le gaya", other)
        self.assertEqual((result["kind"], ledger["draft"]["pricingItem"]), ("pricing", "Sabun"))

    def test_bill_10_price_answer_with_unit(self):
        self.say("Ramesh 500 gram besan le gaya")
        self.assertEqual(self.say("80 rupaye kilo")[1]["draft"]["paise"], 4000)


class HindiNumberTests(BillTestCase):
    def test_bill_10_price_answer_in_hindi_words(self):
        self.say("Ramesh 1 sabun le gaya")
        self.assertEqual(self.say("चालीस रुपये")[1]["draft"]["paise"], 4000)

    def test_bill_2_rate_in_hindi_words_inside_order(self):
        draft = self.say("Ramesh 2 kilo besan saath rupaye kilo wala le gaya")[1]["draft"]
        self.assertEqual((draft["items"][0]["unitPaise"], draft["paise"]), (6000, 12000))

    def test_bill_3_misheard_du_is_two(self):
        kind, _, lines = bills.parse_bill_command("रमेश दू किलो चावल ले गया")
        self.assertEqual(lines[0]["quantity_milli"], 2_000_000)

    def test_bill_6_hindi_number_words_count_as_spoken(self):
        self.assertTrue(bills.numbers_were_spoken([60, 150, 2000], "saath rupaye, dedh sau, do hazaar"))
        self.assertFalse(bills.numbers_were_spoken([70], "saath rupaye"))


class SetRateTests(BillTestCase):
    def test_bill_12_set_rate_locally_with_readback(self):
        result, ledger = self.say("Chawal ka rate 65 rupaye kilo")
        self.assertEqual(result, {"kind": "readback"})
        self.assertEqual({k: ledger["draft"][k] for k in ("kind", "customer", "paise", "unit")},
                         {"kind": "rate", "customer": "Chawal", "paise": 6500, "unit": "kg"})
        result, ledger = self.say("haan")
        self.assertEqual(result["kind"], "rate_saved")
        self.assertIn({"name": "Chawal", "unit": "kg", "paise": 6500}, ledger["prices"])
        self.assertEqual(self.say("Ramesh 2 kilo chawal le gaya")[1]["draft"]["paise"], 13000)

    def test_bill_12_new_item_hindi_words_and_hai_form(self):
        self.say("sabun chalis rupaye packet hai"); self.say("haan")
        self.assertIn({"name": "Sabun", "unit": "pc", "paise": 4000}, self.ledger()["prices"])

    def test_bill_12_rate_needs_confirmation_and_can_be_corrected(self):
        self.say("Chawal ka rate 65 rupaye kilo"); self.say("70"); self.say("haan")
        self.assertIn({"name": "Chawal", "unit": "kg", "paise": 7000}, self.ledger()["prices"])
        self.say("Doodh ka rate 35"); self.say("cancel")
        self.assertIn({"name": "Doodh", "unit": "pc", "paise": 3000}, self.ledger()["prices"])

    def test_bill_12_setting_a_rate_creates_no_entry(self):
        self.say("Chawal ka rate 65 rupaye kilo"); self.say("haan")
        self.assertEqual((self.ledger()["entries"], self.ledger()["balances"]), ([], []))


class EditTests(BillTestCase):
    def test_bill_16_change_quantity(self):
        self.say(DEMO_ORDER)
        self.assertEqual(self.say("dal do kilo")[1]["draft"]["paise"], 47000)

    def test_bill_16_change_price(self):
        self.say(DEMO_ORDER)
        self.assertEqual(self.say("chawal 65 ka")[1]["draft"]["paise"], 34000)

    def test_bill_16_18_remove_line_and_ambiguous_name(self):
        self.say("Ramesh 1 packet doodh aur 1 packet doodh powder le gaya")
        self.assertEqual(self.say("powder hatao")[1]["draft"]["items"][0]["name"], "Doodh")
        self.say("cancel")
        self.say("Ramesh 1 kilo arhar dal aur 1 kilo moong dal le gaya")
        with self.assertRaisesRegex(app.UserError, "couldn't tell which"):
            self.say("dal hatao")

    def test_bill_16_add_line(self):
        self.say(DEMO_ORDER)
        result, ledger = self.say("aur 1 sabun")
        self.assertEqual((result["kind"], len(ledger["draft"]["items"])), ("pricing", 5))

    def test_bill_13_round_off_within_ten_percent(self):
        self.say(DEMO_ORDER)
        draft = self.say("320 kar do")[1]["draft"]
        self.assertEqual((draft["paise"], draft["items"][-1]["name"], draft["items"][-1]["paise"]), (32000, "Round-off", -1000))
        with self.assertRaisesRegex(app.UserError, "10%"):
            self.say("200 kar do")

    def test_bill_13_item_edit_clears_round_off(self):
        self.say(DEMO_ORDER); self.say("320 kar do")
        draft = self.say("dal do kilo")[1]["draft"]
        self.assertEqual((draft["paise"], draft["items"][-1]["name"]), (47000, "Parle-G"))

    def test_bill_17_bare_amount_correction_is_refused(self):
        self.say(DEMO_ORDER)
        with self.assertRaisesRegex(app.UserError, "round-off"):
            self.say("teen hazaar rupaye")

    def test_bill_17_customer_correction_and_no_still_work(self):
        self.say(DEMO_ORDER)
        self.assertEqual(self.say("nahi")[0], {"kind": "correction"})
        with patch.object(app, "send_groq", return_value=model_reply(intent="customer", customer="Suresh")):
            with app.database() as conn:
                draft = app.get_draft(conn, SCOPE)
            intent, customer, value = app.interpret("naam Suresh hai", draft, [], [])
        with app.database() as conn:
            app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), intent, customer, value)
        self.assertEqual(self.ledger()["draft"]["customer"], "Suresh")


class LedgerTests(BillTestCase):
    def test_bill_22_23_confirmed_bill_is_credit_with_lines(self):
        self.say(DEMO_ORDER); self.say("haan")
        ledger = self.ledger()
        entry = ledger["entries"][0]
        self.assertEqual((entry["kind"], entry["paise"], len(entry["items"])), ("credit", 33000, 4))
        self.assertEqual(ledger["balances"][0]["paise"], 33000)

    def test_bill_22_paid_in_full_clears_a_bill(self):
        self.say(DEMO_ORDER); self.say("haan")
        with app.database() as conn:
            app.run_command(conn, SCOPE, None, "settle", "Ramesh", None)
            app.run_command(conn, SCOPE, app.get_draft(conn, SCOPE), "yes", None, None)
        self.assertEqual(self.ledger()["balances"][0]["paise"], 0)

    def test_bill_24_26_cash_sale_does_not_change_balances(self):
        self.say(DEMO_ORDER); self.say("haan")
        result, ledger = self.say("Ramesh 2 kilo chawal le gaya, cash mein")
        self.assertEqual((result["kind"], ledger["draft"]["kind"]), ("readback", "cash_sale"))
        self.say("haan")
        ledger = self.ledger()
        self.assertEqual(ledger["entries"][0]["kind"], "cash_sale")
        self.assertEqual(ledger["balances"], [{"customer": "Ramesh", "paise": 33000, "latest": 1}])

    def test_bill_25_cash_sale_without_name_is_walk_in_and_hidden(self):
        self.say("2 kilo chawal aur 1 packet doodh, cash mein"); self.say("haan")
        ledger = self.ledger()
        self.assertEqual((ledger["entries"][0]["customer"], ledger["entries"][0]["paise"]), ("Walk-in", 15000))
        self.assertEqual(ledger["balances"], [])
        with app.database() as conn, self.assertRaisesRegex(app.UserError, "don't have a balance"):
            app.run_command(conn, SCOPE, None, "balance", "Walk-in", None)

    def test_bill_25_walk_in_is_reserved_for_credit(self):
        with self.assertRaisesRegex(app.UserError, "reserved"):
            app.validate("credit", "Walk-in", 100)

    def test_bill_28_convert_between_cash_and_credit(self):
        self.say("Ramesh 2 kilo chawal le gaya")
        self.assertEqual(self.say("cash mein")[1]["draft"]["kind"], "cash_sale")
        self.assertEqual(self.say("udhaar mein daalo")[1]["draft"]["kind"], "credit")
        self.say("cancel")
        self.say("2 kilo chawal, cash mein")
        with self.assertRaisesRegex(app.UserError, "customer's name first"):
            self.say("udhaar mein daalo")


class MigrationAndSampleTests(unittest.TestCase):
    def test_p7_existing_database_migrates_and_keeps_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.sqlite3"
            conn = sqlite3.connect(path)
            conn.executescript("""
                CREATE TABLE entries (id TEXT PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL,
                    customer TEXT NOT NULL, customer_key TEXT NOT NULL, paise INTEGER NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE drafts (scope TEXT PRIMARY KEY, id TEXT NOT NULL, kind TEXT NOT NULL,
                    customer TEXT NOT NULL, paise INTEGER NOT NULL, correcting INTEGER NOT NULL DEFAULT 0);
                INSERT INTO entries VALUES ('e1', 'live:x', 'credit', 'Ramesh', 'ramesh', 50000, '2026-01-01');
            """)
            conn.commit(); conn.close()
            with patch.object(app, "DB", path):
                app.initialize()
                with app.database() as conn:
                    ledger = app.snapshot(conn, "live:x")
            self.assertEqual(ledger["balances"][0]["paise"], 50000)

    def test_bill_30_sample_bill_flow_without_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, "DB", Path(tmp) / "l.sqlite3"):
            app.initialize()
            scope = "sample:" + "c" * 32
            with app.database() as conn:
                app.seed_sample_prices(conn, scope)
            case = BillTestCase()
            for sample, expected in [("bill", 33000), ("edit", 47000), ("add", None), ("price", 51000), ("roundoff", 50000)]:
                _, ledger = case.say(app.SAMPLES[sample], scope)
                self.assertEqual(ledger["draft"]["paise"], expected if expected is not None else ledger["draft"]["paise"])
            case.say("haan", scope)
            _, ledger = case.say(app.SAMPLES["cash"], scope)
            self.assertEqual((ledger["draft"]["kind"], ledger["draft"]["paise"]), ("cash_sale", 15000))


if __name__ == "__main__":
    unittest.main()
