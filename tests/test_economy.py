import tempfile
import unittest
from pathlib import Path

from commands.economy.store import EconomyError, Wallets


class EconomyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.wallets = Wallets(Path(folder.name) / "economy.db")

    def test_agreement_is_per_server_and_version(self):
        self.wallets.agree(1, 2, 1)
        self.assertTrue(self.wallets.has_agreed(1, 2, 1))
        self.assertFalse(self.wallets.has_agreed(9, 2, 1))
        self.assertFalse(self.wallets.has_agreed(1, 2, 2))

    def test_pay_never_goes_negative_and_refunds(self):
        self.wallets.pay(1, 2, -100)
        with self.assertRaises(EconomyError):
            self.wallets.pay(1, 2, 101)
        self.assertEqual(self.wallets.pay(1, 2, 100), 0)

    def test_owner_adjust_and_coinflip(self):
        self.assertEqual(self.wallets.adjust(1, 2, 100), 100)
        with self.assertRaises(EconomyError):
            self.wallets.coinflip(1, 2, 101, "heads")
        _, won, balance = self.wallets.coinflip(1, 2, 100, "heads")
        self.assertEqual(balance, 200 if won else 0)
        self.assertEqual(self.wallets.adjust(1, 2, -999), 0)

    def test_deliver_waits_and_daily_goal_pays_once(self):
        self.wallets.deliver(1, 2, 100000)
        with self.assertRaises(EconomyError):
            self.wallets.deliver(1, 2, 100001)
        bonuses = [self.wallets.cook(1, 3, 100000 + 60 * i)["goal"] for i in range(7)]
        self.assertEqual(bonuses, [0, 0, 0, 0, 300, 0, 0])

    def test_shop_and_place(self):
        self.wallets.add_shop_role(1, 5, 50)
        self.wallets.add_shop_role(1, 5, 70)
        self.assertEqual(self.wallets.shop_roles(1), [(5, 70)])
        self.assertTrue(self.wallets.remove_shop_role(1, 5))
        self.assertIsNone(self.wallets.place(1, 2))
        self.wallets.pay(1, 2, -10)
        self.wallets.pay(1, 3, -20)
        self.assertEqual(self.wallets.place(1, 2), 2)
