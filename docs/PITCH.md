# DukaanVoice: the pitch

## One-liner

**DukaanVoice is a khata you talk to.** The shopkeeper says the sale in Hindi, Hinglish or English, the way they would across the counter. DukaanVoice makes the itemized bill, updates the customer's udhaar, and sends the bill on WhatsApp. They never put down the weighing scale.

---

## The 3-minute pitch (spoken script)

### 1. Hook (15 s)

> "Ramesh 2 kilo chawal, 1 kilo arhar dal aur 2 packet doodh le gaya… aur bill WhatsApp pe bhej do."
>
> That's one sentence. In those few seconds DukaanVoice priced three items from the shop's rate chart, added them up, put ₹320 on Ramesh's account, and opened WhatsApp with his bill ready to send. Nobody typed anything.

### 2. The problem (30 s)

India has more than a crore kirana stores, and most of them still run on udhaar. The khata is a notebook, the calculator is the owner's head, and the record is whatever someone remembers.

The worst moment is the rush hour. Four customers are at the counter, one takes goods on credit and leaves, and the owner has to:
- stop serving,
- add up the items in their head,
- write it in the notebook, or open an app and type it.

Digital khata apps exist, but they're **tap-and-type**. They need two free hands and full attention, and a busy counter has neither. So entries get skipped, totals come out wrong, and customers argue: *"maine 500 nahi, 300 ka liya tha."*

### 3. The product, as a live demo (75 s)

Everything below works today:

| The owner says | DukaanVoice does |
|---|---|
| "Ramesh 2 kilo chawal, 1 kilo dal aur 2 doodh le gaya" | Itemized bill: each line priced from the rate chart, total computed, saved to Ramesh's khata |
| *(an item with no saved rate)* | Asks once, "Sabun: what is the rate?", then remembers the answer |
| "Aaj tamatar 40 rupaye kilo" | Updates today's rate |
| "Dal do kilo" / "Parle-G hatao" | Edits a line in the pending bill |
| "…cash mein" | Records a cash sale, so it also works as the billing counter |
| "Ramesh ne 500 diye" | Records the payment |
| "Ramesh ka kitna baaki hai?" | Speaks the balance aloud |
| "Pichli entry hatao" | Undoes the last entry. It stays visible, struck through |
| "Riya ko bill bhejo" | Opens WhatsApp with the bill. The first time, it asks for her number by voice, reads it back digit by digit, and saves it after a "haan" |
| *Tap ▶ on any entry* | Plays the shopkeeper's **own recording** of that command |

The last row is what settles disputes. When a customer says "maine itna nahi liya," the owner presses play.

### 4. Why voice comes first (20 s)

At the counter the owner's hands are busy weighing, packing and handing over change. Their eyes are on the customer, and their language is Hinglish. Voice is the only input that fits that moment. We didn't add voice to a ledger app. **The ledger is built around speaking.** The interface is one microphone button.

### 5. Why people can trust it (30 s)

Talking to an AI about money only works if the AI can't make up numbers. We built these rules into the system, and 124 automated tests enforce them:

1. **The AI never does arithmetic.** The model only pulls out what was said. The server computes every total, unit conversion (grams to kg, dozen to pieces) and balance.
2. **It asks instead of guessing.** If a quantity or rate the model returns wasn't actually spoken, it's rejected. If a value is missing, the app asks for it.
3. **Exact money.** Amounts are stored as integer paise, so there are no floating-point rupees.
4. **Every entry has proof and can be undone.** Each entry keeps the original voice clip. Undo marks an entry as removed and never deletes it, so history is never silently rewritten.
5. **Common phrases skip the AI entirely.** Undo, share, yes/no and rate changes are matched by local rules, so they're instant and predictable.

### 6. The moat: an Indian AI stack that runs locally (20 s)

- **Speech-to-text:** SraVaani-1.0 (ARTPARK, IISc)
- **Understanding:** BharatGen Param-1-7B (an Indian foundation model), running through Ollama
- **Voice replies:** Indic Parler-TTS (AI4Bharat), with the browser's voice as a fallback

**All model inference runs on our own machine.** A shop's customer list and credit book never go to a foreign cloud API, and there's no per-call AI cost to pass on to a shopkeeper who earns a thin margin.

The interface is available in English, हिन्दी, தமிழ் and తెలుగు. Voice works in Hindi and English today.

### 7. Impact and how we'll measure it (20 s)

Pilot: **50–100 neighbourhood shops for 4–6 weeks.** Success means:
- **Adoption:** at least 70% of shops use it 4 or more days a week in the last two weeks
- **Coverage:** at least 80% of credit transactions are recorded by voice
- **Speed:** time to answer "how much does X owe?" falls by at least 50%
- **Accuracy:** at least 95% of saved entries match what the owner meant

### 8. Close (10 s)

> Every kirana owner already runs their business by talking. DukaanVoice is the first khata that listens.
>
> **Bolo, aur hisaab ho gaya.** (Say it, and the accounts are done.)

---

## 30-second elevator version

> Crores of Indian shopkeepers keep udhaar in a notebook because khata apps need two free hands, and a busy counter never has them. DukaanVoice is a khata you talk to. Say "Ramesh 2 kilo chawal aur 1 dal le gaya" and it prices the items from your rate chart, totals the bill, updates Ramesh's account, and sends the bill on WhatsApp. The AI only listens. The server does all the maths, so totals are always exact, and every entry keeps your own voice recording as proof. It runs on Indian models (SraVaani, BharatGen Param-1, Indic Parler-TTS) entirely on local hardware, so a shop's data stays with the shop.

---

## Demo run sheet (rehearse in this order)

1. Open the ledger. It starts empty, and the interface is in Hindi.
2. "Chawal ka rate 60 rupaye kilo". The rate is saved.
3. "Ramesh 2 kilo chawal, 1 kilo dal aur 2 packet doodh le gaya". The app asks for the dal rate. Say "140". The bill is saved. **Pause on the itemized card.**
4. "Ramesh ka kitna baaki hai?". The balance is spoken aloud.
5. "Ramesh ne 100 diye". The balance goes down.
6. "Pichli entry hatao". The payment is struck through and the balance is restored.
7. Tap ▶ on the bill to play the original recording. **This is the dispute-proof moment.**
8. "Ramesh ko bill bhejo". Give the number by voice, hear the digit-by-digit read-back, say "haan", and WhatsApp opens.

Backup: if the room is noisy or the model is slow, steps 2, 6 and 8 still work because local rules handle them without the model. Keep a pre-seeded ledger ready.

---

## Questions judges will ask

**"What if speech recognition gets it wrong in a noisy shop?"**
Four safety nets. The transcript is shown on screen. Any number the model returns that wasn't spoken is rejected. Every entry has its recording. Undo is one sentence. Shops that want stricter control can turn on read-back with a spoken "haan" before every save (`AUTO_SAVE=off`).

**"Param-1-7B is a base model. Is it reliable?"**
Not on its own, and we don't depend on it alone. In our tests it sometimes mixed up payments and credit. That's why the server checks every number against the transcript, common phrases go through local rules, and every entry can be replayed and undone. The model is one component, and the safeguards around it are what make the product trustworthy.

**"How is this different from existing khata apps?"**
Those apps digitized the notebook but kept the typing. We removed the typing. On top of that: itemized bills from a spoken order, a rate chart that learns from use, voice-recorded proof for every entry, and Indian models running locally.

**"Business model?"**
Freemium for single shops, with a paid tier for multiple counters, staff accounts and reminders. Because inference is local, our cost per extra voice command is close to zero. Later, the ledger data can support credit scoring for small-business loans, but only with the shop's consent.

**"What's the biggest risk?"**
Trust. A few wrong amounts and a shopkeeper stops using it. Every design rule above exists to protect that trust.

---

## Roadmap (specced, not built yet)

- **"Aaj ka hisaab"** (spec 04): a spoken end-of-day summary with credit given, cash collected and the top dues
- **Full WhatsApp statement** (spec 03): everything a customer owes since their balance was last zero, not only the latest bill
- **Private customer link** (spec 05): customers see their own entries and hear the recordings behind them
- **"Needs review" queue** (spec 05): failed commands wait to be retried instead of being lost
- Voice in Tamil, Telugu and more languages (the interface already supports them)
