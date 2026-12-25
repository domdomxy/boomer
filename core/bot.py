"""The Boomer bot: startup, slash command sync and status rotation."""
import datetime
from itertools import cycle

import discord
from discord.ext import commands, tasks

from .config import EXTENSIONS
from .prefixes import PrefixStore

ACTIVITIES = (
    discord.Game(name="over your server"),
    discord.Activity(type=discord.ActivityType.watching, name="the community"),
    discord.Activity(type=discord.ActivityType.listening, name="your commands"),
    discord.Activity(type=discord.ActivityType.competing, name="for the best server"),
)


class BoomerContext(commands.Context):
    async def send(self, *args, **kwargs):
        # Slash command replies are private; prefix command replies stay public.
        if self.interaction is not None:
            kwargs.setdefault("ephemeral", True)
        return await super().send(*args, **kwargs)


class Boomer(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(
            command_prefix=lambda bot, message: bot.prefixes.get(message.guild),
            intents=intents,
            help_command=None,
        )
        self.prefixes = PrefixStore()
        self.launch_time = datetime.datetime.now(datetime.timezone.utc)
        self._activities = cycle(ACTIVITIES)

    async def get_context(self, origin, *, cls=BoomerContext):
        return await super().get_context(origin, cls=cls)

    async def setup_hook(self):
        for extension in EXTENSIONS:
            await self.load_extension(extension)
            print(f"Loaded: {extension}")

        try:
            synced = await self.tree.sync()
            print(f"Synced {len(synced)} slash command(s).")
        except discord.HTTPException as error:
            print(f"Slash command sync failed: {error}")

        self.rotate_activity.start()

    async def on_ready(self):
        print(f"Bot is online: {self.user} (ID: {self.user.id})")

    @tasks.loop(seconds=20)
    async def rotate_activity(self):
        await self.change_presence(activity=next(self._activities), status=discord.Status.online)

    @rotate_activity.before_loop
    async def before_rotate_activity(self):
        await self.wait_until_ready()
