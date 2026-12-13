import re
import unicodedata
from datetime import date

from indic_numtowords import num2words


DATE = re.compile(r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}(?P<sep>[/.-])\d{1,2}(?P=sep)\d{4})(?!\d)")
NUMBER = re.compile(
    r"(?P<sign>[+−-])?(?P<currency>₹\s*|\bRs\.?\s*)?"
    r"(?P<whole>(?:\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+)(?!,\d)|\d+)"
    r"(?:\.(?P<fraction>\d+))?"
    r"(?P<unit>\s*(?:%|\brupees?\b|रुपये|रुपए|रुपया))?",
    flags=re.IGNORECASE,
)
MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
}
WORDS = {
    # Currency, fraction, percentage, decimal marker, conjunction.
    "as": ("টকা", "পইচা", "শতাংশ", "দশমিক", "আৰু"),
    "bn": ("রুপি", "পয়সা", "শতাংশ", "দশমিক", "ও"),
    "gu": ("રૂપિયા", "પૈસા", "ટકા", "દશાંશ", "અને"),
    "kn": ("ರೂಪಾಯಿ", "ಪೈಸೆ", "ಶೇಕಡಾ", "ದಶಮಾಂಶ", "ಮತ್ತು"),
    "mai": ("रुपैया", "पैसा", "प्रतिशत", "दशमलव", "आ"),
    "ml": ("രൂപ", "പൈസ", "ശതമാനം", "ദശാംശം", "ഉം"),
    "mr": ("रुपये", "पैसे", "टक्के", "दशांश", "आणि"),
    "ne": ("रुपैयाँ", "पैसा", "प्रतिशत", "दशमलव", "र"),
    "or": ("ଟଙ୍କା", "ପଇସା", "ପ୍ରତିଶତ", "ଦଶମିକ", "ଓ"),
    "pa": ("ਰੁਪਏ", "ਪੈਸੇ", "ਫ਼ੀਸਦੀ", "ਦਸ਼ਮਲਵ", "ਅਤੇ"),
    "sa": ("रूप्यकाणि", "पैसाः", "प्रतिशतम्", "दशमलवः", "च"),
    "sd": ("رپيا", "پئسا", "سيڪڙو", "اعشاريه", "۽"),
    "ta": ("ரூபாய்", "பைசா", "சதவீதம்", "புள்ளி", "மற்றும்"),
    "te": ("రూపాయలు", "పైసలు", "శాతం", "దశాంశం", "మరియు"),
}


def normalize_speech(text, language):
    """Expand numeric text for the voice model in the language of the reply."""
    hindi = language == "hi"
    text = "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)
    text = text.translate(str.maketrans({"٬": ",", "٫": ".", "\u200e": None, "\u200f": None, "\u061c": None}))
    currency, minor_unit, percentage, point, conjunction = WORDS.get(language, (
        ("रुपये", "पैसे", "प्रतिशत", "दशमलव", "और") if hindi else ("rupees", "paise", "percent", "point", "and")
    ))

    def spell(value):
        return " ".join(num2words(int(digit), lang=language) for digit in value)

    def cardinal(value):
        if len(value) > 9 or (len(value) > 1 and value.startswith("0")):
            return spell(value)
        try:
            return num2words(int(value), lang=language)
        except (ValueError, KeyError, IndexError):
            return spell(value)

    def speak_date(match):
        value = match[0]
        if match["sep"]:
            day, month, year = map(int, value.split(match["sep"]))
        else:
            year, month, day = map(int, value.split("-"))
        try:
            date(year, month, day)
        except ValueError:
            separators = dict(zip("-./", ("डैश", "बिंदु", "स्लैश") if hindi else ("dash", "dot", "slash")))
            separator = separators[match["sep"] or "-"]
            return f" {separator} ".join(cardinal(part) for part in re.split(r"[/.-]", value))
        month_word = MONTHS[language][month - 1] if language in MONTHS else cardinal(str(month))
        return f"{cardinal(str(day))} {month_word} {cardinal(str(year))}"

    def speak_number(match):
        value = match["whole"].replace(",", "")
        fraction = match["fraction"] or ""
        unit = (match["unit"] or "").strip()
        words = []
        if match["sign"]:
            if match["sign"] == "+":
                words.append("धन" if hindi else "plus")
            else:
                words.append("ऋण" if hindi else "minus")
        words.append(cardinal(value))
        money = match["currency"] or (unit and unit != "%")
        if money and unit != "%" and len(fraction) <= 2:
            rupees = ("रुपया", "रुपये") if hindi else ("rupee", "rupees") if language == "en" else (currency,) * 2
            words.append(rupees[int(value) != 1])
            paise = int(fraction.ljust(2, "0"))
            if paise:
                minor_units = ("पैसा", "पैसे") if hindi else ("paisa", "paise") if language == "en" else (minor_unit,) * 2
                words.extend((conjunction, cardinal(str(paise)), minor_units[paise != 1]))
        else:
            if fraction:
                words.extend((point, spell(fraction)))
            if money:
                words.append(currency)
            if unit == "%":
                words.append(percentage)
        return " ".join(words)

    text = NUMBER.sub(speak_number, DATE.sub(speak_date, text))
    return text.replace("₹", f" {currency} ").replace("%", f" {percentage} ")
