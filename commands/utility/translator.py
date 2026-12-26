"""The translation services: Google first, MyMemory if that fails."""
import asyncio

import aiohttp

from .languages import find

GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
MYMEMORY_BYTES = 500  # per-request limit
TIMEOUT = aiohttp.ClientTimeout(total=15)
# Anything a service can do wrong: unreachable, slow, or an unexpected answer.
FAILURES = (aiohttp.ClientError, asyncio.TimeoutError, ValueError, LookupError, TypeError)


class TranslationError(Exception):
    """A message that is safe to show in Discord."""


async def _google(session, text, source, target):
    """Google's free web endpoint. Unofficial, but good and detects the language."""
    params = {"client": "gtx", "sl": source or "auto", "tl": target, "dt": "t"}
    async with session.post(GOOGLE_URL, params=params, data={"q": text}) as response:
        response.raise_for_status()
        data = await response.json(content_type=None)
    translated = "".join(part[0] for part in data[0] if part[0])
    if not translated:
        raise ValueError("empty translation")
    return translated, data[2]


def split_text(text, limit=MYMEMORY_BYTES):
    """Cut text between words into pieces of at most `limit` bytes."""
    pieces, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if len(candidate.encode("utf-8")) <= limit:
            current = candidate
            continue
        if current:
            pieces.append(current)
        # A single huge word (or text without spaces) is cut by characters.
        while len(word.encode("utf-8")) > limit:
            head = word.encode("utf-8")[:limit].decode("utf-8", "ignore")
            pieces.append(head)
            word = word[len(head):]
        current = word
    return pieces + [current] if current else pieces


async def _mymemory(session, text, source, target):
    translated, detected = [], source
    for piece in split_text(text):
        params = {"q": piece, "langpair": f"{source or 'Autodetect'}|{target}"}
        async with session.get(MYMEMORY_URL, params=params) as response:
            response.raise_for_status()
            data = await response.json(content_type=None)
        if str(data.get("responseStatus")) != "200":
            raise ValueError(data.get("responseDetails") or "request refused")
        result = data["responseData"]
        translated.append(result["translatedText"])
        detected = detected or result.get("detectedLanguage")
    return " ".join(translated), detected


async def translate(text, target, source=None):
    """Return (translation, detected source code or None, service name)."""
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        for name, service in (("Google", _google), ("MyMemory", _mymemory)):
            try:
                translated, detected = await service(session, text, source, target)
            except FAILURES as error:
                print(f"{name} translation failed: {type(error).__name__}: {error}")
                continue
            return translated, (find(detected) or detected) if detected else None, name
    raise TranslationError("The translation services aren't answering. Please try again in a little while.")
