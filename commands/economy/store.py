"""Wallets, shared by every server. Each action is one transaction, so nothing can be claimed twice.

Methods still accept the server ID the command came from, but it doesn't change the data.
"""
import json
import random
import sqlite3
from contextlib import closing

from core.config import ECONOMY_DATABASE
from core.shared import GLOBAL, back_up

from . import games, kitchen, ranks
from .merge import merge_wallets


# Names typed in the trade command, mapped to the stored trophy names.
ANIMAL_ITEMS = {"rabbit": "rabbit", "duck": "duck", "deer": "deer", "boar": "boar", "stag": "golden stag"}


class EconomyError(Exception):
    """A refused action, with the text to show. until: when a cooldown ends."""

    def __init__(self, message, until=None):
        super().__init__(message)
        self.until = until


class Wallets:
    def __init__(self, path=ECONOMY_DATABASE):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS wallets (guild_id INTEGER, user_id INTEGER, "
                       "balance INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY (guild_id, user_id))")
            db.execute("CREATE TABLE IF NOT EXISTS agreements (guild_id INTEGER, user_id INTEGER, "
                       "version INTEGER NOT NULL, PRIMARY KEY (guild_id, user_id))")
            self._merge_servers(db)

    def _merge_servers(self, db):
        """One-time move from per-server wallets."""
        old = "SELECT 1 FROM {} WHERE guild_id != ? LIMIT 1"
        if not any(db.execute(old.format(table), (GLOBAL,)).fetchone() for table in ("wallets", "agreements")):
            return
        back_up(db, self.path)
        with db:
            db.execute("BEGIN IMMEDIATE")
            for user_id, in db.execute("SELECT DISTINCT user_id FROM wallets").fetchall():
                guilds = db.execute("SELECT guild_id FROM wallets WHERE user_id = ?", (user_id,)).fetchall()
                merged = merge_wallets([self._load(db, guild_id, user_id) for guild_id, in guilds])
                db.execute("DELETE FROM wallets WHERE user_id = ?", (user_id,))
                self._write(db, GLOBAL, user_id, merged)
            db.execute("INSERT OR REPLACE INTO agreements SELECT ?, user_id, MAX(version) "
                       "FROM agreements GROUP BY user_id", (GLOBAL,))
            db.execute("DELETE FROM agreements WHERE guild_id != ?", (GLOBAL,))

    def _read(self, db, guild_id, user_id):
        return self._load(db, GLOBAL, user_id)

    def _load(self, db, guild_id, user_id):
        row = db.execute("SELECT balance, data FROM wallets WHERE guild_id = ? AND user_id = ?",
                         (guild_id, user_id)).fetchone()
        wallet = {"balance": 0, "daily_at": 0, "streak": 0, "cooked_at": 0, "delivered_at": 0, "goal_day": 0, "goal_count": 0, "weapon": "slingshot",
                  "weapons": ["slingshot"], "trophies": {}, "hunted_at": 0, "uses": {}, "dishes": [], "upgrades": {}, "xp": 0}
        if row:
            wallet.update(json.loads(row[1]), balance=row[0])
        return wallet

    def _write(self, db, guild_id, user_id, wallet):
        data = {key: value for key, value in wallet.items() if key != "balance"}
        db.execute("INSERT OR REPLACE INTO wallets VALUES (?, ?, ?, ?)",
                   (GLOBAL, user_id, wallet["balance"], json.dumps(data)))

    def _change(self, guild_id, user_id, action):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                wallet = self._read(db, guild_id, user_id)
                result = action(db, wallet)
                self._write(db, guild_id, user_id, wallet)
                return result

    def wallet(self, guild_id, user_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self._read(db, guild_id, user_id)

    def daily(self, guild_id, user_id, now):
        def action(db, wallet):
            ready = wallet["daily_at"] + kitchen.DAILY_WAIT
            if now < ready:
                raise EconomyError(f"Your daily bowl is ready <t:{int(ready) + 1}:R>.", until=ready)
            wallet["streak"], reward = kitchen.daily_reward(wallet["daily_at"], wallet["streak"], now)
            wallet["daily_at"] = now
            wallet["balance"] += reward
            ranks.gain(wallet, ranks.DAILY_XP)
            return reward, wallet["streak"], wallet["balance"]
        return self._change(guild_id, user_id, action)

    def cook(self, guild_id, user_id, now):
        def action(db, wallet):
            ready = wallet["cooked_at"] + kitchen.cook_wait(wallet["upgrades"])
            if now < ready:
                raise EconomyError(f"Your stove is still hot. Cook again <t:{int(ready) + 1}:R>.", until=ready)
            dish, rarity, pay = kitchen.cook(wallet["upgrades"])
            new = dish not in wallet["dishes"]
            bonus = 0
            if new:
                wallet["dishes"].append(dish)
                bonus = kitchen.RARITIES[rarity][3]
                if len(wallet["dishes"]) == len(kitchen.DISHES):
                    bonus += kitchen.BOOK_BONUS
            wallet["cooked_at"] = now
            count = kitchen.goal_progress(wallet, now) + 1
            wallet["goal_day"], wallet["goal_count"] = int(now // 86400), count
            goal = kitchen.GOAL_BONUS if count == kitchen.GOAL_COOKS else 0
            wallet["balance"] += goal
            wallet["balance"] += pay + bonus
            ranks.gain(wallet, ranks.COOK_XP)
            return dict(dish=dish, rarity=rarity, pay=pay, bonus=bonus, new=new,
                        found=len(wallet["dishes"]), goal=goal, balance=wallet["balance"],
                        next=now + kitchen.cook_wait(wallet["upgrades"]))
        return self._change(guild_id, user_id, action)

    def deliver(self, guild_id, user_id, now, rng=random):
        def action(db, wallet):
            ready = wallet["delivered_at"] + kitchen.DELIVER_WAIT
            if now < ready:
                raise EconomyError(f"Your scooter needs a rest. Deliver again <t:{int(ready) + 1}:R>.", until=ready)
            pay = rng.randint(*kitchen.DELIVER_PAY)
            wallet["delivered_at"] = now
            wallet["balance"] += pay
            ranks.gain(wallet, ranks.DELIVER_XP)
            return pay, wallet["balance"]
        return self._change(guild_id, user_id, action)

    def coinflip(self, guild_id, user_id, bet, guess, rng=random):
        def action(db, wallet):
            if not 1 <= bet <= kitchen.MAX_BET:
                raise EconomyError(f"Bet between 1 and {kitchen.MAX_BET:,}.")
            if bet > wallet["balance"]:
                raise EconomyError(f"You only have {kitchen.coins(wallet['balance'])}.")
            side = rng.choice(("heads", "tails"))
            wallet["balance"] += bet if side == guess else -bet
            return side, side == guess, wallet["balance"]
        return self._change(guild_id, user_id, action)

    def arm(self, guild_id, user_id, weapon):
        """Equip a weapon, buying it first if needed. Returns what it cost."""
        def action(db, wallet):
            price = 0 if weapon in wallet["weapons"] else games.WEAPONS[weapon][0]
            if price > wallet["balance"]:
                raise EconomyError(f"You need {kitchen.coins(price - wallet['balance'])} more for that.")
            wallet["balance"] -= price
            if weapon not in wallet["weapons"]:
                wallet["weapons"].append(weapon)
                if weapon in games.DURABILITY:
                    wallet["uses"][weapon] = games.DURABILITY[weapon]
            wallet["weapon"] = weapon
            return price
        return self._change(guild_id, user_id, action)

    def start_hunt(self, guild_id, user_id, now):
        def action(db, wallet):
            ready = wallet["hunted_at"] + games.HUNT_WAIT
            if now < ready:
                raise EconomyError(f"The woods are quiet. Hunt again <t:{int(ready) + 1}:R>.", until=ready)
            wallet["hunted_at"] = now
            weapon = wallet["weapon"]
            if weapon not in games.DURABILITY:
                return weapon, None
            left = wallet["uses"].get(weapon, games.DURABILITY[weapon]) - 1
            if left > 0:
                wallet["uses"][weapon] = left
            else:  # worn out: this is its last hunt
                wallet["uses"].pop(weapon, None)
                wallet["weapons"].remove(weapon)
                wallet["weapon"] = "slingshot"
            return weapon, left
        return self._change(guild_id, user_id, action)

    def trophy(self, guild_id, user_id, animal, pay):
        def action(db, wallet):
            wallet["trophies"][animal] = wallet["trophies"].get(animal, 0) + 1
            wallet["balance"] += pay
            ranks.gain(wallet, ranks.HUNT_XP)
        self._change(guild_id, user_id, action)

    def _trade_problem(self, seller, buyer, item, amount):
        if item in games.DURABILITY:
            if amount != 1 or item not in seller["weapons"]:
                return f"The seller has one {item} to sell at most."
            if item in buyer["weapons"]:
                return f"The buyer already owns a {item}."
        elif seller["trophies"].get(ANIMAL_ITEMS[item], 0) < amount:
            return f"The seller doesn't have {amount} {item}."
        return None

    def check_trade(self, guild_id, seller_id, buyer_id, item, amount):
        problem = self._trade_problem(self.wallet(guild_id, seller_id), self.wallet(guild_id, buyer_id),
                                      item, amount)
        if problem:
            raise EconomyError(problem)

    def trade(self, guild_id, seller_id, buyer_id, item, price, amount=1):
        """Swap the item for the price, all at once or not at all."""
        def action(db, seller):
            buyer = self._read(db, guild_id, buyer_id)
            problem = self._trade_problem(seller, buyer, item, amount)
            if problem:
                raise EconomyError(problem)
            if buyer["balance"] < price:
                raise EconomyError(f"You need {kitchen.coins(price - buyer['balance'])} more for that.")
            buyer["balance"] -= price
            seller["balance"] += price
            if item in games.DURABILITY:
                seller["weapons"].remove(item)
                buyer["weapons"].append(item)
                buyer["uses"][item] = seller["uses"].pop(item, games.DURABILITY[item])
                if seller["weapon"] == item:
                    seller["weapon"] = "slingshot"
            else:
                animal = ANIMAL_ITEMS[item]
                seller["trophies"][animal] -= amount
                if not seller["trophies"][animal]:
                    del seller["trophies"][animal]
                buyer["trophies"][animal] = buyer["trophies"].get(animal, 0) + amount
            self._write(db, guild_id, buyer_id, buyer)
        self._change(guild_id, seller_id, action)

    def adjust(self, guild_id, user_id, amount):
        """Owner gift (or removal, when negative). Never goes below zero."""
        def action(db, wallet):
            wallet["balance"] = max(0, wallet["balance"] + amount)
            return wallet["balance"]
        return self._change(guild_id, user_id, action)

    def buy(self, guild_id, user_id, key):
        def action(db, wallet):
            name, _, prices = kitchen.UPGRADES[key]
            level = wallet["upgrades"].get(key, 0)
            if level >= len(prices):
                raise EconomyError(f"Your {name.lower()} is already at the top level.")
            if wallet["balance"] < prices[level]:
                raise EconomyError(f"You need {kitchen.coins(prices[level] - wallet['balance'])} more for that.")
            wallet["balance"] -= prices[level]
            wallet["upgrades"][key] = level + 1
            return name, level + 1, wallet["balance"]
        return self._change(guild_id, user_id, action)

    def give(self, guild_id, giver_id, receiver_id, amount):
        def action(db, wallet):
            if amount > wallet["balance"]:
                raise EconomyError(f"You only have {kitchen.coins(wallet['balance'])}.")
            other = self._read(db, guild_id, receiver_id)
            wallet["balance"] -= amount
            other["balance"] += amount
            self._write(db, guild_id, receiver_id, other)
            return wallet["balance"]
        return self._change(guild_id, giver_id, action)

    def _run(self, query, *parameters):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                return db.execute(query, parameters).fetchall()

    def has_agreed(self, guild_id, user_id, version):
        rows = self._run("SELECT version FROM agreements WHERE guild_id = ? AND user_id = ?",
                         GLOBAL, user_id)
        return bool(rows) and rows[0][0] >= version

    def agree(self, guild_id, user_id, version):
        self._run("INSERT OR REPLACE INTO agreements VALUES (?, ?, ?)", GLOBAL, user_id, version)

    def place(self, guild_id, user_id):
        """Position on the richest list, or None without any coins."""
        balance = self.wallet(guild_id, user_id)["balance"]
        if balance <= 0:
            return None
        return self._run("SELECT COUNT(*) + 1 FROM wallets WHERE guild_id = ? AND balance > ?",
                         GLOBAL, balance)[0][0]

    def pay(self, guild_id, user_id, amount):
        """Take coins, or give them back with a negative amount."""
        def action(db, wallet):
            if amount > wallet["balance"]:
                raise EconomyError(f"You need {kitchen.coins(amount - wallet['balance'])} more for that.")
            wallet["balance"] -= amount
            return wallet["balance"]
        return self._change(guild_id, user_id, action)

    def top_xp(self, limit=10):
        """(user_id, economy XP), highest first."""
        return self._run("SELECT user_id, json_extract(data, '$.xp') AS xp FROM wallets "
                         "WHERE guild_id = ? AND xp > 0 ORDER BY xp DESC, user_id LIMIT ?", GLOBAL, limit)

    def richest(self, guild_id, limit=10):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT user_id, balance FROM wallets WHERE guild_id = ? AND balance > 0 "
                              "ORDER BY balance DESC LIMIT ?", (GLOBAL, limit)).fetchall()
