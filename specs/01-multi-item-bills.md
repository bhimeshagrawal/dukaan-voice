# Spec 01 · Multi-item bills with price memory

**Status:** Implemented · **Depends on:** nothing · **Blocks:** 02, 03, 04, 05

## Problem

A customer rarely buys one thing. They ask for rice, dal, milk and biscuits together. Today the owner must add the prices up in their head and speak one total, which is exactly the slow, error-prone step we want to remove.

## Goal

The owner speaks the whole order once. The app lists each item, prices it from a remembered price list, computes the total on the server, and reads it back for confirmation.

```
🎤 "Ramesh 2 kilo chawal, 1 kilo arhar dal, 2 packet doodh aur 1 Parle-G le gaya"

Ramesh · udhaar
  Chawal       2 kg   × ₹60/kg   = ₹120
  Arhar dal    1 kg   × ₹140/kg  = ₹140
  Doodh        2 pkt  × ₹30/pkt  = ₹60
  Parle-G      1 pc   × ₹10/pc   = ₹10
  Total                            ₹330   Sahi hai?
```

## User stories

1. As an owner, I say a full order in one sentence and get an itemized total without doing maths.
2. As an owner, I teach the app a price once ("chawal 60 rupaye kilo") and it remembers it.
3. As an owner, I fix one line ("dal do kilo") without repeating the whole order.
4. As an owner, I round off the total ("320 kar do") the way I do at the counter.
5. As an owner, I bill a customer who pays on the spot ("cash mein"), so the app works as my billing counter, not only my udhaar khata.

## Requirements

### Understanding the order
| ID | Level | Requirement |
|---|---|---|
| BILL-1 | MUST | A new intent `bill` represents a credit with one or more item lines. A plain single-amount credit ("Ramesh 500 le gaya") keeps working exactly as today. |
| BILL-2 | MUST | Each line has a **name**, and either a **quantity with a unit** ("2 kilo chawal") or a **line amount** ("50 ka dhaniya"). It MAY also carry a spoken **unit price** ("dal 140 wali", "chawal 60 rupaye kilo"). |
| BILL-3 | MUST | Supported units: weight `kg`, `g`; volume `l`, `ml`; count `pc` (piece, packet, nag), `dozen` (= 12 pc). Spoken forms include kilo, kg, gram, litre, liter, ml, packet, pkt, piece, nag, dozen, darjan, aadha (½), paav (¼ kg), sawa (1¼), dedh (1½), dhai (2½). A line with no unit means `pc`. |
| BILL-4 | MUST | Quantities MAY be fractional (0.25 kg, 1.5 l). They are stored in thousandths of the base unit (g, ml, pc) as integers. |
| BILL-5 | MUST | A bill has 1–20 lines. Each line is at most ₹1,00,000. More lines, or an over-limit line, is refused (P3). |
| BILL-6 | MUST | The model extracts lines but MUST NOT return totals. If the model returns a number that does not appear in the transcript as digits or number words, the server refuses the command (P2, P3). |

### Pricing and totals
| ID | Level | Requirement |
|---|---|---|
| BILL-7 | MUST | The server computes every line total and the bill total. Line total = quantity in the price's unit × unit price, **rounded half-up to the nearest paisa per line**. Bill total = sum of line totals + any round-off (BILL-13). |
| BILL-8 | MUST | Unit conversion happens on the server: `g ↔ kg` (×1000), `ml ↔ l` (×1000), `dozen → pc` (×12). Weight, volume and count never convert into each other. A mismatch (e.g. price per kg, ordered in packets) needs a price for the spoken unit. |
| BILL-9 | MUST | Price source, in order: (1) price spoken in this order, (2) the shop's price list, (3) ask the owner. |
| BILL-10 | MUST | If any line has no price, the draft enters **pricing mode** and asks for one item at a time: "Chawal ka rate kya hai?" The owner answers "60 rupaye kilo" or "60". A bare number is the price per pricing unit of the line: per kg for weights, per litre for volumes, per dozen for dozens, otherwise per piece. After all prices are known, the normal read-back follows. |
| BILL-11 | MUST | Prices learned or spoken in a bill are saved to the price list **only when the bill is confirmed**. Cancelling a bill learns nothing. |
| BILL-12 | SHOULD | The owner can set a price outside a bill: "chawal ka rate 60 rupaye kilo", or announce today's price: "aloo 5rs kilo k hisab se aaj bechunga", "aaj tamatar 40 rupaye kilo", "pyaz 30 ka kilo chal raha hai". This is a direct update with a read-back and confirmation, because it affects future bills. |
| BILL-13 | SHOULD | During read-back, "total 320 kar do" or "320 kar do" records a round-off line equal to the difference (−₹10). It is shown and stored as "Round-off". It is limited to ±10% of the item total, and refused otherwise. |

### Read-back and corrections
| ID | Level | Requirement |
|---|---|---|
| BILL-14 | MUST | The screen shows every line with quantity, unit price and line total, plus the bill total. |
| BILL-15 | MUST | Spoken read-back: up to 3 lines are spoken in full. With more than 3 lines, it speaks the item count and total: "Ramesh, 4 cheezein, kul 330 rupaye. Sahi hai?" |
| BILL-16 | MUST | The owner can edit a draft by voice without saying "nahi" first: change a quantity ("dal do kilo"), change a price ("chawal 65 ka"), remove a line ("biscuit hatao"), or add a line ("aur 1 sabun"). Every edit recomputes the total and repeats the read-back. |
| BILL-17 | MUST | Yes, no, cancel and customer-name corrections behave as today. A bare amount correction ("teen hazaar rupaye") on an itemized bill is refused with: "Change an item, say a round-off like '320 kar do', or cancel." |
| BILL-18 | MUST | Edits identify lines by item name. If the name matches several lines, or none, the app asks again. |

### Price list (catalog)
| ID | Level | Requirement |
|---|---|---|
| BILL-19 | MUST | Each ledger scope has its own price list: item key, display name, unit (`kg`, `l`, `pc` or `dozen`), price in paise per unit, and updated time. |
| BILL-20 | MUST | Item keys are normalized like customer keys (NFKC, casefold, single spaces). The model receives the known item names and MUST map spoken variants to an existing name when it is clearly the same item (chaawal → Chawal, rice → Chawal). |
| BILL-21 | SHOULD | The ledger panel shows the price list ("Rates") with each item's current price. |

### Ledger and balances
| ID | Level | Requirement |
|---|---|---|
| BILL-22 | MUST | A confirmed credit bill is a `credit` entry whose `paise` equals the bill total, so balances, paid in full, and every other feature keep working unchanged. Its lines are stored in a separate `entry_items` table. |
| BILL-23 | MUST | The entry list shows a bill as "Credit sale · 4 items" and expands to its lines. |

### Cash sales
| ID | Level | Requirement |
|---|---|---|
| BILL-24 | MUST | A new entry kind `cash_sale` records a bill or an amount that was paid on the spot. Phrases: "… cash mein", "… cash diya", "… nagad", "… paise de diye saath mein", "… paid in cash". Example: "Ramesh 2 kilo chawal aur 1 doodh le gaya, cash mein" → cash sale of ₹150. |
| BILL-25 | MUST | A cash sale MAY have no customer ("2 kilo chawal, cash mein"). It is stored under the reserved customer "Walk-in", which never appears in the balances list and can't be the target of balance, paid in full or statement commands. |
| BILL-26 | MUST | Cash sales never change any balance. Every balance query MUST count only `credit` (+) and `payment` (−) explicitly, so new kinds can't leak into balances. |
| BILL-27 | MUST | Cash sales go through the same read-back and confirmation as credit (P1). The read-back says "Cash sale" instead of "udhaar". |
| BILL-28 | MUST | During read-back, "udhaar mein daalo" turns a cash sale draft into credit, and "cash mein" turns a credit draft into a cash sale (customer required for credit). |
| BILL-29 | MUST | The entry list shows cash sales as "Cash sale · 2 items · ₹150" with no balance change. |

### Sample mode
| ID | Level | Requirement |
|---|---|---|
| BILL-30 | MUST | Sample mode gains a "bill" sample with fixed lines. The sample price list is seeded on first use: Chawal ₹60/kg, Arhar dal ₹140/kg, Doodh ₹30/pkt, Parle-G ₹10/pc. Add samples for one edit ("dal do kilo"), a missing price ("sabun", answered with "40") and a cash sale. |

## Data model

```sql
-- New
CREATE TABLE prices (
  scope TEXT NOT NULL, item_key TEXT NOT NULL, name TEXT NOT NULL,
  unit TEXT NOT NULL CHECK (unit IN ('kg','l','pc','dozen')),
  paise INTEGER NOT NULL CHECK (paise > 0), updated_at TEXT NOT NULL,
  PRIMARY KEY (scope, item_key)
);
CREATE TABLE entry_items (
  entry_id TEXT NOT NULL REFERENCES entries(id), position INTEGER NOT NULL,
  name TEXT NOT NULL, quantity_milli INTEGER, unit TEXT,        -- null for amount-only lines
  unit_paise INTEGER, price_unit TEXT, line_paise INTEGER NOT NULL,
  PRIMARY KEY (entry_id, position)
);
-- Changed: drafts gains columns (added with ALTER TABLE when missing, per P7)
ALTER TABLE drafts ADD COLUMN items TEXT;          -- JSON array of lines, null for single-amount drafts
ALTER TABLE drafts ADD COLUMN pricing INTEGER;     -- index of the line awaiting a price, or null
```

Round-off is stored as an `entry_items` line named "Round-off" with no quantity.

`entries.kind` gains `cash_sale`. All balance SQL changes from `CASE WHEN kind='credit' THEN paise ELSE -paise END` to `CASE kind WHEN 'credit' THEN paise WHEN 'payment' THEN -paise ELSE 0 END` (BILL-26).

## AI contract

New model intents: `bill` and `cash_sale` (no draft), and during a draft `edit_item`, `remove_item`, `add_item`, `set_price`, `round_off`.

```json
{
  "intent": "bill",
  "customer": "Ramesh",
  "items": [
    {"name": "Chawal", "quantity": 2, "unit": "kg", "unit_price_paise": null, "line_paise": null},
    {"name": "Dhaniya", "quantity": null, "unit": null, "unit_price_paise": null, "line_paise": 5000}
  ]
}
```

- The schema stays strict and every field is required (null when not spoken).
- `known_items` is passed alongside `known_customers`.
- The prompt gives examples in Hinglish, Devanagari and English, plus one in Awadhi ("2 kilo chawal lai gaen").

**Local parsing (P5):** the demo order phrase and its edits MUST resolve without the model. The pattern is "<name> <list of [qty] [unit] <item>> (le gaya | lekar gaya | …)", with items separated by commas, "aur" or "और".

## API changes

- `GET /api/ledger` adds `prices: [{name, unit, paise}]` and `stock: [{name, unit, quantity}]`. Each entry adds `items: [...]` (empty for single-amount entries).
- `draft` adds `items` and `pricing`. When `pricing` is set, `pricingItem` names the line being asked about.
- `POST /api/command` result kinds add `pricing` (asking for a price) and `inventory_saved` (recording a stock intake or batch rate update for the shop).

## Edge cases

| Case | Behaviour |
|---|---|
| Same item twice ("2 doodh … aur 1 doodh") | Kept as two lines. The owner can remove one. |
| Unknown unit ("1 bori chawal") | Treated as `pc`, which needs a per-piece price, so the app asks "Chawal ka rate kya hai?" |
| Price spoken for a different unit than stored ("dal 70 aadha kilo") | Stored as ₹140/kg after conversion (server), shown on the read-back. |
| Fraction produces sub-paisa (250 g × ₹33/kg = ₹8.25) | Exact. 1/3 cases round half-up per line (BILL-7). |
| Order with a payment ("… le gaya aur 200 de gaya") | Refused as two actions in one sentence (P3). |
| Itemized credit bill with a spoken part payment | Save the bill and its payment together, after collecting any missing rates. |
| Stock intake includes an incomplete item | Ask for the complete update again and save neither quantities nor rates from that batch. |
| "Walk-in" spoken as a real customer name | Refused as reserved; ask for the customer's name. |
| More than 20 lines | Refused: "Please split the order into two bills." |

## Acceptance tests

| Test | Covers |
|---|---|
| Demo order resolves locally into 4 lines, total ₹330, no model call | BILL-1, 2, 7, 9, P5 |
| "250 gram jeera" at ₹400/kg → ₹100 | BILL-4, 7, 8 |
| "1 darjan kele" at ₹5/pc → ₹60 | BILL-3, 8 |
| Unknown price → pricing mode → "60" → read-back with price | BILL-10 |
| Cancelled bill does not save learned prices; confirmed bill does | BILL-11 |
| "dal do kilo" updates one line and the total | BILL-16 |
| "biscuit hatao" removes the line; ambiguous names ask again | BILL-16, 18 |
| "320 kar do" on ₹330 adds −₹10 round-off; "200 kar do" refused | BILL-13 |
| Bare amount correction on a bill is refused with the hint | BILL-17 |
| Model total or invented number is refused | BILL-6 |
| Confirmed bill updates the balance and paid in full clears it | BILL-22 |
| Existing database without new columns migrates and keeps entries | P7 |
| Cash sale saves with no balance change; balance SQL ignores other kinds | BILL-24, 26 |
| Cash sale without a name is stored as Walk-in and hidden from balances | BILL-25 |
| "udhaar mein daalo" converts a cash draft to credit | BILL-28 |
| Sample-mode bill and cash sale work without a key | BILL-30, P6 |

## Implementation notes

- Code is in [bills.py](../backend/bills.py) and [app.py](../backend/app.py).
- Billing and stock tests are in [test_bills.py](../backend/tests/test_bills.py) and [test_inventory.py](../backend/tests/test_inventory.py).
- **BILL-12** is built: "chawal ka rate 65 rupaye kilo", "चावल का भाव 60 रुपये किलो है" and "sabun chalis rupaye packet hai" create a rate draft that needs a spoken yes. It can be corrected ("70") or cancelled, and creates no ledger entry.
- **Hindi number words** (gyarah … nabbe, ग्यारह … नब्बे, "dedh sau", "do hazaar") work in rates, rate answers and the spoken-number check. "दू" is read as 2, a common Whisper spelling of "दो".
- **Common Hindi item names** (चावल, दाल, दूध, साबुन and about 60 more, in `bills.COMMON_ITEMS`) map to their Latin rate-chart names locally. This avoids a model call and prevents duplicate rates like "चावल" next to "Chawal". Other new names are spelled by a small model call. If that fails, they're kept as heard.
- **Live model check (12 Dec 2026):** Devanagari, Hinglish with "ne … liya hai", English, and Awadhi orders all resolved to the right items. Edits like "chawal ko teen kilo kar do" and "dal wali line hata do bhai" worked too.
- **Live voice check (12 Dec 2026, macOS text-to-speech through Whisper):** a new item is asked for its rate once, then reused. "पैंतीस रुपये" priced an item at ₹35. A Hindi order reused the "Chawal" rate. **Known issue:** Whisper heard the synthetic voice's "साठ" (60) as "7" every time. The read-back showed ₹7/kg, so a shopkeeper would say "nahi". Check this with a real voice before the demo.
- **Rate limits:** Groq's free tier allows about 8,000 tokens a minute. Model calls now use low reasoning effort and at most 700 output tokens. Short rate-limit waits (≤ 8 s) and schema-validation failures are retried once.

The Groq and Whisper notes above describe the earlier build. The [13 December localhost verification](../README.md#final-localhost-verification) used SraVaani and Gemma 4 E4B. It confirmed a two-item bill with missing rates and a part payment, plus shop-level stock intake and batch rate updates.

## Decisions

1. **Rounding:** exact paise per line, plus an optional spoken round-off (BILL-7, BILL-13).
2. **Item names:** shown as spoken ("Chawal", not "Rice"). The model maps variants to the existing name (BILL-20).
3. **Cash sales:** in scope for the finale (BILL-24 to BILL-29).
