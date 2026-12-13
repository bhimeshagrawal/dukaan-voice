import contextlib
import difflib
import hashlib
import json
import logging
import os
import re
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fractions import Fraction

if __package__:
    from . import auth, bills, db, recordings
    from .commands import MAX_PAISE, CommandInterpreter, OllamaCommandModel, customer_key
    from .errors import UserError
    from .voice import Voice
else:
    import auth
    import bills
    import db
    import recordings
    from commands import MAX_PAISE, CommandInterpreter, OllamaCommandModel, customer_key
    from errors import UserError
    from voice import Voice


ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend" / "dist"
LOGGER = logging.getLogger("dukaanvoice")

BILL_EDITS = {"edit_item", "remove_item", "add_item", "set_price", "round_off", "to_credit", "to_cash"}
# Only credit and payment move a balance; cash sales never do (BILL-26).
BALANCE_SUM = ("SUM(CASE WHEN removed_at IS NOT NULL THEN 0 WHEN kind='credit' THEN paise "
               "WHEN kind='payment' THEN -paise ELSE 0 END)")
BALANCE = f"CAST({BALANCE_SUM} AS BIGINT)"

VOICE = Voice()
COMMAND_INTERPRETER = CommandInterpreter(OllamaCommandModel())


ASSET_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
}


database = db.connect

def initialize():
    with database() as conn:
        conn.create_schema()
    LOGGER.info("Ledger database: PostgreSQL")


def snapshot(conn, scope):
    data = {
        # Each entry carries the customer's running balance after it was saved.
        "entries": [dict(row) for row in conn.execute(f"""
            SELECT id, kind, customer, paise, created_at, removed_at, balance FROM (
                SELECT seq AS position, id, kind, customer, paise, created_at, removed_at,
                       CAST({BALANCE_SUM} OVER (PARTITION BY customer_key ORDER BY seq) AS BIGINT) AS balance
                FROM entries WHERE scope=?
            ) ORDER BY position DESC LIMIT 50
        """, (scope,))],
        # One row per customer, using the latest spelling of the name. Largest dues first. No Walk-in.
        "balances": [dict(row) for row in conn.execute(f"""
            SELECT latest_entry.customer, totals.paise, totals.latest FROM (
                SELECT customer_key, {BALANCE} AS paise, MAX(seq) AS latest
                FROM entries WHERE scope=? AND kind IN ('credit', 'payment') AND removed_at IS NULL GROUP BY customer_key
            ) AS totals JOIN entries AS latest_entry ON latest_entry.seq = totals.latest
            ORDER BY totals.paise DESC, totals.latest DESC LIMIT 100
        """, (scope,))],
        "prices": [dict(row) for row in conn.execute(
            "SELECT name, unit, paise FROM prices WHERE scope=? ORDER BY lower(name)", (scope,),
        )],
        "stock": [
            {"name": row["name"], "unit": row["unit"],
             "quantity": float(Fraction(row["quantity_milli"], 1000 * bills.UNITS[row["unit"]][1]))}
            for row in conn.execute(
                "SELECT name, unit, quantity_milli FROM stock_received WHERE scope=? ORDER BY lower(name), unit",
                (scope,),
            )
        ],
        "draft": client_draft(get_draft(conn, scope)),
    }
    if data["draft"]:
        # What the shopkeeper said for this pending entry, so they can listen before confirming (REC-7).
        data["draft"]["recordings"] = recordings.with_audio(conn, scope, recordings.draft_commands(get_draft(conn, scope)))
    lines = {}
    ids = [entry["id"] for entry in data["entries"]]
    if ids:
        for row in conn.execute(
            f"SELECT * FROM entry_items WHERE entry_id IN ({','.join('?' * len(ids))}) ORDER BY entry_id, position", ids,
        ):
            lines.setdefault(row["entry_id"], []).append(client_line(dict(row)))
    spoken = recordings.for_entries(conn, scope, ids)
    for entry in data["entries"]:
        entry["items"] = lines.get(entry["id"], [])
        entry["recordings"] = spoken.get(entry["id"], [])
    return data


def voice_replay(conn, scope, request_id, payload_hash):
    if request_id is None:
        return None
    saved = conn.execute(
        "SELECT payload_hash, response FROM voice_requests WHERE scope=? AND id=?", (scope, request_id),
    ).fetchone()
    if saved is None:
        return None
    if saved["payload_hash"] != payload_hash:
        raise auth.AuthError("invalidRequest", 409)
    return {**snapshot(conn, scope), **saved["response"]}


def client_line(line):
    """Line as shown in the UI: quantity in the spoken unit, price per price unit."""
    quantity = None
    if line.get("quantity_milli") is not None:
        quantity = float(Fraction(line["quantity_milli"], 1000) / bills.UNITS[line["unit"]][1])
    return {"name": line["name"], "quantity": quantity, "unit": line.get("unit"),
            "unitPaise": line.get("unit_paise"), "priceUnit": line.get("price_unit"), "paise": line.get("line_paise")}


def client_draft(draft):
    if not draft:
        return None
    result = {key: draft[key] for key in ("id", "kind", "customer", "paise", "correcting")}
    if draft.get("rate_unit"):
        result["unit"] = draft["rate_unit"]
    if draft["kind"] == "phone":
        result["phone"] = draft.get("phone")
        result["targetId"] = draft.get("target_id")
    if draft.get("items"):
        result["items"] = [client_line(line) for line in draft["items"]]
        result["pricing"] = draft.get("pricing")
        if draft.get("pricing") is not None:
            result["pricingItem"] = draft["items"][draft["pricing"]]["name"]
    return result


def outstanding(conn, scope, customer):
    row = conn.execute(f"""
        SELECT COUNT(*) AS count, COALESCE({BALANCE}, 0) AS paise
        FROM entries WHERE scope=? AND customer_key=? AND kind IN ('credit', 'payment') AND removed_at IS NULL
    """, (scope, customer_key(customer))).fetchone()
    return row["paise"], bool(row["count"])


def whatsapp_number(value):
    """Normalize an Indian mobile or a number with an explicit country code for wa.me."""
    if not isinstance(value, str) or not 1 <= len(value) <= 40:
        raise auth.AuthError("invalidWhatsAppNumber")
    value = "".join(str(unicodedata.decimal(character, character)) for character in value)
    if not re.fullmatch(r"[+0-9 ()-]+", value):
        raise auth.AuthError("invalidWhatsAppNumber")
    number = re.sub(r"[ ()-]", "", value)
    if re.fullmatch(r"[6-9][0-9]{9}", number):
        number = "91" + number
    elif number.startswith("+"):
        number = number[1:]
    elif number.startswith("00"):
        number = number[2:]
    elif not re.fullmatch(r"91[0-9]{10}", number):
        raise auth.AuthError("invalidWhatsAppNumber")
    if not re.fullmatch(r"[1-9][0-9]{6,14}", number):
        raise auth.AuthError("invalidWhatsAppNumber")
    return number


def bill_share_number(conn, scope, entry_id, phone):
    entry = conn.execute("""
        SELECT customer_key FROM entries
        WHERE scope=? AND id=? AND kind IN ('credit', 'cash_sale') AND removed_at IS NULL
    """, (scope, entry_id)).fetchone()
    if not entry:
        raise auth.AuthError("billShareUnavailable", 404)
    key = entry["customer_key"]
    # Anonymous sales share a placeholder identity, not a customer's contact.
    if key == customer_key(bills.WALK_IN):
        return {"phone": phone, "remember": False}
    saved = conn.execute(
        "SELECT phone FROM customer_whatsapp_numbers WHERE scope=? AND customer_key=?", (scope, key),
    ).fetchone()
    if saved:
        if phone is not None and phone != saved["phone"]:
            raise auth.AuthError("whatsAppNumberChanged", 409)
        phone = saved["phone"]
    elif phone is not None:
        conn.execute("INSERT INTO customer_whatsapp_numbers (scope, customer_key, phone) VALUES (?, ?, ?)",
                     (scope, key, phone))
    return {"phone": phone, "remember": True}


def get_draft(conn, scope):
    row = conn.execute(
        "SELECT id, kind, customer, paise, correcting, items, pricing, rate_unit, command_ids, target_id, phone, share_after, pay_after "
        "FROM drafts WHERE scope=?", (scope,),
    ).fetchone()
    if not row:
        return None
    draft = dict(row)
    draft["items"] = json.loads(draft["items"]) if draft["items"] else None
    return draft


def catalog(conn, scope):
    return {row["item_key"]: dict(row) for row in conn.execute(
        "SELECT item_key, name, unit, paise FROM prices WHERE scope=?", (scope,),
    )}


def store_bill(conn, scope, draft_id, kind, customer, lines, new=False):
    """Recompute and save a bill draft. Returns the command result (pricing or read-back)."""
    try:
        lines, item_total, unpriced = bills.recompute(lines)
    except ValueError as exc:
        raise UserError(str(exc)) from exc
    if not any(line["name"] != bills.ROUND_OFF for line in lines):
        raise UserError("That would leave the bill empty. Say cancel to discard it.")
    if len(lines) > bills.MAX_LINES + 1:
        raise UserError("Please split the order into two bills.")
    total = bills.bill_total(lines)
    if new:
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise, items, pricing) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (scope, draft_id, kind, customer, total, json.dumps(lines, ensure_ascii=False), unpriced),
        )
    else:
        conn.execute(
            "UPDATE drafts SET id=?, kind=?, customer=?, paise=?, items=?, pricing=?, correcting=0 WHERE scope=?",
            (draft_id, kind, customer, total, json.dumps(lines, ensure_ascii=False), unpriced, scope),
        )
    return {"kind": "pricing" if unpriced is not None else "readback"}


def one_line(lines, name):
    matches = bills.find_line(lines, name)
    if len(matches) != 1:
        raise UserError(f"I couldn't tell which item “{name}” is. Please say the item name again." if matches
                        else f"“{name}” isn't on this bill. Please say the item name again.")
    return matches[0]


def edit_bill(conn, scope, draft, intent, customer, value):
    """Apply one voice edit to an itemized draft (BILL-10, 13, 16, 28)."""
    lines = [line for line in draft["items"]]
    kind = draft["kind"]
    items_only = [line for line in lines if line["name"] != bills.ROUND_OFF]
    if intent not in {"round_off", "to_credit", "to_cash", "customer"}:
        lines = items_only  # Any item change clears a previous round-off.
    if intent == "set_price":
        index = value["index"] if "index" in value else one_line(lines, value["name"])
        line = lines[index]
        if line["quantity_milli"] is None:
            raise UserError(f"{line['name']} has a fixed amount. Remove it and add it again to change it.")
        unit = value.get("unit") or bills.PRICE_UNIT[line["unit"]]
        unit = bills.PRICE_UNIT.get(unit, unit) if unit in {"g", "ml"} else unit
        if bills.UNITS[unit][0] != bills.UNITS[line["unit"]][0]:
            raise UserError(f"That rate doesn't match how {line['name']} was sold. Say the rate per {bills.PRICE_UNIT[line['unit']]}.")
        if not 0 < value["paise"] <= bills.MAX_LINE_PAISE:
            raise UserError("That rate looks wrong. Please say it again.")
        line.update(unit_paise=value["paise"], price_unit=unit, learn=True)
    elif intent == "edit_item":
        line = lines[one_line(lines, value["name"])]
        unit = value.get("unit") or line["unit"] or "pc"
        if not 0 < value["quantity"] <= 1000:
            raise UserError("That quantity looks wrong. Please say it again.")
        if line["unit"] and bills.UNITS[unit][0] != bills.UNITS[line["unit"]][0]:
            line.update(unit_paise=None, price_unit=bills.PRICE_UNIT[unit], learn=False)
        line.update(quantity_milli=bills.to_base_milli(value["quantity"], unit), unit=unit,
                    price_unit=line["price_unit"] or bills.PRICE_UNIT[unit])
    elif intent == "remove_item":
        del lines[one_line(lines, value["name"])]
    elif intent == "add_item":
        if len(lines) + len(value["lines"]) > bills.MAX_LINES:
            raise UserError("Please split the order into two bills.")
        lines += bills.apply_prices(value["lines"], catalog(conn, scope))
    elif intent == "round_off":
        if draft.get("pricing") is not None:
            raise UserError(f"Tell me the rate of {lines[draft['pricing']]['name']} first.")
        item_total = sum(line["line_paise"] for line in items_only)
        difference = value["paise"] - item_total
        if abs(Fraction(difference)) > item_total * bills.MAX_ROUND_OFF:
            raise UserError("That's more than a 10% round-off. Change an item instead, or say cancel.")
        lines = items_only + ([bills.new_line(bills.ROUND_OFF, line_paise=difference)] if difference else [])
    elif intent == "to_credit":
        if customer_key(draft["customer"]) == customer_key(bills.WALK_IN):
            raise UserError("Say the customer's name first, like “naam Ramesh hai”, then “udhaar mein daalo”.")
        kind = "credit"
    elif intent == "to_cash":
        kind = "cash_sale"
    elif intent == "customer":
        return store_bill(conn, scope, uuid.uuid4().hex, kind, customer, lines)
    return store_bill(conn, scope, uuid.uuid4().hex, kind, draft["customer"], lines)


def save_bill(conn, scope, draft):
    """Confirm an itemized draft: entry, its lines, and learned prices (BILL-11, BILL-22)."""
    now = datetime.now(timezone.utc).isoformat()
    conn.execute("INSERT INTO entries (id, scope, kind, customer, customer_key, paise, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (
        draft["id"], scope, draft["kind"], draft["customer"], customer_key(draft["customer"]), draft["paise"], now,
    ))
    conn.executemany("INSERT INTO entry_items VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        (draft["id"], position, line["name"], line["quantity_milli"], line["unit"],
         line["unit_paise"], line["price_unit"], line["line_paise"])
        for position, line in enumerate(draft["items"])
    ])
    conn.executemany("""
        INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(scope, item_key) DO UPDATE SET name=excluded.name, unit=excluded.unit,
            paise=excluded.paise, updated_at=excluded.updated_at
    """, [
        (scope, line["key"], line["name"], line["price_unit"], line["unit_paise"], now)
        for line in draft["items"] if line.get("learn") and line.get("unit_paise")
    ])
    conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))


UNDO_WINDOW = timedelta(minutes=10)


def auto_save():
    """AUTO_SAVE=off brings back the read-back and spoken yes before every entry."""
    return os.getenv("AUTO_SAVE", "on").strip().casefold() not in {"off", "0", "false", "no"}


def remove_entry(conn, scope, entry_id=None, recent_only=False):
    """Mark an entry removed (spec 02). It stays listed, struck through, and stops counting in balances."""
    if entry_id:
        row = conn.execute(
            "SELECT id, kind, customer, paise, created_at FROM entries WHERE scope=? AND id=? AND removed_at IS NULL",
            (scope, entry_id)).fetchone()
    else:
        row = conn.execute(
            "SELECT id, kind, customer, paise, created_at FROM entries WHERE scope=? AND removed_at IS NULL "
            "ORDER BY seq DESC LIMIT 1", (scope,)).fetchone()
    if not row:
        raise UserError("There is no entry to remove.")
    if recent_only and datetime.now(timezone.utc) - datetime.fromisoformat(row["created_at"]) > UNDO_WINDOW:
        raise UserError("Say “pichli entry hatao” to remove the last entry, or tap Remove on it.")
    conn.execute("UPDATE entries SET removed_at=? WHERE scope=? AND id=?",
                 (datetime.now(timezone.utc).isoformat(), scope, row["id"]))
    entry = dict(row)
    if entry["kind"] != "cash_sale":
        entry["balance"] = outstanding(conn, scope, entry["customer"])[0]
    return {"kind": "removed", "entry": entry}


def apply_command(conn, scope, draft, intent, customer, value):
    """run_command, then save straight away when auto-save is on (the shopkeeper checks the ledger and
    the recording instead of saying yes). A bill waiting for an unknown rate still asks for it first."""
    if draft and draft["kind"] == "phone":
        return phone_reply(conn, scope, draft, intent, value)
    if intent == "then_pay":
        if draft:
            raise UserError("Finish or cancel the pending entry first, then ask again.")
        result = apply_command(conn, scope, None, value["intent"], value["customer"], value["value"])
        if result.get("kind") == "saved":
            return record_part_payment(conn, scope, result, value["paid"])
        if get_draft(conn, scope):  # a bill waiting for a rate: take the payment once it's saved
            conn.execute("UPDATE drafts SET pay_after=? WHERE scope=?", (value["paid"], scope))
        return result
    if intent == "then_share":
        if draft:
            raise UserError("Finish or cancel the pending entry first, then ask again.")
        result = apply_command(conn, scope, None, value["intent"], value["customer"], value["value"])
        if result.get("kind") == "saved":
            return then_share(conn, scope, result)
        if get_draft(conn, scope):  # e.g. a bill waiting for a rate: share once it's saved
            conn.execute("UPDATE drafts SET share_after=1 WHERE scope=?", (scope,))
        return result
    if intent in {"share", "set_phone"}:
        if draft:
            raise UserError("Finish or cancel the pending entry first, then ask again.")
        if intent == "share":
            return start_share(conn, scope, customer)
        return start_phone_update(conn, scope, customer, (value or {}).get("phone"))
    if intent == "undo" and not draft:
        return remove_entry(conn, scope, recent_only=bool(value and value.get("recent_only")))
    if intent == "undo":
        intent = "cancel"
    result = run_command(conn, scope, draft, intent, customer, value)
    pending = get_draft(conn, scope)
    if auto_save() and result.get("kind") == "readback" and pending and not pending["correcting"] \
            and pending.get("pricing") is None:
        saved = {**run_command(conn, scope, pending, "yes", None, None), "auto": True}
        return finish_saved(conn, scope, pending, saved)
    if result.get("kind") == "saved" and draft:
        return finish_saved(conn, scope, draft, result)
    return result


def finish_saved(conn, scope, draft, saved):
    """What the shopkeeper asked for along with the bill: a part payment, then sharing it."""
    if saved.get("kind") != "saved":
        return saved
    if draft.get("pay_after"):
        saved = record_part_payment(conn, scope, saved, draft["pay_after"])
    if draft.get("share_after"):
        return then_share(conn, scope, saved)
    return saved


def record_part_payment(conn, scope, saved, paise):
    """ "… le gaya, par 200 hi diye": save the payment for the same customer right after the bill."""
    bill = conn.execute("SELECT customer FROM entries WHERE scope=? AND id=?", (scope, saved["entry_id"])).fetchone()
    if not bill or customer_key(bill["customer"]) == customer_key(bills.WALK_IN):
        return saved
    payment = save_entry(conn, scope, {"id": uuid.uuid4().hex, "kind": "payment", "customer": bill["customer"], "paise": paise})
    return {**saved, "payment": {"entry_id": payment["entry_id"], "paise": paise}}


def then_share(conn, scope, saved):
    """After saving, go straight to WhatsApp (or ask for the number). Payments aren't bills."""
    entry = conn.execute("SELECT kind FROM entries WHERE scope=? AND id=?", (scope, saved["entry_id"])).fetchone()
    if not entry or entry["kind"] not in ("credit", "cash_sale"):
        return saved
    return {**start_share(conn, scope, None, entry_id=saved["entry_id"]), "saved": saved}


def saved_phone(conn, scope, key):
    row = conn.execute(
        "SELECT phone FROM customer_whatsapp_numbers WHERE scope=? AND customer_key=?", (scope, key),
    ).fetchone()
    return row["phone"] if row else None


def start_share(conn, scope, customer, entry_id=None):
    """ "Riya ko bill bhejo": open WhatsApp with Riya's latest bill, or ask for her number first."""
    sql = ("SELECT id, customer, customer_key FROM entries WHERE scope=? AND kind IN ('credit', 'cash_sale') "
           "AND removed_at IS NULL")
    params = [scope]
    if entry_id:
        sql += " AND id=?"
        params.append(entry_id)
    elif customer:
        sql += " AND customer_key=?"
        params.append(customer_key(customer))
    entry = conn.execute(sql + " ORDER BY seq DESC LIMIT 1", params).fetchone()
    if not entry:
        raise UserError(f"There is no bill for {customer} to send." if customer else "There is no bill to send yet.")
    walk_in = entry["customer_key"] == customer_key(bills.WALK_IN)
    phone = None if walk_in else saved_phone(conn, scope, entry["customer_key"])
    if phone:
        return {"kind": "share", "entry_id": entry["id"], "phone": phone, "remember": True}
    conn.execute(
        "INSERT INTO drafts(scope, id, kind, customer, paise, target_id) VALUES (?, ?, 'phone', ?, 0, ?)",
        (scope, uuid.uuid4().hex, entry["customer"], entry["id"]),
    )
    return {"kind": "phone_needed", "customer": entry["customer"]}


def start_phone_update(conn, scope, customer, phone):
    """ "Riya ka naya number 91234 56789": read the number back before saving it."""
    phone = checked_phone(phone) if phone else None
    conn.execute(
        "INSERT INTO drafts(scope, id, kind, customer, paise, phone) VALUES (?, ?, 'phone', ?, 0, ?)",
        (scope, uuid.uuid4().hex, customer, phone),
    )
    return {"kind": "phone_readback" if phone else "phone_needed", "customer": customer}


def checked_phone(digits):
    try:
        return whatsapp_number(digits)
    except auth.AuthError as exc:
        raise UserError("That doesn't sound like a mobile number. Say it again, digit by digit, or say cancel.") from exc


def phone_reply(conn, scope, draft, intent, value):
    """Replies while the app waits for, or reads back, a WhatsApp number. The number needs a yes:
    a misheard digit would send the customer's bill to a stranger."""
    if intent == "cancel":
        conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
        return {"kind": "cancelled"}
    if intent == "phone":
        phone = checked_phone(value["phone"])
        conn.execute("UPDATE drafts SET phone=?, id=? WHERE scope=?", (phone, uuid.uuid4().hex, scope))
        return {"kind": "phone_readback", "customer": draft["customer"]}
    if intent == "no" and draft.get("phone"):
        conn.execute("UPDATE drafts SET phone=NULL, id=? WHERE scope=?", (uuid.uuid4().hex, scope))
        return {"kind": "phone_needed", "customer": draft["customer"]}
    if intent == "yes" and draft.get("phone"):
        conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
        key = customer_key(draft["customer"])
        walk_in = key == customer_key(bills.WALK_IN)
        if not walk_in:
            conn.execute("DELETE FROM customer_whatsapp_numbers WHERE scope=? AND customer_key=?", (scope, key))
            conn.execute("INSERT INTO customer_whatsapp_numbers (scope, customer_key, phone) VALUES (?, ?, ?)",
                         (scope, key, draft["phone"]))
        if draft.get("target_id"):
            return {"kind": "share", "entry_id": draft["target_id"], "phone": draft["phone"], "remember": not walk_in}
        return {"kind": "phone_saved", "customer": draft["customer"], "phone": draft["phone"]}
    raise UserError("Say the WhatsApp number, or say cancel." if not draft.get("phone") else
                    "Say haan to use this number, nahi to say it again, or cancel.")


def same_person(heard, pending):
    """Same customer, or a name one or two sounds away (a likely mishearing)."""
    a, b = customer_key(heard), customer_key(pending)
    return a == b or (min(len(a), len(b)) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def save_rate(conn, scope, draft):
    conn.execute("""
        INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(scope, item_key) DO UPDATE SET name=excluded.name, unit=excluded.unit,
            paise=excluded.paise, updated_at=excluded.updated_at
    """, (scope, bills.item_key(draft["customer"]), draft["customer"], draft["rate_unit"], draft["paise"],
          datetime.now(timezone.utc).isoformat()))
    conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
    return {"kind": "rate_saved", "item": draft["customer"], "paise": draft["paise"], "unit": draft["rate_unit"]}


def inventory_draft(conn, scope, lines):
    same_shop = catalog(conn, scope)
    for row in conn.execute("SELECT DISTINCT item_key, name FROM stock_received WHERE scope=?", (scope,)):
        same_shop.setdefault(row["item_key"], row)
    rates = {}
    prepared = []
    for line in lines:
        saved = bills.catalog_item(line["key"], same_shop)
        if saved:
            line = {**line, "key": saved["item_key"], "name": saved["name"]}
        if line["unit_paise"] is not None:
            rate = line["unit_paise"], line["price_unit"]
            if rates.setdefault(line["key"], rate) != rate:
                raise UserError(f"I heard different rates for {line['name']}. Repeat the update with one rate per item.")
        same_shop.setdefault(line["key"], {"name": line["name"], "item_key": line["key"]})
        prepared.append(line)
    conn.execute(
        "INSERT INTO drafts(scope, id, kind, customer, paise, items) VALUES (?, ?, 'inventory', '', 0, ?) "
        "ON CONFLICT(scope) DO UPDATE SET id=excluded.id, items=excluded.items, correcting=0",
        (scope, uuid.uuid4().hex, json.dumps(prepared, ensure_ascii=False)),
    )
    return {"kind": "readback"}


def save_inventory(conn, scope, draft):
    now = datetime.now(timezone.utc).isoformat()
    for line in draft["items"]:
        if line["quantity_milli"] is not None:
            unit = "pc" if line["unit"] == "dozen" else bills.PRICE_UNIT[line["unit"]]
            conn.execute("""
                INSERT INTO stock_received(scope, item_key, name, unit, quantity_milli) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(scope, item_key, unit) DO UPDATE SET
                    quantity_milli=stock_received.quantity_milli + excluded.quantity_milli, name=excluded.name
            """, (scope, line["key"], line["name"], unit, line["quantity_milli"]))
        if line["unit_paise"] is not None:
            conn.execute("""
                INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(scope, item_key) DO UPDATE SET name=excluded.name, unit=excluded.unit,
                    paise=excluded.paise, updated_at=excluded.updated_at
            """, (scope, line["key"], line["name"], line["price_unit"], line["unit_paise"], now))
    conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
    return {"kind": "inventory_saved", "items": [client_line(line) for line in draft["items"]]}


def save_entry(conn, scope, entry):
    conn.execute("INSERT INTO entries (id, scope, kind, customer, customer_key, paise, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (
        entry["id"], scope, entry["kind"], entry["customer"], customer_key(entry["customer"]),
        entry["paise"], datetime.now(timezone.utc).isoformat(),
    ))
    return {"kind": "saved", "entry_id": entry["id"]}


def run_command(conn, scope, draft, intent, customer, paise):
    if intent == "inventory" and (not draft or (draft["kind"] == "inventory" and draft["correcting"])):
        return inventory_draft(conn, scope, paise)
    if draft and draft["kind"] == "inventory":
        if intent == "yes" and not draft["correcting"]:
            return save_inventory(conn, scope, draft)
        if intent == "cancel":
            conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
            return {"kind": "cancelled"}
        if intent == "no":
            conn.execute("UPDATE drafts SET correcting=1, id=? WHERE scope=?", (uuid.uuid4().hex, scope))
            return {"kind": "correction"}
        raise UserError("Confirm or cancel the pending stock update first.")
    if draft and draft["correcting"] and intent in {"credit", "payment", "bill"} and same_person(customer, draft["customer"]):
        # After "nahi", the whole entry said again for the same customer replaces the pending one and is
        # read back again. A near-identical name counts, so a misheard name (Dhimesh for Bhimesh) is fixed.
        # A clearly different customer is still refused below, so another customer's entry can't replace it.
        conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
        draft = None
    if draft and draft.get("items") and intent not in {"cancel", "no"}:
        if intent == "yes" and not draft["correcting"]:
            if draft.get("pricing") is not None:
                raise UserError(f"Tell me the rate of {draft['items'][draft['pricing']]['name']} first, or say cancel.")
            save_bill(conn, scope, draft)
            return {"kind": "saved", "entry_id": draft["id"]}
        if intent == "customer" and customer_key(customer) == customer_key(draft["customer"]):
            intent = None  # Repeating the same name is not a correction; fall through to the hint below.
        if intent in BILL_EDITS or intent == "customer":
            return edit_bill(conn, scope, draft, intent, customer, paise)
        if draft.get("pricing") is not None:
            raise UserError(f"A bill is waiting for the rate of {draft['items'][draft['pricing']]['name']}. "
                            "Give one rate at a time, or say cancel.")
        raise UserError("A bill is waiting for confirmation. Say yes (haan), change an item, or cancel.")
    if draft and draft["kind"] == "rate" and intent == "yes" and not draft["correcting"]:
        return save_rate(conn, scope, draft)
    if draft:
        if intent == "bill":
            if not same_person(customer, draft["customer"]):
                raise UserError(f"I heard {customer}. {draft['customer']} already has a pending entry. "
                                "Say nahi to change it, or cancel to start over.")
            raise UserError("An entry is waiting for confirmation. Say yes, nahi to change it, or cancel.")
        if intent in {"credit", "payment"}:
            if customer_key(customer) != customer_key(draft["customer"]):
                raise UserError(f"I heard {customer}. {draft['customer']} already has a pending entry. "
                                "Say nahi to change it, or cancel to start over.")
            if (intent, paise) == (draft["kind"], draft["paise"]):
                return {"kind": "readback"}
            raise UserError("An entry is waiting for confirmation. Say nahi to change it, or cancel.")
        if intent == "cancel":
            conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
            return {"kind": "cancelled"}
        if intent == "no":
            conn.execute(
                "UPDATE drafts SET correcting=1, id=? WHERE scope=?",
                (uuid.uuid4().hex, scope),
            )
            return {"kind": "correction"}
        if intent in {"amount", "customer"}:
            field = "paise" if intent == "amount" else "customer"
            value = paise if intent == "amount" else customer
            conn.execute(
                f"UPDATE drafts SET {field}=?, correcting=0, id=? WHERE scope=?",
                (value, uuid.uuid4().hex, scope),
            )
            return {"kind": "readback"}
        if intent == "yes" and not draft["correcting"]:
            result = save_entry(conn, scope, draft)
            conn.execute("DELETE FROM drafts WHERE scope=?", (scope,))
            return result
        raise UserError("Say yes (haan) to confirm, no (nahi) to correct, or cancel." if not draft["correcting"]
                        else "Say the corrected amount or customer name, or say cancel.")
    if intent == "bill":
        lines = bills.apply_prices(paise["lines"], catalog(conn, scope))
        return store_bill(conn, scope, uuid.uuid4().hex, paise["kind"], customer, lines, new=True)
    if intent == "set_rate":
        known = bills.catalog_item(bills.item_key(customer), catalog(conn, scope))
        unit = paise["unit"] or (known["unit"] if known else "pc")
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise, rate_unit) VALUES (?, ?, 'rate', ?, ?, ?)",
            (scope, uuid.uuid4().hex, known["name"] if known else customer, paise["paise"], unit),
        )
        return {"kind": "readback"}
    if intent in {"credit", "payment"}:
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise) VALUES (?, ?, ?, ?, ?)",
            (scope, uuid.uuid4().hex, intent, customer, paise),
        )
        return {"kind": "readback"}
    if intent in {"settle", "balance"} and customer_key(customer) == customer_key(bills.WALK_IN):
        raise UserError("Walk-in cash sales don't have a balance.")
    if intent == "settle":
        # "Paid in full": the amount comes from the ledger, never from the model.
        due, known = outstanding(conn, scope, customer)
        if not known:
            raise UserError(f"No confirmed entries for {customer}, so there is nothing to clear.")
        if due <= 0:
            raise UserError(f"{customer} has nothing outstanding.")
        conn.execute(
            "INSERT INTO drafts(scope, id, kind, customer, paise) VALUES (?, ?, 'payment', ?, ?)",
            (scope, uuid.uuid4().hex, customer, due),
        )
        return {"kind": "readback"}
    if intent == "balance":
        due, known = outstanding(conn, scope, customer)
        return {"kind": "balance", "customer": customer, "paise": due, "known": known}
    raise UserError("Try a credit sale, a payment received, or a customer balance question.")


class Handler(BaseHTTPRequestHandler):
    def send_data(self, status, payload, content_type="application/json; charset=utf-8", cookie=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def account(self, conn):
        account = auth.current_account(conn, auth.request_token(self.headers))
        expected = self.headers.get("X-Account-Id")
        if not account or (expected is not None and expected != account["id"]):
            raise auth.AuthError("signInRequired", 401)
        return account

    def send_auth_error(self, error):
        return self.send_data(error.status, {"errorKey": str(error)})

    def json_payload(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError
        except (ValueError, RecursionError) as exc:
            raise auth.AuthError("invalidRequest") from exc
        return payload

    def post_auth(self):
        payload = self.json_payload()
        previous_token = auth.request_token(self.headers)
        if self.path == "/api/auth/signout":
            with database() as conn:
                self.account(conn)
                auth.end_session(conn, previous_token)
            return self.send_data(200, {"account": None}, cookie=auth.session_cookie())
        if self.path == "/api/auth/language":
            language = auth.language_from(payload)
            with database() as conn:
                account = self.account(conn)
                conn.execute("UPDATE accounts SET language=? WHERE id=?", (language, account["id"]))
                account["language"] = language
            return self.send_data(200, {"account": account})

        signup = self.path == "/api/auth/signup"
        username, password = auth.credentials(payload, signup)
        auth.check_attempt(self.client_address[0], username)
        if signup:
            language = auth.language_from(payload)
            password_hash = auth.hash_password(password)
            with database() as conn:
                account = auth.create_account(conn, username, password_hash, language, payload.get("legacyId"))
                token = auth.start_session(conn, account["id"], previous_token)
        else:
            with database() as conn:
                row = conn.execute(
                    "SELECT id, username, language, password_hash FROM accounts WHERE username_key=?",
                    (username.lower(),),
                ).fetchone()
            account = dict(row) if row else None
            stored = account.pop("password_hash") if account else auth.DUMMY_HASH
            if not auth.verify_password(password, stored) or account is None:
                raise auth.AuthError("invalidCredentials", 401)
            with database() as conn:
                token = auth.start_session(conn, account["id"], previous_token)
        self.send_data(201 if signup else 200, {"account": account}, cookie=auth.session_cookie(token))

    def do_GET(self):
        if self.path.partition("?")[0].removesuffix("/") in {"", "/voice", "/ledger", "/rates"}:
            index = FRONTEND / "index.html"
            if not index.is_file():
                return self.send_data(503, {"error": "Build the frontend with npm --prefix frontend run build."})
            return self.send_data(200, index.read_bytes(), ASSET_TYPES[".html"])
        if self.path == "/dukaan-voice-icon.png" or re.fullmatch(r"/assets/[A-Za-z0-9_-]+\.(?:css|js)", self.path):
            asset = FRONTEND / self.path[1:]
            if asset.is_file():
                return self.send_data(200, asset.read_bytes(), ASSET_TYPES[asset.suffix])
        if self.path == "/api/auth/session":
            with database() as conn:
                account = auth.current_account(conn, auth.request_token(self.headers))
            return self.send_data(200, {"account": account})
        recording = re.fullmatch(r"/api/recordings/([a-f0-9]{32})", self.path)
        if recording or self.path == "/api/ledger":
            try:
                with database() as conn:
                    scope = auth.ledger_scope(self.account(conn)["id"])
                    if not recording:
                        return self.send_data(200, snapshot(conn, scope))
                    found = recordings.audio(conn, scope, recording[1])
            except auth.AuthError as exc:
                return self.send_auth_error(exc)
            if not found:
                return self.send_data(404, {"error": "Recording not found."})
            return self.send_data(200, found[0], found[1])
        self.send_data(404, {"error": "Page not found."})

    def send_speech(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("speech size")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError("speech payload")
            text, voice = payload.get("text"), payload.get("voice")
            if not isinstance(text, str) or not text.strip() or len(text) > 600 or voice not in auth.LANGUAGES:
                raise ValueError("speech text or voice")
        except (ValueError, RecursionError):
            return self.send_data(400, {"error": "Invalid speaker request."})

        try:
            audio = VOICE.speech.synthesize(text, voice)
        except UserError:
            LOGGER.warning("Could not synthesize a spoken reply")
            return self.send_data(503, {"error": "Local speaker audio is unavailable."})
        return self.send_data(200, audio, "audio/wav")

    def do_POST(self):
        auth_path = self.path in {"/api/auth/signup", "/api/auth/signin", "/api/auth/signout", "/api/auth/language"}
        removal = re.fullmatch(r"/api/entries/([a-f0-9]{32})/remove", self.path)
        manual = self.path == "/api/entries/manual"
        decision = self.path == "/api/draft/decision"
        share = re.fullmatch(r"/api/entries/([a-f0-9]{32})/whatsapp", self.path)
        if not (auth_path or removal or manual or decision or share or self.path in {"/api/command", "/api/speech"}):
            return self.send_data(404, {"error": "Page not found."})
        # Cross-origin forms cannot submit JSON and no API route permits cross-origin fetches.
        if self.headers.get_content_type() != "application/json":
            return self.send_auth_error(auth.AuthError("invalidRequest", 415))
        try:
            if auth_path:
                return self.post_auth()
            with database() as conn:
                account = self.account(conn)
                scope = auth.ledger_scope(account["id"])
                if share:
                    payload = self.json_payload()
                    phone = whatsapp_number(payload["phone"]) if "phone" in payload else None
                    conn.lock(scope)
                    destination = bill_share_number(conn, scope, share[1], phone)
        except auth.AuthError as exc:
            return self.send_auth_error(exc)
        if share:
            return self.send_data(200, destination)
        if self.path == "/api/speech":
            return self.send_speech()
        if manual or decision:
            return self.send_typed_action(scope, manual)
        if removal:
            try:
                with database() as conn:
                    conn.lock(scope)
                    result = remove_entry(conn, scope, removal[1])
                    data = {**snapshot(conn, scope), "result": result}
                return self.send_data(200, data)
            except UserError as exc:
                return self.send_data(400, {"error": str(exc)})
        return self.send_command(scope, account.get("language"))

    def send_typed_action(self, scope, manual):
        try:
            payload = self.json_payload()
            with database() as conn:
                conn.lock(scope)
                draft = get_draft(conn, scope)
                if manual:
                    entry_id, kind, customer, amount = (payload.get(k) for k in ("id", "kind", "customer", "amount"))
                    customer = " ".join(customer.split()) if isinstance(customer, str) else ""
                    if (not isinstance(entry_id, str) or not re.fullmatch(r"[a-f0-9]{32}", entry_id)
                            or kind not in ("credit", "payment") or len(customer) > 64
                            or not any(char.isalpha() for char in customer) or customer_key(customer) == customer_key(bills.WALK_IN)
                            or not isinstance(amount, str) or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", amount)):
                        raise auth.AuthError("invalidManualEntry")
                    paise = int(Decimal(amount) * 100)
                    if not 0 < paise <= MAX_PAISE:
                        raise auth.AuthError("invalidManualEntry")
                    entry_id = uuid.uuid5(uuid.NAMESPACE_URL, f"dukaanvoice:{scope}:{entry_id}").hex
                    saved = conn.execute(
                        "SELECT kind, customer, paise FROM entries WHERE scope=? AND id=?", (scope, entry_id),
                    ).fetchone()
                    entry = {"id": entry_id, "kind": kind, "customer": customer, "paise": paise}
                    if saved is not None:
                        if (saved["kind"], saved["customer"], saved["paise"]) != (kind, customer, paise):
                            raise auth.AuthError("manualEntryChanged", 409)
                        result = {"kind": "saved", "entry_id": entry_id}
                    else:
                        if draft:
                            raise auth.AuthError("resolveDraftFirst", 409)
                        result = save_entry(conn, scope, entry)
                else:
                    intent = payload.get("decision")
                    if intent not in ("yes", "cancel"):
                        raise auth.AuthError("invalidRequest")
                    if not draft or payload.get("draftId") != draft["id"]:
                        raise auth.AuthError("draftChanged", 409)
                    result = apply_command(conn, scope, draft, intent, None, None)
                    recordings.link_entry(conn, scope, draft, result)
                data = {**snapshot(conn, scope), "result": result}
            self.send_data(200, data)
        except auth.AuthError as exc:
            self.send_auth_error(exc)
        except UserError as exc:
            self.send_data(400, {"error": str(exc)})

    def send_command(self, scope, preferred_language=None):
        transcript = ""
        language = None
        clip = (None, None)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2_200_000:  # 30 s of WAV plus the compressed clip
                raise UserError("That recording is too large or empty.")
            body = self.rfile.read(size)
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise UserError("Invalid command.")
            request_id = payload.get("requestId")
            if request_id is not None and (not isinstance(request_id, str) or not recordings.ID.fullmatch(request_id)):
                raise UserError("Invalid command.")
            payload_hash = hashlib.sha256(body).hexdigest() if request_id is not None else None
            clip = recordings.audio_from_payload(payload)
            with database() as conn:
                replay = voice_replay(conn, scope, request_id, payload_hash)
                if replay is not None:
                    return self.send_data(200, replay)
                draft = get_draft(conn, scope)
                names = [row["customer"] for row in conn.execute(
                    "SELECT DISTINCT customer FROM entries WHERE scope=? AND customer_key != ? LIMIT 30",
                    (scope, customer_key(bills.WALK_IN)),
                )]
                items = [row["name"] for row in conn.execute(
                    "SELECT name FROM prices WHERE scope=? ORDER BY updated_at DESC LIMIT 60", (scope,),
                )]
            expected = draft["id"] if draft else None
            if payload.get("draftId") != expected:
                raise UserError("Your pending entry changed. Review the current ledger and try again.")
            transcript, language = VOICE.transcribe(payload.get("audio"), preferred_language)
            intent, customer, paise = COMMAND_INTERPRETER.interpret(transcript, draft, names, items, language)

            with database() as conn:
                conn.lock(scope)
                data = voice_replay(conn, scope, request_id, payload_hash)
                if data is None:
                    if get_draft(conn, scope) != draft:
                        raise UserError("Your pending entry changed. Review the current ledger and try again.")
                    result = apply_command(conn, scope, draft, intent, customer, paise)
                    recordings.record(conn, scope, uuid.uuid4().hex, *clip, transcript, draft, get_draft(conn, scope), result)
                    recordings.purge_expired(conn)
                    response = {"transcript": transcript, "language": language, "result": result}
                    if request_id is not None:
                        conn.execute("DELETE FROM voice_requests WHERE created_at < now() - interval '1 day'")
                        conn.execute(
                            "INSERT INTO voice_requests(scope, id, payload_hash, response) VALUES (?, ?, ?, ?::jsonb)",
                            (scope, request_id, payload_hash, json.dumps(response, ensure_ascii=False)),
                        )
                    data = {**snapshot(conn, scope), **response}
            self.send_data(200, data)
        except auth.AuthError as exc:
            self.send_auth_error(exc)
        except UserError as exc:
            if clip[0] is not None and transcript:
                # Keep what was said even when the command failed, for review later (REC-8).
                with contextlib.suppress(Exception), database() as conn:
                    recordings.record(conn, scope, uuid.uuid4().hex, *clip, transcript, None, None, None, error=str(exc))
            self.send_data(400, {"error": str(exc), "transcript": transcript, "language": language})
        except (ValueError, TypeError, RecursionError):
            self.send_data(400, {"error": "Invalid command. Please try again."})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        initialize()
        VOICE.speech.start()
        LOGGER.info("SraVaani-1.0 and Indic Parler-TTS are ready" if VOICE.speech.tts_enabled else
                    "SraVaani-1.0 is ready. Local TTS is off; the browser speaks replies.")
        host = os.getenv("HOST", "127.0.0.1")
        ThreadingHTTPServer((host, int(os.getenv("PORT", "8080"))), Handler).serve_forever()
    except UserError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        VOICE.speech.close()
