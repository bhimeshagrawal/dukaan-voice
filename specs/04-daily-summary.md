# Spec 04 · Spoken daily summary

**Status:** Approved · **Depends on:** 01 (bill counts), 02 (removed entries excluded)

## Problem

At closing time the owner wants to know how the day went and who to chase, without opening a notebook or doing sums.

## Goal

The owner says "aaj ka hisaab" and hears today's numbers and the biggest dues. The same summary is always visible at the top of the ledger.

```
🎤 "Aaj ka hisaab"
   Today · 12 Dec
   Credit given    ₹4,200  (6 entries)
   Collected       ₹2,800  (3 payments)
   Cash sales      ₹1,150  (5 bills)
   Total due now   ₹9,450  from 7 customers
   Top dues: Ramesh ₹2,330 (35 days) · Sunita ₹1,200 · Mahesh ₹800

🔊 "Aaj 4,200 rupaye udhaar gaya, 2,800 rupaye jama hue. Sabse zyada baaki: Ramesh 2,330, Sunita 1,200, Mahesh 800."
```

## Requirements

| ID | Level | Requirement |
|---|---|---|
| SUM-1 | MUST | A new intent `summary`. Phrases: "aaj ka hisaab", "aaj ka total", "aaj kitna hua", "today's summary", "आज का हिसाब". It needs no confirmation (it changes nothing). |
| SUM-2 | MUST | Today's figures: total credit given and its entry count, total collected and its payment count, and total cash sales and their count. Removed entries are excluded. |
| SUM-3 | MUST | Total currently due across all customers, and the number of customers who owe money (balance > 0). |
| SUM-4 | MUST | Top 3 customers by balance due. Customers with zero or advance balances are not listed. |
| SUM-5 | MUST | Each top due shows how long it has been outstanding, when that is over 30 days. Age = days since the oldest credit not yet covered by payments, matching payments to the oldest credits first (FIFO). |
| SUM-6 | MUST | The spoken version is at most 3 sentences: today's credit, today's collections and cash sales, top dues. An empty day says "Aaj koi entry nahi hui" and still reads the top dues. |
| SUM-7 | MUST | "Today" uses the shop's time zone: the `TIMEZONE` environment variable, default `Asia/Kolkata`. If the time-zone database isn't available, the server falls back to a fixed UTC+05:30. |
| SUM-8 | MUST | A summary strip at the top of the ledger panel shows today's credit, collected and total due, and updates after every command (P6). |
| SUM-9 | MUST | The phrases in SUM-1 resolve locally without the model (P5). |
| SUM-10 | SHOULD | "Purane baaki" / "overdue" lists every customer with dues older than 30 days, oldest first. |
| SUM-11 | LATER | Summaries for other days or ranges ("kal ka hisaab", "is hafte ka"). |

## API changes

- `GET /api/ledger` adds:
  ```json
  "summary": {
    "date": "2026-12-12",
    "credit": {"paise": 420000, "count": 6},
    "collected": {"paise": 280000, "count": 3},
    "cashSales": {"paise": 115000, "count": 5},
    "due": {"paise": 945000, "customers": 7},
    "top": [{"customer": "Ramesh", "paise": 233000, "days": 35}]
  }
  ```
- Result kind `summary` returns the same object.
- Sample commands add `summary`.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `TIMEZONE` | Shop time zone for "today" and dates | `Asia/Kolkata` |

Add it to `.env.example` and the README configuration table.

## Acceptance tests

| Test | Covers |
|---|---|
| Summary phrases resolve locally | SUM-1, 9 |
| Today's credit and collected exclude yesterday's and removed entries | SUM-2 |
| Total due counts only customers with balance > 0 | SUM-3 |
| Top 3 ordered by due, excludes zero and advance | SUM-4 |
| FIFO age: credit on day 1, partial payment, new credit → age from day 1 | SUM-5 |
| A fully paid old credit doesn't make a new due look old | SUM-5 |
| Entry at 23:30 IST counts as that day, not the next UTC day | SUM-7 |
| Empty day → "koi entry nahi hui" | SUM-6 |
| Summary changes no data and creates no draft | SUM-1 |
