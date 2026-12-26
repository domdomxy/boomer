"""The first message inside a new ticket: its text and look, and the form that edits them."""
import re

import discord

from core.ui import build_embed

from .footer import FOOTER_HINT_LIMIT, apply_footer, footer_default, read_footer
from .panel import check_look

DEFAULTS = {
    "title": "Ticket #{number}",
    "description": ("**Opened by:** {user}\n**Subject:** {subject}\n\n{details}\n\n"
                    "Describe the problem here and the staff will answer."),
    "color": "",
    "image": "",
}


def ticket_embed(bot, guild, store, member, number, subject, details=""):
    values = {**DEFAULTS, **store.message_values(guild.id)}
    words = {"number": f"{number:04d}", "user": member.mention, "subject": subject,
             "details": details, "server": guild.name}

    def fill(text, **changes):
        # One pass, so a subject that contains "{user}" stays as it was typed.
        found = {**words, **changes}
        return re.sub(r"\{(number|user|subject|details|server)\}", lambda m: found[m[1]], text)

    # Mentions don't work in embed titles, so the title uses the member's name.
    title = fill(values["title"], user=member.display_name)[:256]
    description = re.sub(r"\n{3,}", "\n\n", fill(values["description"])).strip()[:4096]
    embed = build_embed(bot, guild, title, description, "brand")
    if values["color"]:
        embed.color = discord.Color(int(values["color"], 16))
    if values["image"]:
        embed.set_image(url=values["image"])
    # Footers can't show mentions, so {user} is the member's name.
    apply_footer(embed, values, lambda text: fill(text, user=member.display_name))
    return embed


def preview_embed(bot, guild, store, member):
    return ticket_embed(bot, guild, store, member, 1, "Example subject", "Example details")


class TicketMessageForm(discord.ui.Modal, title="Edit the ticket message"):
    def __init__(self, service, guild_id):
        super().__init__()
        self.service = service
        values = {**DEFAULTS, **service.store.message_values(guild_id)}
        self.heading = discord.ui.TextInput(label="Title", default=values["title"], max_length=200)
        self.body = discord.ui.TextInput(label="Text: {user} {subject} {details} {number}",
                                         default=values["description"],
                                         style=discord.TextStyle.paragraph, max_length=2000)
        self.color = discord.ui.TextInput(label="Color, e.g. #5865F2 (optional)", required=False,
                                          default=values["color"] and f"#{values['color']}", max_length=7)
        self.image = discord.ui.TextInput(label="Image link (optional)", required=False,
                                          default=values["image"], max_length=500)
        self.footer = discord.ui.TextInput(label="Footer | icon link (or none)", required=False,
                                           default=footer_default(values), max_length=FOOTER_HINT_LIMIT)
        for item in (self.heading, self.body, self.color, self.image, self.footer):
            self.add_item(item)

    async def on_submit(self, interaction):
        color, image, problem = check_look(self.color.value, self.image.value)
        footer, footer_problem = read_footer(self.footer.value)
        problem = problem or footer_problem
        if problem:
            await interaction.response.send_message(f"{problem} Nothing was saved.", ephemeral=True)
            return
        self.service.store.save_message_values(interaction.guild.id, {
            "title": self.heading.value, "description": self.body.value, "color": color, "image": image, **footer})
        await interaction.response.send_message(
            "Saved. New tickets will look like this.", ephemeral=True,
            embed=preview_embed(self.service.bot, interaction.guild, self.service.store, interaction.user))
