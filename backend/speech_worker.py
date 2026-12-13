import base64
import io
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

if __package__:
    from .languages import REGISTRY, transcript_language
else:
    from languages import REGISTRY, transcript_language


def load_stt(torch):
    from transformers import AutoModel

    model = AutoModel.from_pretrained(
        "ARTPARK-IISc/SraVaani-1.0",
        revision="a7254684e699e464fb70d10ad301e28fa0330cad",
        trust_remote_code=True,
    ).eval()
    # Load the lazily initialized TorchScript artifacts before reporting readiness.
    with torch.inference_mode():
        model.transcribe([torch.zeros(16000)])

    def recognize(wav, language=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recording.wav"
            path.write_bytes(wav)
            (transcript,) = model.transcribe([str(path)])
        return transcript, transcript_language(transcript, language)

    return recognize


def load_indicconformer():
    import soundfile
    import torch
    from transformers import AutoModel

    model = AutoModel.from_pretrained(
        "ai4bharat/indic-conformer-600m-multilingual",
        revision="2a77d305038dfc502fd9464e7d028b90381976cb",
        trust_remote_code=True,
    )

    def recognize(wav, language):
        if REGISTRY.get(language, {}).get("asr") != "indicconformer":
            raise ValueError("Unsupported IndicConformer language.")
        samples, _ = soundfile.read(io.BytesIO(wav), dtype="float32")
        return model(torch.from_numpy(samples).unsqueeze(0), language, "ctc"), language

    return recognize


def load_tts():
    import soundfile
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    if __package__:
        from .speech_text import normalize_speech
    else:
        from speech_text import normalize_speech

    checkpoint = "ai4bharat/indic-parler-tts"
    model = ParlerTTSForConditionalGeneration.from_pretrained(checkpoint).eval()
    prompt_tokenizer = AutoTokenizer.from_pretrained(checkpoint)
    description_tokenizer = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    descriptions = {
        language: description_tokenizer(
            f"{settings.get('speaker', 'The speaker')} speaks clearly at a moderate pace. "
            "The recording has no background noise.",
            return_tensors="pt",
        )
        for language, settings in REGISTRY.items()
    }

    def synthesize(text, language):
        description = descriptions[language]
        prompt = prompt_tokenizer(normalize_speech(text, language), return_tensors="pt")
        samples = model.generate(
            input_ids=description.input_ids,
            attention_mask=description.attention_mask,
            prompt_input_ids=prompt.input_ids,
            prompt_attention_mask=prompt.attention_mask,
        )[0]
        output = io.BytesIO()
        soundfile.write(output, samples.float().cpu().numpy(), model.config.sampling_rate, format="WAV", subtype="PCM_16")
        return output.getvalue()

    return synthesize


def main(stage, output):
    def send(data):
        print(json.dumps(data), file=output, flush=True)

    try:
        import torch

        torch.set_num_threads(4)
        loaders = {"stt": lambda: load_stt(torch), "indicconformer": load_indicconformer, "tts": load_tts}
        work = loaders[stage]()
    except Exception as exc:
        traceback.print_exc()
        detail = next(iter(str(exc).strip().splitlines()), "model setup failed")
        send({"error": f"{type(exc).__name__}: {detail}"})
        return

    send({"ready": True})
    for line in sys.stdin:
        try:
            payload = json.loads(line)
            with torch.inference_mode():
                if stage != "tts":
                    text, language = work(base64.b64decode(payload["audio"], validate=True), payload.get("language"))
                    result = {"text": text, "language": language}
                else:
                    wav = work(payload["text"], payload["language"])
                    result = {"audio": base64.b64encode(wav).decode()}
            send(result)
        except Exception:
            traceback.print_exc()
            send({"error": "Model inference failed. See the speech worker logs."})


if __name__ == "__main__":
    (stage,) = sys.argv[1:]
    if stage not in {"stt", "indicconformer", "tts"}:
        raise SystemExit("Unknown speech stage.")
    # Keep model logs away from the JSON protocol.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8") as protocol:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        main(stage, protocol)
