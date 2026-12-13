import os
import unittest
from unittest.mock import Mock, patch

from backend import app, commands
from backend.errors import UserError
from backend.tests import ledger_schema

SCOPE = "account:" + "a" * 32


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(ledger_schema())
        self.enterContext(patch.dict(os.environ, {"AUTO_SAVE": "on"}))
        app.initialize()
        self.model = Mock()
        self.interpreter = commands.CommandInterpreter(self.model)

    def say(self, phrase, scope=SCOPE):
        with app.database() as conn:
            conn.lock(scope)
            draft = app.get_draft(conn, scope)
            intent, customer, value = self.interpreter.interpret(phrase, draft)
            result = app.apply_command(conn, scope, draft, intent, customer, value)
            return result, app.snapshot(conn, scope)

    def test_customerless_stock_and_rates_save_as_one_update(self):
        result, data = self.say(
            "Add stock two kilos of rice at 50 rupees per kilo and three packs of soap at 25 rupees a packet."
        )
        self.assertEqual(result["kind"], "inventory_saved")
        self.assertEqual(data["stock"], [{"name": "Rice", "unit": "kg", "quantity": 2.0},
                                         {"name": "Soap", "unit": "pc", "quantity": 3.0}])
        self.assertEqual([(row["name"], row["paise"]) for row in data["prices"]], [("Rice", 5000), ("Soap", 2500)])
        self.assertEqual((data["entries"], data["balances"], data["draft"]), ([], [], None))
        self.model.extract.assert_not_called()
        with app.database() as conn:
            other = app.snapshot(conn, "account:" + "b" * 32)
            self.assertEqual((other["stock"], other["prices"]), ([], []))

    def test_hindi_and_hinglish_quantities_accumulate_without_a_connector(self):
        self.say("स्टॉक में दो किलो चावल तीन पीस साबुन ऐड करो")
        _, data = self.say("Stock mein add karo chawal 500 gram aur sabun one dozen")
        self.assertEqual(data["stock"], [{"name": "Chawal", "unit": "kg", "quantity": 2.5},
                                         {"name": "Sabun", "unit": "pc", "quantity": 15.0}])
        self.assertEqual((data["prices"], data["entries"]), ([], []))

    def test_batch_rate_updates_without_changing_stock(self):
        self.say("Add inventory two hundred and fifty kilos of rice and five packets of soap")
        result, data = self.say("Update rates rice 50 rupees per kilo and soap 25 rupees a piece.")
        self.assertEqual(result["kind"], "inventory_saved")
        self.assertEqual([row["quantity"] for row in data["stock"]], [250, 5])
        self.assertEqual([row["paise"] for row in data["prices"]], [5000, 2500])

    def test_litre_homophone_is_recognized_in_an_explicit_rate(self):
        _, data = self.say("Update rates rice fifty rupees per kilo and milk twenty five rupees per litter")
        self.assertEqual(data["prices"], [{"name": "Milk", "unit": "l", "paise": 2500},
                                          {"name": "Rice", "unit": "kg", "paise": 5000}])

    def test_incomplete_or_conflicting_line_leaves_the_batch_unwritten(self):
        for phrase in (
            "Add stock 2 kg rice and soap",
            "Add stock 2 kg rice dal",
            "Add stock 2 kg rice at 50 rupees per litre and 3 packets of soap",
            "Add stock 2 kg rice at 50 rupees per kilo and 3 kg chawal at 60 rupees per kilo",
            "Update rates rice 50 rupees per kilo and soap",
            "Add stock 2 kg rice and 3 kg dal on credit",
            "Had stopped two kilos of rice and three packets of soap",
        ):
            with self.subTest(phrase=phrase), self.assertRaises(UserError):
                self.say(phrase)
        with app.database() as conn:
            data = app.snapshot(conn, SCOPE)
            self.assertEqual((data["stock"], data["prices"], data["entries"], data["draft"]), ([], [], [], None))
        self.model.extract.assert_not_called()

    def test_readback_can_be_corrected_or_cancelled(self):
        self.enterContext(patch.dict(os.environ, {"AUTO_SAVE": "off"}))
        result, data = self.say("Add stock two kilos of rice and three packets of soap")
        self.assertEqual((result["kind"], data["draft"]["kind"], data["stock"]), ("readback", "inventory", []))
        self.say("no")
        self.say("Add stock three kilos of rice and four packets of soap")
        result, data = self.say("हाँ")
        self.assertEqual((result["kind"], [row["quantity"] for row in data["stock"]]), ("inventory_saved", [3, 4]))
        self.say("Add stock three kilos of rice and four packets of soap")
        result, data = self.say("cancel")
        self.assertEqual((result["kind"], data["draft"], [row["quantity"] for row in data["stock"]]),
                         ("cancelled", None, [3, 4]))

    def test_sale_without_a_name_cannot_become_inventory(self):
        self.model.extract.return_value = (
            '{"intent":"bill","customer_text":null,"customer":null,"rupees":null,'
            '"items":[{"name_text":"rice","name":"rice","quantity":"2","unit":"kg",'
            '"rate_rupees":null,"amount_rupees":null}]}'
        )
        with self.assertRaisesRegex(UserError, "customer"):
            self.say("Took two kilos of rice on credit")
        with app.database() as conn:
            data = app.snapshot(conn, SCOPE)
            self.assertFalse(data["stock"])
            self.assertFalse(data["entries"])
