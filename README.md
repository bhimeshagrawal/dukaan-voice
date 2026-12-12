# DukaanVoice

DukaanVoice is a voice-operated customer credit ledger. Use the microphone to record credit, log payments, or check a balance. The app saves complete entries automatically.

## Run with Docker Compose

1. Accept the access conditions on the [SraVaani-1.0](https://huggingface.co/ARTPARK-IISc/SraVaani-1.0) and [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) model pages using the same Hugging Face account.
2. Set `HF_TOKEN` in your local `.env` using a token with read access to both models. The defaults for the other settings are in [.env.example](.env.example).
3. Run `docker compose up --build` and open <http://localhost:8080> once the speech models have loaded. Select **Open ledger** or go directly to <http://localhost:8080/ledger>. The first launch downloads both checkpoints and the Ollama command model.

Tap the microphone, allow access, and speak a command. Tap again to finish recording and hear the reply. Tap the microphone again for the next command. Microphone access requires localhost or HTTPS.

SraVaani-1.0 handles speech recognition and Ollama interprets ledger commands. The browser uses an installed voice for spoken replies when it has one in the reply language. Indic Parler-TTS generates the reply when browser speech is unavailable. Replies support Hindi and English. The transcript’s script determines the reply language. Model inference runs locally, and Docker volumes persist both the model cache and the ledger.

## Interface language

Choose English, हिन्दी, தமிழ், or తెలుగు from the header on the home page or ledger. The app initially uses the browser’s preferred supported language, with English as the fallback. A selection applies immediately and is saved in that browser. Voice commands and spoken replies support Hindi and English.

## Spoken numbers

Keep number normalization immediately before TTS tokenization. Spell out amounts, dates, percentages, and decimal digits in the reply language so the speech model receives the words to pronounce. Slash-separated dates use day-month-year. The ledger stores amounts as integer paise, and the UI formats amounts for display.

## Itemized bills and the rate chart

Speak a whole order, for example "Ramesh 2 kilo chawal, 1 kilo arhar dal aur 2 packet doodh le gaya". The command model lists the items it heard. The server prices them from the shop's rate chart, converts units (g → kg, dozen → pieces) and computes every total in [backend/bills.py](backend/bills.py). Any quantity or rate the model returns that wasn't spoken is refused.

- **New item:** the app asks "Sabun: what is the rate?" and remembers the answer when it saves the bill.
- **Set a rate directly:** "Chawal ka rate 65 rupaye kilo", or announce today's price: "aloo 5rs kilo k hisab se aaj bechunga", "aaj tamatar 40 rupaye kilo". The app saves the rate automatically.
- **Rates from orders:** a rate said inside an order, or given when the app asks, is saved with the bill and used for later bills.
- **Edit a pending bill:** say "dal do kilo", "chawal 65 ka", or "Parle-G hatao" while the app is still waiting for a rate. With spoken confirmation enabled, you can also edit or round off a complete bill before saving it.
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

## Saved recordings

Every voice command is saved with what was heard, in the ledger database (the `commands` table), so the shopkeeper can check it:

- **Before confirming:** the read-back card has **▶ Hear what you said**, which plays the latest recording for the pending entry.
- **Afterwards:** each saved entry has **▶ Play recording**, which plays the original command. Every command for that entry (the order, any "nahi" and corrections, and the "haan") stays linked to it.
- Failed commands are kept too, for review later.

The browser's compressed recording is stored (Opus/WebM in Chrome, about 2 KB a second), and the WAV is used only if no compressed clip arrives. Recordings are served only to the ledger that made them. Audio is deleted after `RECORDING_RETENTION_DAYS` (default 30); entries and transcripts stay. Set `SAVE_RECORDINGS=off` to stop saving.

## Saving and undo

Entries save **as soon as they're understood**: there's no "haan" for each one. The app says "बही में दर्ज हो गया" and shows the entry with **▶ Play recording**, so the shopkeeper can hear exactly what they said.

- **Wrong entry?** Say "pichli entry hatao" (or "nahi, ye galat hai" within 10 minutes), or tap **Remove** on it. It stays in the list, struck through, and stops counting in every balance.
- **Unknown rate:** a bill still asks "Sabun: what is the rate?" once, then saves.
- `AUTO_SAVE=off` brings back the read-back and spoken yes before every entry.
