import unittest
from types import SimpleNamespace
from unittest import mock

import discord

from commands.moderation.lockdown import plan_lock, plan_unlock


def role(role_id, **permissions):
    fake = mock.MagicMock(spec=discord.Role)
    fake.id, fake.managed, fake.permissions = role_id, False, discord.Permissions(**permissions)
    return fake


class LockdownTest(unittest.TestCase):
    def test_lock_then_unlock_restores_permissions(self):
        everyone, members, staff = role(1), role(2), role(3, manage_messages=True)
        me = mock.MagicMock(spec=discord.Member)
        me.id, me.guild_permissions = 9, discord.Permissions.all()
        by_id = {r.id: r for r in (everyone, members, staff)} | {9: me}
        guild = SimpleNamespace(default_role=everyone, me=me, roles=[everyone, members, staff],
                                get_role=by_id.get, get_member=by_id.get)
        original = {members: discord.PermissionOverwrite(send_messages=True, view_channel=True)}
        channel = SimpleNamespace(guild=guild, overwrites=original)

        locked, changes = plan_lock(channel)
        self.assertFalse(locked[everyone].send_messages)
        self.assertFalse(locked[members].send_messages)  # its allow would bypass the lock
        self.assertTrue(locked[staff].send_messages)
        self.assertTrue(locked[me].send_messages)

        channel.overwrites = locked
        self.assertEqual(plan_unlock(channel, changes), original)


if __name__ == "__main__":
    unittest.main()
