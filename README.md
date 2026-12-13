# DukaanVoice

DukaanVoice is a voice-operated customer credit ledger. Use the microphone to record credit, log payments, or check a balance. The app saves complete entries automatically.

## Run with Docker Compose

1. Accept the access conditions on the [SraVaani-1.0](https://huggingface.co/ARTPARK-IISc/SraVaani-1.0) and [Indic Parler-TTS](https://huggingface.co/ai4bharat/indic-parler-tts) model pages using the same Hugging Face account.
2. Set `HF_TOKEN` in your local `.env` using a token with read access to both models. The defaults for the other settings are in [.env.example](.env.example).
3. Run `docker compose up --build` and open <http://localhost:8080> once the speech models have loaded. Select **Open ledger** or go directly to <http://localhost:8080/ledger>. The first launch downloads both checkpoints and the Ollama command model.

Tap the microphone, allow access, and speak a command. Tap again to finish recording and hear the reply. Tap the microphone again for the next command. Microphone access requires localhost or HTTPS. Use **Enter manually** to record a credit sale or payment when you cannot use the microphone.

The three-model pipeline is **SraVaani-1.0** for speech recognition, **Gemma 4 E4B** via Ollama for interpreting transcripts that do not match a local command rule, and **Indic Parler-TTS** for server-side speech synthesis. The default `OLLAMA_MODEL` is Ollama’s `gemma4:e4b` tag. The transcript’s script and the selected language determine the reply language. The browser uses an installed local voice when available; otherwise Indic Parler-TTS speaks the reply. The Parler model card describes Punjabi synthesis as unofficial, so prefer a local Punjabi voice where available. Model inference runs locally, and Docker volumes persist both the model cache and the ledger.

The installed `gemma4:e4b` Ollama model occupies about 6.6 GB. The exact download size can change with the Ollama tag revision.

## Demo walkthrough

Before a full-pipeline demo, check that `docker compose exec ollama ollama list` shows `gemma4:e4b` and that the app logs report both speech workers ready. Sign in to a fresh test ledger and open **Voice**. These walkthrough commands use local parsing with auto-save enabled. The verification run below also exercised Gemma fallback with longer balance questions in English, Hindi, and Hinglish. For faster spoken replies, demo with a browser that has a local voice installed for the chosen language.

**Hindi — rate, bill, and repayment**

1. **“आज बासमती चावल पचास रुपये किलो”** — saves the basmati rate at ₹50/kg, separate from plain rice.
2. **“रिया दो किलो बासमती चावल ले गई”** — saves a ₹100 itemized credit bill.
3. **“रिया पचास रुपये वापस दे गई”** — records a ₹50 repayment and leaves ₹50 due.
4. **“रिया का कितना बाकी है?”** — reads the ₹50 balance without adding an entry.

**English — credit and balance**

1. **“Sam took three hundred rupees.”** — saves ₹300 in credit.
2. **“Sam paid one hundred rupees.”** — records a ₹100 repayment and leaves ₹200 due.
3. **“What is Sam’s balance?”** — reads the ₹200 balance without adding an entry.

**English — stock intake and batch rates**

1. **“Stock received. Two kilos of rice and three packets of soap.”** — records both quantities against the shop. Open **Rates** and look under **Stock received**.
2. **“Update rates. Rice fifty rupees per kilo and milk twenty-five rupees per litre.”** — saves both selling rates in one update.

Open **Ledger** to inspect the two entries or replay a voice clip, and **Rates** to show the saved price. To demonstrate WhatsApp, open a bill's share dialog with test data; the app prepares the message, but WhatsApp sends it only if you tap Send there.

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

The interface and voice pipeline use the same **14 languages total**: English, Hindi, Assamese, Bengali, Gujarati, Kannada, Malayalam, Marathi, Nepali, Odia, Punjabi, Sanskrit, Tamil, and Telugu. Language changes affect display and speech routing, not stored amounts, original transcripts, or customer keys. Accounts previously set to Maithili or Sindhi move to English on upgrade; their ledger and sign-in sessions are preserved.

If you used the ledger before accounts were added, create your account in the same browser and on the same site address to bring over your existing entries, prices, drafts, and recordings. Other accounts start with their own ledger.

For an HTTPS deployment, set `SECURE_SESSION_COOKIE=on` to send the session cookie only over HTTPS.

## Spoken numbers

Keep number normalization immediately before TTS tokenization. Spell out amounts, dates, percentages, and decimal digits in the reply language so the speech model receives the words to pronounce. Slash-separated dates use day-month-year. The ledger stores amounts as integer paise, and the UI formats amounts for display.

## Itemized bills and the rate chart

Speak a whole order, for example "Ramesh 2 kilo chawal, 1 kilo arhar dal aur 2 packet doodh le gaya". The command model lists the items it heard. The server prices them from the shop's rate chart, converts units (g → kg, dozen → pieces) and computes every total in [backend/bills.py](backend/bills.py). Any quantity or rate the model returns that wasn't spoken is refused.

- **New items:** the app asks for each missing rate in turn and remembers the answers when it saves the bill. Name an item to give its rate out of order.
- **Set a rate directly:** "Chawal ka rate 65 rupaye kilo", or announce today's price: "aloo 5rs kilo k hisab se aaj bechunga", "aaj tamatar 40 rupaye kilo". The app saves the rate automatically.
- **Receive stock without a customer:** "Add stock two kilos of rice and three packets of soap." The **Rates** page shows the total quantities received. For batch prices, say "Update rates rice 50 rupees per kilo and soap 25 rupees a piece." A stock intake can also include selling rates after the quantities.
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

### Final localhost verification

On 13 December 2026, the QA build ran on localhost with SraVaani-1.0, `gemma4:e4b`, and Indic Parler-TTS. The recorded-audio checks used disposable shop accounts and covered English, Hindi, and Hinglish.

| Check | Result | Coverage |
|---|---|---|
| Backend regression suite | 184 passed | Ledger and account isolation, itemized billing, strict confirmation, inventory, replay protection, and speech handling |
| Core localhost voice checks | 20 passed | Credit, repayment, undo, Gemma balance queries, several missing rates, recording playback, WhatsApp number confirmation, and Hindi server speech |
| Inventory, noise, and missing-word checks | 14 passed | Two-item stock intake, batch rates, recordings with added noise, omitted words, and rejection of incomplete updates |

The bill with two missing rates saved ₹140 in credit and ₹50 in payment, leaving ₹90 due. The browser showed both saved stock quantities, 2 kg of rice and 3 packets of soap. Earlier regional speech-recognition cases remain open outside the three languages exercised in this run.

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
- **Unknown rates:** a bill stays pending until all its items have rates.
- `AUTO_SAVE=off` shows a draft before saving. Say "haan" or tap **Save entry** after checking it.
