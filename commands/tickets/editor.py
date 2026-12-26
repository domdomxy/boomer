"""Buttons behind `ticket panel`, for the panel and for the message inside new tickets."""
import discord

from .message import TicketMessageForm, preview_embed
from .panel import PanelForm, saved_message


class PanelEditor(discord.ui.View):
    """Staff are checked again on every click."""

    def __init__(self, service):
        super().__init__(timeout=300)
        self.service = service

    async def interaction_check(self, interaction):
        if self.service.is_staff(interaction.user):
            return True
        await interaction.response.send_message("Only the ticket staff can do that.", ephemeral=True)
        return False

    @discord.ui.button(label="Edit panel", style=discord.ButtonStyle.primary)
    async def edit_panel(self, interaction, button):
        await interaction.response.send_modal(PanelForm(self.service, interaction.guild.id))

    @discord.ui.button(label="Reset panel", style=discord.ButtonStyle.secondary)
    async def reset_panel(self, interaction, button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        self.service.store.save_panel_values(interaction.guild.id, {})
        await saved_message(self.service, interaction)

    @discord.ui.button(label="Edit ticket message", style=discord.ButtonStyle.primary, row=1)
    async def edit_message(self, interaction, button):
        await interaction.response.send_modal(TicketMessageForm(self.service, interaction.guild.id))

    @discord.ui.button(label="Reset ticket message", style=discord.ButtonStyle.secondary, row=1)
    async def reset_message(self, interaction, button):
        self.service.store.save_message_values(interaction.guild.id, {})
        await interaction.response.send_message(
            "Reset. New tickets will look like this.", ephemeral=True,
            embed=preview_embed(self.service.bot, interaction.guild, self.service.store, interaction.user))
