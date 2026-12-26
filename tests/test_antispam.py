import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from commands.moderation.antispam import SpamTracker
from core.spamstore import DEFAULTS, SpamStore


def message(content="", mentions=()):
    return SimpleNamespace(content=content, raw_mentions=list(mentions), raw_role_mentions=[])


class SpamTrackerTests(unittest.TestCase):
    def feed(self, texts, gap):
        tracker = SpamTracker()
        return [tracker.add("key", message(text), DEFAULTS, i * gap) for i, text in enumerate(texts)]

    def test_flood(self):
        found = self.feed("abcde", 0.5)
        self.assertEqual(found[:4], [None] * 4)
        self.assertEqual(len(found[4][1]), 5)

    def test_slow_chat_is_fine(self):
        self.assertEqual(self.feed("abcdefgh", 3), [None] * 8)

    def test_repeats(self):
        self.assertEqual(self.feed(["hi"] * 4, 6)[3][0], "Repeating the same message")

    def test_files_are_not_repeats(self):
        self.assertEqual(self.feed([""] * 4, 6), [None] * 4)

    def test_mass_mentions(self):
        found = SpamTracker().add("key", message("yo", range(6)), DEFAULTS, 0)
        self.assertEqual(found[0], "Mass mentions")


class SpamStoreTests(unittest.TestCase):
    def test_saved_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            SpamStore(path).update(1, enabled=True, channels=[5])
            self.assertEqual(SpamStore(path).settings(1)["channels"], [5])
            self.assertFalse(SpamStore(path).settings(2)["enabled"])
