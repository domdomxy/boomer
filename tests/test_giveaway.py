import tempfile
import unittest
from pathlib import Path

from commands.utility.giveaway import draw
from core.giveawaystore import GiveawayStore


class GiveawayTests(unittest.TestCase):
    def test_store(self):
        with tempfile.TemporaryDirectory() as folder:
            store = GiveawayStore(Path(folder) / "test.db")
            store.create(1, 2, 3, 100.0, {"prize": "Nitro", "winners": 1})
            self.assertTrue(store.toggle_entry(1, 7))
            self.assertFalse(store.toggle_entry(1, 7))
            self.assertEqual(store.entries(1), [])
            self.assertEqual(len(store.due(101)), 1)
            self.assertTrue(store.finish(1, 101))
            self.assertFalse(store.finish(1, 102))
            store.set_winners(1, [7])
            self.assertEqual(store.get(1)["winner_ids"], [7])

    def test_draw(self):
        self.assertEqual(sorted(draw([1, 2, 3], 5)), [1, 2, 3])
        self.assertEqual(draw([1, 2], 1, exclude=[1]), [2])
        self.assertEqual(draw([], 1), [])
