"""Language codes and names understood by the translate command."""

NAMES = {
    "af": "Afrikaans", "ar": "Arabic", "bg": "Bulgarian", "bn": "Bengali", "ca": "Catalan",
    "cs": "Czech", "da": "Danish", "de": "German", "el": "Greek", "en": "English",
    "es": "Spanish", "et": "Estonian", "fa": "Persian", "fi": "Finnish", "fr": "French",
    "he": "Hebrew", "hi": "Hindi", "hr": "Croatian", "hu": "Hungarian", "id": "Indonesian",
    "it": "Italian", "ja": "Japanese", "ko": "Korean", "lt": "Lithuanian", "lv": "Latvian",
    "ms": "Malay", "nl": "Dutch", "no": "Norwegian", "pl": "Polish", "pt": "Portuguese",
    "ro": "Romanian", "ru": "Russian", "sk": "Slovak", "sl": "Slovenian", "sr": "Serbian",
    "sv": "Swedish", "sw": "Swahili", "ta": "Tamil", "th": "Thai", "tr": "Turkish",
    "uk": "Ukrainian", "ur": "Urdu", "vi": "Vietnamese", "zh-CN": "Chinese",
    "zh-TW": "Chinese (Traditional)",
}

# Other spellings people or the services use.
ALIASES = {"zh": "zh-CN", "iw": "he", "nb": "no", "in": "id"}

_LOOKUP = {code.lower(): code for code in NAMES}
_LOOKUP.update({name.lower(): code for code, name in NAMES.items()})
_LOOKUP.update(ALIASES)


def find(word):
    """The language code for a code or English name, or None."""
    return _LOOKUP.get(word.strip().lower())


def name_of(code):
    return NAMES.get(find(code) or code, code)
