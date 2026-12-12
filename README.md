# DukaanVoice

DukaanVoice is a voice-operated customer credit ledger. Use the microphone to record credit, log payments, or check a balance. The app reads an entry back and saves it after spoken confirmation.

## Run with Docker Compose

1. Accept the access conditions on the [SraVaani-1.0](https://huggingface.co/ARTPARK-IISc/SraVaani-1.0) and [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) model pages using the same Hugging Face account.
2. Set `HF_TOKEN` in your local `.env` using a token with read access to both models. The defaults for the other settings are in [.env.example](.env.example).
3. Run `docker compose up --build` and open <http://localhost:8080> once the speech models have loaded. The first launch downloads both checkpoints and the Ollama command model.

Tap the microphone, allow access, and speak a command. Pause to hear the reply. The microphone resumes listening after playback. Tap Stop to end the conversation. Microphone access requires localhost or HTTPS.

SraVaani-1.0 handles speech recognition, Indic Parler-TTS speaks the replies, and Ollama interprets ledger commands. Replies support Hindi and English. The initial transcript’s script determines the reply language for the session. Model inference runs locally, and Docker volumes persist both the model cache and the ledger.

## Spoken numbers

Keep number normalization immediately before TTS tokenization. Spell out amounts, dates, percentages, and decimal digits in the reply language so the speech model receives the words to pronounce. Slash-separated dates use day-month-year. The ledger stores amounts as integer paise, and the UI formats amounts for display.
