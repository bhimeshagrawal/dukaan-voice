# Spec 05 · Saved voice recordings

**Status:** Partly implemented (REC-1 to REC-8, REC-14, REC-15, REC-17, REC-18) · **Depends on:** 01 (entries with items), 02 (undo read-back), 03 (statement message carries the customer link)

## Problem

1. **Disputes.** A customer says "maine 500 nahi, 300 liya tha". Today the owner has only the entry, not what was actually said.
2. **Mistakes are hard to trace.** When an entry looks wrong, there's no way to tell whether the owner misspoke, speech-to-text misheard, or the app misread the sentence.
3. **Failed commands are lost.** If Groq is rate-limited or down, or the app doesn't understand, the owner must remember to repeat it later, usually with a queue at the counter.

## Goal

Every live voice command is saved with its transcript and outcome.
- An entry can be **played back**: "▶ Ramesh 2 kilo chawal…".
- Commands that failed wait in a **Needs review** list, where the owner can play them, retry them, or dismiss them.
- The **customer** gets a private link, sent with their WhatsApp statement, to see their entries and hear the recordings behind them.

```
Ledger                                   Needs review (2)
  Credit sale · Ramesh · ₹330  ▶           ▶ "Sunita 200…"  Groq rate limit   [Retry] [Dismiss]
  Payment · Ramesh · ₹3,000    ▶           ▶ "…"            Not understood    [Retry] [Dismiss]
```

## Requirements

### Saving
| ID | Level | Requirement |
|---|---|---|
| REC-1 | MUST | Every live voice command that reaches the server with valid audio is saved: the audio, transcript (if any), interpreted intent, outcome, error message (if any), time, and the draft or entry it belongs to. Invalid audio (too short, too long, unreadable) is not saved. |
| REC-2 | MUST | The browser sends its original compressed recording (`audio/webm` or `audio/mp4`, as produced by MediaRecorder) alongside the WAV used for transcription. The server stores the compressed clip, which is about 20× smaller than WAV. If no compressed clip is sent, the server stores the WAV. |
| REC-3 | MUST | Stored clips are at most 512 KB and one of `audio/webm`, `audio/ogg`, `audio/mp4` or `audio/wav`. Anything else is not stored (the command itself still runs). |
| REC-4 | MUST | Recordings are stored in PostgreSQL, in the same ledger scope as the entries, so backups and the "fresh ledger" reset cover them. |

### Linking to entries
| ID | Level | Requirement |
|---|---|---|
| REC-5 | MUST | A draft collects the ids of every command that shaped it: the original command, corrections, edits and the confirmation. When the draft is confirmed, all of them link to the new entry. |
| REC-6 | MUST | Each entry with a recording shows a ▶ button that plays the **original command**. Expanding the entry lists every linked clip with its transcript, e.g. "Ramesh 500 de gaya" → "Nahi" → "Teen hazaar rupaye" → "Haan". |
| REC-7 | MUST | Read-back cards for drafts and undo drafts (spec 02) have a ▶ button for the clip that created them. |

### Needs review
| ID | Level | Requirement |
|---|---|---|
| REC-8 | MUST | A command that ends in an error is saved with outcome `failed` and appears in **Needs review**, newest first, with its transcript (or "No transcript") and the error. |
| REC-9 | MUST | **Retry** is offered only for failed **new commands** (made with no draft pending), and only while no draft is pending. Retry reuses the stored transcript, or transcribes the stored audio again if there was none. The result goes through the normal draft and confirmation flow (P1). |
| REC-10 | MUST | Failed **replies** (e.g. a yes/no that failed during a read-back) are listed for listening only, without Retry, because the draft they answered may have changed. |
| REC-11 | MUST | **Dismiss** marks a failed command as reviewed and hides it from Needs review. It stays in the history. |
| REC-12 | MUST | A retried command records the new attempt as its own command, linked to the original, and the original is marked reviewed. |
| REC-13 | MUST | The Needs review count is shown as a badge, so the owner notices it after a busy rush. |

### Retention, deletion and privacy
| ID | Level | Requirement |
|---|---|---|
| REC-14 | MUST | Recordings are kept for `RECORDING_RETENTION_DAYS` days (default 30), then deleted, while entries and transcripts stay. Purging runs at startup and then hourly. Expired entries show "Recording expired". |
| REC-15 | MUST | Recordings are saved by default. `SAVE_RECORDINGS=false` turns saving off; commands still work, and nothing is saved. |
| REC-16 | MUST | The owner can delete a single recording. The entry stays and shows "Recording deleted". |
| REC-17 | MUST | Audio is served only to the same ledger scope (`X-Ledger-Id` and `X-Ledger-Mode`). Requests for another scope's recording get a 404, never a 403, so ids can't be probed. |
| REC-18 | MUST | Audio and transcripts are never written to logs (same rule as today). |
| REC-19 | SHOULD | The UI shows a one-line note that voice commands are saved for 30 days. |

### Sample mode
| ID | Level | Requirement |
|---|---|---|
| REC-20 | MUST | Sample commands are saved as commands **without audio**, so entries show their transcript and "Sample command, no recording". A sample `unclear` command fails on purpose, so Needs review, Retry and Dismiss can be shown without a key (P6). |

### Customer link
| ID | Level | Requirement |
|---|---|---|
| REC-21 | MUST | The owner can create a **customer link** for one customer: by voice ("Ramesh ko link bhejo"), from the balances list, or automatically as part of the WhatsApp statement (spec 03, WA-15). |
| REC-22 | MUST | The link opens a read-only **customer page** at `/c/<token>`: the shop's statement for that customer (same entries and rules as WA-3 to WA-5), with a ▶ button on each entry that has a saved recording, and its transcript. |
| REC-23 | MUST | The page shows only that customer's entries from that ledger. No other customers, totals, prices list, review list or controls. |
| REC-24 | MUST | Tokens are 32 random bytes (URL-safe base64). Only a SHA-256 hash is stored. Links expire after `CUSTOMER_LINK_DAYS` days (default 7) and can be revoked by the owner. Expired, revoked or unknown tokens all show the same "This link has expired" page. |
| REC-25 | MUST | The page and its audio use the token for access, not the ledger headers. Audio is served from `/c/<token>/audio/<commandId>` and only for commands linked to that customer's entries. |
| REC-26 | MUST | Links use `PUBLIC_BASE_URL` (e.g. `https://dukaan.example.com`) when set. When it isn't set, the app builds links from `http://localhost:<PORT>`, which only open on the shop's own machine, and the UI says so. **Making the server reachable from customers' phones is a deployment step** (a hosted server or a tunnel), outside this spec. |
| REC-27 | MUST | Creating a link is a read-only action on the ledger, so it needs no spoken confirmation. Revoking needs none either. |
| REC-28 | SHOULD | The page is mobile-first: big amounts, one-tap play, and Hindi labels ("Baaki", "Jama", "Udhaar"). |
| REC-29 | SHOULD | The owner sees how many active links exist per customer and can revoke them from the customer's row. |

### Later
| ID | Level | Requirement |
|---|---|---|
| REC-30 | LATER | Offline queue: record while the network or Groq is down, and process automatically when it's back. |
| REC-31 | LATER | Customer replies or disputes from the customer page. |

## Data model

```sql
CREATE TABLE commands (
  id TEXT PRIMARY KEY, scope TEXT NOT NULL, created_at TEXT NOT NULL,
  audio BLOB, mime TEXT, duration_ms INTEGER,              -- null for samples, expired or deleted audio
  audio_state TEXT NOT NULL DEFAULT 'none'                 -- none | saved | expired | deleted
    CHECK (audio_state IN ('none','saved','expired','deleted')),
  transcript TEXT, intent TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('draft','updated','saved','cancelled','info','failed')),
  error TEXT,
  had_draft INTEGER NOT NULL,                              -- 1 if a draft was pending (REC-10)
  draft_id TEXT, entry_id TEXT REFERENCES entries(id),
  retry_of TEXT REFERENCES commands(id), reviewed_at TEXT
);
CREATE INDEX commands_scope_review ON commands(scope, outcome, reviewed_at);
CREATE INDEX commands_entry ON commands(entry_id);
ALTER TABLE drafts ADD COLUMN command_ids TEXT;            -- JSON list (REC-5)

CREATE TABLE customer_links (
  token_hash TEXT PRIMARY KEY,                             -- SHA-256 of the token (REC-24)
  scope TEXT NOT NULL, customer_key TEXT NOT NULL,
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT
);
```

## API changes

| Endpoint | Purpose |
|---|---|
| `POST /api/command` | Accepts an optional `clip: {data: <base64>, mime}` next to `audio`. The payload limit rises to 2 MB. The response adds `commandId`. |
| `GET /api/ledger` | Each entry adds `recordings: [{id, transcript, state, createdAt}]`. Adds `review: {count, items: [{id, transcript, error, createdAt, retryable, hasAudio}]}` (latest 20). |
| `GET /api/recordings/<id>` | Returns the audio bytes with the stored MIME type. Scoped (REC-17). The browser starts an audio context on the Play tap, then fetches the bytes with the ledger headers and decodes them for playback. |
| `POST /api/recordings/<id>/retry` | Retries a failed command (REC-9). Returns the same shape as `/api/command`. |
| `POST /api/recordings/<id>/dismiss` | Marks it reviewed (REC-11). |
| `POST /api/recordings/<id>/delete` | Deletes the audio, keeps the command (REC-16). |
| `POST /api/customer-links` | Body `{customer}`. Returns `{url, expiresAt}` (REC-21). |
| `POST /api/customer-links/revoke` | Body `{customer}`. Revokes all of that customer's active links (REC-24). |
| `GET /c/<token>` | Public, read-only customer page (REC-22). |
| `GET /c/<token>/audio/<commandId>` | Audio for one linked command (REC-25). |

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SAVE_RECORDINGS` | Save voice commands for playback and review | `true` |
| `RECORDING_RETENTION_DAYS` | Days to keep audio before deleting it | `30` |
| `CUSTOMER_LINK_DAYS` | Days before a customer link expires | `7` |
| `PUBLIC_BASE_URL` | Base URL used in customer links | `http://localhost:<PORT>` |

## Size estimate

A typical 4-second command is about 8–15 KB as Opus/WebM. At 200 commands a day for 30 days, a shop stores about 50–90 MB of audio.

## Acceptance tests

| Test | Covers |
|---|---|
| Live command saves audio, transcript, intent and outcome | REC-1 |
| Compressed clip is stored instead of WAV; WAV is stored when no clip is sent | REC-2 |
| Oversize or disallowed clip isn't stored, but the command still runs | REC-3 |
| Command, "nahi", correction and "haan" all link to the saved entry | REC-5, 6 |
| Groq error saves a `failed` command that appears in Needs review | REC-8 |
| Retry with a stored transcript doesn't call transcription again; without one, it does | REC-9 |
| Retry is refused while a draft is pending, and for failed replies | REC-9, 10 |
| Retry links the new command and marks the original reviewed | REC-12 |
| Dismiss hides a command from Needs review | REC-11 |
| Expired audio is purged and the entry shows "expired"; entries remain | REC-14 |
| `SAVE_RECORDINGS=false` stores nothing | REC-15 |
| Deleting a recording keeps the entry | REC-16 |
| Another scope's recording id returns 404 | REC-17 |
| Logs contain no transcript or audio | REC-18 |
| Sample `unclear` appears in Needs review without a key | REC-20 |
| Customer page shows only that customer's statement and recordings | REC-22, 23 |
| Audio for a command of another customer via a valid token → 404 | REC-25 |
| Only the token hash is stored; expired, revoked and unknown tokens show the same page | REC-24 |
| Links use `PUBLIC_BASE_URL` when set, localhost otherwise | REC-26 |
| Creating and revoking a link creates no draft | REC-27 |

## Decisions

1. **Saved by default**, with an off switch (REC-15).
2. **Retention:** 30 days for audio. Entries and transcripts are kept (REC-14).
3. **Customer access:** in the finale, through a private, expiring customer link (REC-21 to REC-29).

Even though privacy isn't a judging criterion, the customer link keeps three cheap safeguards: unguessable tokens, expiry, and access to one customer only. A public link without them would expose every customer's dues to anyone who guesses a URL.
