"""Instant local rules for common phrases (restored from before the Ollama merge).

The command model is only asked when none of these rules match, so everyday commands
answer immediately and keep working if the local model is slow or busy.
"""
import re
import unicodedata
from decimal import Decimal

if __package__:
    from . import bills
    from .errors import UserError
else:
    import bills
    from errors import UserError


def customer_key(name):
    return unicodedata.normalize("NFKC", name).casefold()


DEMO_NAMES = {"रमेश": "Ramesh", "रामेश": "Ramesh", "ramesh": "Ramesh", "raamesh": "Ramesh"}

# Complete spellings only. "कुल"/"Kul" is not equivalent to Kullu.
CUSTOMER_SPELLINGS = dict.fromkeys(("कुल्लू", "कुल्लु", "कुलू", "कुलु"), "Kullu")

SMALL_NUMBERS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5,
}

AMOUNT_UNITS = {"sau": 100, "सौ": 100, "hazaar": 1000, "hazar": 1000, "हजार": 1000, "हज़ार": 1000,
                "hundred": 100, "thousand": 1000}

RUPEE_NUMBER = r"[0-9][0-9,]*(?:\.[0-9]{1,2})?"

RUPEE_WORD = r"rupees?|rupaye|rupay|रुपये|रुपए|रुपया|रुपय|રૂપે|રૂપિયા|રુપિયા"

CUSTOMER_PHRASE = r"(?P<customer>[^\d₹,.!?;:।]+?)"
ENGLISH_CUSTOMER = r"(?P<customer>(?!(?:i|you|he|she|it|we|they|someone) )[a-z]+(?:[-'][a-z]+)*)"

AMOUNT_PHRASE = (
    rf"(?P<amount>(?:₹|rs\.?\s*)?\d[\d,]*(?:\.\d{{1,2}})?\s*(?:{RUPEE_WORD}|rs\.?)?"
    rf"|\S+ (?:{'|'.join(AMOUNT_UNITS)})(?: (?:{RUPEE_WORD}))?)"
)

GOODS = r"(?:(?:ka|का) )?(?:(?:saamaan|samaan|saman|सामान|maal|माल|udhaar|udhar|उधार) )?"

BACK = r"(?:(?:[wv]a{1,2}p[ai]s|वापस|वापिस) )?"

TOOK_AWAY = r"(?:le(?: ?ka?r|ke)? (?:gaya|gayi|gaye|gya|gyi|gye)|ले(?: ?कर|के)? (?:गया|गई|गयी|गए|गये))"

TOOK = r"(?:liya|liye|li|लिया|लिए|लिये|ली)"

PAID_AWAY = (
    r"(?:de(?: ?ka?r|ke)? (?:gaya|gayi|gaye|gya|gyi|gye)|दे(?: ?कर|के)? (?:गया|गई|गयी|गए|गये)"
    r"|de (?:diya|diye|di)|दे (?:दिया|दिए|दिये|दी)"
    r"|jama (?:kiya|kiye|karaye|kar diye)|जमा (?:किया|किए|किये|कराए|कर दिए)"
    r"|chuka (?:diya|diye|di)|chukaye|चुका (?:दिया|दिए|दिये|दी)|चुकाए)"
)

GAVE = r"(?:diya|diye|di|दिया|दिए|दिये|दी)"

RECEIVED = r"(?:liya|liye|li|mila|mile|लिया|लिए|लिये|ली|मिला|मिले)"

DIRECT_COMMANDS = (
    ("credit", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ko|को) (?P<amount>.+?) (?:ka|का) (?:udhaar|udhar|उधार) (?:diya|दिया)",
        re.IGNORECASE,
    )),
    # "Ramesh 500 lekar gaya", "Ramesh 500 ka saamaan le gaya", "भीमेश तीन सौ रुपए वापस ले गया"
    ("credit", re.compile(
        rf"{CUSTOMER_PHRASE} (?:(?:ne|ने) )?{AMOUNT_PHRASE} {GOODS}{BACK}{TOOK_AWAY}", re.IGNORECASE,
    )),
    # "Ramesh ne 500 ka udhaar liya"
    ("credit", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ne|ने) {AMOUNT_PHRASE} {GOODS}{BACK}{TOOK}", re.IGNORECASE,
    )),
    # "Ramesh 500 de gaya", "Ramesh ne 500 jama kiye"
    ("payment", re.compile(
        rf"{CUSTOMER_PHRASE} (?:(?:ne|ने) )?{AMOUNT_PHRASE} {BACK}{PAID_AWAY}", re.IGNORECASE,
    )),
    # "Ramesh ne 500 diye"
    ("payment", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ne|ने) {AMOUNT_PHRASE} {BACK}{GAVE}", re.IGNORECASE,
    )),
    # "Ramesh se 500 liye" (shopkeeper received money from Ramesh)
    ("payment", re.compile(
        rf"{CUSTOMER_PHRASE} (?:se|से) {AMOUNT_PHRASE} {BACK}{RECEIVED}", re.IGNORECASE,
    )),
    ("payment", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ne|ने) (?P<amount>(?:₹|rs\.?\s+).+?|.+? (?:{RUPEE_WORD})) (?:de |दे )?(?:diye|दिए|दिये)",
        re.IGNORECASE,
    )),
    ("credit", re.compile(
        rf"{ENGLISH_CUSTOMER} (?:borrowed|took(?: back)?) {AMOUNT_PHRASE}(?: from (?:me|the shop))?",
        re.IGNORECASE,
    )),
    ("payment", re.compile(
        rf"{ENGLISH_CUSTOMER} (?:paid back|paid me|repaid|gave me) {AMOUNT_PHRASE}", re.IGNORECASE,
    )),
    ("balance", re.compile(
        rf"{CUSTOMER_PHRASE} (?:ka|का) (?:kitna|कितना) (?:baaki|baki|बाकी) (?:hai|है)",
        re.IGNORECASE,
    )),
)

def amount_only(phrase):
    number = re.fullmatch(
        r"(?:₹|rs\.?\s*)?\s*(\d+(?:\.\d{1,2})?|\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d{1,2})?)"
        rf"\s*(?:{RUPEE_WORD}|rs\.?)?", phrase,
    )
    if number:
        return int(Decimal(number[1].replace(",", "")) * 100)
    tokens = phrase.split()
    if tokens and re.fullmatch(rf"{RUPEE_WORD}|rs\.?", tokens[-1]):
        tokens.pop()
    if len(tokens) == 2 and tokens[1] in AMOUNT_UNITS:
        count = (int(tokens[0]) if re.fullmatch(r"\d{1,2}", tokens[0])
                 else SMALL_NUMBERS.get(tokens[0], bills.QUANTITY_WORDS.get(tokens[0])))
        if count is not None:
            return 100 * count * AMOUNT_UNITS[tokens[1]]
    return None

def normalize_customer(customer):
    customer = " ".join(customer.split())
    alternate = re.fullmatch(r"(.+?)\s*\(([^()]+)\)", customer)
    if alternate:
        customer = next((name.strip() for name in alternate.groups() if name.isascii()), customer)
    return DEMO_NAMES.get(customer_key(customer), customer)


CONSONANTS = dict(zip(
    "क ख ग घ ङ च छ ज झ ञ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ".split(),
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l".split(),
))
NUKTA = {"क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f"}
VOWELS = dict(zip("अ आ इ ई उ ऊ ए ऐ ओ औ ऋ".split(), "a a i i u u e ai o au ri".split()))
SIGNS = dict(zip("ा ि ी ु ू े ै ो ौ ृ".split(), "a i i u u e ai o au ri".split()))
MARKS = {"ं": "n", "ँ": "n", "ः": "h"}


def transliterate(text):
    """Devanagari -> Latin with the common Hindi final-schwa rule: भीमेश -> Bhimesh, सुनीता -> Sunita.

    Deterministic, so the same spoken name always maps to the same ledger spelling.
    """
    words = []
    for word in unicodedata.normalize("NFC", text).split():
        out, chars, i = [], list(word), 0
        while i < len(chars):
            char = chars[i]
            pair = char + chars[i + 1] if i + 1 < len(chars) and chars[i + 1] == "\u093c" else None
            if pair in NUKTA or char in CONSONANTS:
                out.append(NUKTA.get(pair) or CONSONANTS[char])
                i += 2 if pair in NUKTA else 1
                nxt = chars[i] if i < len(chars) else ""
                if nxt in SIGNS:
                    out.append(SIGNS[nxt])
                    i += 1
                elif nxt == "\u094d":  # virama: no vowel
                    i += 1
                elif nxt and nxt not in MARKS:
                    out.append("a")  # inherent vowel between consonants; dropped at the word's end
                elif nxt in MARKS:
                    out.append("a")
                continue
            out.append(VOWELS.get(char) or SIGNS.get(char) or MARKS.get(char) or (char if char.isascii() else ""))
            i += 1
        latin = "".join(out)
        words.append(latin[:1].upper() + latin[1:])
    return " ".join(word for word in words if word)


def resolve_customer(heard, names):
    """Known spelling, demo alias, or the name as heard in Latin letters."""
    heard = " ".join(heard.split())
    key = customer_key(heard)
    customer = next((name for name in names if customer_key(name) == key), DEMO_NAMES.get(key))
    if not customer and not heard.isascii():
        latin = CUSTOMER_SPELLINGS.get(key) or transliterate(heard)
        customer = next((name for name in names if customer_key(name) == customer_key(latin)), latin or None)
    if not customer and heard.isascii():
        customer = normalize_customer(heard)
    if not customer or len(customer) > 64 or not any(c.isalpha() for c in customer):
        return None
    if customer_key(customer) == customer_key(bills.WALK_IN):
        raise UserError("“Walk-in” is reserved for cash sales. Please say the customer's name.")
    return customer


def known_line_names(lines, items):
    """Preserve known item names and aliases; transliterate unfamiliar Devanagari labels."""
    keys = {bills.item_key(name): name for name in items}
    for line in lines:
        if not line["name"].isascii() and line["key"] not in keys and line["key"] not in bills.GROCERY_TERMS:
            latin = transliterate(line["name"])
            if not latin:
                return False
            line.update(name=bills.display_name(latin), key=bills.item_key(latin))
        if line["key"] in keys:
            line["name"] = keys[line["key"]]
    return True


def new_command(phrase, names, items):
    direct_phrase = re.sub(r",? (?:yaar|यार)$", "", phrase, flags=re.IGNORECASE)
    # "तरुण 500 उधार लेकर गया है": the trailing helper verb only marks tense.
    tenseless = re.sub(r" (?:hai|hain|tha|thi|है|हैं|था|थी|थे)$", "", direct_phrase, flags=re.IGNORECASE)
    for intent, pattern in DIRECT_COMMANDS:
        match = pattern.fullmatch(direct_phrase) or (intent != "balance" and pattern.fullmatch(tenseless))
        if not match:
            continue
        heard = match["customer"]
        if re.search(r" (?:ne|ने|se|से|ko|को)$", heard, re.IGNORECASE):
            continue  # Do not let a role marker become part of the customer's name.
        customer = resolve_customer(heard, names)
        amount = match.groupdict().get("amount", "")
        paise = amount_only(amount.casefold()) if amount else None
        if not customer or (amount and paise is None):
            return None
        if paise is not None and not 0 < paise <= bills.MAX_LINE_PAISE * 1000:
            return None
        return intent, customer, paise
    rate = bills.parse_rate_command(phrase)
    if rate:
        name, paise, unit = rate
        line = bills.new_line(name, 1, "pc")
        if not known_line_names([line], items):
            return None
        return "set_rate", line["name"], {"paise": paise, "unit": unit}
    bill = bills.parse_bill_command(phrase)
    if bill:
        kind, heard, lines = bill
        customer = resolve_customer(heard, names) if heard else bills.WALK_IN
        if customer and known_line_names(lines, items):
            return "bill", customer, {"kind": kind, "lines": lines}
    return None


# "nahi, ye galat hai", "नहीं ये तो गलत है": a rejection, as long as it carries no new value.
REJECTION = re.compile(
    r"^(?:nahi|nahin|nai|no|galat|wrong|नहीं|नही|ना|गलत|ग़लत)(?:\s|,|$)", re.IGNORECASE)
REJECTION_ONLY = re.compile(
    r"^(?:(?:nahi|nahin|nai|no|ji|bhai|ye|yeh|to|toh|bilkul|galat|wrong|hai|sahi|nahin|"
    r"नहीं|नही|ना|जी|भाई|ये|यह|तो|बिल्कुल|गलत|ग़लत|है|सही)\s*)+$", re.IGNORECASE)


# "pichli entry hatao" and the ways speech-to-text spells it: हटाओ often comes back as हताओ.
UNDO = re.compile(
    r"^(?:(?:pichli|pichhli|pichla|last|aakhri|akhri|पिछली|पिछला|आखिरी|आख़िरी|लास्ट)\s+"
    r"(?:(?:entry|wali|waali|vali|एंट्री|एन्ट्री|इंट्री|एंट्री|वाली|वाला)\s+)?"
    r"(?:hatao|hata do|hatado|hataiye|hata|cancel karo|cancel|mita do|mitao|delete karo|delete|"
    r"ह[टत]ाओ|ह[टत]ा दो|ह[टत]ाइए|ह[टत]ा|मिटा दो|मिटाओ|कैंसल करो|कैंसल|डिलीट करो)"
    r"|undo|undo karo|remove last entry|delete last entry|galti ho gayi|गलती हो गई|ग़लती हो गई|गलती हो गयी)$",
    re.IGNORECASE)

REGIONAL_UNDO = {
    "শেষৰ এণ্ট্ৰি আঁতৰাওক", "শেষ এন্ট্রি সরান", "છેલ્લી નોંધ દૂર કરો", "ಕೊನೆಯ ದಾಖಲೆ ತೆಗೆದುಹಾಕಿ",
    "पछिला नोंद हटाउ", "അവസാന രേഖ നീക്കുക", "शेवटची नोंद काढा", "पछिल्लो प्रविष्टि हटाउनुहोस्",
    "ଶେଷ ଏଣ୍ଟ୍ରି ହଟାନ୍ତୁ", "ਪਿਛਲੀ ਐਂਟਰੀ ਹਟਾਓ", "अन्तिमं लेखम् अपनयतु", "آخري داخلا هٽايو",
    "கடைசி பதிவை நீக்கு", "చివరి నమోదు తొలగించండి",
}


BILL_WORDS = r"(?:bill|बिल|hisaab|hisab|हिसाब|invoice|parchi|पर्ची|raseed|रसीद)"
WHATSAPP_WORDS = r"(?:whatsapp|whats app|watsapp|व्हाट्सएप|व्हाट्सऐप|वॉट्सऐप|वाट्सएप|व्हाट्सअप|व्हाट्सप)"
SEND_WORDS = (r"(?:bhejo|bhej do|bhejdo|bhejiye|bhej dijiye|bhej dena|send karo|send kar do|send|kar do|karo|"
              r"share karo|share kar do|share kardo|share kar dijiye|"
              r"message karo|message kar do|message bhejo|message bhej do|msg karo|msg kar do|"
              r"मैसेज करो|मैसेज कर दो|मैसेज भेजो|मैसेज भेज दो|मेसेज करो|मेसेज कर दो|मैसेज कर दीजिए|"
              r"भेजो|भेज दो|भेजिए|भेज दीजिए|भेज देना|सेंड करो|सेंड कर दो|शेयर करो|शेयर कर दो|शेयर कर दीजिए|शेयर करना|कर दो|करो)")
# "Riya ko bill bhejo", "bill WhatsApp kar do", "रिया को बिल भेज दो"
SHARE = re.compile(
    # Speech-to-text often joins the name and को: "रियाको बिल भेज दो".
    rf"^(?:(?P<customer>[^\d,]+?)(?:\s+(?:ko|ka|ki)|\s*(?:को|का|की))\s+)?(?P<bill>{BILL_WORDS}\s+)?"
    rf"(?P<wa>{WHATSAPP_WORDS}\s+)?(?:(?P<garbled>(?:[^\s\d]+\s+){{1,3}})(?=(?:pe|par|पे|पर)\s))?"
    rf"(?:(?:pe|par|पे|पर)\s+)?{SEND_WORDS}$", re.IGNORECASE)
# "Riya ka number 98765 43210 hai", "रिया का नया नंबर …", "Riya ka WhatsApp number badlo"
SET_PHONE = re.compile(
    rf"^(?P<customer>[^\d,]+?)\s+(?:ka|का|ki|की)\s+(?:(?:naya|nayaa|नया)\s+)?(?:{WHATSAPP_WORDS}\s+)?"
    r"(?:number|nambar|नंबर|नम्बर)(?:\s+(?:badlo|badal do|change karo|बदलो|बदल दो))?(?:\s+(?P<digits>.+?))?"
    r"(?:\s+(?:hai|है|likho|लिखो|save karo|सेव करो))?$", re.IGNORECASE)


# "… और बिल व्हाट्सएप पर भेज दो" / "… aur WhatsApp kar do" at the end of an order.
SHARE_TAIL = re.compile(
    rf"^(?P<rest>.+?)[\s,।]+(?:(?:aur|और|and|phir|फिर|fir)\s+)?(?:(?:iska|इसका|uska|उसका|unka|उनका|usko|उसको|use|उसे)\s+)?"
    rf"(?P<bill>{BILL_WORDS}\s+)?(?P<wa>{WHATSAPP_WORDS}\s+)?"
    # "bill <garbled WhatsApp> par bhej do": speech-to-text heard व्हाट्सएप as "भात सैद" / "भात सहित".
    rf"(?P<garbled>(?:[^\s\d]+\s+){{1,3}}(?=(?:pe|par|पे|पर)\s))?(?:(?:pe|par|पे|पर|me|में)\s+)?{SEND_WORDS}$",
    re.IGNORECASE)


# "… chawal le gaya, usko WhatsApp kar do, udhaar pe liya hai": the request in the middle of the order.
MID_SHARE = re.compile(
    rf"[\s,।]+(?:(?:aur|और|phir|फिर|fir)\s+)?(?:(?:iska|इसका|uska|उसका|unka|उनका|usko|उसको|isko|इसको|use|उसे)\s+)?"
    rf"(?:{BILL_WORDS}\s+)?{WHATSAPP_WORDS}\s+(?:(?:pe|par|पे|पर)\s+)?{SEND_WORDS}(?=[\s,।]|$)",
    re.IGNORECASE)


def split_share_request(transcript):
    """The command without its "send it on WhatsApp" part, or None if there isn't one."""
    phrase = " ".join(unicodedata.normalize("NFKC", transcript).split()).strip(" .!?।,")
    match = SHARE_TAIL.fullmatch(phrase)
    if SHARE.fullmatch(phrase):
        return None
    if not match or not (match["bill"] or match["wa"]):
        middle = MID_SHARE.search(phrase)
        if not middle:
            return None
        rest = " ".join(f"{phrase[:middle.start()]} {phrase[middle.end():]}".split()).strip(" ,")
        return rest if len(rest.split()) >= 3 else None
    if match["garbled"] and not match["bill"]:
        return None  # Unknown words are only trusted after the word "bill".
    return match["rest"].strip(" ,")


# "Ramesh 1 kilo chawal aur 5 kilo gehun le gaya, par 200 hi de paya": a bill plus a part payment.
PAYMENT_TAIL = re.compile(
    r"^(?P<rest>.+?)"
    # A clear break before the payment: a comma, "lekin/par/aur", or "usne/wo". Without one,
    # "Ramesh ko 5 kilo aloo 200 diya" stays a single credit.
    r"(?:\s*[,।]\s*(?:(?:lekin|par|pr|magar|but|aur|और|लेकिन|पर|मगर|बट)\s+)?(?:(?:usne|wo|woh|vo|उसने|वो|वह)\s+)?"
    r"|\s+(?:lekin|par|pr|magar|but|aur|और|लेकिन|पर|मगर|बट)\s+(?:(?:usne|wo|woh|vo|उसने|वो|वह)\s+)?"
    r"|\s+(?:usne|wo|woh|vo|उसने|वो|वह)\s+)"
    r"(?:(?:abhi|अभी|bas|बस|sirf|सिर्फ|filhal|फिलहाल|फ़िलहाल|is samay|इस समय|is waqt|इस वक्त|इस वक़्त|abhi ke liye|अभी के लिए)\s+)*"
    rf"(?P<amount>(?:₹|rs\.?\s*)?\d[\d,]*(?:\.\d{{1,2}})?\s*(?:{RUPEE_WORD}|rs\.?)?|(?:\S+ ){{0,2}}\S+?(?: (?:{RUPEE_WORD}))?)"
    r"\s+(?:(?:hi|ही|only|bas|बस)\s+)?"
    r"(?:de (?:gaya|gayi|gaye|gya|diya|diye|di|paya|payi|sakta hai|sakti hai|sake|dega|degi)|diya|diye|di|dega|degi"
    r"|दे (?:गया|गई|गयी|गए|दिया|दिए|दी|पाया|पाई|सकता है|सकती है|सका|सकी)|दिया|दिए|दिये|दी|देगा|देगी"
    r"|jama (?:kiya|kiye|kar diye|karaye)|जमा (?:किया|किए|किये|कर दिए|कराए)"
    r"|(?:can |could )?(?:give|gave|pay|paid|pays|gives)(?: me)?)"
    r"(?:\s+(?:hai|हैं|है|tha|था|only|hi|ही))*$",
    re.IGNORECASE)
ENGLISH_PAYMENT_TAIL = re.compile(
    r"^(?P<rest>.+?)[\s,]+(?:but|and)\s+(?:he|she|they)\s+(?:can |could |will )?(?:only )?"
    r"(?:give|gave|pay|paid|pays|gives)(?: me)?\s+"
    rf"(?P<amount>(?:₹|rs\.?\s*)?\d[\d,]*(?:\.\d{{1,2}})?\s*(?:{RUPEE_WORD}|rs\.?)?)(?:\s+(?:only|now|for now))?$",
    re.IGNORECASE)


def spoken_paise(phrase):
    """ "200", "200 रुपये", "दो सौ", "पचास रुपये" -> paise, or None."""
    paise = amount_only(phrase)
    if paise is not None:
        return paise
    words = re.sub(rf"\s*(?:{RUPEE_WORD})$", "", phrase).strip()
    number = bills.parse_number(words) if words else None
    return int(number * 100) if number else None


def split_payment_tail(transcript):
    """(the order, paise paid now) when the sentence ends with a part payment, else None."""
    phrase = " ".join(unicodedata.normalize("NFKC", transcript).split()).strip(" .!?।,")
    for pattern in (ENGLISH_PAYMENT_TAIL, PAYMENT_TAIL):
        match = pattern.fullmatch(phrase)
        if not match:
            continue
        rest = match["rest"].strip(" ,")
        paise = spoken_paise(match["amount"].casefold().strip())
        # The order before it must itself say what was bought, not just a name ("Ramesh 200 de gaya").
        if paise and 0 < paise <= bills.MAX_LINE_PAISE * 1000 and len(rest.split()) >= 3:
            return rest, paise
    return split_payment_inside(phrase)


# "…चीनी लेकर गया है, उसने भी बीस रुपये दे दिए हैं, बाकी बाद में देगा": the payment told in the middle.
MID_PAYMENT = re.compile(
    r"(?:^|[\s,।]+)(?:(?:to|तो|aur|और|lekin|लेकिन|par|पर|but|बट)\s+)?(?:usne|उसने|wo|woh|vo|वो|वह)\s+"
    r"(?:(?:bhi|भी|mujhe|मुझे|mujhko|मुझको|abhi|अभी|sirf|सिर्फ|bas|बस)\s+)*"
    r"(?P<amount>(?:\S+\s+){0,2}?\S+)\s+(?:(?:hi|ही)\s+)?"
    r"(?:de diye|de diya|de di|diye|diya|di|de gaya|de gayi|jama kiye|jama kiya"
    r"|दे दिए|दे दिये|दे दिया|दे दी|दिए|दिये|दिया|दी|दे गया|दे गई|जमा किए|जमा किये|जमा किया)"
    r"(?:\s+(?:hai|hain|है|हैं))?(?=[\s,।]|$)",
    re.IGNORECASE)
# Talk around the payment that isn't part of the order: "पूरा पैसा तो नहीं दे पाया", "उसके पास पैसे नहीं थे".
NOT_PAID_IN_FULL = re.compile(
    r"[\s,।]+(?:(?:aur|और|to|तो)\s+)?(?:pura|poora|पूरा|पूरे|uske paas|उसके पास|paise|पैसे)(?=\s|$).*$|"
    r"[\s,।]+(?:aur|और|to|तो)$",
    re.IGNORECASE)


def split_payment_inside(phrase):
    """(the order, paise) when "usne 20 rupaye diye" sits inside the sentence, else None."""
    for match in MID_PAYMENT.finditer(phrase):
        paise = spoken_paise(match["amount"].casefold().strip())
        if not paise or not 0 < paise <= bills.MAX_LINE_PAISE * 1000:
            continue
        order = phrase[:match.start()]
        for _ in range(3):
            trimmed = NOT_PAID_IN_FULL.sub("", order).strip(" ,।")
            if trimmed == order:
                break
            order = trimmed
        if len(order.split()) >= 3:
            return order, paise
    return None


# "हाँ ये सही है", "haan bilkul theek hai", "ji haan sahi hai": a confirmation that carries no new value.
AFFIRMATION = re.compile(
    r"^(?:haan|han|ha|haa|haanji|ji|jee|yes|yeah|ok|okay|sahi|theek|thik|bilkul|correct|right|"
    r"हाँ|हां|हा|जी|सही|ठीक|बिल्कुल|बिलकुल|ओके)(?:\s|$)", re.IGNORECASE)
AFFIRMATION_ONLY = re.compile(
    r"^(?:(?:haan|han|ha|haa|haanji|ji|jee|yes|yeah|ok|okay|sahi|theek|thik|bilkul|correct|right|hai|he|"
    r"ye|yeh|ya|to|toh|bhai|bhaiya|ekdum|barabar|achha|acha|accha|number|wala|wohi|vahi|wahi|save|karo|kar|do|"
    r"हाँ|हां|हा|जी|सही|ठीक|बिल्कुल|बिलकुल|ओके|है|हैं|ये|यह|यही|तो|भाई|भैया|एकदम|बराबर|अच्छा|नंबर|वाला|"
    r"वही|सेव|करो|कर|दो)\s*)+$", re.IGNORECASE)


def interpret_locally(transcript, draft, names=(), items=()):
    """Return (intent, customer, value) for a phrase the rules understand, else None."""
    phrase = " ".join(unicodedata.normalize("NFKC", transcript).split()).strip(" .!?।,")
    if not phrase:
        return None
    words = phrase.replace(",", " ")
    if draft and AFFIRMATION.match(phrase) and AFFIRMATION_ONLY.fullmatch(words) and not bills.spoken_numbers(words) - {1, 2}:
        # Numbers like "do" (2) can appear as a verb ("save kar do"); anything else means it isn't a plain yes.
        return "yes", None, None
    if draft and draft.get("kind") == "phone":
        if REJECTION.match(phrase) and REJECTION_ONLY.fullmatch(words):
            return "no", None, None  # "नहीं ये गलत है": say the number again
        phone = bills.spoken_phone(phrase)
        return ("phone", None, {"phone": phone}) if phone else None
    share = SHARE.fullmatch(phrase)
    if share and (share["bill"] or share["wa"]) and not (share["garbled"] and not share["bill"]) and not draft:
        customer = resolve_customer(share["customer"], names) if share["customer"] else None
        if share["customer"] and not customer:
            return None
        return "share", customer, None
    set_phone = SET_PHONE.fullmatch(phrase)
    if set_phone and not draft:
        customer = resolve_customer(set_phone["customer"], names)
        phone = bills.spoken_phone(set_phone["digits"]) if set_phone["digits"] else None
        if customer and (phone or not set_phone["digits"]):
            return "set_phone", customer, {"phone": phone}
    if UNDO.fullmatch(phrase) or phrase in REGIONAL_UNDO:
        return "undo", None, {"recent_only": False}
    if not draft and REJECTION.match(phrase) and REJECTION_ONLY.fullmatch(phrase.replace(",", " ")):
        # With auto-save, "nahi, ye galat hai" right after an entry removes it.
        return "undo", None, {"recent_only": True}
    if draft and REJECTION.match(phrase) and REJECTION_ONLY.fullmatch(phrase.replace(",", " ")):
        return "no", None, None
    if draft and draft.get("items"):
        if draft["correcting"]:
            # After "nahi", the whole order said again replaces the bill (run_command checks the name).
            replacement = new_command(phrase, names, items)
            if replacement:
                return replacement
        if draft.get("pricing") is not None:
            answer = bills.parse_price_answer(phrase)
            if answer:
                return "set_price", None, {"index": draft["pricing"], "paise": answer[0], "unit": answer[1]}
        edit = bills.parse_bill_edit(phrase, draft["items"])
        if edit and (edit[0] != "add_item" or known_line_names(edit[1]["lines"], items)):
            return edit[0], None, edit[1]
        return None
    if draft:
        correction = amount_only(phrase.casefold())
        if correction is not None and 0 < correction <= bills.MAX_LINE_PAISE * 1000:
            return "amount", None, correction
        # While correcting, a complete new command replaces the pending entry (see run_command).
        return new_command(phrase, names, items) if draft["correcting"] else None
    return new_command(phrase, names, items)
