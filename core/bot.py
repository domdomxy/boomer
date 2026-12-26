"""The Boomer bot: startup, slash command sync and status rotation."""
import datetime
from itertools import cycle

import discord
from discord.ext import commands, tasks

from .blacklist import Blacklist, BoomerTree
from .config import EXTENSIONS
from .prefixes import PrefixStore
from .ratelimit import RateLimit
from .visibility import is_private

ACTIVITIES = (
    discord.Game(name="over your server"),
    discord.Activity(type=discord.ActivityType.watching, name="the community"),
    discord.Activity(type=discord.ActivityType.listening, name="your commands"),
    discord.Activity(type=discord.ActivityType.competing, name="for the best server"),
)


class BoomerContext(commands.Context):
    async def send(self, *args, **kwargs):
        # core.visibility decides which slash replies are private; prefix replies are always public.
        if self.interaction is not None:
            kwargs.setdefault("ephemeral", is_private(self.command))
        return await super().send(*args, **kwargs)

    async def defer(self, *, ephemeral=False):
        # A deferred reply keeps this visibility, so it follows the same rule as send.
        # Discord allows one acknowledgement, so a command and its helpers may both ask for it.
        if self.interaction is not None and self.interaction.response.is_done():
            return
        await super().defer(ephemeral=is_private(self.command))


class Boomer(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(
            command_prefix=lambda bot, message: bot.prefixes.get(message.guild),
            intents=intents,
            help_command=None,
            tree_cls=BoomerTree,
        )
        self.prefixes = PrefixStore()
        self.blacklist = Blacklist()
        self.rate_limit = RateLimit()
        # call_once: counted once per command, for prefix and slash alike
        self.add_check(self.check_rate, call_once=True)
        self.launch_time = datetime.datetime.now(datetime.timezone.utc)
        self._activities = cycle(ACTIVITIES)

    def check_rate(self, ctx):
        self.rate_limit.hit(ctx.author.id)
        return True

    async def process_commands(self, message):
        # Silent, so a blacklisted user can't use the bot to spam a channel.
        if not self.blacklist.blocks(message.author, message.guild):
            await super().process_commands(message)

    async def get_context(self, origin, *, cls=BoomerContext):
        return await super().get_context(origin, cls=cls)

    async def setup_hook(self):
        for extension in EXTENSIONS:
            await self.load_extension(extension)
            print(f"Loaded: {extension}")

        try:
            synced = await self.sync_commands()
            print(f"Synced {len(synced)} slash command(s).")
        except discord.HTTPException as error:
            print(f"Slash command sync failed: {error}")

        self.rotate_activity.start()

    async def sync_commands(self):
        """Sync slash commands without deleting the Activity's "Launch" command.

        Enabling Activities adds that command, and Discord rejects a sync that leaves it out.
        """
        existing = await self.http.get_global_commands(self.application_id)
        entry_points = [
            {key: value for key, value in command.items()
             if key not in ("application_id", "version") and value is not None}
            for command in existing if command.get("type") == 4
        ]
        if not entry_points:
            return await self.tree.sync()
        payload = [command.to_dict(self.tree) for command in self.tree.get_commands()]
        return await self.http.bulk_upsert_global_commands(self.application_id, payload + entry_points)

    async def on_ready(self):
        print(f"Bot is online: {self.user} (ID: {self.user.id})")

    @tasks.loop(seconds=20)
    async def rotate_activity(self):
        await self.change_presence(activity=next(self._activities), status=discord.Status.online)

    @rotate_activity.before_loop
    async def before_rotate_activity(self):
        await self.wait_until_ready()
