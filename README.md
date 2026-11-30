# DukaanVoice

**A voice-first credit ledger (udhaar khata) for kirana shops.**

Shop owners speak in Hindi, Awadhi, Hinglish or English to record credit, log payments and check what a customer owes. The app reads every entry back and saves it only after a spoken "yes".

> 🎤 *"Ramesh ko paanch hazaar ka udhaar diya"* → **Credit sale · Ramesh · ₹5,000. Sahi hai?** → *"Haan"* → **Saved · ₹5,000 due**

## Quick start (no API key needed)

You need **either** Docker **or** Python 3.11 or later. There are no other dependencies.

```sh
git clone https://github.com/bhimeshagrawal/dukaan-voice.git
cd dukaan-voice
```

**With Docker:**
```sh
docker compose up --build
```

**Without Docker:**
```sh
python3 app.py
```

Open **http://localhost:8080**.

Without a key the app opens in **Sample mode** and shows *"Groq API key not set"*. Sample mode uses buttons instead of the microphone, and runs the same ledger, confirmation and balance logic. You don't need a `.env` file.

### Try it in Sample mode
1. **Credit** sample → **Haan**. Ramesh owes ₹5,000.
2. **Payment** sample → **Nahi** → **Teen hazaar rupaye** → **Haan**. A ₹3,000 payment is saved.
3. **Balance** sample shows **₹2,000 due**.

## Enable live voice

Live voice needs a free [Groq API key](https://console.groq.com/keys).

**With Docker:**
```sh
cp .env.example .env
# Edit .env and set GROQ_API_KEY to your key
docker compose up --build
```

**Without Docker** (`app.py` does not read `.env`, so export the key in your shell):
```sh
export GROQ_API_KEY=your_key_here
python3 app.py
```

Open the page, allow microphone access, and tap the mic once to start and again to stop. The microphone only works on `localhost` or over HTTPS.

## What you can say

| Use case | Example phrases |
| --- | --- |
| **Credit** (customer takes goods) | "Ramesh ko paanch hazaar ka udhaar diya" · "Ramesh 500 lekar gaya" · "Ramesh paanch sau ka saamaan lai gaen" (Awadhi) · "Sunita took groceries worth 450 on credit" |
| **Payment** (customer pays) | "Ramesh 500 de gaya" · "Ramesh ne 500 jama kiye" · "Ramesh se 1000 mile" · "Ramesh 500 rupiya dai gaen" (Awadhi) · "Ramesh gave me 300 rupees" |
| **Paid in full** (amount comes from the ledger) | "Ramesh ne pura hisaab clear kar diya" · "Ramesh paid in full" |
| **Balance** | "Ramesh ka kitna baaki hai?" · "रमेस के केतना बाकी है?" (Awadhi) · "How much does Ramesh owe?" |

**Replying to a read-back:**

| Reply | Examples | Result |
| --- | --- | --- |
| Confirm | haan, yes, ji, theek hai, जी हाँ, ہاں, હા, ਹਾਂ | Saves the entry |
| Correct | nahi, no, galat, नहीं, ना | Then say the right amount ("teen hazaar rupaye") or name ("naam Suresh hai") |
| Discard | cancel, rehne do, radd karo | Deletes the unconfirmed entry |

Yes, no and cancel are recognised in 13 Indian languages and English.

## How it works

```
Browser mic ──► 16 kHz WAV ──► server ──► Groq Whisper (speech → text)
                                  │
                                  ├─► built-in rules for common phrases (instant, no AI call)
                                  └─► Groq gpt-oss-20b for everything else (structured JSON)
                                  │
                           server validates ──► draft ──► spoken "yes" ──► SQLite ledger
```

- **Nothing is saved without confirmation.** Every command creates a draft that is read back aloud and as text.
- **Balances are worked out, not guessed.** Each customer's balance is credits minus payments over confirmed entries. The AI never calculates money.
- **Exact amounts.** Money is stored as whole paise, so there are no rounding errors.
- **Refuses to guess.** A missing name, a missing amount, or two different amounts in one sentence gets "please repeat", not a guessed entry.
- **The key stays on the server.** The browser never sees the Groq key.
- **No dependencies.** It uses only the Python standard library and plain HTML, CSS and JavaScript, with no build step.

## Configuration

Every variable is optional. See [.env.example](.env.example).

| Variable | Purpose | Default |
| --- | --- | --- |
| `GROQ_API_KEY` | Enables live voice. Without it the app runs in Sample mode. | *(empty)* |
| `PORT` | Port the app is served on | `8080` |
| `DB_PATH` | SQLite file location | `data/ledger.sqlite3` locally, `/data/ledger.sqlite3` in Docker |

The ledger persists between restarts, in a Docker volume or in `data/` locally. Each browser profile gets its own ledger, and Sample and Live ledgers are kept separate.

## Run the tests

```sh
python3 -m unittest discover -s tests
```

The tests mock Groq, so they run without a key or a network connection.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Shows "Groq API key not set" | Expected without a key. Use Sample mode, or set `GROQ_API_KEY` (see above). |
| Mic button does nothing | Open the app on `http://localhost:8080`, not a LAN IP, and allow microphone access. |
| "Groq denied access" | The key is wrong or revoked. Create a new one in the Groq console. |
| "Rate limit" message | You hit the Groq free-tier limit. Wait about 10 seconds and try again. |
| Certificate errors behind a corporate proxy | Mount your trusted CA bundle into the container (see below). |
| Start with an empty ledger | Stop the app and delete `data/ledger.sqlite3`, or run `docker compose down -v` with Docker. |

**Corporate proxy / custom CA:** create an untracked `compose.override.yaml`. For example, on macOS:

```yaml
services:
  dukaanvoice:
    environment:
      SSL_CERT_FILE: /run/host-ca.pem
    volumes:
      - /private/etc/ssl/cert.pem:/run/host-ca.pem:ro
```

`docker compose logs --tail 50` shows each Groq call with its stage, attempt, duration and status. Keys, audio and transcripts are never logged.

## Project structure

```
app.py              Server: HTTP API, command parsing, Groq calls, SQLite ledger
public/             Web UI (index.html, app.js, style.css)
tests/              Unit tests (parsing, confirmations, balances, Groq errors)
.env.example        Template for optional environment variables
compose.yaml        Docker Compose setup (binds to localhost only)
DEMO.md             Demo walkthrough
```

## Submission materials

- [Pitch PDF](output/pdf/DukaanVoice-Round-2.pdf)
- [Demo script](DEMO.md)
