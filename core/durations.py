"""Parsing and formatting of short durations such as 30s, 10m, 1h30m or 1d."""
import re

UNIT_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Return the duration in seconds, or None if the text is not valid."""
    text = text.lower()
    if len(text) > 20 or not re.fullmatch(r"(?:\d+[smhd])+", text):
        return None
    parts = re.findall(r"(\d+)([smhd])", text)
    return sum(int(amount) * UNIT_SECONDS[unit] for amount, unit in parts) or None


def format_duration(seconds):
    parts = []
    for unit, size in UNIT_SECONDS.items():
        amount, seconds = divmod(seconds, size)
        if amount:
            parts.append(f"{amount}{unit}")
    return " ".join(parts) or "0s"
