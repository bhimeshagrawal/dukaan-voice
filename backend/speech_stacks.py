import base64
import binascii
import contextlib
import json
import os
import select
import subprocess
import sys
import threading
from pathlib import Path

if __package__:
    from .errors import SpeechSetupError, UserError
    from .languages import REGISTRY
else:
    from errors import SpeechSetupError, UserError
    from languages import REGISTRY


WORKER = Path(__file__).with_name("speech_worker.py")


class SpeechWorker:
    """Keep one model warm in a dedicated process."""

    def __init__(self, stage, label, lazy=False):
        self.stage = stage
        self.label = label
        self.process = None
        self.lock = threading.Lock()
        self.lazy = lazy

    def start(self):
        try:
            self.process = subprocess.Popen(
                [sys.executable, "-u", str(WORKER), self.stage],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            )
            response = self._read(timeout=600)
            if "error" in response:
                raise UserError(response["error"])
        except (OSError, ValueError, UserError) as exc:
            self.close()
            raise SpeechSetupError(f"Could not start {self.label}. {exc}") from exc

    def _read(self, timeout):
        if not select.select([self.process.stdout], [], [], timeout)[0]:
            raise UserError(f"{self.label} timed out.")
        line = self.process.stdout.readline()
        if not line:
            raise UserError(f"{self.label} stopped. Check its logs and Python environment.")
        return json.loads(line)

    def request(self, **payload):
        with self.lock:
            if self.lazy and not self.process:
                self.start()
            if not self.process or self.process.poll() is not None:
                raise UserError(f"{self.label} is unavailable. Restart the application.")
            try:
                self.process.stdin.write(json.dumps(payload).encode() + b"\n")
                self.process.stdin.flush()
                response = self._read(timeout=85)
            except (OSError, ValueError, UserError):
                # A timed-out worker could still return its old reply on the next request.
                self.close()
                raise
            if "error" in response:
                raise UserError(response["error"])
            return response

    def close(self):
        if not self.process:
            return
        with contextlib.suppress(ProcessLookupError):
            if self.process.poll() is None:
                self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()
        self.process = None


class SpeechStack:
    def __init__(self):
        self.stt = SpeechWorker("stt", "SraVaani-1.0")
        self.indicconformer = SpeechWorker("indicconformer", "IndicConformer", lazy=True)
        self.tts = SpeechWorker("tts", "Indic Parler-TTS")
        # LOCAL_TTS=off skips loading Parler (several GB, slower than real time on CPU).
        # The browser then speaks replies with its own voice.
        self.tts_enabled = os.getenv("LOCAL_TTS", "on").strip().casefold() not in {"off", "0", "false", "no"}

    def start(self):
        try:
            self.stt.start()
            if self.tts_enabled:
                self.tts.start()
        except UserError:
            self.close()
            raise

    def transcribe(self, wav, language=None):
        worker = self.indicconformer if REGISTRY.get(language, {}).get("asr") == "indicconformer" else self.stt
        payload = {"audio": base64.b64encode(wav).decode()}
        if language:
            payload["language"] = language
        try:
            result = worker.request(**payload)
            return result["text"], result["language"]
        except (OSError, ValueError, KeyError) as exc:
            raise UserError("The speech model could not read the recording.") from exc

    def synthesize(self, text, language):
        if not self.tts_enabled:
            raise UserError("Local speaker audio is turned off.")
        try:
            result = self.tts.request(text=text, language=language)
            return base64.b64decode(result["audio"], validate=True)
        except (OSError, ValueError, KeyError, binascii.Error) as exc:
            raise UserError("The speech model could not generate a reply.") from exc

    def close(self):
        self.tts.close()
        self.indicconformer.close()
        self.stt.close()
