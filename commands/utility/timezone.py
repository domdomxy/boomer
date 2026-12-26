"""Members can share their city and time zone with the server."""
import asyncio
import datetime
import sqlite3
from contextlib import closing
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from core.config import TIMEZONE_DATABASE
from core.ui import reply

from ..catalog import meta
from .timezone_cards import create_list_card, create_member_card

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
SCHEMA = """CREATE TABLE IF NOT EXISTS timezones
    (guild_id INTEGER, user_id INTEGER, location TEXT, zone TEXT, PRIMARY KEY (guild_id, user_id))"""


def run(query, *parameters):
    """Run one query and return (rows, number of changed rows)."""
    with closing(sqlite3.connect(TIMEZONE_DATABASE)) as db:
        with db:
            cursor = db.execute(query, parameters)
            return cursor.fetchall(), cursor.rowcount


async def find_location(query):
    """(location, IANA zone) for a city or a zone name, or None if nothing matches."""
    zones = {zone.lower(): zone for zone in available_timezones()}
    zone = zones.get(query.lower().replace(" ", "_"))
    if zone:
        return zone.split("/")[-1].replace("_", " "), zone

    params = {"name": query, "count": 1, "language": "en", "format": "json"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
        async with http.get(GEOCODING_URL, params=params) as response:
            response.raise_for_status()
            data = await response.json()

    results = data.get("results")
    if not results or not results[0].get("timezone"):
        return None
    place = results[0]
    location = ", ".join(part for part in (place["name"], place.get("country")) if part)
    return location, place["timezone"]


def now_in(zone):
    return datetime.datetime.now(ZoneInfo(zone))


PAGE_SIZE = 10


class TimezoneList(discord.ui.View):
    """Previous / Next buttons for the list card."""

    def __init__(self, entries, owner_id):
        super().__init__(timeout=120)
        self.entries = entries  # (member, location, zone)
        self.owner_id = owner_id
        self.page = 0
        self.page_count = -(-len(entries) // PAGE_SIZE)
        self.message = None
        self.update_buttons()

    def update_buttons(self):
        self.previous_button.disabled = self.page <= 0
        self.next_button.disabled = self.page >= self.page_count - 1

    async def make_page_file(self):
        start = self.page * PAGE_SIZE
        entries = [(member, location, now_in(zone))
                   for member, location, zone in self.entries[start:start + PAGE_SIZE]]
        return await create_list_card(entries, self.page, self.page_count)

    async def turn(self, interaction, step):
        self.page = min(max(self.page + step, 0), self.page_count - 1)
        self.update_buttons()
        await interaction.response.defer()
        await interaction.edit_original_response(attachments=[await self.make_page_file()], view=self)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this list can use these controls.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous_button(self, interaction, button):
        await self.turn(interaction, -1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction, button):
        await self.turn(interaction, 1)

    async def on_timeout(self):
        for button in self.children:
            button.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Timezone(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        run(SCHEMA)

    async def show(self, ctx, member):
        member = member or ctx.author
        rows, _ = run("SELECT location, zone FROM timezones WHERE guild_id = ? AND user_id = ?",
                      ctx.guild.id, member.id)
        if not rows:
            prefix = self.bot.prefixes.get(ctx.guild)
            await reply(ctx, "No time zone set",
                        f"{member.mention} hasn't set one. Use `{prefix}tz set <city>` to set yours.", "warning")
            return
        location, zone = rows[0]
        await ctx.defer(ephemeral=True)
        await ctx.send(file=await create_member_card(member, location, zone, now_in(zone)))

    @commands.hybrid_group(name="tz", fallback="show",
                           invoke_without_command=True, **meta("tz"))
    @commands.guild_only()
    @app_commands.describe(member="Member to look up (defaults to you)")
    async def tz(self, ctx, member: discord.Member = None):
        await self.show(ctx, member)

    @tz.command(name="set", **meta("tz set"))
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @app_commands.describe(location="City (e.g. Tunis or Paris, France) or zone (e.g. Africa/Tunis)")
    async def tz_set(self, ctx, *, location: str):
        await ctx.defer(ephemeral=True)
        try:
            found = await find_location(location.strip()[:100])
            if found:
                ZoneInfo(found[1])  # make sure this computer knows the zone
        except (aiohttp.ClientError, asyncio.TimeoutError, ZoneInfoNotFoundError) as error:
            print(f"Time zone lookup failed: {error!r}")
            await reply(ctx, "Lookup failed", "I couldn't look that up right now. Try again in a moment.", "error")
            return
        if not found:
            await reply(ctx, "Location not found",
                        "Try a city name, `City, Country` or a zone such as `Africa/Tunis`.", "warning")
            return

        name, zone = found
        run("INSERT OR REPLACE INTO timezones VALUES (?, ?, ?, ?)", ctx.guild.id, ctx.author.id, name, zone)
        card = await create_member_card(ctx.author, name, zone, now_in(zone))
        await ctx.send("Saved. Members of this server can now see this.", file=card)

    @tz.command(name="remove", **meta("tz remove"))
    @commands.guild_only()
    async def tz_remove(self, ctx):
        _, removed = run("DELETE FROM timezones WHERE guild_id = ? AND user_id = ?",
                         ctx.guild.id, ctx.author.id)
        if removed:
            await reply(ctx, "Time zone removed", "Your location and time zone are deleted.", "success")
        else:
            await reply(ctx, "Nothing to remove", "You haven't set a time zone.", "warning")

    @tz.command(name="list", **meta("tz list"))
    @commands.guild_only()
    async def tz_list(self, ctx):
        rows, _ = run("SELECT user_id, location, zone FROM timezones WHERE guild_id = ?", ctx.guild.id)
        # Members who left stay saved but hidden.
        entries = [(ctx.guild.get_member(user_id), location, zone) for user_id, location, zone in rows]
        entries = sorted((e for e in entries if e[0]), key=lambda e: now_in(e[2]).utcoffset())
        if not entries:
            await reply(ctx, "Member time zones", "Nobody has set a time zone yet.", "warning")
            return

        await ctx.defer(ephemeral=True)
        view = TimezoneList(entries, ctx.author.id)
        view.message = await ctx.send(file=await view.make_page_file(), view=view)


async def setup(bot):
    await bot.add_cog(Timezone(bot))
