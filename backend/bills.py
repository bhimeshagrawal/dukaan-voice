"""Multi-item bills: units, local parsing, pricing and totals (spec 01).

Everything here is deterministic. The language model may extract item lines, but every
quantity conversion, line total and bill total is computed in this module (principle P2).
"""
import json
import re
import unicodedata
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

if __package__:
    from .errors import UserError
else:
    from errors import UserError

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
    "चालीस": 40, "चाळीस": 40, "पैंतालीस": 45, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90,
}

# Every Hindi number word from 11 to 99 (बासठ, पैंसठ, उनसठ…), from the same library the speech output uses.
try:
    from indic_numtowords import num2words as _hindi_words
    for _n in range(11, 100):
        NUMBER_WORDS.setdefault(unicodedata.normalize("NFC", _hindi_words(_n, lang="hi")), _n)
except ImportError:  # pragma: no cover - the dependency is in backend/requirements.txt
    pass

# English number words, as spoken and as speech-to-text writes them in Devanagari ("सिक्स्टी" = sixty).
_ENGLISH_ONES = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फ़ोर": 4, "फाइव": 5, "फ़ाइव": 5, "सिक्स": 6, "सेवन": 7, "एट": 8, "नाइन": 9,
}
_ENGLISH_TENS = {
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    "टेन": 10, "ट्वेंटी": 20, "ट्वेन्टी": 20, "थर्टी": 30, "फोर्टी": 40, "फ़ोर्टी": 40, "फिफ्टी": 50, "फ़िफ़्टी": 50,
    "सिक्स्टी": 60, "सिक्सटी": 60, "सेवेंटी": 70, "सेवनटी": 70, "एटी": 80, "एइटी": 80, "नाइंटी": 90, "नाइन्टी": 90,
}
QUANTITY_WORDS.update(_ENGLISH_ONES)
NUMBER_WORDS.update(_ENGLISH_TENS)

# "paav" is a quarter kilo on its own ("paav bhar jeera").
PAAV_WORDS = {"paav", "pav", "pao", "पाव"}
QTY_WORD_PATTERN = "|".join(sorted(map(re.escape, QUANTITY_WORDS), key=len, reverse=True))
QTY_PATTERN = r"\d+(?:\.\d+)?|" + QTY_WORD_PATTERN
# Python's \b fails after Devanagari vowel signs (दो, किलो), so word ends are checked explicitly.
END = r"(?=[\s,.]|$)"
NUMBER_UNITS = {"sau": 100, "सौ": 100, "hazaar": 1000, "hazar": 1000, "हजार": 1000, "हज़ार": 1000,
                "hundred": 100, "हंड्रेड": 100, "thousand": 1000, "थाउजेंड": 1000, "थाउज़ेंड": 1000}
_WORDS = "|".join(sorted(map(re.escape, {**QUANTITY_WORDS, **NUMBER_WORDS}), key=len, reverse=True))
_UNITS = "|".join(map(re.escape, NUMBER_UNITS))
# A rupee figure as digits or words: "60", "saath", "dedh sau", "do hazaar".
# "140", "saath", "dedh sau", "ek sau chalis", "do hazaar paanch sau": digits or a number phrase.
NUMBER = rf"(?:\d+(?:\.\d+)?|(?:(?:{_WORDS}) )?(?:{_UNITS})(?: (?:{_WORDS}) (?:{_UNITS}))?(?: (?:{_WORDS}))?|(?:{_WORDS}))"


def parse_number(text):
    """'60', 'saath', 'dedh sau', 'do hazaar' -> Fraction, or None."""
    words = number_key(text.casefold()).split()
    if len(words) == 1 and re.fullmatch(r"\d+(?:\.\d+)?", words[0]):
        return Fraction(words[0])
    if len(words) == 1 and number_word_value(words[0]) is not None:
        return Fraction(number_word_value(words[0]))
    if words and words[-1] in NUMBER_UNITS:
        count = {**QUANTITY_WORDS, **NUMBER_WORDS}.get(words[0], 1) if len(words) == 2 else 1 if len(words) == 1 else None
        return None if count is None else Fraction(count) * NUMBER_UNITS[words[-1]]
    if 2 <= len(words) <= 5 and any(word in NUMBER_UNITS for word in words):
        values = compound_numbers(words)  # "ek sau chalis" -> 140
        return max(values) if values else None
    return None

RUPEES = r"(?:rs\.?|₹|rupaye|rupay|rupees?|रुपये|रुपए|रुपया|रुपियाँ|रुपियां|रुपीस|रुपीज़|रुपीज|रूपीस)"
MONEY_NUMBER = rf"(?:\d+(?:,\d+)*(?:\.\d+)?|(?:{_WORDS}|{_UNITS})(?:[ -](?:{_WORDS}|{_UNITS}|and))*)"
SPOKEN_MONEY = re.compile(
    rf"(?<!\w)(?P<rupees>{MONEY_NUMBER})\s*{RUPEES}(?!\w)"
    rf"(?:\s+(?:(?:and|aur|और)\s+)?(?P<paise>{MONEY_NUMBER})\s+(?:pais[ae]|पैसा|पैसे)(?!\w))?",
    re.IGNORECASE,
)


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
    """Normalize digits in any script to ASCII without changing item or customer names."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def item_key(name):
    text = unicodedata.normalize("NFKC", name).casefold().replace("-", " ")
    text = "".join(" " if unicodedata.category(c).startswith(("P", "S")) else c for c in text)
    return " ".join(text.split())


COMMON_ITEMS = {item_key(hindi): latin for hindi, latin in COMMON_ITEMS.items()}
GROCERY_DATA = Path(__file__).resolve().parents[1] / "frontend" / "src" / "i18n"
GROCERY_ALIASES = json.loads((GROCERY_DATA / "groceryAliases.json").read_text(encoding="utf-8"))
GROCERY_LABELS = json.loads((GROCERY_DATA / "groceryLabels.json").read_text(encoding="utf-8"))
ALIAS_KEYS = {item_key(alias): item_key(key) for key, aliases in GROCERY_ALIASES.items() for alias in aliases}

# Store every candidate group. A shared regional name must not hide a second matching rate.
GROCERY_TERMS = defaultdict(set)
for alias, group in ALIAS_KEYS.items():
    GROCERY_TERMS[alias].add(group)
for name, labels in GROCERY_LABELS.items():
    key = item_key(name)
    group = ALIAS_KEYS.get(key, key)
    GROCERY_TERMS[key].add(group)
    for label in labels.values():
        GROCERY_TERMS[item_key(label)].add(group)
for alias, name in COMMON_ITEMS.items():
    key = item_key(name)
    GROCERY_TERMS[alias].add(ALIAS_KEYS.get(key, key))

MAX_GROCERY_WORDS = max(len(term.split()) for term in GROCERY_TERMS)


def grocery_keys(name):
    """Alias groups for matching only; never use them as persisted rate keys."""
    key = item_key(name)
    return GROCERY_TERMS.get(key, {key})


def catalog_item(key, catalog):
    """Find an exact rate or one equivalent record in this shop's catalog."""
    if key in catalog:
        return catalog[key]
    groups = grocery_keys(key)
    matches = [record for stored_key, record in catalog.items() if grocery_keys(stored_key) & groups]
    if len(matches) > 1:
        names = " or ".join(f"“{record['name']}”" for record in matches)
        raise UserError(f"“{key}” matches more than one item. Please say the exact name: {names}.")
    return matches[0] if matches else None


def grocery_names(name):
    groups = grocery_keys(name)
    return (name, *groups, *(term for term, keys in GROCERY_TERMS.items() if keys & groups))


def grocery_mentions(text, item_names=()):
    """Find complete known items, ignoring smaller terms inside a longer recognized name."""
    item_names = {item_key(name) for name in item_names}
    max_words = max(MAX_GROCERY_WORDS, max((len(name.split()) for name in item_names), default=0))
    for clause in re.split(r"[,;.!?।؟،]+", text):
        words = clause.split()
        covered_until = 0
        for start in range(len(words)):
            for end in range(min(len(words), start + max_words), start, -1):
                name = " ".join(words[start:end])
                key = item_key(name)
                if key in item_names or key in GROCERY_TERMS:
                    if end > covered_until:
                        yield name
                        covered_until = end
                    break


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
    """An item name never contains rupee, unit, rate or number words; if it does, the sentence was misread."""
    text = number_key(name)
    if not text or NOT_A_NAME.search(text) or re.search(r"\d", text):
        return False
    return not any(word in NUMBER_UNITS or number_word_value(word) is not None for word in text.casefold().split())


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
    """Resolve bill items against the shop's price list and fill compatible missing rates."""
    for line in lines:
        if line["name"] == ROUND_OFF:
            continue
        known = catalog_item(line["key"], catalog)
        if not known:
            continue
        line.update(key=known["item_key"], name=known["name"])
        if line["quantity_milli"] is not None and line["unit_paise"] is None and UNITS[known["unit"]][0] == UNITS[line["unit"]][0]:
            line["unit_paise"], line["price_unit"], line["learn"] = known["paise"], known["unit"], False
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
    rf"(?:ke hisaab se|ke hisab se|ke bhav se|के हिसाब से|के भाव से|wala|wali|wale|वाला|वाली|वाले|mein|me|में)\s+(?P<rest>.+)",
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
        if match and any(c.isalpha() for c in match["name"]) and plausible_name(match["name"]):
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


CLAUSE_VERB = re.compile(rf"\s+(?P<verb>{TOOK_AWAY}|{GAVE})(?:\s+(?:hai|है|tha|था))?\s+", re.IGNORECASE)
GAVE_VERB = re.compile(rf"^{GAVE}$", re.IGNORECASE)
# "Riya dukaan pe aayi hai, usko …": the name comes first, then a pronoun stands in for it.
VISIT_LEAD = re.compile(
    r"^(?P<customer>[^\d,]+?)\s+(?:dukaan|dukan|दुकान)\s+(?:pe|par|पे|पर)\s+(?:aayi|aaya|aaye|ayi|aya|आई|आया|आए|आयी)"
    r"(?:\s+(?:hai|है|thi|tha|थी|था))?\s*,?\s+(?:aur\s+|और\s+)?(?:usko|use|unko|unhe|उसको|उसे|उनको|उन्हें)\s+(?P<rest>.+)$",
    re.IGNORECASE)
# Credit markers at the end: "udhaar pe", "उधार में", and "धार पे" (उधार with the first syllable lost).
CREDIT_TAIL = re.compile(r"\s*,?\s+(?:udhaar|udhar|उधार|धार)(?:\s+(?:pe|par|mein|me|में|पे|पर))?\s*$", re.IGNORECASE)


def normalize_order(phrase):
    """Rewrite conversational orders into the shapes the parser reads."""
    match = VISIT_LEAD.match(phrase)
    if match:
        phrase = f"{match['customer']} ko {match['rest']}"
    return CREDIT_TAIL.sub("", phrase)
TRAILING_QUANTITY = re.compile(rf"^(?P<qty>(?:{QTY_PATTERN}|{'|'.join(PAAV_WORDS)}){END}(?:\s*(?:{UNIT_PATTERN}){END})?)(?P<rest>.*)$",
                               re.IGNORECASE)
RATE_LEAD = re.compile(
    rf"^(?P<rate>(?:{NUMBER})\s*{RUPEES}?\s*(?:(?:per|prati|ek|प्रति|एक)\s+)?(?:{UNIT_PATTERN})\s+"
    rf"(?:ke hisaab se|ke hisab se|ke bhav se|के हिसाब से|के भाव से|wala|wali|wale|वाला|वाली|वाले|mein|me|में)\s+)(?P<item>.+)$",
    re.IGNORECASE,
)


def reorder_trailing_quantities(phrase):
    """'Ramesh sixty rupees kilo mein aloo le gaya hai paanch kilo aur ...' ->
    'Ramesh sixty rupees kilo mein paanch kilo aloo aur ... le gaya'. None if the phrase isn't shaped like that."""
    pieces = CLAUSE_VERB.split(phrase + " ")  # split keeps the matched verb at odd positions
    if len(pieces) < 3:
        return None
    verbs = pieces[1::2]
    gave = all(GAVE_VERB.match(verb) for verb in verbs)
    if not gave and any(GAVE_VERB.match(verb) for verb in verbs):
        return None  # Mixed "diya" and "le gaya" in one order: leave it to the model.
    verb = "diya" if gave else "le gaya"
    clauses = []
    head = pieces[0]
    for piece in pieces[2::2]:
        match = TRAILING_QUANTITY.match(piece.strip())
        if not match:
            return None
        qty, rest = match["qty"], match["rest"].strip(" ,")
        clauses.append((head, qty))
        joiner = re.match(r"^(?:,\s*)?(?:aur|और|and)\s+(?P<next>.+)$", rest, re.IGNORECASE)
        if rest and not joiner:
            return None
        head = joiner["next"] if joiner else ""
    if head:
        return None
    parts = []
    for index, (body, qty) in enumerate(clauses):
        customer = ""
        if index == 0:
            ko = re.match(r"^(?P<customer>[^\d,]+?)\s+(?:ko|को)\s+(?P<body>.+)$", body, re.IGNORECASE) if gave else None
            lead = ko or re.match(rf"^(?P<customer>[^\d,]+?)\s+(?=(?:{NUMBER}|\d))", body, re.IGNORECASE)
            if not lead:
                return None
            customer = f"{lead['customer']} ko" if ko else lead["customer"]
            body = ko["body"] if ko else body[lead.end():]
        rate = RATE_LEAD.match(body)
        part = f"{rate['rate']}{qty} {rate['item']}" if rate else f"{qty} {body}"
        parts.append(f"{customer} {part}".strip() if customer else part)
    return " aur ".join(parts) + f" {verb}"


def parse_bill_command(phrase):
    """Return (kind, customer_phrase_or_None, lines) for a local bill, or None (BILL-1, BILL-24)."""
    phrase = normalize_order(number_key(phrase))
    reordered = reorder_trailing_quantities(phrase)
    if reordered:
        result = parse_bill_command(reordered)
        if result:
            return result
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
    rf"(?:₹\s*)?(?P<price>{NUMBER})\s*{RUPEES}?\s*(?:(?:per|an?|ka|ki|ke|का|की|के|ek|एक|प्रति)\s+){{0,2}}(?P<punit>{UNIT_PATTERN})?(?: (?:ka|ki|ke|का|की|के|hai|है))?",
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
    groups = grocery_keys(key)
    aliases = [i for i, line in enumerate(lines)
               if line["name"] != ROUND_OFF and grocery_keys(line["key"]) & groups]
    if aliases:
        return aliases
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
        elif number_word_value(word) is not None:
            value = Fraction(number_word_value(word))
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
        value = number_word_value(token)
        if value is not None:
            numbers.add(Fraction(value))
        if token in PAAV_WORDS:
            numbers.update({Fraction(1, 4), Fraction(250)})
        if token in NUMBER_UNITS:
            before = (parse_quantity(tokens[i - 1]) or NUMBER_WORDS.get(tokens[i - 1])) if i else None
            numbers.add(Fraction((before or 1) * NUMBER_UNITS[token]))
    return numbers | compound_numbers(tokens)


def parse_money_number(text):
    tokens = number_key(text.casefold().replace(",", "").replace("-", " ")).split()
    return max(compound_numbers(token for token in tokens if token != "and"), default=None)


def spoken_currency_amounts(transcript):
    """Read complete expressions like 'two hundred and fifty rupees' or '875 रुपये 50 पैसे'."""
    values = set()
    for match in SPOKEN_MONEY.finditer(" ".join(transcript.split())):
        rupees = parse_money_number(match["rupees"])
        if rupees is None:
            continue
        if match["paise"] is None:
            values.add(rupees)
            continue
        paise = parse_money_number(match["paise"])
        if rupees.denominator == 1 and paise is not None and 0 <= paise < 100 and paise.denominator == 1:
            values.add(rupees + paise / 100)
    return values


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


# Today's price, announced without a sale: "aloo 5rs kilo k hisab se aaj bechunga",
# "आज आलू पाँच रुपये किलो के हिसाब से बेचूंगा", "aaj tamatar 40 rupaye kilo", "pyaz 30 ka kilo chal raha hai".
TODAY = r"(?:aaj|aj|आज)(?:\s+(?:se|से))?"
SELLING = (
    r"(?:bechunga|bechungi|bechenge|bechega|bechegi|bikega|bikegi|bikenge|milega|milegi|milenge|dunga|dungi|denge|"
    r"chal raha hai|chal rahi hai|chalega|chalegi|hai|hain|rahega|rahegi|"
    r"बेचूंगा|बेचूँगा|बेचूंगी|बेचेंगे|बेचेगा|बिकेगा|बिकेगी|बिकेंगे|मिलेगा|मिलेगी|मिलेंगे|दूंगा|दूँगा|देंगे|"
    r"चल रहा है|चल रही है|चलेगा|चलेगी|है|हैं|रहेगा|रहेगी)"
)
PRICE_ANNOUNCEMENT = re.compile(
    rf"(?:{TODAY}\s+)?(?P<name>[^\d,]+?)\s+(?:{TODAY}\s+)?(?:(?:ka|का|ki|की)\s+)?"
    rf"(?:(?:rate|daam|dam|bhav|bhaav|keemat|रेट|दाम|भाव|कीमत)\s+)?"
    rf"(?P<price>{NUMBER})\s*{RUPEES}?\s*(?:(?:ka|का|ki|की|per|prati|ek|प्रति|एक)\s+)?(?P<unit>{UNIT_PATTERN})"
    rf"(?:\s+(?:k|ke|ka|के|का)\s+(?:hisab|hisaab|हिसाब)\s+(?:se|से))?(?:\s+{TODAY})?(?:\s+{SELLING})*",
    re.IGNORECASE,
)


def parse_rate_command(phrase):
    """Return (item_name, paise, unit_or_None) for a direct rate update, or None."""
    phrase = number_key(" ".join(phrase.split())).strip(" .?!।")
    for pattern in (*RATE_COMMANDS, PRICE_ANNOUNCEMENT):
        match = pattern.fullmatch(phrase)
        if match and any(c.isalpha() for c in match["name"]) and plausible_name(match["name"]):
            price = parse_number(match["price"])
            if not price:
                return None
            unit = UNIT_ALIASES.get(match["unit"].casefold()) if match["unit"] else None
            return match["name"], int(price * 100), PRICE_UNIT.get(unit) if unit else None
    return None


# Stock intake and batch rate updates never enter a customer's ledger.
STOCK_QTY = rf"(?:{MONEY_NUMBER}|{'|'.join(PAAV_WORDS)})"
STOCK_UNIT_ALIASES = {
    **UNIT_ALIASES, "pack": "pc", "packs": "pc", "पैक": "pc",
    # English speech recognition can spell a liquid unit as "litter".
    "litter": "l", "litters": "l",
}
STOCK_UNITS = "(?:" + "|".join(sorted(map(re.escape, STOCK_UNIT_ALIASES), key=len, reverse=True)) + ")"
STOCK_PREFIX = re.compile(
    r"^(?:(?:please|pl[sz]|कृपया|प्लीज़|प्लीज)\s+)?"
    r"(?:add(?: new)?(?: stock| inventory| to (?:stock|inventory))|(?:record|log) (?:stock|inventory)|"
    r"(?:stock|inventory) (?:received|intake|add(?: kar(?:o| do))?|mein (?:add karo|add kar do|jodo))|"
    r"received (?:new )?(?:stock|inventory)|restocked|new stock|"
    r"(?:स्टॉक|इन्वेंटरी) (?:आया|आई|जोड़ो|जोड़ दो|ऐड करो|एड करो|में (?:जोड़ो|जोड़ दो|डालो|ऐड करो|एड करो|ऐड कर दो|एड कर दो))|"
    rf"(?:stock|inventory|स्टॉक|इन्वेंटरी)(?: (?:mein|में))?(?=\s+{STOCK_QTY}\s*{STOCK_UNITS}(?:\s|$)))"
    r"(?=\s|[:,]|$)\s*[:,]?\s*", re.IGNORECASE,
)
STOCK_SUFFIX = re.compile(
    r"\s+(?:to (?:my |the )?(?:stock|inventory)|(?:stock|inventory) mein (?:add karo|add kar do|jodo)|"
    r"(?:स्टॉक|इन्वेंटरी) में (?:जोड़ो|जोड़ दो|डालो|ऐड करो|एड करो|ऐड कर दो|एड कर दो))$",
    re.IGNORECASE,
)
RATE_BATCH = re.compile(
    r"^(?:(?:please|कृपया)\s+)?(?:set (?:the )?rates|update (?:the )?(?:rates|rate chart)|rate chart update|"
    r"today'?s rates|aaj ke rates|आज के (?:रेट|दाम)|रेट अपडेट करो|दाम बदलो)\s*[:,]?\s+",
    re.IGNORECASE,
)
STOCK_STARTS = re.compile(rf"(?<!\S){STOCK_QTY}\s*{STOCK_UNITS}(?=\s|$)", re.IGNORECASE)
UNCLEAR_STOCK_START = re.compile(
    rf"^(?:had stock|had stopped|add stop)\s+{STOCK_QTY}\s*{STOCK_UNITS}(?=\s|$)", re.IGNORECASE,
)
STOCK_QUANTITY = (
    re.compile(rf"(?P<qty>{STOCK_QTY})\s*(?P<unit>{STOCK_UNITS})\s+(?:of\s+)?(?P<name>.+)", re.IGNORECASE),
    re.compile(rf"(?P<name>.+?)\s+(?P<qty>{STOCK_QTY})\s*(?P<unit>{STOCK_UNITS})", re.IGNORECASE),
)
STOCK_RATE = re.compile(
    rf"(?P<name>.+?)\s+(?:is\s+|at\s+|@\s*)?(?P<rate>₹\s*{MONEY_NUMBER}|{MONEY_NUMBER}\s*{RUPEES})"
    rf"\s*(?:(?:per|प्रति|/|a|an)\s*)?(?P<unit>{STOCK_UNITS})?",
    re.IGNORECASE,
)
STOCK_END = re.compile(
    r"\s+(?:aay[aei]|aa gay[aei]|आया|आए|आई|आ गया|आ गई|arrived|add kar(?:o| do)|"
    r"(?:ऐड|एड) कर(?:ो| दो)|जोड़ो|जोड़ दो|डालो)$", re.IGNORECASE,
)
STOCK_UNSAFE = re.compile(
    rf"(?:^|\s)(?:{TOOK_AWAY}|{CASH}|on credit|on .{{1,50}}(?:'s|’s) tab|"
    r"udhaar|udhar|उधार|paid|sold|from|no|not|except|don'?t|nahi|nahin|नहीं|मत)(?=\s|$)",
    re.IGNORECASE,
)


def inventory_rate(phrase):
    rate = parse_rate_command(phrase)
    if rate is None:
        match = STOCK_RATE.fullmatch(phrase)
        if match and match["unit"] and plausible_name(match["name"]):
            amount = parse_money_number(re.sub(RUPEES, "", match["rate"], flags=re.IGNORECASE).strip())
            if amount and (amount * 100).denominator == 1:
                rate = match["name"], int(amount * 100), PRICE_UNIT[STOCK_UNIT_ALIASES[match["unit"].casefold()]]
    if rate:
        name, paise, unit = rate
        if unit and 0 < paise <= MAX_LINE_PAISE:
            return new_line(name, unit_paise=paise, price_unit=unit)
    return None


def stock_line(phrase):
    """A stock quantity, optionally followed by a separately marked selling rate."""
    rate = STOCK_RATE.fullmatch(phrase)
    if rate:
        phrase = rate["name"]
    for pattern in STOCK_QUANTITY:
        match = pattern.fullmatch(phrase)
        if not match or not plausible_name(match["name"]) or len(list(grocery_mentions(match["name"]))) > 1:
            continue
        words = match["qty"].casefold()
        quantity = Fraction(1, 4) if words in PAAV_WORDS else parse_money_number(words)
        unit = STOCK_UNIT_ALIASES[match["unit"].casefold()]
        if quantity is None or not 0 < quantity <= 1000 or to_base_milli(quantity, unit) <= 0:
            return None
        name = match["name"]
        if not rate:
            return new_line(name, quantity, unit)
        amount = parse_money_number(re.sub(RUPEES, "", rate["rate"], flags=re.IGNORECASE).strip())
        rate_unit = STOCK_UNIT_ALIASES[rate["unit"].casefold()] if rate["unit"] else unit
        if UNITS[unit][0] == UNITS[rate_unit][0] and amount and 0 < amount * 100 <= MAX_LINE_PAISE \
                and (amount * 100).denominator == 1:
            return new_line(name, quantity, unit, int(amount * 100), PRICE_UNIT[rate_unit])
        return None
    return None


def parse_inventory(text):
    """Parse all stock or rate clauses before accepting any of them."""
    phrase = number_key(" ".join(unicodedata.normalize("NFKC", text).split())).strip(" .?!।")
    prefix = STOCK_PREFIX.match(phrase)
    suffix = STOCK_SUFFIX.search(phrase)
    rates = RATE_BATCH.match(phrase)
    stock = prefix or suffix
    if not stock and UNCLEAR_STOCK_START.match(phrase):
        raise UserError("I didn't catch the stock instruction. Say ‘stock received’ and repeat the items.")
    if stock:
        phrase = STOCK_END.sub("", phrase[prefix.end() if prefix else 0:suffix.start() if suffix else None])
        phrase = re.sub(r"^(?:please\s+)?add\s+", "", phrase, flags=re.IGNORECASE)
    elif rates:
        phrase = phrase[rates.end():]
    if STOCK_UNSAFE.search(phrase):
        if stock or rates:
            raise UserError("I heard conflicting instructions. Repeat just the stock or rate update.")
        return None
    if stock or rates:
        phrase = re.sub(rf"\b(hundred|thousand) and (?=(?:{_WORDS})(?:\s|$))", r"\1 ", phrase,
                        flags=re.IGNORECASE)
    parts = [part.strip() for part in SEPARATOR.split(phrase) if part.strip()]
    if stock:
        # When conjunctions are lost, a second leading quantity and unit still starts a new line.
        separated = []
        for part in parts:
            starts = [mark.start() for mark in STOCK_STARTS.finditer(part)]
            boundaries = starts + [len(part)] if starts and starts[0] == 0 else [0, len(part)]
            separated.extend(part[a:b].strip() for a, b in zip(boundaries, boundaries[1:]))
        parts = separated
        lines = [stock_line(part) for part in parts[:MAX_LINES]]
    else:
        if not rates and len(parts) < 2:
            return None
        lines = [inventory_rate(part) for part in parts[:MAX_LINES]]
        if not rates and not all(lines):
            if not any(lines) or not any(list(grocery_mentions(part)) for part, line in zip(parts, lines) if line is None):
                return None
    if not lines or len(parts) > MAX_LINES or any(line is None or not 0 < len(line["name"]) <= 60 for line in lines):
        raise UserError("I couldn't read every item. Repeat the whole stock update with each quantity and unit, "
                        "or each item's rate per unit.")
    return lines


LEADING_QUANTITY = re.compile(
    rf"^(?:(?:{QTY_PATTERN}|{'|'.join(PAAV_WORDS)}){END}\s*)?(?:(?:{UNIT_PATTERN}){END}\s*)?", re.IGNORECASE)


def strip_quantity(text):
    """'2 kilo chawal' -> 'chawal'. Models sometimes copy the quantity into the item name."""
    stripped = LEADING_QUANTITY.sub("", number_key(" ".join(text.split())), count=1).strip()
    return stripped or text


# --- Phone numbers spoken aloud (voice WhatsApp sharing) -----------------------------------

ZERO_WORDS = {"zero", "sunya", "shunya", "shoonya", "शून्य", "जीरो", "ज़ीरो", "सुन्ना"}
REPEAT_WORDS = {"double": 2, "डबल": 2, "triple": 3, "ट्रिपल": 3}


def spoken_phone(text):
    """Digits of a phone number said aloud: "98765 43210", "नौ आठ सात छह पाँच…", "अट्ठानवे सत्तासी…",
    "double five". Returns the digit string (with a leading + if said), or None if it isn't a number."""
    tokens = re.findall(r"[^\s,.\-()]+", number_key(unicodedata.normalize("NFC", text)).casefold())
    digits, repeat, plus = "", 1, False
    for token in tokens:
        if token in REPEAT_WORDS:
            repeat = REPEAT_WORDS[token]
            continue
        if token in {"plus", "प्लस"}:
            plus = not digits
            continue
        if token.startswith("+") and token[1:].isdigit():
            plus, token = not digits, token[1:]
        if token.isdigit():
            part = token * repeat if len(token) == 1 else token
        elif token in ZERO_WORDS:
            part = "0" * repeat
        else:
            value = number_word_value(token)
            if value is None or Fraction(value).denominator != 1 or not 1 <= value <= 99:
                continue  # filler words like "mera", "number", "hai"
            part = str(int(value)) * repeat if value < 10 else str(int(value))
        digits += part
        repeat = 1
    if not 7 <= len(digits) <= 15:
        return None
    return ("+" if plus else "") + digits


# --- Hindi number words, matched loosely ------------------------------------------------
# Speech-to-text spells the same number several ways: तिरसठ/तिरेसठ (63), सत्तानवे/सत्तानबे (97),
# चौंसठ/चौसठ (64), अट्ठानवे/अठानवे (98). Compare a simplified form instead of listing every spelling.
_SIMPLIFY = (("ं", ""), ("ँ", ""), ("़", ""), ("ट्ठ", "ठ"), ("त्त", "त"), ("क्क", "क"), ("च्च", "च"),
             ("ब्ब", "ब"), ("प्प", "प"), ("न्न", "न"), ("ड्ड", "ड"), ("्ह", "ह"), ("ेह", "ह"), ("हत", "त"), ("तिरे", "तिर"), ("छिय", "छि"),
             ("छिह", "छि"))


def numeral_key(word):
    word = unicodedata.normalize("NFD", word)
    for old, new in _SIMPLIFY:
        word = word.replace(unicodedata.normalize("NFD", old), new)
    word = unicodedata.normalize("NFC", word)
    return word[:-2] + "वे" if word.endswith("बे") else word


_LOOSE = {}
for _word, _value in {**QUANTITY_WORDS, **NUMBER_WORDS}.items():
    if not _word.isascii() and Fraction(_value).denominator == 1:
        _LOOSE.setdefault(numeral_key(_word), _value)


def number_word_value(token):
    """Value of a number word in any common spelling, or None."""
    value = QUANTITY_WORDS.get(token, NUMBER_WORDS.get(token))
    if value is None and not token.isascii():
        value = _LOOSE.get(numeral_key(token))
    return value
