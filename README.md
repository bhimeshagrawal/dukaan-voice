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

## Itemized bills and the rate chart

Speak a whole order, for example "Ramesh 2 kilo chawal, 1 kilo arhar dal aur 2 packet doodh le gaya". The command model lists the items it heard. The server prices them from the shop's rate chart, converts units (g → kg, dozen → pieces) and computes every total in [backend/bills.py](backend/bills.py). Any quantity or rate the model returns that wasn't spoken is refused.

- **New item:** the app asks "Sabun: what is the rate?" and remembers the answer once the bill is confirmed.
- **Set a rate directly:** "Chawal ka rate 65 rupaye kilo", confirmed with a spoken yes.
- **Edit before confirming:** "dal do kilo", "chawal 65 ka", "Parle-G hatao", "aur 1 sabun", or round off with "320 kar do".
- **Cash sales:** "…cash mein" records the sale without changing any balance.

See [specs/](specs/) for the full requirements.

## Run the tests

```sh
python3 -m venv .venv && .venv/bin/pip install indic-numtowords==1.1.0
.venv/bin/python -m unittest discover -s backend/tests -t .
```

The tests mock the speech and command models, so they run without Docker, Ollama or a Hugging Face token.

## Database

The ledger is stored in **PostgreSQL**.

- **Docker Compose** starts a `postgres` service for you. Set `POSTGRES_PASSWORD` in `.env` first (letters, digits, `-` and `_`); Compose refuses to start without it. The database publishes no port, so only the app can reach it.
- **Without Docker**, point the app at any Postgres with `DATABASE_URL`, for example a local Homebrew install:
  ```sh
  brew install postgresql@17 && brew services start postgresql@17
  createuser --pwprompt dukaanvoice && createdb -O dukaanvoice dukaanvoice
  # .env
  DATABASE_URL=postgresql://dukaanvoice:<password>@127.0.0.1:5432/dukaanvoice
  ```
- With no `DATABASE_URL`, the app falls back to a SQLite file (`DB_PATH`) so it still starts with zero setup.

Tables are created and upgraded automatically on start. To run the tests on Postgres as well:

```sh
TEST_DATABASE_URL=postgresql://dukaanvoice:<password>@127.0.0.1:5432/dukaanvoice \
  .venv/bin/python -m unittest discover -s backend/tests -t .
```

The app listens on `127.0.0.1` by default. Set `HOST` only inside a container whose port is published to localhost, as `compose.yaml` does.
