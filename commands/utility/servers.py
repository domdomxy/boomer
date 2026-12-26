"""Bot owner only: browse the bot's servers, then leave or blacklist any of them."""
import asyncio
import math

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import bot_name, build_embed, reply

from ..catalog import meta
from ..general.welcome import welcome_channel
from ..moderation.logs import post_bot_ban
from .blacklist_notice import notify_server

PAGE_SIZE = 10


async def send_farewell(bot, guild):
    """Say goodbye before leaving. Never stops the bot from leaving."""
    channel = welcome_channel(guild)
    if channel is None:
        return
    embed = build_embed(
        bot, guild, "Goodbye",
        f"{bot_name(bot, guild)} is leaving this server at the bot owner's request.\n"
        "Thanks for having me.", "brand")
    embed.set_thumbnail(url=guild.me.display_avatar.url)
    try:
        await channel.send(embed=embed)
    except discord.HTTPException as error:
        print(f"Could not send the farewell message in {guild.id}: {error}")


SORTS = {  # key: (label, sort key, newest or largest first)
    "members": ("Most members", lambda guild: guild.member_count or 0, True),
    "newest": ("Recently joined", lambda guild: guild.me.joined_at.timestamp() if guild.me.joined_at else 0, True),
    "oldest": ("Joined longest ago", lambda guild: guild.me.joined_at.timestamp() if guild.me.joined_at else 0, False),
    "name": ("Name", lambda guild: guild.name.casefold(), False),
}


def joined_within(guild, days):
    joined = guild.me.joined_at
    return joined is not None and (discord.utils.utcnow() - joined).days < days


FILTERS = {  # key: (label, keeps a server)
    "all": ("All servers", lambda guild: True),
    "small": ("Small (under 50 members)", lambda guild: (guild.member_count or 0) < 50),
    "medium": ("Medium (50 to 499 members)", lambda guild: 50 <= (guild.member_count or 0) < 500),
    "large": ("Large (500+ members)", lambda guild: (guild.member_count or 0) >= 500),
    "week": ("Joined in the last 7 days", lambda guild: joined_within(guild, 7)),
    "month": ("Joined in the last 30 days", lambda guild: joined_within(guild, 30)),
}


def when(moment, style="d"):
    return discord.utils.format_dt(moment, style) if moment else "unknown"


class SearchForm(discord.ui.Modal, title="Search servers"):
    query = discord.ui.TextInput(label="Part of the name, or the server ID", max_length=100)

    def __init__(self, view):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction):
        self.view.search, self.view.page = self.query.value.strip(), 0
        await self.view.update(interaction)


class ServersView(discord.ui.View):
    """Three screens: the list, one server's details, and a confirmation."""

    def __init__(self, bot, owner_id, search=""):
        super().__init__(timeout=180)
        self.bot = bot
        self.owner_id = owner_id
        self.search = search
        self.sort = "members"
        self.filter = "all"
        self.page = 0
        self.selected = None  # server shown on the details screen
        self.action = None  # "leave" or "blacklist" while waiting for confirmation
        self.message = None
        self.refresh()

    def matching_guilds(self):
        _, key, reverse = SORTS[self.sort]
        text = self.search.casefold()
        keep = FILTERS[self.filter][1]
        found = [guild for guild in self.bot.guilds if keep(guild)
                 and (not text or text in guild.name.casefold() or text == str(guild.id))]
        return sorted(found, key=key, reverse=reverse)

    def page_count(self, guilds):
        return max(1, math.ceil(len(guilds) / PAGE_SIZE))

    # ---- Controls

    def add_button(self, label, style, callback, disabled=False, row=None):
        button = discord.ui.Button(label=label, style=style, disabled=disabled, row=row)
        button.callback = callback
        self.add_item(button)

    def add_menu(self, placeholder, options, callback, row):
        menu = discord.ui.Select(placeholder=placeholder, options=options, row=row)
        menu.callback = callback
        self.add_item(menu)

    def refresh(self):
        """Rebuild the controls to match the current screen."""
        self.clear_items()
        danger, plain = discord.ButtonStyle.danger, discord.ButtonStyle.secondary
        if self.action:
            label = "Confirm leave" if self.action == "leave" else "Confirm leave and blacklist"
            self.add_button(label, danger, self.confirm)
            self.add_button("Cancel", plain, self.cancel)
            return
        if self.selected:
            self.add_button("Back", plain, self.back)
            self.add_button("Leave", danger, self.ask_leave)
            self.add_button("Leave and blacklist", danger, self.ask_blacklist)
            return

        guilds = self.matching_guilds()
        last_page = self.page_count(guilds) - 1
        self.page = max(0, min(self.page, last_page))
        shown = guilds[self.page * PAGE_SIZE:(self.page + 1) * PAGE_SIZE]
        if shown:
            self.add_menu("View a server", [
                discord.SelectOption(label=guild.name[:100], value=str(guild.id),
                                     description=f"{guild.member_count} members")
                for guild in shown], self.choose_server, 0)
        self.add_menu("Sort by", [
            discord.SelectOption(label=label, value=key, default=key == self.sort)
            for key, (label, _, _) in SORTS.items()], self.choose_sort, 1)
        self.add_menu("Filter", [
            discord.SelectOption(label=label, value=key, default=key == self.filter)
            for key, (label, _) in FILTERS.items()], self.choose_filter, 2)
        self.add_button("Previous", plain, self.previous_page, self.page == 0, row=3)
        self.add_button("Next", plain, self.next_page, self.page == last_page, row=3)
        self.add_button("Search", discord.ButtonStyle.primary, self.open_search, row=3)
        if self.search:
            self.add_button("Clear search", plain, self.clear_search, row=3)

    # ---- Screens

    def make_embed(self, notice=None):
        if self.action:
            guild = self.selected
            extra = (" It will also be blacklisted, so it can't add the bot again."
                     if self.action == "blacklist" else " A new invite brings the bot back.")
            return build_embed(
                self.bot, None, "Leave this server?",
                f"**{discord.utils.escape_markdown(guild.name)}** ({guild.member_count} members)\n"
                f"{bot_name(self.bot)} will leave.{extra}", "warning")
        if self.selected:
            return self.details_embed(self.selected)
        return self.list_embed(notice)

    def list_embed(self, notice):
        guilds = self.matching_guilds()
        start = self.page * PAGE_SIZE
        total = sum(guild.member_count or 0 for guild in guilds)
        header = f"{len(guilds)} server(s), {total:,} members"
        if self.filter != "all":
            header += f" • {FILTERS[self.filter][0]}"
        if self.search:
            header += f" matching `{self.search.replace('`', '')}`"
        lines = [
            f"**{number}. {discord.utils.escape_markdown(guild.name)}**\n"
            f"{guild.member_count:,} members, joined {when(guild.me.joined_at)}"
            for number, guild in enumerate(guilds[start:start + PAGE_SIZE], start=start + 1)
        ]
        parts = [notice, header, "\n".join(lines) or "No servers found."]
        embed = build_embed(self.bot, None, "Servers", "\n\n".join(filter(None, parts)), "brand")
        embed.set_footer(text=f"Page {self.page + 1} of {self.page_count(guilds)}")
        return embed

    def details_embed(self, guild):
        embed = build_embed(self.bot, None, guild.name[:256], guild.description or "", "brand")
        owner = guild.owner or self.bot.get_user(guild.owner_id)
        bots = sum(member.bot for member in guild.members)
        fields = (
            ("Owner", f"{discord.utils.escape_markdown(str(owner)) if owner else 'Unknown'}\n`{guild.owner_id}`"),
            ("Members", f"{guild.member_count:,} ({bots} bots)"),
            ("Channels", f"{len(guild.text_channels)} text, {len(guild.voice_channels)} voice"),
            ("Roles", str(len(guild.roles) - 1)),
            ("Boosts", f"{guild.premium_subscription_count} (level {guild.premium_tier})"),
            ("Created", when(guild.created_at)),
            ("Bot joined", when(guild.me.joined_at, "R")),
            ("Server ID", f"`{guild.id}`"),
        )
        for name, value in fields:
            embed.add_field(name=name, value=value)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        return embed

    # ---- Actions

    async def update(self, interaction, notice=None):
        self.refresh()
        await interaction.response.edit_message(embed=self.make_embed(notice), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the bot owner can use this.", ephemeral=True)
            return False
        return True

    async def choose_server(self, interaction):
        self.selected = self.bot.get_guild(int(interaction.data["values"][0]))
        await self.update(interaction)

    async def choose_sort(self, interaction):
        self.sort, self.page = interaction.data["values"][0], 0
        await self.update(interaction)

    async def choose_filter(self, interaction):
        self.filter, self.page = interaction.data["values"][0], 0
        await self.update(interaction)

    async def open_search(self, interaction):
        await interaction.response.send_modal(SearchForm(self))

    async def clear_search(self, interaction):
        self.search, self.page = "", 0
        await self.update(interaction)

    async def back(self, interaction):
        self.selected = None
        await self.update(interaction)

    async def ask_leave(self, interaction):
        self.action = "leave"
        await self.update(interaction)

    async def ask_blacklist(self, interaction):
        self.action = "blacklist"
        await self.update(interaction)

    async def cancel(self, interaction):
        self.action = None
        await self.update(interaction)

    async def confirm(self, interaction):
        guild, action = self.selected, self.action
        self.selected = self.action = None
        # Sending the goodbye and leaving can take longer than a button click allows.
        await interaction.response.defer()
        name = discord.utils.escape_markdown(guild.name)
        if action == "blacklist":
            self.bot.blacklist.add(guild.id, "server", "", guild.name)
            await notify_server(self.bot, guild)
            await post_bot_ban(self.bot, "blacklist", "Server banned from the bot",
                               fields=[("Server", f"{name}\n`{guild.id}`")])
        else:
            await send_farewell(self.bot, guild)
        try:
            await guild.leave()
        except discord.HTTPException as error:
            print(f"Could not leave server {guild.id}: {error}")
            notice = f"I couldn't leave **{name}**."
        else:
            # The cached list can lag behind, so wait for Discord to confirm the removal.
            if self.bot.get_guild(guild.id):
                try:
                    await self.bot.wait_for("guild_remove", check=lambda left: left.id == guild.id, timeout=5)
                except asyncio.TimeoutError:
                    pass
            notice = f"Left **{name}**" + (" and blacklisted it." if action == "blacklist" else ".")
        self.refresh()
        await interaction.edit_original_response(embed=self.make_embed(notice), view=self)

    async def previous_page(self, interaction):
        self.page -= 1
        await self.update(interaction)

    async def next_page(self, interaction):
        self.page += 1
        await self.update(interaction)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Servers(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(hidden=True, **meta("servers"))
    @commands.is_owner()
    @app_commands.describe(search="Part of a server name, or its ID")
    async def servers(self, ctx, *, search: str = ""):
        view = ServersView(self.bot, ctx.author.id, search.strip()[:100])

        # Slash replies are private. A prefix command in a server goes to DMs instead,
        # so other members never see the list.
        if ctx.interaction is None and ctx.guild is not None:
            view.message = await ctx.author.send(embed=view.make_embed(), view=view)
            await reply(ctx, "Check your DMs", "I sent you the server list privately.", "success")
        else:
            view.message = await ctx.send(embed=view.make_embed(), view=view)


async def setup(bot):
    await bot.add_cog(Servers(bot))
