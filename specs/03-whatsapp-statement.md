# Spec 03 · WhatsApp statement

**Status:** Approved · **Depends on:** 01 (item lines), 02 (removed entries excluded), 05 (customer link)

## Problem

Collecting udhaar is awkward. Customers dispute amounts they can't see, and owners don't want to chase them in person. Every shopkeeper already uses WhatsApp.

## Goal

The owner says "Ramesh ko hisaab bhejo". The app prepares a clear statement of what Ramesh owes, with the items. One tap opens WhatsApp with the message ready to send.

```
🎤 "Ramesh ko hisaab bhejo"
   Statement ready for Ramesh · ₹2,330 due   [Send on WhatsApp]

WhatsApp message:
   Namaste Ramesh ji 🙏
   Aapka hisaab (12 Dec 2026):

   10 Dec · Udhaar ₹5,000
   11 Dec · Jama ₹3,000
   12 Dec · Udhaar ₹330
     Chawal 2 kg ₹120 · Arhar dal 1 kg ₹140 · Doodh 2 pkt ₹60 · Parle-G 1 ₹10

   Kul baaki: ₹2,330
   Dhanyavaad!
```

## Requirements

| ID | Level | Requirement |
|---|---|---|
| WA-1 | MUST | A new intent `statement` takes a customer name. Phrases: "Ramesh ko hisaab bhejo", "Ramesh ka hisaab bhejo", "send Ramesh his statement", "रमेश को हिसाब भेजो". |
| WA-2 | MUST | The statement doesn't change the ledger, so it needs no confirmation (P1 does not apply). It returns the message text and the balance. |
| WA-3 | MUST | The statement covers entries **since the customer's balance was last zero**, or all entries if it never was. This keeps it short and relevant. It is capped at the latest 15 entries, with "…aur N purani entries" when trimmed. Removed entries and cash sales are excluded (UNDO-3, BILL-26). |
| WA-4 | MUST | Bills list their item lines in one compact line under the entry. |
| WA-5 | MUST | The message ends with the current balance: "Kul baaki: ₹X", or "Hisaab barabar hai 🙏" at zero, or "Aapka ₹X advance jama hai" when negative. |
| WA-6 | MUST | The message is in Hinglish (Latin script) so it reads on any phone. Amounts use Indian grouping (₹1,00,000). Dates use the shop's time zone (see spec 04, SUM-7). |
| WA-7 | MUST | The UI shows a **Send on WhatsApp** button that opens `https://wa.me/?text=<url-encoded message>`. The owner picks the contact in WhatsApp. **No phone numbers are stored** in the finale build. |
| WA-8 | MUST | The button opens the link on a user tap. Browsers block pop-ups that open after an async request, so the app MUST NOT open WhatsApp automatically. |
| WA-9 | MUST | A customer with no entries gets "No confirmed entries for Suresh" and no statement. |
| WA-10 | MUST | Each row in the balances list has a share icon that builds the same statement without voice (P6). |
| WA-11 | MUST | The phrases in WA-1 resolve locally without the model (P5). |
| WA-12 | SHOULD | A **Copy** button copies the message for other apps. |
| WA-15 | MUST | The message ends with the customer's private link (spec 05, REC-21): "Apna hisaab aur recording yahan dekhein: <url>". A new link is created for each statement. |
| WA-13 | LATER | Save the customer's phone number to send directly (`wa.me/<number>`). This is personal data, so it needs consent and storage rules. |
| WA-14 | LATER | Automatic reminders through the WhatsApp Business API. |

## API changes

- Result kind `statement`: `{customer, paise, text, whatsappUrl}`.
- `GET /api/statement?customer=<name>` returns the same data for the share icon (WA-10). It is scoped by the same ledger headers.
- Sample commands add `statement` (for Ramesh).

## Privacy

- The text leaves the app only when the owner taps Send and picks a contact themselves.
- The server doesn't log statement text (same rule as transcripts).

## Acceptance tests

| Test | Covers |
|---|---|
| Statement phrases resolve locally | WA-1, 11 |
| Statement includes only entries since the balance was last zero | WA-3 |
| More than 15 entries are trimmed with a count | WA-3 |
| Bill lines appear under their entry | WA-4 |
| Due, zero and advance endings | WA-5 |
| Indian number grouping and local dates | WA-6 |
| `whatsappUrl` is `https://wa.me/?text=` with the encoded message, with no phone number | WA-7 |
| Removed entries are excluded | WA-3 |
| Unknown customer → message, no statement | WA-9 |
| Statement creates no draft and changes no data | WA-2 |
