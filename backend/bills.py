"""Multi-item bills: units, local parsing, pricing and totals (spec 01).

Everything here is deterministic. The language model may extract item lines, but every
quantity conversion, line total and bill total is computed in this module (principle P2).
"""
import re
import unicodedata
from fractions import Fraction

MAX_LINES = 20                 # BILL-5
MAX_LINE_PAISE = 10_000_000    # ₹1,00,000 per line (BILL-5)
MAX_ROUND_OFF = Fraction(1, 10)  # ±10% of the item total (BILL-13)
WALK_IN = "Walk-in"            # Reserved customer for cash sales without a name (BILL-25)
ROUND_OFF = "Round-off"

# unit -> (family, base units per one of this unit). Base units: g, ml, pc.
UNITS = {
    "kg": ("weight", 1000), "g": ("weight", 1),
    "l": ("volume", 1000), "ml": ("volume", 1),
    "pc": ("count", 1), "dozen": ("count", 12),
}
# Unit that prices are quoted in for each spoken unit (spec 01, BILL-10).
PRICE_UNIT = {"kg": "kg", "g": "kg", "l": "l", "ml": "l", "pc": "pc", "dozen": "dozen"}
UNIT_WORDS = {
    "kg": ["kilo", "kilos", "kg", "kgs", "kilogram", "kilograms", "किलो", "केजी"],
    "g": ["gram", "grams", "gm", "gms", "g", "ग्राम"],
    "l": ["litre", "litres", "liter", "liters", "ltr", "l", "लीटर"],
    "ml": ["ml", "एमएल"],
    "pc": ["packet", "packets", "pkt", "pkts", "piece", "pieces", "pc", "pcs", "nag", "पैकेट", "पीस", "नग"],
    "dozen": ["dozen", "darjan", "दर्जन"],
}
UNIT_ALIASES = {word: unit for unit, words in UNIT_WORDS.items() for word in words}
UNIT_PATTERN = "|".join(sorted(map(re.escape, UNIT_ALIASES), key=len, reverse=True))

QUANTITY_WORDS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7,
    "आठ": 8, "नौ": 9, "दस": 10,
    "aadha": Fraction(1, 2), "adha": Fraction(1, 2), "sawa": Fraction(5, 4), "dedh": Fraction(3, 2),
    "dhai": Fraction(5, 2), "dhaai": Fraction(5, 2),
    "आधा": Fraction(1, 2), "सवा": Fraction(5, 4), "डेढ़": Fraction(3, 2), "ढाई": Fraction(5, 2),
}
# Whisper sometimes writes "दो" (two) as "दू".
QUANTITY_WORDS["दू"] = 2
# Larger number words, mostly used for rates ("chawal saath rupaye kilo").
NUMBER_WORDS = {
    "gyarah": 11, "barah": 12, "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "solah": 16,
    "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "pachchis": 25, "pachis": 25, "tees": 30,
    "paintis": 35, "chalis": 40, "chaalis": 40, "paintalis": 45, "pachas": 50, "pachaas": 50,
    "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16,
    "सत्रह": 17, "अठारह": 18, "उन्नीस": 19, "बीस": 20, "पच्चीस": 25, "तीस": 30, "पैंतीस": 35,
    "चालीस": 40, "पैंतालीस": 45, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90,
}

# Every Hindi number word from 11 to 99 (बासठ, पैंसठ, उनसठ…), from the same library the speech output uses.
try:
    from indic_numtowords import num2words as _hindi_words
    for _n in range(11, 100):
        NUMBER_WORDS.setdefault(unicodedata.normalize("NFC", _hindi_words(_n, lang="hi")), _n)
except ImportError:  # pragma: no cover - the dependency is in backend/requirements.txt
    pass

# "paav" is a quarter kilo on its own ("paav bhar jeera").
PAAV_WORDS = {"paav", "pav", "pao", "पाव"}
QTY_WORD_PATTERN = "|".join(sorted(map(re.escape, QUANTITY_WORDS), key=len, reverse=True))
QTY_PATTERN = r"\d+(?:\.\d+)?|" + QTY_WORD_PATTERN
# Python's \b fails after Devanagari vowel signs (दो, किलो), so word ends are checked explicitly.
END = r"(?=[\s,.]|$)"
NUMBER_UNITS = {"sau": 100, "सौ": 100, "hazaar": 1000, "hazar": 1000, "हजार": 1000, "हज़ार": 1000}
_WORDS = "|".join(sorted(map(re.escape, {**QUANTITY_WORDS, **NUMBER_WORDS}), key=len, reverse=True))
_UNITS = "|".join(map(re.escape, NUMBER_UNITS))
# A rupee figure as digits or words: "60", "saath", "dedh sau", "do hazaar".
NUMBER = rf"(?:\d+(?:\.\d+)?|(?:(?:{_WORDS}) )?(?:{_UNITS})|(?:{_WORDS}))"


def parse_number(text):
    """'60', 'saath', 'dedh sau', 'do hazaar' -> Fraction, or None."""
    words = number_key(text.casefold()).split()
    if len(words) == 1 and re.fullmatch(r"\d+(?:\.\d+)?", words[0]):
        return Fraction(words[0])
    if len(words) == 1 and (words[0] in NUMBER_WORDS or words[0] in QUANTITY_WORDS):
        return Fraction(NUMBER_WORDS.get(words[0], QUANTITY_WORDS.get(words[0])))
    if words and words[-1] in NUMBER_UNITS:
        count = {**QUANTITY_WORDS, **NUMBER_WORDS}.get(words[0], 1) if len(words) == 2 else 1 if len(words) == 1 else None
        return None if count is None else Fraction(count) * NUMBER_UNITS[words[-1]]
    return None

RUPEES = r"(?:rs\.?|₹|rupaye|rupay|rupees?|रुपये|रुपए|रुपया)"
SEPARATOR = re.compile(r"\s*(?:,|\band\b|\baur\b|और|&)\s*", re.IGNORECASE)
# Verbs for a credit bill (customer took goods) or the shopkeeper giving goods.
TOOK_AWAY = r"(?:le(?: ?ka?r|ke)? (?:gaya|gayi|gaye|gya|gyi|gye)|lai (?:gaen|gaye|gayi|gawa|gaya)|ले(?: ?कर|के)? (?:गया|गई|गयी|गए|गये))"
TOOK = r"(?:liya|liye|li|लिया|लिए|लिये|ली)"
GAVE = r"(?:diya|diye|de diya|de diye|दिया|दिए|दिये|दे दिया)"
CASH = r"(?:cash|nagad|naqad|कैश|नकद|नगद)(?: (?:mein|me|mai|में|diya|diye|de diya|दिया|दिए|payment))?"
GOODS_ONLY = {"saamaan", "samaan", "saman", "सामान", "maal", "माल", "udhaar", "udhar", "उधार", "goods", "groceries"}


# Common kirana items in Devanagari, spelled the way the price list stores them. Mapping these
# locally keeps the rate chart free of duplicates (चावल vs Chawal) without calling the model.
COMMON_ITEMS = {
    "चावल": "Chawal", "दाल": "Dal", "अरहर दाल": "Arhar dal", "तूर दाल": "Toor dal", "मूंग दाल": "Moong dal",
    "मसूर दाल": "Masoor dal", "चना दाल": "Chana dal", "उड़द दाल": "Urad dal", "दूध": "Doodh", "दही": "Dahi",
    "पनीर": "Paneer", "घी": "Ghee", "मक्खन": "Makkhan", "आटा": "Aata", "मैदा": "Maida", "सूजी": "Sooji",
    "बेसन": "Besan", "चीनी": "Cheeni", "शक्कर": "Shakkar", "गुड़": "Gud", "नमक": "Namak", "तेल": "Tel",
    "सरसों का तेल": "Sarson ka tel", "चाय": "Chai", "चायपत्ती": "Chaipatti", "कॉफी": "Coffee",
    "बिस्कुट": "Biscuit", "ब्रेड": "Bread", "अंडा": "Anda", "अंडे": "Ande", "साबुन": "Sabun",
    "सर्फ": "Surf", "शैम्पू": "Shampoo", "टूथपेस्ट": "Toothpaste", "माचिस": "Machis", "मोमबत्ती": "Mombatti",
    "आलू": "Aloo", "प्याज": "Pyaz", "प्याज़": "Pyaz", "टमाटर": "Tamatar", "लहसुन": "Lahsun", "अदरक": "Adrak",
    "हरी मिर्च": "Hari mirch", "धनिया": "Dhaniya", "जीरा": "Jeera", "हल्दी": "Haldi", "मिर्च": "Mirch",
    "लाल मिर्च": "Lal mirch", "मसाला": "Masala", "केला": "Kela", "केले": "Kele", "सेब": "Seb",
    "पोहा": "Poha", "गेहूं": "Gehun", "गेहूँ": "Gehun", "गेहू": "Gehun", "राजमा": "Rajma", "छोले": "Chhole", "नमकीन": "Namkeen", "मैगी": "Maggi", "पारले जी": "Parle-G", "पारले-जी": "Parle-G",
}


def number_key(text):
    """Normalize digits in any script to ASCII, e.g. '५००' -> '500'. Marathi ळ reads as ल (चाळीस = चालीस)."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text).replace("ळ", "ल")


def item_key(name):
    text = unicodedata.normalize("NFKC", name).casefold().replace("-", " ")
    text = "".join(" " if unicodedata.category(c).startswith(("P", "S")) else c for c in text)
    return " ".join(text.split())


COMMON_ITEMS = {item_key(hindi): latin for hindi, latin in COMMON_ITEMS.items()}


def display_name(name):
    name = " ".join(name.split()).strip(" .,-")
    return name[:1].upper() + name[1:] if name.isascii() else name


def parse_quantity(word):
    word = number_key(word.casefold())
    if re.fullmatch(r"\d+(?:\.\d+)?", word):
        return Fraction(word)
    return QUANTITY_WORDS.get(word)


def to_base_milli(quantity, unit):
    """Quantity in thousandths of the base unit (BILL-4)."""
    return int(Fraction(quantity) * UNITS[unit][1] * 1000)


def round_half_up(value):
    value = Fraction(value)
    return int((value * 2 + 1) // 2) if value >= 0 else -int((-value * 2 + 1) // 2)


def line_total(line):
    """Server-side line total in paise (BILL-7, BILL-8). None when the price is unknown."""
    if line.get("line_paise") is not None and line.get("quantity_milli") is None:
        return line["line_paise"]
    if line.get("unit_paise") is None:
        return None
    family, _ = UNITS[line["unit"]]
    price_family, price_base = UNITS[line["price_unit"]]
    if family != price_family:
        return None
    quantity_in_price_units = Fraction(line["quantity_milli"], 1000) / price_base
    return round_half_up(quantity_in_price_units * line["unit_paise"])


def recompute(lines):
    """Fill in every line total; return (lines, item_total, first_unpriced_index)."""
    total, unpriced = 0, None
    items = [line for line in lines if line["name"] != ROUND_OFF]
    round_off = [line for line in lines if line["name"] == ROUND_OFF]
    for index, line in enumerate(items):
        paise = line_total(line)
        line["line_paise"] = paise
        if paise is None:
            if unpriced is None:
                unpriced = index
        else:
            if not 0 < paise <= MAX_LINE_PAISE:
                raise ValueError(f"{line['name']} is outside the allowed amount for one item.")
            total += paise
    return items + round_off, total, unpriced


def bill_total(lines):
    return sum(line["line_paise"] or 0 for line in lines)


NOT_A_NAME = re.compile(
    rf"(?:^|\s)(?:{RUPEES}|{UNIT_PATTERN}|hisaab|hisab|हिसाब|bhav|भाव|rate|रेट|wala|wali|वाला|वाली)(?=\s|$)", re.IGNORECASE)


def plausible_name(name):
    """An item name never contains rupee, unit or rate words; if it does, the sentence was misread."""
    return bool(name) and not NOT_A_NAME.search(number_key(name)) and not re.search(r"\d", number_key(name))


def new_line(name, quantity=None, unit=None, unit_paise=None, price_unit=None, line_paise=None):
    name = COMMON_ITEMS.get(item_key(name), name)
    if quantity is not None:
        unit = unit or "pc"
        if unit not in UNITS:
            raise ValueError("unknown unit")
        if not 0 < Fraction(quantity) <= 1000:
            raise ValueError(f"The quantity for {name} looks wrong.")
    return {
        "name": display_name(name), "key": item_key(name),
        "quantity_milli": to_base_milli(quantity, unit) if quantity is not None else None,
        "unit": unit if quantity is not None else None,
        "unit_paise": unit_paise, "price_unit": price_unit or (PRICE_UNIT[unit] if quantity is not None else None),
        "line_paise": line_paise, "learn": unit_paise is not None,
    }


def apply_prices(lines, catalog):
    """Fill missing prices from the price list (BILL-9). catalog: key -> {name, unit, paise}."""
    for line in lines:
        if line["name"] == ROUND_OFF or line["quantity_milli"] is None or line["unit_paise"] is not None:
            continue
        known = catalog.get(line["key"])
        if known and UNITS[known["unit"]][0] == UNITS[line["unit"]][0]:
            line["unit_paise"], line["price_unit"], line["learn"] = known["paise"], known["unit"], False
            line["name"] = known["name"]
    return lines


# --- Local parsing (P5) -----------------------------------------------------------------

ITEM_WITH_QTY = re.compile(
    rf"(?P<qty>{QTY_PATTERN})\s*(?:(?P<unit>{UNIT_PATTERN}){END}\.?\s*)?(?P<name>[^\d,]+?)"
    rf"(?:\s+(?P<price>{NUMBER})\s*{RUPEES}?\s*(?:(?:per|ka|ki|ke|का|की|के)\s+)?"
    rf"(?P<punit>{UNIT_PATTERN})?\s*(?:wala|wali|wale|वाला|वाली|वाले|ka|ki|ke|का|की|के)?)?",
    re.IGNORECASE,
)
ITEM_AMOUNT = re.compile(
    rf"(?:₹\s*)?(?P<amount>\d+(?:\.\d+)?)\s*{RUPEES}?\s+(?:ka|ki|ke|का|की|के)\s+(?P<name>[^\d,]+)",
    re.IGNORECASE,
)
ITEM_PAAV = re.compile(rf"(?P<paav>{'|'.join(PAAV_WORDS)})(?:\s+bhar)?\s+(?P<name>[^\d,]+)", re.IGNORECASE)
ITEM_PLAIN = re.compile(r"(?P<name>[^\d,]+)", re.IGNORECASE)


RATE_FIRST = re.compile(
    rf"(?P<price>{NUMBER})\s*{RUPEES}?\s*(?:(?:per|prati|ek|प्रति|एक)\s+)?(?P<punit>{UNIT_PATTERN})\s+"
    rf"(?:ke hisaab se|ke hisab se|ke bhav se|के हिसाब से|के भाव से|wala|wali|wale|वाला|वाली|वाले)\s+(?P<rest>.+)",
    re.IGNORECASE,
)


def parse_item(text, allow_plain=False):
    """One item phrase -> line dict, or None if it can't be read locally."""
    text = number_key(" ".join(text.split())).strip(" .")
    if not text:
        return None
    # "60 rupaye kilo ke hisaab se 5 kilo chawal": the rate comes before the item.
    match = RATE_FIRST.fullmatch(text)
    if match:
        line = parse_item(match["rest"])
        price, unit = parse_number(match["price"]), UNIT_ALIASES.get(match["punit"].casefold())
        if not line or line["quantity_milli"] is None or not price or UNITS[unit][0] != UNITS[line["unit"]][0]:
            return None
        line.update(unit_paise=int(price * 100), price_unit=PRICE_UNIT[unit], learn=True)
        return line
    match = ITEM_AMOUNT.fullmatch(text)
    if match:
        return new_line(match["name"], line_paise=int(Fraction(match["amount"]) * 100))
    match = ITEM_PAAV.fullmatch(text)
    if match:
        return new_line(match["name"], Fraction(1, 4), "kg")
    match = ITEM_WITH_QTY.fullmatch(text)
    if match:
        quantity = parse_quantity(match["qty"])
        unit = UNIT_ALIASES.get(match["unit"].casefold()) if match["unit"] else "pc"
        name = match["name"]
        if quantity is None or not any(c.isalpha() for c in name):
            return None
        line = new_line(name, quantity, unit)
        if match["price"]:
            price_unit = UNIT_ALIASES.get(match["punit"].casefold()) if match["punit"] else PRICE_UNIT[unit]
            if UNITS[price_unit][0] != UNITS[unit][0]:
                return None
            # A price quoted for half a kilo ("dal 70 aadha kilo") is handled by the model; here
            # the spoken price is per one price unit.
            price = parse_number(match["price"])
            if price is None:
                return None
            line["unit_paise"], line["price_unit"], line["learn"] = int(price * 100), price_unit, True
        return line
    if allow_plain:
        match = ITEM_PLAIN.fullmatch(text)
        if match and any(c.isalpha() for c in match["name"]):
            return new_line(match["name"], 1, "pc")
    return None


def parse_items(text, allow_plain=False):
    parts = [part for part in SEPARATOR.split(text) if part.strip()]
    if not parts or len(parts) > MAX_LINES:
        return None
    lines = [parse_item(part, allow_plain) for part in parts]
    if any(line is None or not plausible_name(line["name"]) for line in lines):
        return None
    return lines


CUSTOMER = r"(?P<customer>[^\d,]+?)"
_NUMBER_WORD_PATTERN = "|".join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True))
ITEMS = rf"(?P<items>(?:(?:{QTY_WORD_PATTERN}|{_NUMBER_WORD_PATTERN}|{'|'.join(PAAV_WORDS)}){END}|₹?\d).+?)"
BILL_COMMANDS = (
    # "Ramesh 2 kilo chawal aur 1 doodh le gaya[, cash mein]"
    re.compile(rf"{CUSTOMER} (?:(?:ne|ने) )?{ITEMS},? {TOOK_AWAY}(?P<cash>,? {CASH})?", re.IGNORECASE),
    # "Ramesh ne 2 kilo chawal liya[, cash mein]"
    re.compile(rf"{CUSTOMER} (?:ne|ने) {ITEMS},? {TOOK}(?P<cash>,? {CASH})?", re.IGNORECASE),
    # "Ramesh ko 2 kilo chawal diya"
    re.compile(rf"{CUSTOMER} (?:ko|को) {ITEMS},? {GAVE}(?P<cash>,? {CASH})?", re.IGNORECASE),
    # "Ramesh 2 kilo chawal, cash mein" or "2 kilo chawal aur 1 doodh, cash mein"
    re.compile(rf"(?:{CUSTOMER} )?{ITEMS},? (?P<cash>{CASH})", re.IGNORECASE),
)


def parse_bill_command(phrase):
    """Return (kind, customer_phrase_or_None, lines) for a local bill, or None (BILL-1, BILL-24)."""
    phrase = number_key(phrase)
    for pattern in BILL_COMMANDS:
        match = pattern.fullmatch(phrase)
        if not match:
            continue
        lines = parse_items(match["items"])
        if not lines:
            return None
        # "Ramesh 500 ka saamaan le gaya" is a plain amount, handled by the existing credit rules.
        if len(lines) == 1 and lines[0]["quantity_milli"] is None and lines[0]["key"] in GOODS_ONLY:
            if not match["cash"]:
                return None
        kind = "cash_sale" if match["cash"] else "credit"
        customer = match.groupdict().get("customer")
        if kind == "credit" and not customer:
            return None
        return kind, customer, lines
    return None


# --- Draft edits (BILL-16) ----------------------------------------------------------------

REMOVE = re.compile(r"(?P<name>[^\d]+?) (?:hatao|hata do|hatado|nikalo|nikal do|mat do|cancel karo|हटाओ|हटा दो|निकालो)", re.IGNORECASE)
REMOVE_EN = re.compile(r"(?:remove|delete) (?P<name>[^\d]+)", re.IGNORECASE)
ADD = re.compile(r"(?:aur|और|plus|add) (?P<items>.+)", re.IGNORECASE)
ROUND = re.compile(
    rf"(?:(?:total|kul|कुल) )?(?:₹\s*)?(?P<amount>\d+(?:\.\d+)?)\s*{RUPEES}? (?:kar do|karo|kar dijiye|kar de|कर दो|करो|लगा दो|laga do)",
    re.IGNORECASE,
)
QTY_EDIT = (
    re.compile(rf"(?P<name>[^\d]+?) (?P<qty>{QTY_PATTERN})\s*(?P<unit>{UNIT_PATTERN})?(?: (?:kar do|karo|कर दो))?", re.IGNORECASE),
    re.compile(rf"(?P<qty>{QTY_PATTERN})\s*(?P<unit>{UNIT_PATTERN})? (?P<name>[^\d]+?)", re.IGNORECASE),
)
PRICE_EDIT = re.compile(
    rf"(?P<name>[^\d]+?) (?:ka rate |का रेट |rate )?(?P<price>\d+(?:\.\d+)?|{'|'.join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True))})\s*{RUPEES}?\s*(?P<punit>{UNIT_PATTERN})?\s*(?:ka|ki|ke|wala|wali|wale|का|की|के|वाला|वाली)",
    re.IGNORECASE,
)
PRICE_ANSWER = re.compile(
    rf"(?:₹\s*)?(?P<price>{NUMBER})\s*{RUPEES}?\s*(?:(?:per|ka|ki|ke|का|की|के|ek|एक|प्रति)\s+){{0,2}}(?P<punit>{UNIT_PATTERN})?(?: (?:ka|ki|ke|का|की|के|hai|है))?",
    re.IGNORECASE,
)
TO_CREDIT = re.compile(r"(?:udhaar|udhar|उधार)(?: (?:mein|me|में))?(?: (?:daalo|daal do|likho|likh do|kar do|डालो|लिखो))?", re.IGNORECASE)
TO_CASH = re.compile(rf"{CASH}(?: (?:hai|है|kar do|karo|कर दो))?", re.IGNORECASE)


def find_line(lines, spoken):
    """Indexes of lines whose name matches the spoken name (BILL-18)."""
    key = item_key(spoken)
    if not key:
        return []
    exact = [i for i, line in enumerate(lines) if line["name"] != ROUND_OFF and line["key"] == key]
    if exact:
        return exact
    words = set(key.split())
    return [i for i, line in enumerate(lines)
            if line["name"] != ROUND_OFF and words <= set(line["key"].split())]


def parse_price_answer(phrase):
    """'60', '60 rupaye kilo' -> (paise, price_unit_or_None)."""
    match = PRICE_ANSWER.fullmatch(number_key(phrase).strip(" .?!।"))
    price = parse_number(match["price"]) if match else None
    if not price:
        return None
    unit = UNIT_ALIASES.get(match["punit"].casefold()) if match["punit"] else None
    return int(price * 100), unit


def parse_bill_edit(phrase, lines):
    """Return (op, args) for a local draft edit, or None."""
    phrase = number_key(" ".join(phrase.split())).strip(" .?!।")
    if TO_CREDIT.fullmatch(phrase):
        return "to_credit", {}
    if TO_CASH.fullmatch(phrase):
        return "to_cash", {}
    match = ROUND.fullmatch(phrase)
    if match:
        return "round_off", {"paise": int(Fraction(match["amount"]) * 100)}
    match = REMOVE.fullmatch(phrase) or REMOVE_EN.fullmatch(phrase)
    if match:
        return "remove_item", {"name": match["name"]}
    match = ADD.fullmatch(phrase)
    if match:
        added = parse_items(match["items"], allow_plain=True)
        return ("add_item", {"lines": added}) if added else None
    match = PRICE_EDIT.fullmatch(phrase)
    if match and find_line(lines, match["name"]):
        unit = UNIT_ALIASES.get(match["punit"].casefold()) if match["punit"] else None
        return "set_price", {"name": match["name"], "paise": int(parse_number(match["price"]) * 100), "unit": unit}
    for pattern in QTY_EDIT:
        match = pattern.fullmatch(phrase)
        if match and find_line(lines, match["name"]):
            quantity = parse_quantity(match["qty"])
            if quantity is None:
                continue
            unit = UNIT_ALIASES.get(match["unit"].casefold()) if match["unit"] else None
            return "edit_item", {"name": match["name"], "quantity": quantity, "unit": unit}
    return None


# --- Number evidence (BILL-6) --------------------------------------------------------------

HALF_MORE = {"saadhe", "sadhe", "साढ़े", "साढे"}  # "saadhe teen" = 3.5, "saadhe teen sau" = 350


def compound_numbers(tokens):
    """Values of number phrases like 'ek sau chalis' (140) or 'do hazaar paanch sau' (2500)."""
    values, total, current, half, active = set(), Fraction(0), Fraction(0), False, False

    def flush():
        nonlocal total, current, active
        if active:
            values.add(total + current)
        total, current, active = Fraction(0), Fraction(0), False

    for token in tokens:
        word = token.casefold()
        if word in HALF_MORE:
            half = True
            continue
        value = None
        if re.fullmatch(r"\d+(?:\.\d+)?", word):
            value = Fraction(word)
        elif word in QUANTITY_WORDS or word in NUMBER_WORDS:
            value = Fraction(QUANTITY_WORDS.get(word, NUMBER_WORDS.get(word)))
        if value is not None:
            current += value + (Fraction(1, 2) if half else 0)
            half, active = False, True
        elif word in NUMBER_UNITS:
            scale = NUMBER_UNITS[word]
            if scale == 100:
                current = (current or 1) * 100
            else:
                total, current = (total + (current or 1)) * scale, Fraction(0)
            active = True
        else:
            flush()
            half = False
    flush()
    return values


def spoken_numbers(transcript):
    """Every number the transcript contains, as digits or number words."""
    text = number_key(unicodedata.normalize("NFKC", transcript).casefold())
    numbers = {Fraction(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", text)}
    tokens = re.findall(r"[^\s,.!?।]+", text)
    for i, token in enumerate(tokens):
        value = QUANTITY_WORDS.get(token, NUMBER_WORDS.get(token))
        if value is not None:
            numbers.add(Fraction(value))
        if token in PAAV_WORDS:
            numbers.update({Fraction(1, 4), Fraction(250)})
        if token in NUMBER_UNITS:
            before = (parse_quantity(tokens[i - 1]) or NUMBER_WORDS.get(tokens[i - 1])) if i else None
            numbers.add(Fraction((before or 1) * NUMBER_UNITS[token]))
    return numbers | compound_numbers(tokens)


def numbers_were_spoken(values, transcript):
    """True when every model number appears in the transcript (allowing ×1000 unit scaling)."""
    spoken = spoken_numbers(transcript)
    for value in values:
        if value is None:
            continue
        value = Fraction(value)
        if value == 1 or value in spoken or value * 1000 in spoken or value / 1000 in spoken:
            continue
        return False
    return True


# --- Setting a rate directly (BILL-12) ---------------------------------------------------

RATE_COMMANDS = (
    # "chawal ka rate 60 rupaye kilo", "चावल का भाव 60 रुपये किलो है"
    re.compile(
        rf"(?P<name>[^\d,]+?) (?:ka|का|ki|की) (?:rate|daam|dam|bhav|bhaav|keemat|kimat|रेट|दाम|भाव|कीमत) "
        rf"(?:hai |है )?(?P<price>{NUMBER})\s*{RUPEES}?\s*(?:(?:per|prati|ek|प्रति|एक)\s+)?"
        rf"(?P<unit>{UNIT_PATTERN})?(?: (?:hai|है|kar do|karo|कर दो|rakho|रखो))?",
        re.IGNORECASE,
    ),
    # "chawal 60 rupaye kilo hai"
    re.compile(
        rf"(?P<name>[^\d,]+?) (?P<price>{NUMBER})\s*{RUPEES}\s*(?:(?:per|prati|ek|प्रति|एक)\s+)?"
        rf"(?P<unit>{UNIT_PATTERN}) (?:hai|है)",
        re.IGNORECASE,
    ),
)


def parse_rate_command(phrase):
    """Return (item_name, paise, unit_or_None) for a direct rate update, or None."""
    phrase = number_key(" ".join(phrase.split())).strip(" .?!।")
    for pattern in RATE_COMMANDS:
        match = pattern.fullmatch(phrase)
        if match and any(c.isalpha() for c in match["name"]):
            price = parse_number(match["price"])
            if not price:
                return None
            unit = UNIT_ALIASES.get(match["unit"].casefold()) if match["unit"] else None
            return match["name"], int(price * 100), PRICE_UNIT.get(unit) if unit else None
    return None


LEADING_QUANTITY = re.compile(
    rf"^(?:(?:{QTY_PATTERN}|{'|'.join(PAAV_WORDS)}){END}\s*)?(?:(?:{UNIT_PATTERN}){END}\s*)?", re.IGNORECASE)


def strip_quantity(text):
    """'2 kilo chawal' -> 'chawal'. Models sometimes copy the quantity into the item name."""
    stripped = LEADING_QUANTITY.sub("", number_key(" ".join(text.split())), count=1).strip()
    return stripped or text
