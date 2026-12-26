"""Giveaways: members enter with a button and winners are drawn at the deadline."""
import datetime
import random
import re
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.durations import parse_duration
from core.forms import valid_link
from core.giveawaystore import GiveawayStore
from core.ui import reply

from ..catalog import meta
from ..moderation.toggles import staff_only

MIN_SECONDS, MAX_SECONDS = 10, 60 * 86400
MAX_WINNERS = 20
MAX_ACTIVE = 25
PAGE = 30  # participants per page
# Brighter than the bot's usual palette, so giveaways stand out.
PINK, MAGENTA, ORANGE, YELLOW, CYAN = 0xFF4FD8, 0xFF00FF, 0xFF8C1A, 0xFFE629, 0x00E5FF


def stamp(ends, style):
    return discord.utils.format_dt(datetime.datetime.fromtimestamp(ends, datetime.timezone.utc), style)


def mentions(users):
    return ", ".join(f"<@{user}>" for user in users)


def giveaway_embed(giveaway):
    ended = giveaway["ended"]
    lines = []
    if ended:
        lines.append(f"**Winners:** {mentions(giveaway.get('winner_ids', [])) or 'Nobody entered'}")
    else:
        lines.append(f"**Ends:** {stamp(giveaway['ends'], 'R')} ({stamp(giveaway['ends'], 'f')})")
        lines.append(f"**Winners:** {giveaway['winners']}")
    lines.append(f"**Hosted by:** <@{giveaway['host_id']}>")
    if giveaway.get("donor_id"):
        lines.append(f"**Donated by:** <@{giveaway['donor_id']}>")
    if giveaway.get("role_id") and not ended:
        lines.append(f"**Required role:** <@&{giveaway['role_id']}>")
    embed = discord.Embed(title=giveaway["prize"], description="\n".join(lines),
                          color=MAGENTA if ended else PINK)
    if ended:
        embed.set_footer(text="Ended at")
        embed.timestamp = datetime.datetime.fromtimestamp(giveaway["ends"], datetime.timezone.utc)
    if giveaway.get("image"):
        embed.set_image(url=giveaway["image"])
    return embed


def heading(ended):
    return "**GIVEAWAY ENDED**" if ended else "**GIVEAWAY**"


def donor_embed(author, text):
    embed = discord.Embed(description=text, color=YELLOW)
    embed.set_author(name=f"A message from {author.display_name}", icon_url=author.display_avatar.url)
    return embed


def participants_embed(prize, users, page):
    pages = max(1, -(-len(users) // PAGE))
    shown = users[page * PAGE:(page + 1) * PAGE]
    lines = "\n".join(f"{number}. <@{user}>" for number, user in enumerate(shown, page * PAGE + 1))
    embed = discord.Embed(title=f"Participants: {prize}"[:256],
                          description=lines or "Nobody has entered yet.", color=CYAN)
    embed.set_footer(text=f"{len(users)} total  •  Page {page + 1}/{pages}")
    return embed


def draw(entries, count, exclude=()):
    pool = [user for user in entries if user not in exclude]
    return random.sample(pool, min(count, len(pool)))


class GiveawayView(discord.ui.View):
    """The buttons under a giveaway. Fixed IDs keep them working after a restart."""

    def __init__(self, cog, entries=0, ended=False):
        super().__init__(timeout=None)
        self.cog = cog
        self.enter.label = f"{entries:,}"
        self.enter.disabled = ended

    @discord.ui.button(emoji="🎉", style=discord.ButtonStyle.primary, custom_id="giveaway:enter")
    async def enter(self, interaction, button):
        await self.cog.enter(interaction)

    @discord.ui.button(label="Participants", style=discord.ButtonStyle.secondary,
                       custom_id="giveaway:participants")
    async def participants(self, interaction, button):
        await self.cog.show_participants(interaction)


class ParticipantPages(discord.ui.View):
    def __init__(self, prize, users):
        super().__init__(timeout=300)
        self.prize, self.users, self.page = prize, users, 0
        self.update()

    def update(self):
        self.previous.disabled = self.page == 0
        self.next.disabled = (self.page + 1) * PAGE >= len(self.users)

    async def turn(self, interaction, step):
        self.page += step
        self.update()
        await interaction.response.edit_message(
            embed=participants_embed(self.prize, self.users, self.page), view=self)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous(self, interaction, button):
        await self.turn(interaction, -1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next(self, interaction, button):
        await self.turn(interaction, 1)


class GiveawayFlags(commands.FlagConverter):
    prize: str = commands.flag(positional=True, description="What is being given away")
    donor: Optional[discord.Member] = commands.flag(default=None, description="Who donated the prize")
    message: Optional[str] = commands.flag(default=None, description="The donor's message, sent separately")
    channel: Optional[discord.TextChannel] = commands.flag(default=None, description="Where to post it")
    role: Optional[discord.Role] = commands.flag(default=None, description="Role needed to enter")
    image: Optional[str] = commands.flag(default=None, description="Image link for the embed")

    @classmethod
    def parse_flags(cls, argument, **kwargs):
        # discord.py can leave a trailing space on a value, and then a mention isn't recognised.
        found = super().parse_flags(argument, **kwargs)
        return {name: [value.strip() for value in values] for name, values in found.items()}


class Giveaways(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = GiveawayStore()
        self.view = None

    async def cog_load(self):
        self.view = GiveawayView(self)
        self.bot.add_view(self.view)
        self.check_deadlines.start()

    async def cog_unload(self):
        self.check_deadlines.cancel()
        self.view.stop()

    # ---- Entering and ending

    async def enter(self, interaction):
        async def answer(text):
            await interaction.response.send_message(text, ephemeral=True)

        giveaway = self.store.get(interaction.message.id)
        if giveaway is None or giveaway["ended"] or giveaway["ends"] <= time.time():
            return await answer("This giveaway is over.")
        if self.bot.blacklist.blocks(interaction.user, interaction.guild):
            return await answer("You can't use this bot.")
        role_id = giveaway.get("role_id")
        if role_id and not interaction.user.get_role(role_id):
            return await answer(f"You need the <@&{role_id}> role to enter.")
        joined = self.store.toggle_entry(giveaway["message_id"], interaction.user.id)
        count = len(self.store.entries(giveaway["message_id"]))
        await interaction.response.edit_message(view=GiveawayView(self, count))
        await interaction.followup.send("You're entered. Good luck!" if joined else "You left the giveaway.",
                                        ephemeral=True)

    async def show_participants(self, interaction):
        giveaway = self.store.get(interaction.message.id)
        if giveaway is None:
            return await interaction.response.send_message("This giveaway no longer exists.", ephemeral=True)
        users = self.store.entries(giveaway["message_id"])
        extra = {"view": ParticipantPages(giveaway["prize"], users)} if len(users) > PAGE else {}
        await interaction.response.send_message(
            embed=participants_embed(giveaway["prize"], users, 0), ephemeral=True, **extra)

    def eligible(self, guild, giveaway):
        """Entrants who are still here and still have the required role."""
        role_id = giveaway.get("role_id")
        members = (guild.get_member(user) for user in self.store.entries(giveaway["message_id"]))
        return [m.id for m in members if m and (not role_id or m.get_role(role_id))]

    async def finish(self, giveaway):
        guild = self.bot.get_guild(giveaway["guild_id"])
        if guild is None or not self.store.finish(giveaway["message_id"], time.time()):
            return
        winners = draw(self.eligible(guild, giveaway), giveaway["winners"])
        self.store.set_winners(giveaway["message_id"], winners)
        giveaway = self.store.get(giveaway["message_id"])
        channel = guild.get_channel_or_thread(giveaway["channel_id"])
        if channel is None:
            return
        try:
            message = await channel.fetch_message(giveaway["message_id"])
            count = len(self.store.entries(message.id))
            await message.edit(content=heading(True), embed=giveaway_embed(giveaway),
                               view=GiveawayView(self, count, ended=True))
            await self.announce_winners(message, giveaway, winners)
        except discord.HTTPException as error:
            print(f"Could not finish the giveaway {giveaway['message_id']}: {error}")

    async def announce_winners(self, message, giveaway, winners):
        prize = discord.utils.escape_markdown(giveaway["prize"])
        if winners:
            text = f"{mentions(winners)} won the giveaway of **{prize}**!"
        else:
            text = f"Nobody entered the giveaway of **{prize}**, so there is no winner."
        text += f"\n\nReroll command: `/giveaway reroll giveaway:{message.id}`"
        link = discord.ui.View()
        link.add_item(discord.ui.Button(label="Giveaway Message", url=message.jump_url))
        # Mentions inside an embed don't notify anyone, so the winners are also named above it.
        content = f"Congratulations {mentions(winners)}!" if winners else None
        users = [discord.Object(user) for user in winners]
        embed = discord.Embed(description=text, color=ORANGE)
        if winners:
            embed.set_footer(text="Claim your reward as soon as possible.")
        await message.channel.send(
            content, embed=embed, view=link,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=users))

    @tasks.loop(seconds=5)
    async def check_deadlines(self):
        for giveaway in self.store.due(time.time()):
            try:  # one broken giveaway must not stop the loop
                await self.finish(giveaway)
            except Exception as error:
                print(f"Giveaway {giveaway['message_id']} failed: {type(error).__name__}: {error}")

    @check_deadlines.before_loop
    async def before_check_deadlines(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        self.store.delete(payload.message_id)

    # ---- Commands

    async def find(self, ctx, text, ended):
        """The giveaway named by a message ID or link, or None after explaining why."""
        match = re.search(r"(\d{15,20})/?$", text.strip())
        giveaway = self.store.get(int(match[1])) if match else None
        if giveaway is None or giveaway["guild_id"] != ctx.guild.id:
            await reply(ctx, "Not found", "I can't find that giveaway. Use its message ID or link.", "warning")
        elif giveaway["ended"] != ended:
            state = "still running" if ended else "already over"
            await reply(ctx, "Not possible", f"That giveaway is {state}.", "warning")
        else:
            return giveaway
        return None

    @commands.hybrid_group(fallback="list", invoke_without_command=True, **meta("giveaway"))
    @commands.guild_only()
    async def giveaway(self, ctx):
        lines = [f"**{discord.utils.escape_markdown(g['prize'][:80])}** in <#{g['channel_id']}>, ends "
                 f"{stamp(g['ends'], 'R')} "
                 f"([jump](https://discord.com/channels/{g['guild_id']}/{g['channel_id']}/{g['message_id']}))"
                 for g in self.store.active(ctx.guild.id)[:15]]
        await reply(ctx, "Active giveaways", "\n".join(lines) or "No giveaways are running.", "brand")

    @giveaway.command(name="start", **meta("giveaway start"))
    @commands.guild_only()
    @staff_only()
    @app_commands.describe(duration="How long it runs, such as 30m, 12h or 3d", winners="How many winners")
    async def giveaway_start(self, ctx, duration: str, winners: int, *, options: GiveawayFlags):
        seconds = parse_duration(duration)
        channel = options.channel or ctx.channel
        allowed = channel.permissions_for(ctx.guild.me)
        author = channel.permissions_for(ctx.author)
        problem = None
        if seconds is None or not MIN_SECONDS <= seconds <= MAX_SECONDS:
            problem = "Use a duration from `10s` to `60d`, such as `30m` or `1d12h`."
        elif not 1 <= winners <= MAX_WINNERS:
            problem = f"Choose 1 to {MAX_WINNERS} winners."
        elif len(options.prize) > 256:
            problem = "The prize can hold up to 256 characters."
        elif options.message and len(options.message) > 2000:
            problem = "The donor message can hold up to 2000 characters."
        elif options.image and not valid_link(options.image):
            problem = "The image must be a link starting with `https://`."
        elif not (author.view_channel and author.send_messages):
            problem = "You can't send messages in that channel."
        elif not (allowed.view_channel and allowed.send_messages and allowed.embed_links):
            problem = "I need to view, send messages and embed links in that channel."
        elif len(self.store.active(ctx.guild.id)) >= MAX_ACTIVE:
            problem = f"You can run up to {MAX_ACTIVE} giveaways at once."
        if problem:
            await reply(ctx, "Giveaway not started", problem, "warning")
            return

        await ctx.defer(ephemeral=True)
        data = {"host_id": ctx.author.id, "donor_id": options.donor.id if options.donor else None,
                "prize": options.prize, "winners": winners,
                "role_id": options.role.id if options.role else None, "image": options.image}
        ends = time.time() + seconds
        message = await channel.send(heading(False), view=GiveawayView(self),
                                     embed=giveaway_embed({**data, "ends": ends, "ended": False}))
        if options.message:
            extra = await channel.send(embed=donor_embed(
                options.donor or ctx.author, options.message.replace("\\n", "\n")))
            data["donor_message_id"] = extra.id
        self.store.create(message.id, ctx.guild.id, channel.id, ends, data)

        if ctx.interaction:
            await reply(ctx, "Giveaway started", f"Giveaway started in {channel.mention}.", "success")
        elif channel == ctx.channel:
            try:  # keep the channel clean
                await ctx.message.delete()
            except discord.HTTPException:
                pass
        else:
            await reply(ctx, "Giveaway started", f"Giveaway started in {channel.mention}.", "success")

    @giveaway.command(name="end", **meta("giveaway end"))
    @commands.guild_only()
    @staff_only()
    async def giveaway_end(self, ctx, giveaway: str):
        found = await self.find(ctx, giveaway, ended=False)
        if found:
            await ctx.defer(ephemeral=True)
            await self.finish(found)
            await reply(ctx, "Giveaway ended", "The giveaway has ended.", "success")

    @giveaway.command(name="reroll", **meta("giveaway reroll"))
    @commands.guild_only()
    @staff_only()
    async def giveaway_reroll(self, ctx, giveaway: str, winners: int = 1):
        found = await self.find(ctx, giveaway, ended=True)
        if not found:
            return
        previous = found.get("winner_ids", [])
        new = draw(self.eligible(ctx.guild, found), max(1, min(winners, MAX_WINNERS)), exclude=previous)
        channel = ctx.guild.get_channel_or_thread(found["channel_id"])
        if not new or channel is None:
            await reply(ctx, "No reroll", "There is nobody else to draw.", "warning")
            return
        await ctx.defer(ephemeral=True)
        message = await channel.fetch_message(found["message_id"])
        await self.announce_winners(message, found, new)
        self.store.set_winners(found["message_id"], previous + new)
        await reply(ctx, "Rerolled", "New winner drawn.", "success")

    @giveaway.command(name="cancel", **meta("giveaway cancel"))
    @commands.guild_only()
    @staff_only()
    async def giveaway_cancel(self, ctx, giveaway: str):
        found = await self.find(ctx, giveaway, ended=False)
        if not found:
            return
        await ctx.defer(ephemeral=True)
        self.store.delete(found["message_id"])
        channel = ctx.guild.get_channel_or_thread(found["channel_id"])
        for message_id in (found["message_id"], found.get("donor_message_id")):
            if channel and message_id:
                try:
                    await channel.get_partial_message(message_id).delete()
                except discord.HTTPException as error:
                    print(f"Could not delete the giveaway message {message_id}: {error}")
        await reply(ctx, "Giveaway cancelled", "The giveaway was cancelled.", "success")

    async def choices(self, interaction, current, rows):
        return [app_commands.Choice(name=g["prize"][:100], value=str(g["message_id"]))
                for g in rows if current.lower() in g["prize"].lower()][:25]

    @giveaway_end.autocomplete("giveaway")
    @giveaway_cancel.autocomplete("giveaway")
    async def active_autocomplete(self, interaction, current: str):
        return await self.choices(interaction, current, self.store.active(interaction.guild_id))

    @giveaway_reroll.autocomplete("giveaway")
    async def ended_autocomplete(self, interaction, current: str):
        return await self.choices(interaction, current, self.store.ended(interaction.guild_id)[::-1])


async def setup(bot):
    await bot.add_cog(Giveaways(bot))
