"""Ticket buttons. Fixed custom IDs keep them working after a restart."""
import discord

from core.blacklist import allow_interaction

from .service import TicketError


async def run(interaction, action):
    """Run a ticket action for a button or form and answer privately."""
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        answer = await action
    except TicketError as error:
        answer = str(error)
    except discord.Forbidden:
        answer = "I'm missing permissions. I need Manage Channels and Manage Roles."
    if answer:
        try:
            await interaction.followup.send(answer, ephemeral=True)
        except discord.NotFound:  # the ticket channel was just deleted
            pass


class SubjectForm(discord.ui.Modal, title="Open a ticket"):
    subject = discord.ui.TextInput(label="What do you need help with?", max_length=200)
    details = discord.ui.TextInput(label="Details", style=discord.TextStyle.paragraph,
                                   required=False, max_length=1000)

    def __init__(self, service):
        super().__init__()
        self.service = service

    async def on_submit(self, interaction):
        await run(interaction, self.service.open(interaction.user, self.subject.value, self.details.value))


class PanelView(discord.ui.View):
    def __init__(self, service, label=None):
        super().__init__(timeout=None)
        self.service = service
        if label:
            self.open_ticket.label = label

    async def interaction_check(self, interaction):
        return await allow_interaction(interaction)

    @discord.ui.button(label="Open a ticket", style=discord.ButtonStyle.primary, custom_id="ticket:open")
    async def open_ticket(self, interaction, button):
        await interaction.response.send_modal(SubjectForm(self.service))


class ConfirmClose(discord.ui.View):
    """Private "are you sure" step, so one stray click doesn't close a ticket."""

    def __init__(self, service):
        super().__init__(timeout=60)
        self.service = service

    @discord.ui.button(label="Yes, close it", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        await run(interaction, self.service.close(interaction.channel, interaction.user))


class TicketControls(discord.ui.View):
    def __init__(self, service):
        super().__init__(timeout=None)
        self.service = service

    async def interaction_check(self, interaction):
        return await allow_interaction(interaction)

    @discord.ui.button(label="Claim", style=discord.ButtonStyle.secondary, custom_id="ticket:claim")
    async def claim(self, interaction, button):
        await run(interaction, self.service.claim(interaction.channel, interaction.user))

    @discord.ui.button(label="Close", style=discord.ButtonStyle.danger, custom_id="ticket:close")
    async def close(self, interaction, button):
        try:
            self.service.check_close(interaction.channel, interaction.user)
        except TicketError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await interaction.response.send_message(
            "Close this ticket?", view=ConfirmClose(self.service), ephemeral=True)


class ClosedControls(discord.ui.View):
    def __init__(self, service):
        super().__init__(timeout=None)
        self.service = service

    async def interaction_check(self, interaction):
        return await allow_interaction(interaction)

    @discord.ui.button(label="Reopen", style=discord.ButtonStyle.secondary, custom_id="ticket:reopen")
    async def reopen(self, interaction, button):
        await run(interaction, self.service.reopen(interaction.channel, interaction.user))

    @discord.ui.button(label="Delete", style=discord.ButtonStyle.danger, custom_id="ticket:delete")
    async def delete(self, interaction, button):
        await run(interaction, self.service.delete(interaction.channel, interaction.user))
