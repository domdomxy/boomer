"""The noodle economy's numbers and rules, kept apart from Discord so they're easy to tune."""
import random

from core.config import COIN

DAILY_WAIT = 20 * 3600      # a little under a day, so claim times don't drift later
STREAK_LIMIT = 48 * 3600    # miss this long and the streak starts over
DAILY_BASE, STREAK_STEP, STREAK_CAP, WEEK_BONUS = 200, 25, 14, 500
COOK_WAIT = 10              # TESTING VALUE: set back to 30 * 60 before real use
DELIVER_WAIT = 60 * 60
DELIVER_PAY = (100, 180)
MAX_BET = 5000
GOAL_COOKS, GOAL_BONUS = 5, 300   # cook this many times in a day (UTC) for a bonus
BOOK_BONUS = 5000

# rarity: (chance weight, lowest pay, highest pay, bonus the first time)
RARITIES = {
    "Common": (60, 20, 40, 50),
    "Rare": (28, 50, 90, 150),
    "Epic": (10, 120, 200, 400),
    "Legendary": (2, 400, 600, 1500),
}
DISHES = {
    "Plain Ramen": "Common", "Miso Bowl": "Common", "Cup Noodles": "Common",
    "Egg Noodles": "Common", "Veggie Udon": "Common",
    "Spicy Tantanmen": "Rare", "Shrimp Pad Thai": "Rare", "Beef Pho": "Rare", "Cold Soba": "Rare",
    "Black Garlic Tonkotsu": "Epic", "Lobster Laksa": "Epic",
    "Flipsy's Special": "Legendary",
}
# key: (name, what each level does, price of level 1, 2, 3)
UPGRADES = {
    "pot": ("Bigger pot", "+15% cooking pay", (800, 2500, 7000)),
    "stove": ("Faster stove", "13% shorter cooldown", (1000, 3000, 8000)),
    "chopsticks": ("Lucky chopsticks", "better chance of rare dishes", (1500, 4000, 10000)),
}


def coins(amount):
    """An amount with the coin icon. Embed titles and footers can't show it."""
    return f"{COIN} **{amount:,}**"


def cook_wait(levels):
    return round(COOK_WAIT * (1 - 0.13 * levels.get("stove", 0)))


def cook(levels, rng=random):
    """(dish, rarity, pay) for one go at the stove."""
    boost = 1 + 0.35 * levels.get("chopsticks", 0)
    weights = [weight if name == "Common" else weight * boost
               for name, (weight, *_) in RARITIES.items()]
    rarity = rng.choices(list(RARITIES), weights)[0]
    dish = rng.choice([name for name, kind in DISHES.items() if kind == rarity])
    _, low, high, _ = RARITIES[rarity]
    pay = round(rng.randint(low, high) * (1 + 0.15 * levels.get("pot", 0)))
    return dish, rarity, pay


def goal_progress(wallet, now):
    """Dishes cooked today."""
    return wallet["goal_count"] if wallet["goal_day"] == int(now // 86400) else 0


def daily_reward(last_claim, streak, now):
    """(new streak, noodles). The caller checks the wait first."""
    streak = streak + 1 if last_claim and now - last_claim <= STREAK_LIMIT else 1
    reward = DAILY_BASE + STREAK_STEP * min(streak - 1, STREAK_CAP)
    if streak % 7 == 0:
        reward += WEEK_BONUS
    return streak, reward
