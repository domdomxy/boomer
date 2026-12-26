"""The "Open a ticket" panel: its text and look, and the editor staff use to change them."""
import discord

from core.ui import build_embed

from .footer import FOOTER_HINT_LIMIT, apply_footer, footer_default, read_footer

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


def read_look(typed):
    """(color, image, problem) from one field holding a color, an image link or both."""
    words = typed.split()
    links = [word for word in words if word.lower().startswith("http")]
    colors = [word for word in words if word not in links]
    if len(links) > 1 or len(colors) > 1:
        return "", "", "Give at most one color and one image link."
    return check_look("".join(colors), "".join(links))


def panel_embed(bot, guild, store):
    values = {**DEFAULTS, **store.panel_values(guild.id)}
    embed = build_embed(bot, guild, values["title"], values["description"], "brand")
    if values["color"]:
        embed.color = discord.Color(int(values["color"], 16))
    if values["image"]:
        embed.set_image(url=values["image"])
    apply_footer(embed, values, lambda text: text.replace("{server}", guild.name))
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
    except discord.NotFound:  # deleted while the bot was offline
        service.store.save_panel_location(guild.id, None, None)
        return False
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
        color = values["color"] and f"#{values['color']}"
        self.footer = discord.ui.TextInput(label="Footer | icon link (or none)", required=False,
                                           default=footer_default(values), max_length=FOOTER_HINT_LIMIT)
        self.look = discord.ui.TextInput(label="Color and/or image link (optional)", required=False,
                                         default=f"{color} {values['image']}".strip(),
                                         placeholder="#5865F2 https://...", max_length=520)
        for item in (self.heading, self.body, self.button, self.footer, self.look):
            self.add_item(item)

    async def on_submit(self, interaction):
        color, image, problem = read_look(self.look.value)
        footer, footer_problem = read_footer(self.footer.value)
        problem = problem or footer_problem
        if problem:
            await interaction.response.send_message(f"{problem} Nothing was saved.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        self.service.store.save_panel_values(interaction.guild.id, {
            "title": self.heading.value, "description": self.body.value,
            "button": self.button.value, "color": color, "image": image, **footer})
        await saved_message(self.service, interaction)
