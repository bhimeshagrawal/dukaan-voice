# DukaanVoice: mentor session script

No slides. This is a conversation with a live demo, and it takes about 5 minutes.

## Opening: start with the demo, not an introduction (30 sec)

Have the ledger open. Before saying anything else, tap the mic:

> 🎤 "Ramesh 2 kilo chawal, 1 kilo dal aur 2 packet doodh le gaya."

Turn the screen toward them.

> "That was one sentence. It made an itemized bill, priced every item from my rate chart, did the total, and put it on Ramesh's khata. I didn't touch a keyboard. This is DukaanVoice, a khata you talk to."

## The problem (45 sec)

> "Think of your local kirana shop at 7 in the evening. Four customers at the counter. One of them, Ramesh, takes his groceries on udhaar and leaves. Right now the shopkeeper has three bad choices. Remember it and hope. Stop serving, add it up in their head and write it in the notebook. Or open a khata app and type it in.
>
> Khata apps exist, but they all need typing. At the counter the shopkeeper's hands are weighing rice and handing over change, and their eyes are on the customer. So entries get skipped, totals come out wrong, and at the end of the month there's an argument: 'maine itna nahi liya tha.'
>
> The problem isn't that the shopkeeper has no app. It's that they have no free hands."

## Why voice is the answer (20 sec)

> "The shopkeeper already runs the whole shop by talking, in Hinglish, while doing three other things. So we didn't add a voice button to a ledger app. We built the ledger around speaking. The whole interface is basically one mic button."

## Live demo: the features (2 min)

1. **A rate the app doesn't know yet.** 🎤 "Sunita 1 sabun aur 2 Parle-G le gayi". "It doesn't know the price of sabun, so it asks me once. I answer, and it remembers the rate for every bill after this."
2. **Changing a rate the way they'd say it.** 🎤 "Aaj tamatar 40 rupaye kilo". "Prices change every day. They say it like this, and the rate chart updates."
3. **Payment and balance.** 🎤 "Ramesh ne 100 diye", then 🎤 "Ramesh ka kitna baaki hai?". "It says the balance out loud, so the owner can answer the customer without looking down."
4. **Fixing a mistake.** 🎤 "Pichli entry hatao". "One sentence undoes it. The entry isn't deleted, though. It stays on the list, struck through, so nobody can quietly rewrite history."
5. **Proof for every entry ⭐ (slow down here).** Tap ▶ on Ramesh's bill and the original recording plays. "This is my favourite part. Every entry keeps the shopkeeper's own voice. When a customer says 'maine itna nahi liya,' the owner just presses play."
6. **The bill on WhatsApp.** 🎤 "Ramesh ko bill bhejo". "The first time, it asks for his number by voice and reads it back digit by digit. I say 'haan', and WhatsApp opens with the bill ready to send. After that it remembers the number."

## What makes it different (60 sec)

> "There are three things nobody else is doing together.
>
> **One: the AI never does the maths.** If you let a language model add up money, it will eventually invent a number. In our system the AI only listens and pulls out what was said. Our own code calculates every total, every gram-to-kilo conversion and every balance. If the AI returns a quantity or price that wasn't actually spoken, we reject it and ask again.
>
> **Two: proof by voice.** Recording every entry turns it from a number on a screen into evidence.
>
> **Three: Indian AI that runs on our own machine.** Speech recognition is SraVaani from IISc, understanding is BharatGen's Param-1, and the voice is AI4Bharat's Indic Parler-TTS. None of it calls OpenAI or Google. A shop's credit book stays with the shop, and there's no per-request AI bill."

## Where we need your help (30 sec)

1. **Noisy shops.** Our safety nets are the visible transcript, the recordings and undo. Is that enough, or should every entry need a spoken confirmation?
2. **What to build next:** a spoken end-of-day summary ("aaj ka hisaab"), or a full statement the customer can see on WhatsApp?
3. **The pilot.** We're planning 50 to 100 shops for 4 to 6 weeks. How would you get the first 10?

## Close (10 sec)

> "Every shopkeeper already runs their business by talking. DukaanVoice is the first khata that listens. Bolo, aur hisaab ho gaya." (Say it, and the accounts are done.)

---

## If they ask: "How is this different from Khatabook, and why can't they do the same?"

> "Khatabook could add a mic button tomorrow. But a mic that fills in their existing form isn't the same as a khata built around speech: one that understands a whole order, knows the shop's prices, refuses to guess with money, and keeps the shopkeeper's voice as proof. Our edge isn't that nobody else can do voice. It's that we built it voice-first from day one, and we're focused on the one moment they don't handle: the busy counter."

Why it's hard for them:
- **Their data model stores amounts, not items.** Itemized bills need a rate chart, units and unit conversion.
- **Voice that's good enough to trust is the hard part, not the mic button.**
- **Cloud speech and AI calls cost money on every request** for a free app with millions of users.
- **Their app and their users already exist.** Rebuilding it around voice risks breaking things for those users.

---

## If they ask: "How does it actually work, end to end?"

### 30-second answer

> "Five steps. The browser records the shopkeeper's voice. SraVaani, the IISc speech model, turns it into text. Then we decide what the text means. Common phrases like 'pichli entry hatao' or 'bill bhejo' are matched by our own rules, instantly, with no AI. For everything else, BharatGen's Param-1 model pulls out structured data: the customer, the items and the quantities. It never computes anything. Then our server checks every number against what was actually said, prices each item from the shop's rate chart, does all the maths in exact paise, and saves to Postgres along with the voice clip. Finally the reply is spoken back in Hindi or English. All of the AI runs on our own machine."

### The full flow, with one example

Example: 🎤 *"Ramesh 2 kilo chawal aur 1 kilo dal le gaya"*

| # | Step | What happens | Where in the code |
|---|---|---|---|
| 1 | **Capture** | The browser records with the mic. It makes a 16 kHz mono WAV for the speech model and also keeps the small compressed clip (about 2 KB/s) for playback. | `frontend/src/features/voice/recording.js` |
| 2 | **Speech to text** | The server checks the audio (between 0.1 s and 30 s, correct format). SraVaani-1.0 transcribes it and detects the language. The model stays loaded in its own process, so there's no startup delay per command. | `backend/voice.py`, `backend/speech_stacks.py` |
| 3a | **Understanding: rules first** | Undo, share on WhatsApp, yes/no, rate changes, phone numbers, Hinglish units (dedh, paav, darjan) and Devanagari spelling variants are matched by local rules. This is instant and needs no AI. | `backend/local_rules.py`, `backend/bills.py` |
| 3b | **Understanding: model when needed** | Anything the rules don't cover goes to Param-1-7B (via Ollama) with a strict JSON schema. The model can only return fields like `intent`, `customer`, `items` and `quantity`, and it's given the shop's known customers and items as context. | `backend/commands.py` |
| 4 | **Verify** | Every quantity and rate the model returns is checked against the numbers actually in the transcript. If the model "heard" a number nobody said, it's rejected with "please repeat". | `bills.numbers_were_spoken` |
| 5 | **Compute** | The server prices each line from the rate chart, converts units (g→kg, dozen→pieces) and computes the totals in integer paise. If an item has no rate, it asks "Dal: what is the rate?" once and saves the answer. | `backend/bills.py` |
| 6 | **Save** | The entry, its item lines and the voice clip are stored in PostgreSQL. Balances are calculated from entries in SQL, and removed entries are excluded. Even failed commands keep their recording for later review. | `backend/app.py`, `backend/recordings.py` |
| 7 | **Reply** | Amounts and dates are spelled out as words in the reply language, then spoken by the browser's Indian voice, or by Indic Parler-TTS if the browser doesn't have one. | `backend/speech_text.py`, `frontend/src/features/voice/playback.js` |

On screen: an itemized card (Chawal 2 kg × ₹60 = ₹120, Dal 1 kg × ₹140 = ₹140, **Total ₹260**) with ▶ Play recording, and Ramesh's balance updated.

**The one line to remember:**

> "AI for listening, rules and code for money. The model understands the sentence. It never touches a rupee."

### Follow-up questions

**"Why not just use GPT or Whisper?"**
Three reasons. Indian models handle Hinglish and Indian names better. A shop's credit data shouldn't go to a foreign cloud. And local inference has no per-request cost. Our first version used Whisper on Groq's cloud. We moved to Indian models that run locally.

**"How fast is it?"**
Rule-based commands resolve as soon as the speech is transcribed. Commands that go to the model take longer on a laptop CPU, and a GPU or a hosted model would reduce that. *(Measure real timings before the session and quote those.)*

**"What if two people use it at once, or the same shop is open on two phones?"**
Each shop has its own account and ledger. Each command checks that the pending entry hasn't changed in the meantime and locks the shop's ledger while it saves, so a second tab can't overwrite the first.

**"How do you know it's correct?"**
124 automated tests run against Postgres. They cover bills, rates, undo, WhatsApp sharing, spoken numbers and recordings, with the AI models mocked out so the logic is tested on its own.

**"Stack?"**
React and Vite on the frontend, a Python server, PostgreSQL, and Ollama for Param-1. SraVaani and Parler-TTS run in their own worker processes. Everything starts with one `docker compose up`.
