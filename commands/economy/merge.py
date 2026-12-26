"""Combine one person's per-server wallets into one."""


def merge_wallets(wallets):
    """Earnings add up; unlocks keep the best; cooldowns keep the latest."""
    richest = max(wallets, key=lambda w: w["balance"])
    daily = max(wallets, key=lambda w: (w["daily_at"], w["streak"]))
    goal_day = max(w["goal_day"] for w in wallets)
    merged = dict(
        richest,
        balance=sum(w["balance"] for w in wallets),
        daily_at=daily["daily_at"], streak=daily["streak"],
        goal_day=goal_day,
        goal_count=max(w["goal_count"] for w in wallets if w["goal_day"] == goal_day),
        weapons=list(dict.fromkeys(name for w in wallets for name in w["weapons"])),
        dishes=list(dict.fromkeys(name for w in wallets for name in w["dishes"])),
        trophies={}, uses={}, upgrades={}, xp=sum(w["xp"] for w in wallets),
    )
    for key in ("cooked_at", "delivered_at", "hunted_at"):
        merged[key] = max(w[key] for w in wallets)
    for wallet in wallets:
        for name, count in wallet["trophies"].items():
            merged["trophies"][name] = merged["trophies"].get(name, 0) + count
        for key in ("uses", "upgrades"):
            for name, value in wallet[key].items():
                merged[key][name] = max(value, merged[key].get(name, 0))
    return merged
