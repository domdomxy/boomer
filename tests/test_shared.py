import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from commands.economy import ranks
from commands.economy.store import Wallets


class SharedEconomyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_wallets_merge_once(self):
        path = self.folder / "economy.db"
        Wallets(path)
        with closing(sqlite3.connect(path)) as db, db:
            for guild, balance, level in ((1, 100, 2), (2, 50, 1)):
                data = {"trophies": {"deer": 1}, "upgrades": {"stove": level}}
                db.execute("INSERT INTO wallets VALUES (?, 7, ?, ?)", (guild, balance, json.dumps(data)))
        Wallets(path)
        wallet = Wallets(path).wallet(99, 7)
        self.assertEqual((wallet["balance"], wallet["trophies"], wallet["upgrades"]),
                         (150, {"deer": 2}, {"stove": 2}))
        self.assertTrue((self.folder / "economy.per-server-backup.db").exists())

    def test_work_levels_up_and_pays_bonus_once(self):
        wallets = Wallets(self.folder / "economy.db")
        wallets.deliver(1, 7, 100000)
        for n in range(1, 7):  # 7 deliveries are 105 XP: level 1
            wallets.deliver(2, 7, 100000 + 100000 * n)
        wallet = wallets.wallet(3, 7)
        self.assertEqual((wallet["xp"], ranks.level_of(wallet["xp"])), (105, 1))
        before = wallet["balance"]
        wallets.adjust(1, 7, 0)
        self.assertEqual(wallets.wallet(1, 7)["balance"], before)
        for level in range(50):
            self.assertEqual(ranks.level_of(ranks.xp_needed(level)), level)
            self.assertEqual(ranks.level_of(ranks.xp_needed(level + 1) - 1), level)


if __name__ == "__main__":
    unittest.main()
