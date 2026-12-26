"""Bot owner only: list every server the bot is in and leave any of them."""
import asyncio
import math

import discord
from discord.ext import commands

from core.ui import bot_name, build_embed, reply

from ..catalog import meta

PAGE_SIZE = 10


class ServersView(discord.ui.View):
    """Paginated server list. Leaving a server takes a selection and a confirmation."""

    def __init__(self, bot, owner_id):
        super().__init__(timeout=180)
        self.bot = bot
        self.owner_id = owner_id
        self.page = 0
        self.selected = None  # server waiting for confirmation
        self.message = None
        self.refresh()

    def sorted_guilds(self):
        return sorted(self.bot.guilds, key=lambda guild: guild.member_count or 0, reverse=True)

    def refresh(self):
        """Rebuild the controls to match the current state."""
        self.clear_items()
        if self.selected:
            self.add_button("Confirm leave", discord.ButtonStyle.danger, self.confirm_leave)
            self.add_button("Cancel", discord.ButtonStyle.secondary, self.cancel)
            return

        guilds = self.sorted_guilds()
        last_page = max(0, math.ceil(len(guilds) / PAGE_SIZE) - 1)
        self.page = min(self.page, last_page)

        page_guilds = guilds[self.page * PAGE_SIZE:(self.page + 1) * PAGE_SIZE]
        if page_guilds:
            menu = discord.ui.Select(
                placeholder="Choose a server to leave",
                options=[
                    discord.SelectOption(label=guild.name[:100], value=str(guild.id),
                                         description=f"{guild.member_count} members")
                    for guild in page_guilds
                ],
            )
            menu.callback = self.choose_server
            self.add_item(menu)

        self.add_button("Previous", discord.ButtonStyle.secondary, self.previous_page, self.page == 0)
        self.add_button("Next", discord.ButtonStyle.primary, self.next_page, self.page == last_page)

    def add_button(self, label, style, callback, disabled=False):
        button = discord.ui.Button(label=label, style=style, disabled=disabled)
        button.callback = callback
        self.add_item(button)

    def make_embed(self, notice=None):
        if self.selected:
            return build_embed(
                self.bot, None, "Leave this server?",
                f"**{self.selected.name}** ({self.selected.member_count} members)\n"
                f"{bot_name(self.bot)} will need a new invite to come back.",
                "warning",
            )

        guilds = self.sorted_guilds()
        start = self.page * PAGE_SIZE
        lines = [
            f"**{number}.** {discord.utils.escape_markdown(guild.name)} - "
            f"{guild.member_count} members (`{guild.id}`)"
            for number, guild in enumerate(guilds[start:start + PAGE_SIZE], start=start + 1)
        ]
        total_members = sum(guild.member_count or 0 for guild in guilds)
        header = f"**Servers:** {len(guilds)}\n**Total members:** {total_members}"
        if notice:
            header = f"{notice}\n\n{header}"

        embed = build_embed(self.bot, None, f"{bot_name(self.bot)}'s Servers", header + "\n\n" + "\n".join(lines), "brand")
        page_count = max(1, math.ceil(len(guilds) / PAGE_SIZE))
        embed.set_footer(text=f"Page {self.page + 1} of {page_count}")
        return embed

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

    async def confirm_leave(self, interaction):
        guild, self.selected = self.selected, None
        try:
            await guild.leave()
        except discord.HTTPException as error:
            print(f"Could not leave server {guild.id}: {error}")
            await self.update(interaction, f"I couldn't leave **{guild.name}**.")
            return

        # The cached list can lag behind, so wait for Discord to confirm the removal.
        await interaction.response.defer()
        if self.bot.get_guild(guild.id):
            try:
                await self.bot.wait_for("guild_remove", check=lambda left: left.id == guild.id, timeout=5)
            except asyncio.TimeoutError:
                pass
        self.refresh()
        await interaction.edit_original_response(
            embed=self.make_embed(f"Left **{guild.name}**."), view=self)

    async def cancel(self, interaction):
        self.selected = None
        await self.update(interaction)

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
    async def servers(self, ctx):
        view = ServersView(self.bot, ctx.author.id)

        # Slash replies are private. A prefix command in a server goes to DMs instead,
        # so other members never see the list.
        if ctx.interaction is None and ctx.guild is not None:
            view.message = await ctx.author.send(embed=view.make_embed(), view=view)
            await reply(ctx, "Check your DMs", "I sent you the server list privately.", "success")
        else:
            view.message = await ctx.send(embed=view.make_embed(), view=view)


async def setup(bot):
    await bot.add_cog(Servers(bot))
