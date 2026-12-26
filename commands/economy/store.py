"""Wallets, saved per server. Each action is one transaction, so nothing can be claimed twice."""
import json
import sqlite3
from contextlib import closing

from core.config import ECONOMY_DATABASE

from . import kitchen


class EconomyError(Exception):
    """A refused action, with the text to show."""


class Wallets:
    def __init__(self, path=ECONOMY_DATABASE):
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS wallets (guild_id INTEGER, user_id INTEGER, "
                       "balance INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY (guild_id, user_id))")

    def _read(self, db, guild_id, user_id):
        row = db.execute("SELECT balance, data FROM wallets WHERE guild_id = ? AND user_id = ?",
                         (guild_id, user_id)).fetchone()
        wallet = {"balance": 0, "daily_at": 0, "streak": 0, "cooked_at": 0, "dishes": [], "upgrades": {}}
        if row:
            wallet.update(json.loads(row[1]), balance=row[0])
        return wallet

    def _write(self, db, guild_id, user_id, wallet):
        data = {key: value for key, value in wallet.items() if key != "balance"}
        db.execute("INSERT OR REPLACE INTO wallets VALUES (?, ?, ?, ?)",
                   (guild_id, user_id, wallet["balance"], json.dumps(data)))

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
                raise EconomyError(f"Your daily bowl is ready <t:{int(ready) + 1}:R>.")
            wallet["streak"], reward = kitchen.daily_reward(wallet["daily_at"], wallet["streak"], now)
            wallet["daily_at"] = now
            wallet["balance"] += reward
            return reward, wallet["streak"], wallet["balance"]
        return self._change(guild_id, user_id, action)

    def cook(self, guild_id, user_id, now):
        def action(db, wallet):
            ready = wallet["cooked_at"] + kitchen.cook_wait(wallet["upgrades"])
            if now < ready:
                raise EconomyError(f"Your stove is still hot. Cook again <t:{int(ready) + 1}:R>.")
            dish, rarity, pay = kitchen.cook(wallet["upgrades"])
            new = dish not in wallet["dishes"]
            bonus = 0
            if new:
                wallet["dishes"].append(dish)
                bonus = kitchen.RARITIES[rarity][3]
                if len(wallet["dishes"]) == len(kitchen.DISHES):
                    bonus += kitchen.BOOK_BONUS
            wallet["cooked_at"] = now
            wallet["balance"] += pay + bonus
            return dict(dish=dish, rarity=rarity, pay=pay, bonus=bonus, new=new,
                        found=len(wallet["dishes"]), balance=wallet["balance"],
                        next=now + kitchen.cook_wait(wallet["upgrades"]))
        return self._change(guild_id, user_id, action)

    def buy(self, guild_id, user_id, key):
        def action(db, wallet):
            name, _, prices = kitchen.UPGRADES[key]
            level = wallet["upgrades"].get(key, 0)
            if level >= len(prices):
                raise EconomyError(f"Your {name.lower()} is already at the top level.")
            if wallet["balance"] < prices[level]:
                raise EconomyError(f"You need {prices[level] - wallet['balance']:,} more noodles for that.")
            wallet["balance"] -= prices[level]
            wallet["upgrades"][key] = level + 1
            return name, level + 1, wallet["balance"]
        return self._change(guild_id, user_id, action)

    def give(self, guild_id, giver_id, receiver_id, amount):
        def action(db, wallet):
            if amount > wallet["balance"]:
                raise EconomyError(f"You only have {wallet['balance']:,} noodles.")
            other = self._read(db, guild_id, receiver_id)
            wallet["balance"] -= amount
            other["balance"] += amount
            self._write(db, guild_id, receiver_id, other)
            return wallet["balance"]
        return self._change(guild_id, giver_id, action)

    def richest(self, guild_id, limit=10):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT user_id, balance FROM wallets WHERE guild_id = ? AND balance > 0 "
                              "ORDER BY balance DESC LIMIT ?", (guild_id, limit)).fetchall()
