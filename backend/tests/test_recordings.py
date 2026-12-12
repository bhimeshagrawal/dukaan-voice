"""Spec 05: saved voice commands, linked to drafts and entries, replayable per ledger."""
import base64
import json
import os
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from backend import app, recordings

SCOPE = "live:" + "c" * 32
CLIP = b"\x1aE\xdf\xa3 fake webm audio"


def clip_payload(data=CLIP, mime="audio/webm;codecs=opus"):
    return {"clip": {"data": base64.b64encode(data).decode(), "mime": mime}, "audio": base64.b64encode(b"RIFFwav").decode()}


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = patch.object(app, "DB", Path(self.tmp.name) / "ledger.sqlite3")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        app.initialize()
        self.ids = iter(f"{n:032x}" for n in range(1, 100))

    def say(self, intent, customer=None, value=None, transcript="", audio=CLIP, mime="audio/webm"):
        """Run a command and save its recording, as the /api/command handler does."""
        with app.database() as conn:
            draft = app.get_draft(conn, SCOPE)
            result = app.run_command(conn, SCOPE, draft, intent, customer, value)
            command = next(self.ids)
            recordings.record(conn, SCOPE, command, audio, mime, transcript, draft, app.get_draft(conn, SCOPE), result)
            return command, app.snapshot(conn, SCOPE)

    def test_rec_2_compressed_clip_is_preferred_and_wav_is_the_fallback(self):
        self.assertEqual(recordings.audio_from_payload(clip_payload()), (CLIP, "audio/webm"))
        self.assertEqual(recordings.audio_from_payload({"audio": base64.b64encode(b"RIFFwav").decode()}), (b"RIFFwav", "audio/wav"))
        self.assertEqual(recordings.audio_from_payload(clip_payload(mime="text/html"))[1], "audio/wav")
        self.assertEqual(recordings.audio_from_payload(clip_payload(b"x" * (recordings.MAX_CLIP_BYTES + 1)))[1], "audio/wav")

    def test_rec_7_pending_draft_lists_what_was_said(self):
        first, ledger = self.say("credit", "Ramesh", 50000, "Ramesh 500 le gaya")
        self.assertEqual(ledger["draft"]["recordings"], [first])

    def test_rec_5_6_every_command_for_a_draft_links_to_the_saved_entry(self):
        first, _ = self.say("credit", "Ramesh", 50000, "Ramesh 500 le gaya")
        second, _ = self.say("no", transcript="nahi")
        third, _ = self.say("amount", None, 30000, "teen sau")
        fourth, ledger = self.say("yes", transcript="haan")
        self.assertIsNone(ledger["draft"])
        entry = ledger["entries"][0]
        self.assertEqual([r["id"] for r in entry["recordings"]], [first, second, third, fourth])
        self.assertEqual(entry["recordings"][0]["transcript"], "Ramesh 500 le gaya")

    def test_rec_17_audio_is_served_only_to_its_own_ledger(self):
        command, _ = self.say("credit", "Ramesh", 50000, "Ramesh 500 le gaya")
        status, body, mime = self.get(f"/api/recordings/{command}", "c" * 32)
        self.assertEqual((status, body, mime), (200, CLIP, "audio/webm"))
        self.assertEqual(self.get(f"/api/recordings/{command}", "d" * 32)[0], 404)
        self.assertEqual(self.get("/api/recordings/" + "f" * 32, "c" * 32)[0], 404)

    def test_rec_14_expired_audio_is_removed_but_entries_stay(self):
        self.say("credit", "Ramesh", 50000, "Ramesh 500 le gaya")
        self.say("yes", transcript="haan")
        with app.database() as conn:
            conn.execute("UPDATE commands SET created_at='2000-01-01T00:00:00+00:00'")
            recordings.purge_expired(conn, force=True)
            ledger = app.snapshot(conn, SCOPE)
        self.assertEqual((len(ledger["entries"]), ledger["entries"][0]["recordings"]), (1, []))

    def test_rec_15_saving_can_be_turned_off(self):
        with patch.dict(os.environ, {"SAVE_RECORDINGS": "off"}):
            _, ledger = self.say("credit", "Ramesh", 50000, "Ramesh 500 le gaya")
        self.assertEqual(ledger["draft"]["recordings"], [])

    def test_rec_8_failed_commands_are_kept_without_a_link(self):
        with app.database() as conn:
            recordings.record(conn, SCOPE, "e" * 32, CLIP, "audio/webm", "kuch bhi", None, None, None, error="not understood")
            row = conn.execute("SELECT outcome, error, entry_id FROM commands WHERE id=?", ("e" * 32,)).fetchone()
        self.assertEqual((row["outcome"], row["error"], row["entry_id"]), ("failed", "not understood", None))

    def get(self, path, ledger):
        handler = app.Handler.__new__(app.Handler)
        handler.path = path
        handler.headers = Message()
        handler.headers["X-Ledger-Id"] = ledger
        with patch.object(handler, "send_data") as sent:
            handler.do_GET()
        status, body, *rest = sent.call_args.args
        return status, body, rest[0] if rest else None


if __name__ == "__main__":
    unittest.main()
