"""Ask the person who ran a command to confirm before coins move."""
import discord

from core.ui import make_embed, reply

TIMEOUT = 30


class ConfirmView(discord.ui.View):
    def __init__(self, owner_id):
        super().__init__(timeout=TIMEOUT)
        self.owner_id = owner_id
        self.confirmed = None  # stays None if nobody answers

    async def interaction_check(self, interaction):
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("This isn't yours to confirm.", ephemeral=True)
        return False

    async def answer(self, interaction, confirmed):
        if self.is_finished():  # a second click before the message disappeared
            return await interaction.response.defer()
        self.confirmed = confirmed
        self.stop()
        await interaction.response.defer()

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.success)
    async def confirm_button(self, interaction, button):
        await self.answer(interaction, True)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_button(self, interaction, button):
        await self.answer(interaction, False)


async def confirm(ctx, title, description):
    """True only if they press Confirm. Nothing should be changed before this returns."""
    view = ConfirmView(ctx.author.id)
    message = await ctx.send(embed=make_embed(ctx, title, description, "brand"), view=view, ephemeral=True)
    await view.wait()
    try:
        await message.delete()
    except discord.HTTPException:
        pass
    if view.confirmed:
        return True
    reason = "Cancelled." if view.confirmed is False else "Timed out."
    await reply(ctx, title, f"{reason} No coins were moved.", "warning")
    return False
