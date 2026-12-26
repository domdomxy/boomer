"""Helpers for form fields that hold two values."""


def valid_link(link):
    return link.startswith("https://") and " " not in link


def split_icon(typed):
    """(text, icon link, problem or None) from "Text | https://icon"."""
    typed = typed.strip()
    text, separator, icon = typed.rpartition("|")
    icon = icon.strip()
    if not separator or not icon.lower().startswith("http"):
        return typed, "", None  # a "|" that is just part of the text
    problem = None if valid_link(icon) else "The icon must be a link starting with `https://`."
    return text.strip(), icon, problem


def join_icon(text, icon):
    return f"{text} | {icon}".strip() if icon else text
