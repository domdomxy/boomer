"""The leaderboard with period tabs and Previous / Next buttons."""
import math

import discord

from .cards import create_leaderboard_card

PAGE_SIZE = 10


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
        for button, period in ((self.weekly_button, "weekly"), (self.monthly_button, "monthly"),
                               (self.overall_button, "overall")):
            active = period == self.period
            button.style = discord.ButtonStyle.primary if active else discord.ButtonStyle.secondary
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
        await interaction.response.edit_message(attachments=[await self.make_page_file()], view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this leaderboard can use these buttons.", ephemeral=True)
            return False
        return True

    async def show_period(self, interaction, period):
        self.period = period
        await self.show_page(interaction, 0)

    @discord.ui.button(label="Weekly", row=0)
    async def weekly_button(self, interaction, button):
        await self.show_period(interaction, "weekly")

    @discord.ui.button(label="Monthly", row=0)
    async def monthly_button(self, interaction, button):
        await self.show_period(interaction, "monthly")

    @discord.ui.button(label="Overall", row=0)
    async def overall_button(self, interaction, button):
        await self.show_period(interaction, "overall")

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, row=1)
    async def previous_button(self, interaction, button):
        await self.show_page(interaction, self.page - 1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary, row=1)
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
