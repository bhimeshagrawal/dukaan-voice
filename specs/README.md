# DukaanVoice finale specs

These specs define the features we are building for the hackathon finale. We work spec-first:

1. **Draft.** Write the spec: behaviour, examples, data and API changes, and acceptance tests.
2. **Review.** The team agrees on the spec and answers its open questions. Status becomes **Approved**.
3. **Build.** Implement against the requirement IDs. Each test names the requirement it covers, e.g. `test_bill_7_server_computes_total`.
4. **Done.** Every acceptance test passes, the demo phrases work against the live model, and status becomes **Implemented**.

## Specs

| # | Spec | Status | Demo moment |
|---|---|---|---|
| 01 | [Multi-item bills with price memory](01-multi-item-bills.md) | Implemented | "Ramesh 2 kilo chawal, 1 kilo dal aur 2 doodh le gaya" → itemized bill with a total |
| 02 | [Undo the last entry](02-undo-last-entry.md) | Implemented (voice and tap) | "Pichli entry hatao" → entry removed, balance restored |
| 03 | [WhatsApp statement](03-whatsapp-statement.md) | Approved | "Ramesh ko hisaab bhejo" → itemized dues ready to send on WhatsApp |
| 04 | [Spoken daily summary](04-daily-summary.md) | Approved | "Aaj ka hisaab" → today's totals and the top dues, spoken aloud |
| 05 | [Saved voice recordings](05-voice-recordings.md) | Partly implemented | Tap an entry → hear exactly what was said; failed commands wait in "Needs review"; customers open a private link to see and hear their own entries |

Build order: **01 → 02 → 05 → 04 → 03**. Spec 03's customer link (WA-15) is built with spec 05. Spec 01 changes the data model that the others read. Spec 05 changes the command pipeline, so it goes in before the read-only features. Spec 03 depends on the item lines from spec 01 to be impressive.

## Principles every spec must keep

These are what make DukaanVoice trustworthy. A spec that breaks one needs an explicit, agreed exception.

| ID | Principle |
|---|---|
| P1 | **Every entry can be checked and undone.** *Changed 12 Dec 2026:* entries now save as soon as they're understood (no spoken yes, `AUTO_SAVE=on`). Each one carries the shopkeeper's own recording, and a wrong entry is removed by voice ("pichli entry hatao") or a Remove tap. A bill with an unknown rate still asks for it first. `AUTO_SAVE=off` restores the read-back and yes. |
| P2 | **The AI never does arithmetic.** The model extracts what was said. The server computes every total, balance and conversion. |
| P3 | **Refuse instead of guessing.** Missing or conflicting values produce a clear "please repeat", never an invented value. |
| P4 | **Exact money.** Store money as integer paise. Round only at clearly defined points (see each spec). |
| P5 | **Common phrases work without the AI.** The phrases in each spec's demo script resolve locally where practical, so the demo survives Groq rate limits. |
| P6 | **Works without a key.** Every feature has a Sample-mode path that runs without `GROQ_API_KEY`. |
| P7 | **Existing ledgers keep working.** Schema changes migrate existing PostgreSQL tables in place, without data loss. |
| P8 | **History is never silently rewritten.** Removing an entry marks it as removed and keeps it visible. |

## Conventions

- **Requirement keywords.** **MUST** means required for the finale. **SHOULD** means build it if time allows. **LATER** means out of scope for the finale and listed so nobody builds it by accident.
- **Languages.** Every voice feature MUST work in Hinglish, Hindi (Devanagari) and English. Awadhi SHOULD work through the model. Each spec lists the phrases we test.
- **Replies.** The interface supports English, Hindi, Tamil, and Telugu. Spoken replies use Hindi or English based on the transcript.
- **Tests.** Unit tests mock Groq (see `tests/`). A short live check against the real model runs before marking a spec Implemented.

## Current system (baseline)

- `entries` table: one row per confirmed credit or payment (`kind`, `customer`, `customer_key`, `paise`).
- `drafts` table: at most one pending entry per ledger scope, confirmed with yes, corrected with no, or cancelled.
- Intents: `credit`, `payment`, `settle`, `balance`. During a draft: `yes`, `no`, `cancel`, `amount`, `customer`.
- Balance = credits minus payments, computed in SQL.
- API: `GET /api/config`, `GET /api/ledger`, `POST /api/command` (audio or sample).
