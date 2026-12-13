# DukaanVoice

DukaanVoice is a voice-operated customer credit ledger. Use the microphone to record credit, log payments, or check a balance. The app saves complete entries automatically.

## Run with Docker Compose

1. Accept the access conditions on the [SraVaani-1.0](https://huggingface.co/ARTPARK-IISc/SraVaani-1.0) and [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) model pages using the same Hugging Face account.
2. Set `HF_TOKEN` in your local `.env` using a token with read access to both models. The defaults for the other settings are in [.env.example](.env.example).
3. Run `docker compose up --build` and open <http://localhost:8080> once the speech models have loaded. Select **Open ledger** or go directly to <http://localhost:8080/ledger>. The first launch downloads both checkpoints and the Ollama command model.

Tap the microphone, allow access, and speak a command. Tap again to finish recording and hear the reply. Tap the microphone again for the next command. Microphone access requires localhost or HTTPS. Use **Enter manually** to record a credit sale or payment when you cannot use the microphone.

SraVaani-1.0 handles speech recognition in most languages. To speak Maithili or Sindhi, choose that language in the app and accept the additional [IndicConformer model access terms](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) with the same account. The separate recognizer loads on first use; access or download failures do not prevent the rest of the app from starting.

Ollama interprets ledger commands. The default `OLLAMA_MODEL` is `qwen3:8b`. To use BharatGen Param-1-7B instead, whose model card lists all 16 languages, set `OLLAMA_MODEL=hf.co/arunmcops/Param-1-7B-GGUF:Q4_K_M` (a [Q4_K_M conversion](https://huggingface.co/arunmcops/Param-1-7B-GGUF)). The transcript’s script and the selected language determine the reply language. The browser uses an installed local voice when available; otherwise Indic Parler-TTS speaks the reply. The Parler model card describes Punjabi synthesis as unofficial, so prefer a local Punjabi voice where available. Model inference runs locally, and Docker volumes persist both the model cache and the ledger.

Param-1-7B is a pretrained base model. In live parser tests it classified a payment and a balance question as new credit. Use a test ledger when evaluating it.

## Develop with automatic updates

Run `docker compose up --watch` when starting the stack for development. If the stack is already running, use `docker compose watch dukaanvoice` in another terminal. Compose rebuilds and replaces the app container when frontend source, backend source, or the Dockerfile changes. Once the app finishes starting, refresh <http://localhost:8080> in your browser.

For instant browser updates while editing the frontend, keep the Docker stack running and start the Vite dev server with `npm --prefix frontend ci` followed by `npm --prefix frontend run dev`. Open <http://localhost:5173>. Vite reloads frontend changes and forwards API requests to the Docker backend. If you publish the backend on a different port, pass the same `PORT` to the Vite command.

## Test on your phone with ngrok

1. Copy your [ngrok authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) into `NGROK_AUTHTOKEN` in your local `.env`.
2. Run `docker compose up ngrok` and look for the `https://` URL in its logs.
3. Open that URL on your phone, choose **Open ledger**, and allow microphone access when prompted.

The ngrok URL is reachable over the internet. Press Ctrl+C to stop the tunnel when you finish.

## Shopkeeper accounts and interface language

Open the ledger to create an account with a username and password. Choose a language during signup, or change it from the header after signing in. The account's language applies to the home page and ledger and follows the shopkeeper across browsers and devices. Before signing in, the app uses the last language chosen in that browser, the browser's preferred supported language, or English.

The interface supports English, Hindi, Assamese, Bengali, Gujarati, Kannada, Maithili, Malayalam, Marathi, Nepali, Odia, Punjabi, Sanskrit, Sindhi, Tamil, and Telugu. Language changes affect display and speech routing, not stored amounts, original transcripts, or customer keys.

If you used the ledger before accounts were added, create your account in the same browser and on the same site address to bring over your existing entries, prices, drafts, and recordings. Other accounts start with their own ledger.

For an HTTPS deployment, set `SECURE_SESSION_COOKIE=on` to send the session cookie only over HTTPS.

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
python3 -m venv .venv && .venv/bin/pip install indic-numtowords==1.1.0 "psycopg[binary]==3.2.13"
TEST_DATABASE_URL=postgresql://dukaanvoice:<password>@127.0.0.1:5432/dukaanvoice_test \
  .venv/bin/python -m unittest discover -s backend/tests -t .
```

Create the test database first. The database tests create and drop a temporary schema per test. The tests mock the speech and command models, so they run without Ollama or a Hugging Face token.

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
Tables are created and upgraded automatically on start.

The app listens on `127.0.0.1` by default. Set `HOST` only inside a container whose port is published to localhost, as `compose.yaml` does.

## Saved recordings

Every voice command is saved with what was heard, in the ledger database (the `commands` table), so the shopkeeper can check it:

- **Before confirming:** the read-back card has **▶ Hear what you said**, which plays the latest recording for the pending entry.
- **Afterwards:** each saved entry has **▶ Play recording**, which plays the original command. Every command for that entry (the order, any "nahi" and corrections, and the "haan") stays linked to it.
- Failed commands are kept too, for review later.

The browser's compressed recording is stored (Opus/WebM in Chrome, about 2 KB a second), and the WAV is used only if no compressed clip arrives. Recordings are served only to the ledger that made them. Audio is deleted after `RECORDING_RETENTION_DAYS` (default 30); entries and transcripts stay. Set `SAVE_RECORDINGS=off` to stop saving.

## Saving and undo

With auto-save enabled, entries save as soon as the command can be understood with the required details, whether parsed by the local rules or the model. There is no routine confirmation. Saved voice entries show a recording you can replay.

- **Wrong entry?** Tap **Delete** on the save result, say "pichli entry hatao" (or "nahi, ye galat hai" within 10 minutes), or tap **Remove** in the history. It stays in the list, struck through, and stops counting in every balance.
- **Unknown rate:** a bill still asks "Sabun: what is the rate?" once, then saves.
- `AUTO_SAVE=off` shows a draft before saving. Say "haan" or tap **Save entry** after checking it.
