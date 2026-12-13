import base64
import io
import json
import unittest
import wave
from contextlib import nullcontext
from email.message import Message
from unittest.mock import Mock, patch

from backend import app
from backend.errors import UserError
from backend.languages import REGISTRY, transcript_language
from backend.speech_stacks import SpeechWorker
from backend.speech_text import normalize_speech
from backend.voice import Voice


class SpeechTests(unittest.TestCase):
    def test_next_request_restarts_a_worker_after_a_timeout(self):
        worker = SpeechWorker("tts", "Indic Parler-TTS")
        original, replacement = Mock(), Mock()
        original.poll.return_value = replacement.poll.return_value = None
        worker.process = original
        with patch("backend.speech_stacks.subprocess.Popen", return_value=replacement) as launch, \
                patch.object(worker, "_read", side_effect=[UserError("timed out"), {"ready": True}, {"audio": "fixture"}]):
            with self.assertRaisesRegex(UserError, "timed out"):
                worker.request(text="First reply", language="en")
            self.assertEqual(worker.request(text="Next reply", language="en"), {"audio": "fixture"})
        original.terminate.assert_called_once()
        launch.assert_called_once()

    def test_uses_preference_to_distinguish_languages_with_the_same_script(self):
        self.assertEqual(transcript_language("रमेशचे पाच रुपये बाकी", "mr"), "mr")
        self.assertEqual(transcript_language("रमेशको कति बाँकी छ", "ne"), "ne")
        self.assertEqual(transcript_language("ৰমেশৰ বাকী", "bn"), "as")
        self.assertEqual(transcript_language("ரமேஷ் கணக்கு", "hi"), "ta")
        self.assertEqual(transcript_language("Ramesh paid 20", "te"), "en")

    def test_all_fourteen_supported_languages_use_sravaani(self):
        self.assertEqual(set(REGISTRY), {"en", "hi", "as", "bn", "gu", "kn", "ml", "mr", "ne", "or", "pa", "sa", "ta", "te"})
        voice = Voice()
        def response(**payload):
            return {"text": "test", "language": payload["language"]}

        with patch.object(voice.speech.stt, "request", side_effect=response) as call:
            for language in REGISTRY:
                self.assertEqual(voice.speech.transcribe(b"test", language), ("test", language))
            self.assertEqual([item.kwargs["language"] for item in call.call_args_list], list(REGISTRY))

    def test_all_reply_languages_expand_currency_without_english_units(self):
        for language in REGISTRY:
            with self.subTest(language=language):
                text = normalize_speech("₹250.50", language)
                self.assertTrue(text)
                self.assertNotRegex(text, r"[₹0-9]")
                if language != "en":
                    self.assertNotIn("rupees", text)

    def test_worker_receives_validated_wav_and_returns_language(self):
        stream = io.BytesIO()
        with wave.open(stream, "wb") as clip:
            clip.setparams((1, 2, 16000, 0, "NONE", ""))
            clip.writeframes(b"\x00\x01" * 1600)
        audio = base64.b64encode(stream.getvalue()).decode()
        voice = Voice()
        with patch.object(voice.speech.stt, "request", return_value={"text": "हाँ", "language": "hi"}) as call:
            self.assertEqual(voice.transcribe(audio), ("हाँ", "hi"))
            with self.assertRaises(UserError):
                voice.transcribe("invalid audio")
        call.assert_called_once_with(audio=audio)

    def test_speech_endpoint_uses_the_model_worker(self):
        handler = app.Handler.__new__(app.Handler)
        handler.path = "/api/speech"
        body = json.dumps({"text": "क्या यह सही है?", "voice": "hi"}).encode()
        handler.rfile = io.BytesIO(body)
        handler.headers = Message()
        handler.headers["Content-Length"] = str(len(body))
        handler.headers["Content-Type"] = "application/json"
        with patch.object(app, "database", return_value=nullcontext()), \
                patch.object(handler, "account", return_value={"id": "a" * 32}), \
                patch.object(app.VOICE.speech.tts, "request", return_value={"audio": "YXVkaW8="}) as synthesize, \
                patch.object(handler, "send_data") as response:
            handler.do_POST()
        synthesize.assert_called_once_with(text="क्या यह सही है?", language="hi")
        response.assert_called_once_with(200, b"audio", "audio/wav")

    def test_spells_hindi_currency_and_indian_grouping(self):
        self.assertEqual(
            normalize_speech("राशि ₹१,२५,५००.२५।", "hi"),
            "राशि एक लाख पच्चीस हज़ार पाँच सौ रुपये और पच्चीस पैसे।",
        )

    def test_spells_dates_and_percentages_in_english(self):
        self.assertEqual(
            normalize_speech("12/05/2026: 0.30%.", "en"),
            "twelve May two thousand and twenty six: zero point three zero percent.",
        )
        self.assertEqual(
            normalize_speech("2026-12-12", "en"),
            "twelve December two thousand and twenty six",
        )

    def test_spells_western_grouped_currency_as_one_amount(self):
        self.assertEqual(
            normalize_speech("₹1,234,567.01", "en"),
            "twelve lakh thirty four thousand five hundred and sixty seven rupees and one paisa",
        )
