import groceryAliases from "./groceryAliases.json";
import groceryLabels from "./groceryLabels.json";

// These spellings are for display. Customer matching still uses the stored name.
const customers = {
  "kullu": {
    "hi": "कुल्लू",
    "ta": "குல்லு",
    "te": "కుల్లు",
    "as": "কুল্লু",
    "bn": "কুল্লু",
    "gu": "કુલ્લુ",
    "kn": "ಕುಲ್ಲು",
    "mai": "कुल्लू",
    "ml": "കുല്ലു",
    "mr": "कुल्लू",
    "ne": "कुल्लु",
    "or": "କୁଲ୍ଲୁ",
    "pa": "ਕੁੱਲੂ",
    "sa": "कुल्लू",
    "sd": "ڪُلّو"
  },
  "ramesh": {
    "hi": "रमेश",
    "ta": "ரமேஷ்",
    "te": "రమేష్",
    "as": "ৰমেশ",
    "bn": "রমেশ",
    "gu": "રમેશ",
    "kn": "ರಮೇಶ್",
    "mai": "रमेश",
    "ml": "രമേഷ്",
    "mr": "रमेश",
    "ne": "रमेश",
    "or": "ରମେଶ",
    "pa": "ਰਮੇਸ਼",
    "sa": "रमेशः",
    "sd": "رميش"
  }
};

function itemKey(name) {
  return name.normalize("NFKC").toLowerCase().replace(/[\p{P}\p{S}\s]+/gu, " ").trim();
}

const items = new Map(Object.entries(groceryLabels).map(([name, labels]) => [itemKey(name), labels]));
const aliases = new Map(Object.entries(groceryAliases).flatMap(
  ([name, terms]) => terms.map((term) => [itemKey(term), itemKey(name)]),
));
const localizedKeys = new Map();

for (const [key, labels] of items) {
  for (const label of Object.values(labels)) {
    const term = itemKey(label);
    if (!localizedKeys.has(term)) localizedKeys.set(term, new Set());
    localizedKeys.get(term).add(aliases.get(key) ?? key);
  }
}

export function localizedItemName(language, name) {
  if (!name || language === "en") return name;
  const key = itemKey(name);
  const known = items.get(key)?.[language] ?? items.get(aliases.get(key))?.[language];
  if (known) return known;
  const candidates = localizedKeys.get(key);
  // A label shared by distinct products (e.g. "sugar" in some locales) must not choose one.
  return candidates?.size === 1 ? items.get([...candidates][0])?.[language] ?? name : name;
}

export function localizedCustomerName(language, name) {
  if (!name) return name;
  const key = name.normalize("NFKC").toLowerCase().trim().replace(/\s+/gu, " ");
  return Object.hasOwn(customers, key) ? customers[key][language] ?? name : name;
}
