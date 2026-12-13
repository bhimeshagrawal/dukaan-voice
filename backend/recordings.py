"""Saved voice commands (spec 05): every live command's audio, what was heard, and the entry it became.

The shopkeeper can replay the recording on the read-back card before confirming, and on any saved
entry later. Audio stays in the ledger database, scoped to the ledger that recorded it, and is
deleted after RECORDING_RETENTION_DAYS (default 30). SAVE_RECORDINGS=off turns saving off.
"""
import base64
import binascii
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

ALLOWED_MIME = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav"}
MAX_CLIP_BYTES = 512 * 1024      # compressed browser recording (REC-3)
MAX_WAV_BYTES = 1024 * 1024      # fallback when no compressed clip is sent
ID = re.compile(r"[a-f0-9]{32}")
_last_purge = 0.0
_purge_lock = threading.Lock()


def enabled():
    return os.getenv("SAVE_RECORDINGS", "on").strip().casefold() not in {"off", "0", "false", "no"}


def retention_days():
    try:
        return max(1, int(os.getenv("RECORDING_RETENTION_DAYS", "30")))
    except ValueError:
        return 30


def audio_from_payload(payload):
    """Prefer the browser's compressed clip; fall back to the WAV sent for transcription. (bytes, mime) or (None, None)."""
    clip = payload.get("clip")
    if isinstance(clip, dict) and isinstance(clip.get("data"), str):
        mime = str(clip.get("mime", "")).split(";")[0].strip().casefold()
        try:
            data = base64.b64decode(clip["data"], validate=True)
        except (binascii.Error, ValueError):
            data = b""
        if mime in ALLOWED_MIME and 0 < len(data) <= MAX_CLIP_BYTES:
            return data, mime
    if isinstance(payload.get("audio"), str):
        try:
            data = base64.b64decode(payload["audio"], validate=True)
        except (binascii.Error, ValueError):
            return None, None
        if 0 < len(data) <= MAX_WAV_BYTES:
            return data, "audio/wav"
    return None, None


def draft_commands(draft):
    try:
        ids = json.loads(draft.get("command_ids") or "[]") if draft else []
    except ValueError:
        ids = []
    return [command for command in ids if isinstance(command, str) and ID.fullmatch(command)]


def record(conn, scope, command_id, audio, mime, transcript, old_draft, new_draft, result, error=None):
    """Save one command and link it: to the pending draft, or to the entry the draft just became (REC-1, REC-5)."""
    if not enabled() or audio is None:
        return
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO commands (id, scope, created_at, audio, mime, transcript, outcome, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (command_id, scope, now, audio, mime, transcript, "failed" if error else (result or {}).get("kind", "ok"), error),
    )
    if error:
        return
    ids = draft_commands(old_draft) + [command_id]
    saved = (result or {}).get("saved")
    if saved and saved.get("entry_id"):
        # "… aur bill bhej do": the order was saved, then sharing started. Link to the entry.
        conn.execute(
            f"UPDATE commands SET entry_id=? WHERE scope=? AND id IN ({','.join('?' * len(ids))})",
            (saved["entry_id"], scope, *ids),
        )
        return
    if new_draft:
        conn.execute("UPDATE drafts SET command_ids=? WHERE scope=?", (json.dumps(ids), scope))
    elif (result or {}).get("kind") == "saved":
        entry_id = (result or {}).get("entry_id") or (old_draft or {}).get("id")
        if entry_id:
            conn.execute(
                f"UPDATE commands SET entry_id=? WHERE scope=? AND id IN ({','.join('?' * len(ids))})",
                (entry_id, scope, *ids),
            )


def for_entries(conn, scope, entry_ids):
    """entry id -> [{id, transcript}] in the order they were spoken (REC-6)."""
    if not entry_ids:
        return {}
    found = {}
    for row in conn.execute(
        f"SELECT id, entry_id, transcript FROM commands WHERE scope=? AND audio IS NOT NULL "
        f"AND entry_id IN ({','.join('?' * len(entry_ids))}) ORDER BY created_at",
        (scope, *entry_ids),
    ):
        found.setdefault(row["entry_id"], []).append({"id": row["id"], "transcript": row["transcript"]})
    return found


def with_audio(conn, scope, command_ids):
    """The subset of command ids that still have audio, in order."""
    if not command_ids:
        return []
    rows = conn.execute(
        f"SELECT id FROM commands WHERE scope=? AND audio IS NOT NULL AND id IN ({','.join('?' * len(command_ids))})",
        (scope, *command_ids),
    )
    present = {row["id"] for row in rows}
    return [command for command in command_ids if command in present]


def audio(conn, scope, command_id):
    """(bytes, mime) for a recording in this ledger, or None. Other ledgers' ids look like missing ones (REC-17)."""
    if not ID.fullmatch(command_id):
        return None
    row = conn.execute(
        "SELECT audio, mime FROM commands WHERE id=? AND scope=? AND audio IS NOT NULL", (command_id, scope),
    ).fetchone()
    if not row or row["mime"] not in ALLOWED_MIME:
        return None
    return bytes(row["audio"]), row["mime"]


def purge_expired(conn, force=False):
    """Delete audio older than the retention period; entries and transcripts stay (REC-14). Runs at most hourly."""
    global _last_purge
    with _purge_lock:
        if not force and time.monotonic() - _last_purge < 3600:
            return
        _last_purge = time.monotonic()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days())).isoformat()
    conn.execute("UPDATE commands SET audio=NULL WHERE audio IS NOT NULL AND created_at < ?", (cutoff,))
