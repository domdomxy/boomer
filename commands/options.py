"""Shared autocomplete suggestions for slash command options."""
from discord import app_commands

DURATIONS = [("10 seconds", "10s"), ("30 seconds", "30s"), ("1 minute", "1m"),
             ("5 minutes", "5m"), ("10 minutes", "10m"), ("30 minutes", "30m"),
             ("1 hour", "1h"), ("6 hours", "6h"), ("1 day", "1d"), ("7 days", "7d")]

LANGUAGES = [("English", "en"), ("Arabic", "ar"), ("French", "fr"), ("German", "de"),
             ("Spanish", "es"), ("Italian", "it"), ("Portuguese", "pt"), ("Dutch", "nl"),
             ("Russian", "ru"), ("Turkish", "tr"), ("Chinese", "zh-CN"), ("Japanese", "ja"),
             ("Korean", "ko"), ("Hindi", "hi"), ("Polish", "pl"), ("Swedish", "sv")]


def _matches(pairs, current):
    current = current.lower()
    return [app_commands.Choice(name=f"{label} ({value})", value=value)
            for label, value in pairs
            if current in label.lower() or current in value.lower()][:25]


async def duration_suggestions(interaction, current: str):
    return _matches(DURATIONS, current)


async def slowmode_suggestions(interaction, current: str):
    # Discord caps slowmode at 6 hours.
    return _matches(DURATIONS[:8], current)


async def language_suggestions(interaction, current: str):
    return _matches(LANGUAGES, current)
