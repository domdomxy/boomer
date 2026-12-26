"""Turning text into audio with Microsoft Edge's free voices (edge-tts)."""
import re

import edge_tts

LINK = re.compile(r"https?://\S+")
CUSTOM_EMOJI = re.compile(r"<a?:(\w+):\d+>")

_voices = []  # cached voice names, filled on first use


def clean(text, max_length):
    """Make a message pleasant to hear and cut it to the allowed length."""
    text = LINK.sub("link", text)
    text = CUSTOM_EMOJI.sub(r"\1", text)
    return " ".join(text.split())[:max_length]


async def voice_names():
    """Every available voice, such as en-US-GuyNeural or ar-TN-HediNeural."""
    if not _voices:
        _voices.extend(sorted(voice["ShortName"] for voice in await edge_tts.list_voices()))
    return _voices


async def synthesize(text, voice, speed, pitch, path):
    speaker = edge_tts.Communicate(text, voice, rate=f"{speed:+d}%", pitch=f"{pitch:+d}Hz")
    await speaker.save(path)
