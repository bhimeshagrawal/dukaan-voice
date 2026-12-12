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


def normalize_speech(text, language):
    """Expand numeric text for the voice model in the language of the reply."""
    hindi = language == "hi"
    text = "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)

    def spell(value):
        return " ".join(num2words(int(digit), lang=language) for digit in value)

    def cardinal(value):
        if len(value) > 9 or (len(value) > 1 and value.startswith("0")):
            return spell(value)
        return num2words(int(value), lang=language)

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
        return f"{cardinal(str(day))} {MONTHS[language][month - 1]} {cardinal(str(year))}"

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
            rupees = ("रुपया", "रुपये") if hindi else ("rupee", "rupees")
            words.append(rupees[int(value) != 1])
            paise = int(fraction.ljust(2, "0"))
            if paise:
                minor_units = ("पैसा", "पैसे") if hindi else ("paisa", "paise")
                words.extend(("और" if hindi else "and", cardinal(str(paise)), minor_units[paise != 1]))
        else:
            if fraction:
                words.extend(("दशमलव" if hindi else "point", spell(fraction)))
            if money:
                words.append("रुपये" if hindi else "rupees")
            if unit == "%":
                words.append("प्रतिशत" if hindi else "percent")
        return " ".join(words)

    text = NUMBER.sub(speak_number, DATE.sub(speak_date, text))
    return text.replace("₹", " रुपये " if hindi else " rupees ").replace("%", " प्रतिशत " if hindi else " percent ")
