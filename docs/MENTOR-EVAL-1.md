# DukaanVoice: mentor evaluation 1

**Goal:** the mentor leaves thinking "this team built a real product, not a demo."
**Format:** about 10 minutes. 1 minute of story, 6 minutes of live flows, 2 minutes of startup (impact and GTM), then questions.
**Rule for the room:** show, don't list. Every feature below has a spoken line you can say into the app.

---

## 0. Before you walk in (checklist)

- [ ] App running at http://127.0.0.1:8080, logged in to a **fresh demo account**, interface in हिन्दी.
- [ ] Rates pre-saved: chawal ₹60/kg, aloo ₹30/kg, gehun ₹40/kg, atta ₹30/kg. Leave **sabun** unsaved, so the rate question appears live.
- [ ] One customer (Ramesh) already has a WhatsApp number saved, and one (Sunita) doesn't.
  **Important:** while the app is waiting for a WhatsApp number, every other command is refused ("say the number, or say cancel"). The opening sentence shares Ramesh's bill, so if his number isn't saved, the app gets stuck asking for it. Save his number before the session, or say "रद्द करो" to get out.
- [ ] Phone or laptop mic tested in the room. Browser voice turned up.
- [ ] Backup: a second tab with a pre-filled ledger, plus a screen recording of the full run (in case the room is noisy).
- [ ] Deck open on slide 1 (`docs/deck/index.html`) for the opening and the architecture slides.

---

## 1. Opening: 60 seconds, start with the product

Don't introduce yourselves first. Tap the mic and say:

> 🎤 "रमेश 2 किलो चावल और 5 किलो आलू ले गया, लेकिन 100 ही दिए, और बिल व्हाट्सएप पर भेज दो"

Turn the screen to the mentor:

> "One sentence. It made an itemized bill, priced each item from this shop's rate chart, put ₹270 on Ramesh's khata, took off the ₹100 he paid, so ₹170 is still due, and opened WhatsApp with the bill. No typing. That's DukaanVoice: a khata you talk to."

Then the problem in 3 lines:

> "India has 1.4 crore+ kirana stores, and most run on udhaar written in a notebook. Khata apps exist, but they all need typing, and at 7 pm with four customers at the counter the shopkeeper has no free hands. So entries get skipped and every month ends in 'maine itna nahi liya tha'. The problem isn't a missing app. It's missing hands."

---

## 2. Everything we built (say the numbers, then prove them)

> "In this hackathon we built **25+ voice commands**, in **16 Indian languages**, on **four Indian AI models**, with **164 automated tests**. Let me show you the flows."

| Area | What works today |
|---|---|
| **Credit (udhaar)** | "Ramesh 500 le gaya", "रमेश ने 500 का उधार लिया", "Ramesh borrowed 500", all ways of speaking, including "लेकर गया है" |
| **Payments** | "Ramesh ne 200 diye", "रमेश 200 दे गया", "Ramesh se 200 liye", and "Ramesh ne poora hisaab chuka diya" (settles the full balance) |
| **Itemized bills** | Many items in one sentence, units (kg, gram, litre, packet, dozen, "dedh", "paav"), totals computed by the server in exact paise |
| **Bill + part payment** ⭐ | "…ले गया, लेकिन 200 ही दिए": the bill goes on credit and the payment is subtracted **in the same sentence** |
| **Rate chart** | "आज दाल एक सौ चालीस रुपये किलो बिकेगी" updates the rate. An unknown item makes the app ask once and remember the answer |
| **Unknown rate + part payment** | Asks the sabun rate and **keeps the part payment in mind** until the bill is saved |
| **Editing a pending bill** | "dal do kilo karo", "Parle-G hatao", "round off 500", "udhaar mein daalo" / "cash mein" |
| **Cash sales** | "2 kilo chawal cash mein": billing counter as well as khata |
| **Balance by voice** | "Ramesh ka kitna baaki hai?" The answer is spoken aloud |
| **Undo** | "Pichli entry hatao". The entry is struck through, **never deleted** (audit trail) |
| **Voice proof** ⭐ | ▶ on any entry plays the shopkeeper's own recording of that command. Failed commands are kept too |
| **WhatsApp bills** | "Ramesh ko bill bhejo", "व्हाट्सएप पर शेयर कर दो", "मैसेज कर दो", or mid-sentence. The first time, it asks for the number **by voice**, reads it back digit by digit, and saves it after "haan" |
| **Auto-save + undo** | Entries save instantly. An "Undo" toast appears for 10 minutes. Strict mode (`AUTO_SAVE=off`) reads every entry back first |
| **Accounts** | Sign-up and login, one ledger per shop, the language saved per account |
| **Customers** | Customer balances view, search, advance and due shown separately |
| **Manual entry** | A typed fallback form when voice isn't possible |
| **16 languages** | Interface in English, हिन्दी, বাংলা, தமிழ், తెలుగు, मराठी, ગુજરાતી, ಕನ್ನಡ, മലയാളം, ਪੰਜਾਬੀ, ଓଡ଼ିଆ, অসমীয়া, नेपाली, मैथिली, संस्कृतम्, سنڌي. Yes/no is understood in every script |
| **Spoken replies** | Amounts and dates spoken as words in the reply language (browser voice, or Indic Parler-TTS) |
| **Design** | Mobile-first, one big mic button, a frosted-glass interface, a bottom dock, and works on a cheap Android phone browser |

---

## 3. Live flows: 6 minutes (rehearse in this exact order)

Each flow says **what to say**, **what to point at**, and **the one line to land**.

### Flow 1. A full bill in one sentence (rate chart at work)
🎤 "रमेश 2 किलो चावल और 5 किलो आलू ले गया"
Point at the itemized card: ₹120 + ₹150 = ₹270.
> "The AI only understood the sentence. Our server did the pricing and the maths. **AI listens, code counts money.**"

### Flow 2. The rate it doesn't know
🎤 "सुनीता 2 साबुन ले गई" → the app asks "साबुन का दाम?" → 🎤 "40"
> "It asks once, saves the rate, and never asks again. The rate chart builds itself from normal use."

### Flow 3. Bill + part payment, including an unknown rate ⭐
🎤 "सुनीता 2 साबुन और 1 किलो चावल ले गई, लेकिन 50 ही दिए" (sabun is known now, so this saves straight away)
Point at the two entries: the bill (+) and the payment (−), with the balance remaining.
> "Real shops work like this: 'take it, pay what you can'. One sentence, two entries, the right balance."

### Flow 4. Today's rate, spoken naturally
🎤 "आज दाल एक सौ चालीस रुपये किलो बिकेगी"
Open the Rates tab.
> "Prices change every morning. They say it the way they'd tell a customer."

### Flow 5. Payment and balance, by voice
🎤 "रमेश ने 100 दिए" → 🎤 "रमेश का कितना बाकी है?"
> "It answers out loud, so the owner can tell the customer without looking down."

### Flow 6. Mistake? Undo by voice
🎤 "पिछली एंट्री हटाओ"
> "Struck through, not deleted. Nobody can quietly rewrite the khata."

### Flow 7. Proof for every entry ⭐ (slow down here)
Tap ▶ on Ramesh's bill.
> "When the customer says 'maine itna nahi liya', the owner presses play. That's their own voice, at the counter, with the time on it."

### Flow 8. WhatsApp bill, voice-first
🎤 "सुनीता को व्हाट्सएप पर मैसेज कर दो" → it asks for the number → say it digit by digit → it reads it back → 🎤 "हाँ" → WhatsApp opens with the bill.
> "The number is spoken, confirmed and remembered. Next time it's one sentence."

### Flow 9. Languages (10 seconds)
Switch the language picker to தமிழ் or বাংলা and show the interface change.
> "16 languages in the interface. Speech recognition runs on Indian models built for these languages."

**If the room is noisy:** flows 4, 6 and 8 are matched by our local rules without the model, so they're the safest to repeat.

---

## 4. How it works: 45 seconds, on the architecture slide

> "Tap the mic. The audio goes to our server. **SraVaani** from IISc turns speech into text (**IndicConformer** from AI4Bharat for Maithili and Sindhi). Then a **local fast-path** handles the everyday phrases instantly with no AI call: undo, share, yes/no, rates, part payments, phone numbers. Everything else goes to the language model (**BharatGen Param-1**, or **Qwen3** as a switchable option), which is only allowed to return structured fields. Our server checks every number against what was actually said, does all the maths in exact paise, and saves to **PostgreSQL** with the voice clip. The reply is spoken back with **Indic Parler-TTS**. All AI runs on our own machine. No OpenAI, no Google, no per-request bill."

Three trust rules (say them like a promise):
1. **The AI never does arithmetic.** The server computes every total, unit conversion and balance.
2. **It asks instead of guessing.** A number nobody said is rejected.
3. **Nothing is silently lost.** Every entry has its recording, and undo never deletes.

---

## 5. The startup: 2 minutes (impact + GTM, the part that makes us "undefeated")

### Who and why now
- **User:** an owner-operator kirana (1–2 people at the counter) who gives udhaar to regulars, keeps a paper khata, and speaks Hindi or Hinglish.
- **Market:** 1.4 crore+ kirana stores in India's general trade (DPIIT and ONDC, PIB, 12 June 2026). They already use WhatsApp and UPI daily. **Voice is the missing input.**
- **Why now:** Indian speech and language models (SraVaani, Param-1, IndicConformer) are now good enough, and small enough to run cheaply.

### Impact we will measure (pilot: 50–100 shops, 4–6 weeks)
| Metric | Target |
|---|---|
| Weekly active shops (4+ days a week) | **≥ 70%** |
| Credit sales recorded by voice | **≥ 80%** |
| Time to answer "how much does X owe?" | **50% faster** than the notebook |
| Entries that match what the owner meant | **≥ 95%** |

> "If shops record their udhaar, they recover it. Fewer forgotten entries and fewer arguments mean real money back in a shop that runs on 10–15% margins."

### Go-to-market
1. **Start in one dense market** (one Hindi-speaking mandi or colony). Kiranas copy what the shop next door uses.
2. **Distributors and wholesalers as the channel.** FMCG distributors visit the same 200–400 shops every week. Their salesman installs DukaanVoice in 2 minutes. The shop says one sentence and sees the bill.
3. **WhatsApp is the growth loop.** Every bill sent carries "Sent with DukaanVoice". Customers see it, and other shopkeepers ask about it.
4. **Free for a single shop. Paid tier** (about ₹99–199 a month): multiple counters, staff logins, payment reminders, a daily summary.
5. **Later:** with the shop's consent, a clean credit history helps the shop get **working-capital loans**. The ledger becomes a credit score for the uncredited.

**Why we can be cheap:** inference runs on our own hardware, so the cost per extra voice command is close to zero. Cloud-speech competitors pay for every command.

### Why not Khatabook or OkCredit?
> "They digitized the notebook but kept the typing. A mic button on their form isn't the same as a khata built around speech: whole orders, a rate chart, part payments, voice proof, and the AI never touching the maths. Their data model stores amounts, not items. Rebuilding it voice-first would break their existing app for millions of users. **We start where they can't easily follow: the busy counter.**"

---

## 6. Close: 15 seconds

> "Every kirana already runs on conversation. DukaanVoice is the first khata that listens. **बोलो, हिसाब हो गया।**"

Then ask for something specific (mentors like being asked):
1. "Would you push the distributor channel or a direct market launch first?"
2. "For noisy shops, is a voice proof plus undo enough, or should every entry need a spoken 'haan'?"
3. "Who should we talk to for the first 10 pilot shops?"

---

## 7. Questions they will ask (short answers)

| Question | Answer |
|---|---|
| "What if speech recognition mishears in a noisy shop?" | The transcript is on screen, numbers that weren't spoken are rejected, every entry has its recording, and undo is one sentence. Strict mode makes every entry read back first. |
| "Is a 7B model reliable for money?" | Not on its own, and we don't rely on it alone. It only extracts fields, the server checks every number, and the common phrases never reach it. |
| "How fast is it?" | Everyday commands (rules) answer straight after transcription. Model commands are slower on a laptop CPU, and a GPU cuts that. *(Time 3 commands before the session and quote real numbers.)* |
| "What's the moat?" | A voice-first data model (items, rates, part payments), Indian models running locally (cost and privacy), and voice proof on every entry. |
| "Business model?" | Freemium. A paid tier for multi-counter, staff and reminders, and later consented credit data for loans. |
| "How do you know it's correct?" | 164 automated tests against PostgreSQL, covering bills, rates, part payments, undo, WhatsApp, spoken numbers and recordings, with the AI models mocked out. |
| "What's the biggest risk?" | Trust. One wrong amount and the shopkeeper stops using it. Every design rule exists to protect that. |
| "What's next?" | A spoken end-of-day summary ("aaj ka hisaab"), a full WhatsApp statement, a private customer link, and voice in Tamil and Telugu. All are already specced in `specs/`. |

---

## 8. Facts to check before saying them

- **SraVaani "14 languages, trained on 430M".** Confirm what 430M counts (hours or parameters) and the exact language count from the model card.
- **The model in use:** the app currently defaults to `qwen3:8b`. If you say "Param-1" in the room, run the demo with `OLLAMA_MODEL` set to Param-1, or say "Param-1 or Qwen3, switchable".
- **Pricing (₹99–199) and the distributor channel** are your plan, not tested yet. Say "we plan to", not "we do".
