"""Parsing and formatting of short durations such as 30s, 10m, 2h or 1d."""
import re

UNIT_SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text):
    """Return the duration in seconds, or None if the text is not valid."""
    match = re.fullmatch(r"(\d+)([smhd])", text.lower())
    if not match:
        return None
    return int(match.group(1)) * UNIT_SECONDS[match.group(2)] or None


def format_duration(seconds):
    parts = []
    for unit, size in UNIT_SECONDS.items():
        amount, seconds = divmod(seconds, size)
        if amount:
            parts.append(f"{amount}{unit}")
    return " ".join(parts) or "0s"
