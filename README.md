# DukaanVoice

DukaanVoice is a voice-first credit ledger for owner-operated kirana shops. Speak in Hinglish to record a credit sale, log a repayment, or ask how much a customer owes. The app reads back the customer and amount and writes the entry after a spoken confirmation.

## Start without keys

```sh
docker compose up --build
```

Open **http://localhost:8080**. The main screen opens in **Sample mode**. Choose a credit sale and confirm it. Choose a payment, correct the amount to 3,000 rupees, confirm it, and ask for the balance. One pass on a fresh ledger gives **₹2,000 outstanding**. The sample buttons supply fixed transcripts so judges can exercise the same ledger logic without credentials. Sample and live ledgers are independent.

## Enable live voice

Use `.env.example` as a template and set `OPENAI_API_KEY` in `.env`, then run `docker compose up --build`. The key must belong to an OpenAI API project with billing enabled. [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart)

Open the page in a browser with microphone support, allow access, and tap the mic once to record and again to finish. For each read-back, tap again and say **haan** to save, **nahi** to correct a single field, or **cancel** to discard the draft. The app will read the revised entry back for confirmation.

| Environment variable | Purpose | Default |
| --- | --- | --- |
| `OPENAI_API_KEY` | OpenAI transcription and command interpretation | Empty |
| `PORT` | Host port for the web app | `8080` |
| `DB_PATH` | SQLite file path inside the container | `/data/ledger.sqlite3` |

The API key stays on the server. The browser records and converts audio to a mono 16 kHz WAV. OpenAI's `gpt-4o-mini-transcribe` transcribes the recording, and `gpt-4.1-mini` extracts a structured command when the server cannot resolve the wording directly. The server validates the command, stores pending drafts separately, and uses integer paise for confirmed entries and balances. Browser speech synthesis prefers a Hindi voice when available and falls back to English. Every reply also appears as text. SQLite persists in a named volume and the same browser profile keeps the same ledger identity.

For local development without containers, run `python3 app.py` with Python 3.11 or later. It uses `data/ledger.sqlite3` by default. Export `OPENAI_API_KEY` in the shell for live mode. The standalone server binds on port 8080 by default.

## Submission materials

- [Pitch PDF](output/pdf/DukaanVoice-Round-2.pdf)
- [Demo script](DEMO.md)
