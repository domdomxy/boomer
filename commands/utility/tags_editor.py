"""Buttons and forms that edit a tag's embed, like the ticket panel editor."""
import discord

from core.forms import join_icon, split_icon, valid_link


def preview(store, guild_id, name):
    from .tags import tag_message  # tags.py imports this module
    return tag_message(*store.tag(guild_id, name))


async def save(interaction, store, name, title, content, options):
    store.save_tag(interaction.guild.id, name, title, content, options)
    message = preview(store, interaction.guild.id, name)
    text = message.pop("content", None)
    await interaction.response.send_message(
        f"Saved `{name}`. Preview:" + (f"\n{text}" if text else ""), ephemeral=True, **message)


def current(store, guild_id, name):
    return store.tag(guild_id, name) or ("", "", {})


class TextForm(discord.ui.Modal, title="Edit the tag embed"):
    def __init__(self, store, guild_id, name):
        super().__init__()
        self.store, self.name = store, name
        title, content, options = current(store, guild_id, name)
        color = options.get("color", "")
        self.heading = discord.ui.TextInput(label="Title (optional)", default=title, required=False,
                                            max_length=256)
        self.body = discord.ui.TextInput(label="Message", default=content, max_length=2000,
                                         style=discord.TextStyle.paragraph)
        self.color = discord.ui.TextInput(label="Color, e.g. #5865F2 (optional)", required=False,
                                          default=color and f"#{color}", max_length=7)
        self.author = discord.ui.TextInput(
            label="Author | icon link (optional)", required=False, max_length=700,
            default=join_icon(options.get("author", ""), options.get("authoricon", "")))
        self.footer = discord.ui.TextInput(
            label="Footer | icon link (optional)", required=False, max_length=700,
            default=join_icon(options.get("footer", ""), options.get("footericon", "")))
        for item in (self.heading, self.body, self.color, self.author, self.footer):
            self.add_item(item)

    async def on_submit(self, interaction):
        options = current(self.store, interaction.guild.id, self.name)[2]
        problem = None
        color = self.color.value.strip().lstrip("#")
        if color and (len(color) != 6 or any(c not in "0123456789abcdefABCDEF" for c in color)):
            problem = "The color must be 6 hex digits, such as `#5865F2`."
        values = {"color": color}
        for key, field in (("author", self.author), ("footer", self.footer)):
            text, icon, icon_problem = split_icon(field.value)
            problem = problem or icon_problem
            if len(text) > 256:
                problem = f"The {key} can hold up to 256 characters."
            values[key], values[f"{key}icon"] = text, icon
        if problem:
            await interaction.response.send_message(f"{problem} Nothing was saved.", ephemeral=True)
            return
        for key, value in values.items():
            if value:
                options[key] = value
            else:
                options.pop(key, None)
        await save(interaction, self.store, self.name, self.heading.value.strip(), self.body.value, options)


class ImagesForm(discord.ui.Modal, title="Edit the tag images and link"):
    FIELDS = (("image", "Large image link (optional)"), ("thumbnail", "Thumbnail link (optional)"),
              ("url", "Title link (optional)"))

    def __init__(self, store, guild_id, name):
        super().__init__()
        self.store, self.name = store, name
        options = current(store, guild_id, name)[2]
        self.inputs = {}
        for key, label in self.FIELDS:
            self.inputs[key] = discord.ui.TextInput(label=label, default=options.get(key, ""),
                                                    required=False, max_length=500)
            self.add_item(self.inputs[key])

    async def on_submit(self, interaction):
        title, content, options = current(self.store, interaction.guild.id, self.name)
        for key, field in self.inputs.items():
            link = field.value.strip()
            if link and not valid_link(link):
                await interaction.response.send_message(
                    "Links must start with `https://`. Nothing was saved.", ephemeral=True)
                return
            if link:
                options[key] = link
            else:
                options.pop(key, None)
        await save(interaction, self.store, self.name, title, content, options)


class TagEditor(discord.ui.View):
    """Permissions are checked again on every click."""

    def __init__(self, store, name):
        super().__init__(timeout=300)
        self.store = store
        self.name = name

    async def interaction_check(self, interaction):
        if interaction.permissions.manage_messages:
            return True
        await interaction.response.send_message("You need Manage Messages for that.", ephemeral=True)
        return False

    async def open(self, interaction, form, needs_tag):
        if needs_tag and self.store.tag(interaction.guild.id, self.name) is None:
            await interaction.response.send_message("Use **Edit embed** first to add the text.", ephemeral=True)
            return
        await interaction.response.send_modal(form(self.store, interaction.guild.id, self.name))

    @discord.ui.button(label="Edit embed", style=discord.ButtonStyle.primary)
    async def edit_text(self, interaction, button):
        await self.open(interaction, TextForm, False)

    @discord.ui.button(label="Images and link", style=discord.ButtonStyle.primary)
    async def edit_images(self, interaction, button):
        await self.open(interaction, ImagesForm, True)

    @discord.ui.button(label="Reset look", style=discord.ButtonStyle.secondary)
    async def reset(self, interaction, button):
        tag = self.store.tag(interaction.guild.id, self.name)
        if tag is None:
            await interaction.response.send_message("There is nothing to reset yet.", ephemeral=True)
            return
        await save(interaction, self.store, self.name, "", tag[1], {})
