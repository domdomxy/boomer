"""The paginated leaderboard with Previous and Next buttons."""
import math

import discord

from .cards import create_leaderboard_card

PAGE_SIZE = 10


class LeaderboardView(discord.ui.View):
    def __init__(self, store, guild, owner_id):
        super().__init__(timeout=120)
        self.store = store
        self.guild = guild
        self.owner_id = owner_id
        self.page = 0
        self.message = None
        self.update_buttons()

    def update_buttons(self):
        last_page = max(0, math.ceil(self.store.ranked_count(self.guild.id) / PAGE_SIZE) - 1)
        self.previous_button.disabled = self.page <= 0
        self.next_button.disabled = self.page >= last_page

    async def make_page_file(self):
        rows = self.store.leaderboard(self.guild.id, self.page, PAGE_SIZE)
        total = self.store.ranked_count(self.guild.id)
        image = await create_leaderboard_card(self.guild, rows, self.page, total, PAGE_SIZE)
        return discord.File(image, filename="leaderboard.png")

    async def show_page(self, interaction, page):
        self.page = max(0, page)
        self.update_buttons()
        await interaction.response.edit_message(attachments=[await self.make_page_file()], view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this leaderboard can use these buttons.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous_button(self, interaction, button):
        await self.show_page(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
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
