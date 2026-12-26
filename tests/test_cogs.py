import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from commands.economy.economy import Economy
from commands.economy.store import Wallets
from core.quiet import Quiet


class RefusalTests(unittest.TestCase):
    def test_a_cooldown_is_answered_not_crashed(self):
        with tempfile.TemporaryDirectory() as folder:
            cog = Economy.__new__(Economy)
            cog.quiet = Quiet()
            cog.wallets = Wallets(Path(folder) / "e.db")
            ctx = MagicMock()
            ctx.send = AsyncMock()
            ctx.interaction = None
            ctx.guild.id, ctx.author.id = 1, 2
            for command in (Economy.cook, Economy.deliver, Economy.daily):
                asyncio.run(command.callback(cog, ctx))
                ctx.command.qualified_name = command.name
                asyncio.run(command.callback(cog, ctx))  # one notice
                asyncio.run(command.callback(cog, ctx))  # then silence
            self.assertEqual(ctx.send.await_count, 6)
            self.assertIn("delete_after", ctx.send.await_args.kwargs)
            ctx.send.reset_mock()
            ctx.author.display_name = "Tester"
            cog.bot = ctx.bot = MagicMock()
            cog.bot.get_cog.return_value = None
            ctx.guild.me.display_name, ctx.guild.name = "Flipsy", "Server"
            ctx.guild.me.display_avatar.url = ctx.author.display_avatar.url = "https://example.com/a.png"
            asyncio.run(Economy.profile.callback(cog, ctx))
            ctx.send.assert_awaited_once()
