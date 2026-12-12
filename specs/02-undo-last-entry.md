# Spec 02 · Undo the last entry

**Status:** Approved · **Depends on:** 01 (shows bill lines in the read-back)

## Problem

Once an entry is confirmed there is no way to fix it. A single wrong "haan" leaves a permanent error in a customer's balance. Judges will ask about this.

## Goal

The owner says "pichli entry hatao". The app reads back the most recent entry, and removes it after a spoken yes. The removed entry stays visible, struck through.

```
🎤 "Pichli entry hatao"
   Remove last entry? Credit sale · Ramesh · ₹330 (4 items). Sahi hai?
🎤 "Haan"
   Removed · Ramesh · ₹330. Ramesh now owes ₹2,000.
```

## Requirements

| ID | Level | Requirement |
|---|---|---|
| UNDO-1 | MUST | A new intent `undo` targets the most recent entry in the ledger scope that has not been removed. Phrases: "pichli entry hatao", "last entry hatao", "galti ho gayi, pichli wali hatao", "undo", "remove last entry", "पिछली एंट्री हटाओ". |
| UNDO-2 | MUST | Undo creates a draft that reads back the target entry (kind, customer, amount and item count) and waits for yes, no or cancel (P1). "No" and "cancel" both discard the undo draft. |
| UNDO-3 | MUST | Confirming sets `removed_at` on the entry. Removed entries are excluded from balances, outstanding amounts, paid in full and summaries. They are never deleted (P8). |
| UNDO-4 | MUST | The entry list shows removed entries struck through with "Removed". The running balance column skips them. |
| UNDO-5 | MUST | Saying undo again targets the next most recent entry that hasn't been removed, again with a read-back. |
| UNDO-6 | MUST | With nothing to undo, the app replies "There is no entry to remove" and creates no draft. |
| UNDO-7 | MUST | Undo is refused while another draft is pending: "Finish or cancel the current entry first." |
| UNDO-8 | MUST | The undo draft stores the target entry id. If that entry is no longer the latest one when the owner confirms (e.g. from a second tab), the confirmation is refused and nothing changes. |
| UNDO-13 | MUST | Cash sales can be undone like any entry. Removing one doesn't change any balance. |
| UNDO-9 | MUST | Prices learned from a removed bill stay in the price list (they were explicitly confirmed). |
| UNDO-10 | MUST | The phrases in UNDO-1 resolve locally without the model (P5). |
| UNDO-11 | SHOULD | An "Undo last" button on the latest entry starts the same draft, so the feature also works in Sample mode and without a mic (P6). |
| UNDO-14 | MUST | The undo read-back offers the entry's recording, when one exists (spec 05, REC-7). |
| UNDO-12 | LATER | Undo a specific older entry by voice ("Ramesh ki kal wali entry hatao"). |

## Data model

```sql
ALTER TABLE entries ADD COLUMN removed_at TEXT;   -- null = active (migrated in place, P7)
ALTER TABLE drafts  ADD COLUMN target_id TEXT;    -- entry id for undo drafts
```

Draft `kind` gains `undo`. Every balance query adds `AND removed_at IS NULL`.

## API changes

- Entries add `removedAt` (null when active).
- Draft `kind: "undo"` adds `target`: the entry being removed.
- Result kinds add `removed`.
- Sample commands add `undo`.

## Acceptance tests

| Test | Covers |
|---|---|
| Undo phrases resolve locally to `undo` in Hinglish, Devanagari and English | UNDO-1, 10 |
| Undo + yes removes the last entry and restores the balance | UNDO-2, 3 |
| Undo + no, and undo + cancel, change nothing | UNDO-2 |
| Removed entry is still listed with `removedAt` and excluded from balances | UNDO-3, 4 |
| Two undos remove the last two entries in order | UNDO-5 |
| Empty ledger → message, no draft | UNDO-6 |
| Undo during a pending draft is refused | UNDO-7 |
| Confirming a stale undo draft is refused | UNDO-8 |
| Prices from a removed bill remain | UNDO-9 |
| Paid in full after an undo uses the corrected balance | UNDO-3 |
