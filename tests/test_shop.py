import tempfile
import unittest
from pathlib import Path

from commands.economy.shop import offers, purchase
from commands.economy.store import EconomyError, Wallets


class ShopTest(unittest.TestCase):
    def test_offers_follow_the_wallet(self):
        with tempfile.TemporaryDirectory() as folder:
            wallets = Wallets(Path(folder) / "economy.db")
            with self.assertRaises(EconomyError):
                purchase(wallets, 1, 2, "weapons", "bow")
            wallets.adjust(1, 2, 2500)
            purchase(wallets, 1, 2, "weapons", "bow")
            purchase(wallets, 1, 2, "kitchen", "pot")
            wallet = wallets.wallet(1, 2)
            self.assertEqual(wallet["balance"], 200)
            weapons = offers(wallet, "weapons")
            self.assertIsNone(weapons["bow"].action)
            self.assertEqual(weapons["slingshot"].action, "equip")
            self.assertEqual(offers(wallet, "kitchen")["pot"].price, 2500)


if __name__ == "__main__":
    unittest.main()
