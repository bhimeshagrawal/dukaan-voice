import io
import json
import ssl
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

import app


def response(payload):
    result = io.BytesIO(json.dumps(payload).encode())
    result.status = 200
    result.headers = Message()
    return result


def http_error(status):
    return urllib.error.HTTPError("https://api.groq.com/", status, "error", Message(), io.BytesIO())


class GroqRequestTests(unittest.TestCase):
    @patch.object(app.time, "sleep")
    def test_temporary_connection_error_retries_without_ledger_write(self, sleep):
        with patch.object(app.urllib.request, "urlopen", side_effect=[
            urllib.error.URLError(ConnectionResetError()), response({"ok": True}),
        ]) as upstream, patch.object(app, "run_command") as save:
            self.assertEqual(app.send_groq("chat/completions", b"{}"), {"ok": True})
        self.assertEqual(upstream.call_count, 2)
        sleep.assert_called_once()
        save.assert_not_called()

    @patch.object(app.time, "sleep")
    def test_timeout_identifies_command_interpretation(self, sleep):
        with patch.object(app.urllib.request, "urlopen", side_effect=TimeoutError()):
            with self.assertRaisesRegex(app.UserError, "command interpretation timed out"):
                app.send_groq("chat/completions", b"{}")

    @patch.object(app.time, "sleep")
    def test_timeout_identifies_transcription(self, sleep):
        with patch.object(app.urllib.request, "urlopen", side_effect=urllib.error.URLError(TimeoutError())):
            with self.assertRaisesRegex(app.UserError, "transcription timed out"):
                app.send_groq("audio/transcriptions", b"audio")

    def test_invalid_key_does_not_retry(self):
        with patch.object(app.urllib.request, "urlopen", side_effect=http_error(401)) as upstream:
            with self.assertRaisesRegex(app.UserError, "rejected the API key"):
                app.send_groq("chat/completions", b"{}")
        self.assertEqual(upstream.call_count, 1)

    def test_rate_limit_is_distinct_from_connection_failure(self):
        with patch.object(app.urllib.request, "urlopen", side_effect=http_error(429)) as upstream:
            with self.assertRaisesRegex(app.UserError, "command interpretation reached its rate limit"):
                app.send_groq("chat/completions", b"{}")
        self.assertEqual(upstream.call_count, 1)

    @patch.object(app.time, "sleep")
    def test_short_rate_limit_waits_and_retries_once(self, sleep):
        headers = Message()
        headers["retry-after"] = "3"
        limited = urllib.error.HTTPError("https://api.groq.com/", 429, "error", headers, io.BytesIO())
        with patch.object(app.urllib.request, "urlopen", side_effect=[limited, response({"ok": True})]) as upstream:
            self.assertEqual(app.send_groq("chat/completions", b"{}"), {"ok": True})
        self.assertEqual(upstream.call_count, 2)
        sleep.assert_called_once_with(3.0)

    @patch.object(app.time, "sleep")
    def test_long_rate_limit_is_not_retried(self, sleep):
        headers = Message()
        headers["retry-after"] = "30"
        limited = urllib.error.HTTPError("https://api.groq.com/", 429, "error", headers, io.BytesIO())
        with patch.object(app.urllib.request, "urlopen", side_effect=[limited]) as upstream:
            with self.assertRaisesRegex(app.UserError, "rate limit"):
                app.send_groq("chat/completions", b"{}")
        self.assertEqual(upstream.call_count, 1)

    @patch.object(app.time, "sleep")
    def test_schema_validation_failure_is_retried(self, sleep):
        body = io.BytesIO(b'{"error":{"code":"json_validate_failed"}}')
        invalid = urllib.error.HTTPError("https://api.groq.com/", 400, "error", Message(), body)
        with patch.object(app.urllib.request, "urlopen", side_effect=[invalid, response({"ok": True})]) as upstream:
            self.assertEqual(app.send_groq("chat/completions", b"{}"), {"ok": True})
        self.assertEqual(upstream.call_count, 2)

    def test_other_bad_request_is_not_retried(self):
        with patch.object(app.urllib.request, "urlopen", side_effect=http_error(400)) as upstream:
            with self.assertRaisesRegex(app.UserError, "HTTP 400"):
                app.send_groq("chat/completions", b"{}")
        self.assertEqual(upstream.call_count, 1)

    def test_certificate_error_does_not_retry(self):
        error = urllib.error.URLError(ssl.SSLCertVerificationError("untrusted CA"))
        with patch.object(app.urllib.request, "urlopen", side_effect=error) as upstream:
            with self.assertRaisesRegex(app.UserError, "certificate verification"):
                app.send_groq("audio/transcriptions", b"audio")
        self.assertEqual(upstream.call_count, 1)

    @patch.object(app.time, "sleep")
    def test_service_error_retries(self, sleep):
        with patch.object(app.urllib.request, "urlopen", side_effect=[
            http_error(503), response({"ok": True}),
        ]) as upstream:
            self.assertEqual(app.send_groq("chat/completions", b"{}"), {"ok": True})
        self.assertEqual(upstream.call_count, 2)

    def test_diagnostics_do_not_include_key_or_payload(self):
        with patch.object(app, "GROQ_KEY", "secret-key"), patch.object(
            app.urllib.request, "urlopen", return_value=response({"ok": True}),
        ), self.assertLogs(app.LOGGER, level="INFO") as logs:
            app.send_groq("chat/completions", b"private-transcript")
        output = " ".join(logs.output)
        self.assertIn("stage=chat/completions", output)
        self.assertNotIn("secret-key", output)
        self.assertNotIn("private-transcript", output)


class CommandFailureTests(unittest.TestCase):
    def test_parser_failure_keeps_transcript_and_does_not_change_ledger(self):
        transcript = "अनुराग ने 500 रुपये दिये।"
        with tempfile.TemporaryDirectory() as directory, patch.object(
            app, "DB", Path(directory) / "ledger.sqlite3",
        ), patch.object(app, "LIVE", True), patch.object(
            app, "transcribe", return_value=transcript,
        ), patch.object(
            app, "send_groq", side_effect=app.UserError("Groq command interpretation timed out. Please try again."),
        ):
            app.initialize()
            handler = app.Handler.__new__(app.Handler)
            handler.path = "/api/command"
            body = json.dumps({"audio": "fixture", "draftId": None}).encode()
            handler.headers = Message()
            handler.headers["X-Ledger-Id"] = "a" * 32
            handler.headers["X-Ledger-Mode"] = "live"
            handler.headers["Content-Length"] = str(len(body))
            handler.rfile = io.BytesIO(body)
            with patch.object(handler, "send_data") as result:
                handler.do_POST()
            status, payload = result.call_args.args
            self.assertEqual(status, 400)
            self.assertEqual(payload["transcript"], transcript)
            self.assertIn("command interpretation timed out", payload["error"])
            with app.database() as conn:
                ledger = app.snapshot(conn, "live:" + "a" * 32)
            self.assertEqual((ledger["entries"], ledger["draft"]), ([], None))


if __name__ == "__main__":
    unittest.main()
