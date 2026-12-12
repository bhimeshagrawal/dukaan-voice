import io
import json
import unittest
from email.message import Message
from unittest.mock import patch

from backend import app, commands
from backend.tests import ledger_schema


class CommandFailureTests(unittest.TestCase):
    # These tests cover the command model, so the instant local rules are off.
    def setUp(self):
        local = patch.object(commands.local_rules, "interpret_locally", return_value=None)
        local.start()
        self.addCleanup(local.stop)

    def test_parser_failure_keeps_transcript_and_does_not_change_ledger(self):
        transcript = "अनुराग ने 500 रुपये दिये।"
        model = commands.OllamaCommandModel()
        with ledger_schema(), patch.object(
            app, "COMMAND_INTERPRETER", commands.CommandInterpreter(model),
        ), patch.object(
            app.VOICE, "transcribe", return_value=(transcript, "hi"),
        ), patch.object(
            commands.urllib.request, "urlopen", side_effect=TimeoutError(),
        ):
            app.initialize()
            handler = app.Handler.__new__(app.Handler)
            handler.path = "/api/command"
            body = json.dumps({"audio": "fixture", "draftId": None}).encode()
            handler.headers = Message()
            handler.headers["Content-Type"] = "application/json"
            handler.headers["Content-Length"] = str(len(body))
            handler.rfile = io.BytesIO(body)
            with patch.object(handler, "account", return_value={"id": "a" * 32}), \
                    patch.object(handler, "send_data") as result:
                handler.do_POST()
            status, payload = result.call_args.args
            self.assertEqual(status, 400)
            self.assertEqual(payload["transcript"], transcript)
            self.assertEqual(payload["language"], "hi")
            self.assertIn("local command model timed out", payload["error"])
            with app.database() as conn:
                ledger = app.snapshot(conn, "account:" + "a" * 32)
                self.assertEqual((ledger["entries"], ledger["balances"], ledger["draft"]), ([], [], None))
