"""The "Open a ticket" panel: its text and look, and the editor staff use to change them."""
import discord

from core.ui import build_embed

DEFAULTS = {
    "title": "Support tickets",
    "description": "Press the button to open a private channel with the staff.",
    "button": "Open a ticket",
    "color": "",
    "image": "",
}


def check_look(color, image):
    """Clean up a typed color and image link. Returns (color, image, problem or None)."""
    color, image = color.strip().lstrip("#"), image.strip()
    problem = None
    if color and (len(color) != 6 or any(c not in "0123456789abcdefABCDEF" for c in color)):
        problem = "The color must be 6 hex digits, such as `#5865F2`."
    elif image and (not image.startswith("https://") or " " in image):
        problem = "The image must be a link starting with `https://`."
    return color, image, problem


def panel_embed(bot, guild, store):
    values = {**DEFAULTS, **store.panel_values(guild.id)}
    embed = build_embed(bot, guild, values["title"], values["description"], "brand")
    if values["color"]:
        embed.color = discord.Color(int(values["color"], 16))
    if values["image"]:
        embed.set_image(url=values["image"])
    embed.timestamp = None  # the panel stays up, so a posting time means nothing
    return embed


def button_label(store, guild_id):
    return store.panel_values(guild_id).get("button") or DEFAULTS["button"]


async def refresh_panel(service, guild):
    """Apply the saved look to the posted panel. Returns False if it can't be found."""
    location = service.store.panel_location(guild.id)
    channel = location and guild.get_channel(location[0])
    if channel is None:
        return False
    try:
        await channel.get_partial_message(location[1]).edit(
            embed=panel_embed(service.bot, guild, service.store), view=service.make_panel(guild.id))
    except discord.HTTPException as error:
        print(f"Could not update the ticket panel in {channel.id}: {error}")
        return False
    return True


async def saved_message(service, interaction):
    updated = await refresh_panel(service, interaction.guild)
    note = ("The panel is updated." if updated
            else "Saved. Run `ticket setup` once to post the panel with these settings.")
    preview = panel_embed(service.bot, interaction.guild, service.store)
    await interaction.followup.send(note, embed=preview, ephemeral=True)


class PanelForm(discord.ui.Modal, title="Edit the ticket panel"):
    def __init__(self, service, guild_id):
        super().__init__()
        self.service = service
        values = {**DEFAULTS, **service.store.panel_values(guild_id)}
        self.heading = discord.ui.TextInput(label="Title", default=values["title"], max_length=256)
        self.body = discord.ui.TextInput(label="Message", default=values["description"],
                                         style=discord.TextStyle.paragraph, max_length=2000)
        self.button = discord.ui.TextInput(label="Button text", default=values["button"], max_length=80)
        self.color = discord.ui.TextInput(label="Color, e.g. #5865F2 (optional)", required=False,
                                          default=values["color"] and f"#{values['color']}", max_length=7)
        self.image = discord.ui.TextInput(label="Image link (optional)", required=False,
                                          default=values["image"], max_length=500)
        for item in (self.heading, self.body, self.button, self.color, self.image):
            self.add_item(item)

    async def on_submit(self, interaction):
        color, image, problem = check_look(self.color.value, self.image.value)
        if problem:
            await interaction.response.send_message(f"{problem} Nothing was saved.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        self.service.store.save_panel_values(interaction.guild.id, {
            "title": self.heading.value, "description": self.body.value,
            "button": self.button.value, "color": color, "image": image})
        await saved_message(self.service, interaction)
