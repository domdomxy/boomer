"""Polls, using Discord's own poll messages so votes and results need no storage."""
import datetime
import re
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import reply

from ..catalog import meta
from ..moderation.roles import Duration

DEFAULT_SECONDS = 24 * 3600
MIN_SECONDS, MAX_SECONDS = 3600, 32 * 86400  # Discord's limits
MAX_QUESTION, MAX_ANSWER, MAX_ANSWERS = 300, 55, 10


def parse_poll(text):
    """(question, answers) from "Question | A | B". With no answers it is a yes/no poll."""
    question, *answers = [part.strip() for part in text.split("|")]
    answers = [answer for answer in answers if answer] or ["Yes", "No"]
    return question, answers


def poll_problem(question, answers, seconds):
    if not question:
        return "Write the question first."
    if len(question) > MAX_QUESTION:
        return f"The question can hold up to {MAX_QUESTION} characters."
    if not 2 <= len(answers) <= MAX_ANSWERS:
        return f"Give between 2 and {MAX_ANSWERS} answers, separated with `|`."
    if any(len(answer) > MAX_ANSWER for answer in answers):
        return f"Each answer can hold up to {MAX_ANSWER} characters."
    if not MIN_SECONDS <= seconds <= MAX_SECONDS:
        return "A poll can run from `1h` to `32d`."
    return None


class Polls(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="poll", **meta("poll"))
    @commands.guild_only()
    @commands.has_permissions(send_polls=True)
    @commands.bot_has_permissions(send_polls=True)
    @commands.cooldown(1, 10, commands.BucketType.member)
    @app_commands.describe(duration="How long, from 1h to 32d (default 1d)",
                           choice="Let people pick one answer (default) or several",
                           text="Question | Answer 1 | Answer 2 (no answers means Yes or No)")
    async def poll(self, ctx, duration: Optional[Duration] = None,
                   choice: Optional[Literal["single", "multi"]] = None, *, text: str = ""):
        seconds = duration or DEFAULT_SECONDS
        question, answers = parse_poll(text)
        first = question.split(maxsplit=1)[0] if question else ""
        if duration is None and re.fullmatch(r"\d+[smhd]", first):  # a time outside the limits
            problem = "A poll can run from `1h` to `32d`."
        else:
            problem = poll_problem(question, answers, seconds)
        if problem:
            prefix = self.bot.prefixes.get(ctx.guild)
            await reply(ctx, "Poll not created",
                        f"{problem}\nExample: `{prefix}poll 2d Movie night? | Friday | Saturday`", "warning")
            return

        hours = round(seconds / 3600)
        poll = discord.Poll(question=question, duration=datetime.timedelta(hours=hours),
                            multiple=choice == "multi")
        for answer in answers:
            poll.add_answer(text=answer)
        await ctx.send(poll=poll)

    @commands.hybrid_command(name="endpoll", **meta("endpoll"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @app_commands.describe(message="Link or ID of the poll (or reply to it with the prefix command)")
    async def endpoll(self, ctx, message: Optional[discord.Message] = None):
        replied = ctx.message.reference if ctx.interaction is None else None
        if message is None and replied:
            try:
                message = await ctx.channel.fetch_message(replied.message_id)
            except discord.NotFound:
                pass
        # Only the bot's own polls can be ended, and only from their own server.
        if (message is None or message.poll is None or message.author.id != self.bot.user.id
                or message.guild != ctx.guild
                or not message.channel.permissions_for(ctx.author).manage_messages):
            await reply(ctx, "Poll not found", "Reply to one of my polls, or give its message link.", "warning")
            return
        if message.poll.is_finalised():
            await reply(ctx, "Poll ended", "That poll has already ended.", "warning")
            return
        await message.end_poll()
        await reply(ctx, "Poll ended", "The poll is closed and the results are showing.", "success")


async def setup(bot):
    await bot.add_cog(Polls(bot))
