"""Triggers: react or reply when a message contains a phrase."""
import re
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import reply

from ..catalog import meta
from .tags import NO_PINGS, clean_name, tag_message
from .tags_store import TagStore

MAX_TRIGGERS = 100
MAX_REACTIONS = 3  # per message
REPLY_COOLDOWN = 5  # seconds per channel, so a repeated phrase can't flood it
CUSTOM_EMOJI = re.compile(r"<a?:\w+:\d+>")


def normalize(phrase):
    return " ".join(phrase.lower().split())


def contains(text, phrase):
    """Whole words only: "hi" doesn't match inside "this"."""
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


class Triggers(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = TagStore()
        self.cache = {}  # guild -> trigger rows, read on every message
        self.last_reply = {}  # channel -> time

    @commands.Cog.listener()
    async def on_triggers_changed(self, guild_id):
        self.cache.pop(guild_id, None)

    def rows(self, guild_id):
        if guild_id not in self.cache:
            self.cache[guild_id] = self.store.triggers(guild_id)
        return self.cache[guild_id]

    @commands.Cog.listener()
    async def on_message(self, message):
        if (message.guild is None or message.author.bot or not message.content
                or self.bot.blacklist.blocks(message.author, message.guild)):
            return
        rows = self.rows(message.guild.id)
        if not rows or (await self.bot.get_context(message)).valid:  # commands don't trigger
            return

        text = normalize(message.content)
        matches = [row for row in rows if contains(text, row[0])]
        for _, _, _, emoji in [row for row in matches if row[1] == "react"][:MAX_REACTIONS]:
            try:
                await message.add_reaction(emoji)
            except discord.HTTPException as error:
                print(f"Trigger reaction failed: {error}")

        response = next((row for row in matches if row[1] == "respond"), None)
        now = time.monotonic()
        if response is None or now - self.last_reply.get(message.channel.id, -REPLY_COOLDOWN) < REPLY_COOLDOWN:
            return
        _, _, kind, value = response
        if kind == "tag":
            tag = self.store.tag(message.guild.id, value)
            if tag is None:
                return
            answer = tag_message(*tag)
        else:
            answer = {"content": value, "allowed_mentions": NO_PINGS}
        self.last_reply[message.channel.id] = now
        try:
            await message.reply(mention_author=False, **answer)
        except discord.HTTPException as error:
            print(f"Trigger reply failed: {error}")

    async def add(self, ctx, phrase, action, kind, value):
        phrase = normalize(phrase)
        if not 2 <= len(phrase) <= 100:
            await reply(ctx, "Trigger not saved", "A trigger phrase needs 2 to 100 characters.", "warning")
            return
        rows = self.store.triggers(ctx.guild.id)
        if len(rows) >= MAX_TRIGGERS and not any(row[:2] == (phrase, action) for row in rows):
            await reply(ctx, "Trigger not saved", f"This server already has {MAX_TRIGGERS} triggers.", "warning")
            return
        self.store.save_trigger(ctx.guild.id, phrase, action, kind, value)
        await self.on_triggers_changed(ctx.guild.id)
        shown = discord.utils.escape_markdown(phrase)
        await reply(ctx, "Trigger saved", f"Trigger saved for “{shown}”.", "success")

    @commands.hybrid_group(fallback="list", invoke_without_command=True, **meta("trigger"))
    @app_commands.default_permissions(manage_guild=True)
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def trigger(self, ctx):
        lines = []
        for phrase, action, kind, value in sorted(self.store.triggers(ctx.guild.id)):
            what = {"emoji": f"reacts {value}", "tag": f"sends tag `{value}`",
                    "text": f"replies “{value[:60]}”"}[kind]
            lines.append(f"**{discord.utils.escape_markdown(phrase)}** {what}")
        text = "\n".join(lines)
        if len(text) > 4000:
            text = text[:4000].rsplit("\n", 1)[0] + "\n…"
        await reply(ctx, "Triggers", text or "No triggers yet.", "brand")

    @trigger.command(name="reply", **meta("trigger reply"))
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def trigger_reply(self, ctx, phrase: str, *, message: str):
        message = message.replace("\\n", "\n")
        if len(message) > 2000:
            await reply(ctx, "Trigger not saved", "Replies can hold up to 2000 characters.", "warning")
            return
        await self.add(ctx, phrase, "respond", "text", message)

    @trigger.command(name="tag", **meta("trigger tag"))
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def trigger_tag(self, ctx, phrase: str, name: str):
        name = clean_name(name)
        if self.store.tag(ctx.guild.id, name) is None:
            await reply(ctx, "Trigger not saved", "That tag doesn't exist. Create it first.", "warning")
            return
        await self.add(ctx, phrase, "respond", "tag", name)

    @trigger.command(name="react", **meta("trigger react"))
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def trigger_react(self, ctx, phrase: str, emoji: str):
        usable = bool(CUSTOM_EMOJI.fullmatch(emoji)) or not emoji.isascii()
        if usable and ctx.interaction is None:  # try it, to be sure the bot can use it
            try:
                await ctx.message.add_reaction(emoji)
            except discord.HTTPException:
                usable = False
        if not usable:
            await reply(ctx, "Trigger not saved", "I can't react with that emoji.", "warning")
            return
        await self.add(ctx, phrase, "react", "emoji", emoji)

    @trigger.command(name="delete", **meta("trigger delete"))
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def trigger_delete(self, ctx, *, phrase: str):
        phrase = normalize(phrase.strip().strip('"'))
        if not self.store.delete_trigger(ctx.guild.id, phrase):
            await reply(ctx, "Not found", "There is no trigger for that phrase.", "warning")
            return
        await self.on_triggers_changed(ctx.guild.id)
        await reply(ctx, "Trigger deleted", "Trigger deleted.", "success")


async def setup(bot):
    await bot.add_cog(Triggers(bot))
