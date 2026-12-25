"""How XP is earned and how it turns into levels."""
import math
import random
import re

BASE_XP = (10, 15)     # random amount for any message that counts
MAX_LENGTH_BONUS = 10  # +1 for every 2 different words
ATTACHMENT_BONUS = 3
MAX_XP = 25            # per message
MIN_LETTERS = 5

# Links, mentions, channel references and custom emojis say nothing by themselves.
NOISE = re.compile(r"https?://\S+|<a?:\w+:\d+>|<(?:@[!&]?|#)\d+>")


def normalize(content):
    """The words of a message, lowercased and without links, mentions or punctuation."""
    return " ".join(re.findall(r"\w+", NOISE.sub(" ", content).lower()))


def message_xp(content, has_attachment=False):
    """XP a message is worth, or 0 if it has nothing meaningful in it."""
    words = normalize(content).split()
    letters = "".join(words)
    # "aaaaaaa" or "hahahaha" style filler has very few different characters.
    is_text = len(letters) >= MIN_LETTERS and len(set(letters)) >= 3
    if not is_text and not has_attachment:
        return 0

    length_bonus = min(len(set(words)) // 2, MAX_LENGTH_BONUS) if is_text else 0
    attachment_bonus = ATTACHMENT_BONUS if has_attachment else 0
    return min(random.randint(*BASE_XP) + length_bonus + attachment_bonus, MAX_XP)


def xp_required_for_level(level: int) -> int:
    """Total XP required to reach a level."""
    if level <= 0:
        return 0
    return 25 * level * level + 75 * level


def calculate_level(total_xp: int) -> int:
    """The inverse of xp_required_for_level."""
    return (math.isqrt(5625 + 100 * max(0, total_xp)) - 75) // 50


def progress_for(total_xp: int, level: int):
    """Return (XP earned inside this level, XP the level needs)."""
    floor = xp_required_for_level(level)
    return max(0, total_xp - floor), xp_required_for_level(level + 1) - floor
