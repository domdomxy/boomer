"""Buttons the room owner can press instead of typing commands."""
import discord

from core.blacklist import allow_interaction


class ValueModal(discord.ui.Modal):
    """A one-field popup that passes what was typed to a room action."""

    def __init__(self, cog, title, label, action, max_length):
        super().__init__(title=title)
        self.cog = cog
        self.action = action
        self.value = discord.ui.TextInput(label=label, max_length=max_length)
        self.add_item(self.value)

    async def on_submit(self, interaction):
        await self.cog.press(interaction, self.action, self.value.value)


class RoomPanel(discord.ui.View):
    """Posted in each room's chat. Fixed custom IDs keep it working after a restart."""

    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    async def interaction_check(self, interaction):
        return await allow_interaction(interaction)

    @discord.ui.button(label="Lock", emoji="🔒", custom_id="room:lock")
    async def lock(self, interaction, button):
        await self.cog.press(interaction, self.cog.set_locked, True)

    @discord.ui.button(label="Unlock", emoji="🔓", custom_id="room:unlock")
    async def unlock(self, interaction, button):
        await self.cog.press(interaction, self.cog.set_locked, False)

    @discord.ui.button(label="Hide", emoji="🙈", custom_id="room:hide")
    async def hide(self, interaction, button):
        await self.cog.press(interaction, self.cog.set_hidden, True)

    @discord.ui.button(label="Show", emoji="👀", custom_id="room:show")
    async def show(self, interaction, button):
        await self.cog.press(interaction, self.cog.set_hidden, False)

    @discord.ui.button(label="Rename", emoji="✏️", custom_id="room:name", row=1)
    async def rename(self, interaction, button):
        await interaction.response.send_modal(
            ValueModal(self.cog, "Rename your channel", "New name", self.cog.rename, 100))

    @discord.ui.button(label="Limit", emoji="👥", custom_id="room:limit", row=1)
    async def limit(self, interaction, button):
        await interaction.response.send_modal(
            ValueModal(self.cog, "Member limit", "0 to 99 (0 = no limit)", self.cog.set_limit, 2))
