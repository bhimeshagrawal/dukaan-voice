"""The interface, account database, and voice workers share this language registry."""
import json
import unicodedata
from collections import Counter
from pathlib import Path

REGISTRY = json.loads(
    (Path(__file__).resolve().parents[1] / "frontend" / "src" / "i18n" / "languages.json").read_text(encoding="utf-8")
)


def transcript_language(text, preferred=None):
    """Choose a reply language from the dominant script and the selected language."""
    scripts = {settings["script"] for settings in REGISTRY.values()}
    counts = Counter(unicodedata.name(char, "").split(" ", 1)[0] for char in text if char.isalpha())
    counts = {script: count for script, count in counts.items() if script in scripts}
    if not counts:
        return preferred if preferred in REGISTRY else "hi"
    script = max(counts, key=counts.get)
    if script == "BENGALI" and any(char in text for char in "ৰৱ"):
        return "as"
    if preferred in REGISTRY and REGISTRY[preferred]["script"] == script:
        return preferred
    return next(language for language, settings in REGISTRY.items() if settings["script"] == script)
