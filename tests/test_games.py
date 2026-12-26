import random
import tempfile
import unittest
from pathlib import Path

from commands.economy.games import Blackjack, Hunt, spin, total
from commands.economy.hunt_art import render
from commands.economy.store import EconomyError, Wallets
from core.ratelimit import RateLimit, SlowDown


class GameTests(unittest.TestCase):
    def test_rate_limit_warns_once_then_recovers(self):
        limit = RateLimit(2, 10)
        limit.hit(1, 0)
        limit.hit(1, 1)
        for warn in (True, False):
            with self.assertRaises(SlowDown) as caught:
                limit.hit(1, 2)
            self.assertEqual(caught.exception.warn, warn)
        limit.hit(1, 11)

    def test_hunt_hit_and_escape(self):
        hunt = Hunt("rifle", random.Random(1))
        hunt.accuracy, hunt.aim = 1, hunt.target
        hunt.shoot()
        self.assertEqual(hunt.state, "hit")
        self.assertGreater(hunt.pay, 0)
        hunt = Hunt("bow", random.Random(2))
        for _ in range(20):
            hunt.move(1, 0)
        self.assertEqual((hunt.state, hunt.pay), ("escaped", 0))
        self.assertTrue(render(hunt).read().startswith(b"\x89PNG"))

    def test_cards_and_slots(self):
        self.assertEqual(total(["A", "A", "9"]), 21)
        game = Blackjack(100)
        game.player, game.dealer = ["A", "K"], ["9", "9"]
        self.assertEqual(game.settle()[1], 250)
        rng = random.Random(3)
        returned = sum(spin(rng)[1] for _ in range(100000)) / 100000
        self.assertTrue(0.85 < returned < 0.99, returned)

    def test_weapon_breaks_and_can_be_bought_again(self):
        with tempfile.TemporaryDirectory() as folder:
            wallets = Wallets(Path(folder) / "e.db")
            wallets.adjust(1, 2, 3000)
            wallets.arm(1, 2, "bow")
            uses = [wallets.start_hunt(1, 2, 1000 * n)[1] for n in range(1, 11)]
            self.assertEqual(uses, list(range(9, -1, -1)))
            self.assertEqual(wallets.start_hunt(1, 2, 99999), ("slingshot", None))
            self.assertEqual(wallets.arm(1, 2, "bow"), 1500)

    def test_trade_moves_item_and_coins_together(self):
        with tempfile.TemporaryDirectory() as folder:
            wallets = Wallets(Path(folder) / "e.db")
            wallets.adjust(1, 2, 1500)
            wallets.arm(1, 2, "bow")
            with self.assertRaises(EconomyError):
                wallets.trade(1, 2, 3, "bow", 100)  # buyer has nothing
            wallets.adjust(1, 3, 100)
            wallets.trade(1, 2, 3, "bow", 100)
            seller, buyer = wallets.wallet(1, 2), wallets.wallet(1, 3)
            self.assertEqual((seller["weapon"], seller["balance"], buyer["balance"]), ("slingshot", 100, 0))
            self.assertEqual(buyer["uses"]["bow"], 10)
            with self.assertRaises(EconomyError):
                wallets.trade(1, 2, 3, "deer", 1)

    def test_weapons(self):
        with tempfile.TemporaryDirectory() as folder:
            wallets = Wallets(Path(folder) / "e.db")
            with self.assertRaises(EconomyError):
                wallets.arm(1, 2, "bow")
            wallets.adjust(1, 2, 1500)
            self.assertEqual(wallets.arm(1, 2, "bow"), 1500)
            self.assertEqual(wallets.arm(1, 2, "slingshot"), 0)
            self.assertEqual(wallets.arm(1, 2, "bow"), 0)
            self.assertEqual(wallets.start_hunt(1, 2, 1000), ("bow", 9))
            with self.assertRaises(EconomyError):
                wallets.start_hunt(1, 2, 1001)
