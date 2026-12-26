import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from core.gates import SERVER, GateStore, command_keys, is_enabled
from core.modstore import ModStore

PLAY = command_keys("play", "music")
MUSIC = ["cat:music"]


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"

    def test_channel_exception_survives_restart(self):
        gates = GateStore(self.path)
        gates.set(1, SERVER, MUSIC, ["cmd:play"], False)
        gates.set(1, 50, PLAY, [], True)
        rules = GateStore(self.path).rules(1)
        self.assertFalse(is_enabled(rules, PLAY, [99]))
        self.assertTrue(is_enabled(rules, PLAY, [50]))
        self.assertTrue(is_enabled(rules, PLAY, [77, 50]))  # thread inside channel 50

    def test_category_replaces_command_rules(self):
        gates = GateStore(self.path)
        gates.set(1, SERVER, PLAY, [], False)
        gates.set(1, SERVER, MUSIC, ["cmd:play"], True)
        self.assertEqual(gates.rules(1), {})

    def test_repeating_changes_nothing(self):
        gates = GateStore(self.path)
        self.assertFalse(gates.set(1, SERVER, PLAY, [], True))
        self.assertTrue(gates.set(1, SERVER, PLAY, [], False))
        self.assertFalse(gates.set(1, SERVER, PLAY, [], False))

    def test_old_log_channel_is_migrated_once(self):
        ModStore(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO log_channels VALUES (1, 10)")
        store = ModStore(self.path)
        self.assertEqual(store.log_channels(1), [10])
        store.add_log_channel(1, 20)
        store.remove_log_channel(1, 10)
        self.assertEqual(ModStore(self.path).log_channels(1), [20])

    def test_log_channel_type_can_change(self):
        store = ModStore(self.path)
        store.add_log_channel(1, 10, "public")
        store.add_log_channel(1, 20)
        store.add_log_channel(1, 10, "private")
        self.assertEqual(store.log_targets(1), {10: "private", 20: "all"})


if __name__ == "__main__":
    unittest.main()
