"""The leaderboard with a ranking menu and Previous / Next buttons."""
import math

import discord

from .cards import create_leaderboard_card

PAGE_SIZE = 10
CHOICES = (  # (period, label), in menu order
    ("overall", "Overall Ranking"),
    ("monthly", "Monthly Ranking"),
    ("weekly", "Weekly Ranking"),
)


class LeaderboardView(discord.ui.View):
    def __init__(self, store, guild, owner_id, period="overall"):
        super().__init__(timeout=120)
        self.store = store
        self.guild = guild
        self.owner_id = owner_id
        self.period = period
        self.page = 0
        self.message = None
        self.update_buttons()

    def update_buttons(self):
        count = self.store.ranked_count(self.guild.id, self.period)
        last_page = max(0, math.ceil(count / PAGE_SIZE) - 1)
        for option in self.period_menu.options:
            option.default = option.value == self.period
        self.previous_button.disabled = self.page <= 0
        self.next_button.disabled = self.page >= last_page

    async def make_page_file(self):
        rows = self.store.leaderboard(self.guild.id, self.page, PAGE_SIZE, self.period)
        total = self.store.ranked_count(self.guild.id, self.period)
        image = await create_leaderboard_card(
            self.guild, rows, self.page, total, PAGE_SIZE, self.period)
        return discord.File(image, filename="leaderboard.png")

    async def show_page(self, interaction, page):
        self.page = max(0, page)
        self.update_buttons()
        # Drawing can take longer than Discord's 3 seconds, so acknowledge first.
        await interaction.response.defer()
        await interaction.edit_original_response(
            attachments=[await self.make_page_file()], view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this leaderboard can use these controls.", ephemeral=True)
            return False
        return True

    @discord.ui.select(
        row=0, options=[discord.SelectOption(label=label, value=period)
                        for period, label in CHOICES])
    async def period_menu(self, interaction, menu):
        self.period = menu.values[0]
        await self.show_page(interaction, 0)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, row=1)
    async def previous_button(self, interaction, button):
        await self.show_page(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary, row=1)
    async def next_button(self, interaction, button):
        await self.show_page(interaction, self.page + 1)

    async def on_timeout(self):
        for button in self.children:
            button.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
