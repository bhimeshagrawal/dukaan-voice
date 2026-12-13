import base64
import binascii
import io
import wave

if __package__:
    from .errors import UserError
    from .speech_stacks import SpeechStack
else:
    from errors import UserError
    from speech_stacks import SpeechStack


class Voice:
    def __init__(self):
        self.speech = SpeechStack()

    def transcribe(self, encoded, language=None):
        try:
            wav = base64.b64decode(encoded, validate=True)
            with wave.open(io.BytesIO(wav)) as clip:
                if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (16000, 1, 2):
                    raise ValueError("wrong format")
                if not 1600 <= clip.getnframes() <= 480000:
                    raise ValueError("outside clip limits")
                if len(clip.readframes(clip.getnframes())) != 2 * clip.getnframes():
                    raise ValueError("truncated audio")
        except (TypeError, binascii.Error, wave.Error, EOFError, ValueError) as exc:
            raise UserError("Record between a moment and 30 seconds, then try again.") from exc
        transcript, language = self.speech.transcribe(wav, language)
        if not isinstance(transcript, str) or not any(c.isalnum() for c in transcript):
            raise UserError("Samajh nahi aaya. Please repeat the command.")
        return transcript.strip()[:600], language
