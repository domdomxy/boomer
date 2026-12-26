"""Tags: saved messages that anyone can send and moderators manage."""
import re
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import COLORS, reply

from ..catalog import meta
from ..tickets.panel import check_look
from .tags_editor import TagEditor
from .tags_store import TagStore

MAX_TAGS = 200
MAX_TEXT = 2000  # Discord's limit for a plain message
RESERVED = {"send", "create", "embed", "edit", "delete", "list", "set"}
NO_PINGS = discord.AllowedMentions.none()


def clean_name(name):
    return name.strip().lower()


def tag_message(title, content, options):
    """Keyword arguments that send a tag."""
    if not title and not options:
        return {"content": content, "allowed_mentions": NO_PINGS}
    embed = discord.Embed(title=title or None, description=content, url=options.get("url"),
                          color=int(options["color"], 16) if "color" in options else COLORS["brand"])
    if "author" in options or "authoricon" in options:
        embed.set_author(name=options.get("author", "\u200b"), icon_url=options.get("authoricon"))
    if "footer" in options or "footericon" in options:
        embed.set_footer(text=options.get("footer", "\u200b"), icon_url=options.get("footericon"))
    if "image" in options:
        embed.set_image(url=options["image"])
    if "thumbnail" in options:
        embed.set_thumbnail(url=options["thumbnail"])
    return {"embed": embed, "allowed_mentions": NO_PINGS}


def split_embed(text):
    """("Title", "Body") from "Title | Body", or None when it isn't written that way."""
    title, separator, body = text.partition("|")
    title, body = title.strip(), body.strip()
    if not separator or not title or not body or len(title) > 256:
        return None
    return title, body


class Tags(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = TagStore()

    async def save(self, ctx, name, title, content, done, options=None):
        content = content.replace("\\n", "\n")  # slash options can't hold real line breaks
        if len(content) > MAX_TEXT:
            await reply(ctx, "Too long", f"Tags can hold up to {MAX_TEXT} characters.", "warning")
            return
        self.store.save_tag(ctx.guild.id, name, title, content, options)
        await reply(ctx, "Tag saved", f"Tag `{name}` {done}.", "success")

    async def create(self, ctx, name, title, content):
        name = clean_name(name)
        names = self.store.tag_names(ctx.guild.id)
        problem = None
        if not re.fullmatch(r"[\w-]{1,32}", name) or name in RESERVED:
            problem = "Use 1 to 32 letters, numbers, `-` or `_`. Command words such as `list` are reserved."
        elif name in names:
            problem = f"Tag `{name}` already exists. Use `tag edit` to change it."
        elif len(names) >= MAX_TAGS:
            problem = f"This server already has {MAX_TAGS} tags."
        if problem:
            await reply(ctx, "Tag not created", problem, "warning")
            return
        await self.save(ctx, name, title, content, "created")

    async def open_editor(self, ctx, name):
        # Forms only open from a button or slash command, so prefix users get buttons.
        await ctx.send(f"Edit tag `{name}`:", view=TagEditor(self.store, name), ephemeral=True)

    async def missing(self, ctx, name):
        await reply(ctx, "Tag not found", f"There is no tag called `{discord.utils.escape_markdown(name)}`.",
                    "warning")

    @commands.hybrid_group(fallback="send", invoke_without_command=True, **meta("tag"))
    @commands.guild_only()
    @app_commands.describe(name="Tag to send")
    async def tag(self, ctx, name: str):
        tag = self.store.tag(ctx.guild.id, clean_name(name))
        if tag is None:
            await self.missing(ctx, name)
            return
        await ctx.send(**tag_message(*tag))

    @tag.command(name="create", **meta("tag create"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def tag_create(self, ctx, name: str, *, content: str):
        await self.create(ctx, name, "", content)

    @tag.command(name="embed", **meta("tag embed"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @app_commands.describe(content="Written as: Title | Text")
    async def tag_embed(self, ctx, name: str, *, content: str = ""):
        if not content:
            name = clean_name(name)
            if self.store.tag(ctx.guild.id, name) is None:
                if not re.fullmatch(r"[\w-]{1,32}", name) or name in RESERVED:
                    await reply(ctx, "Tag not created", "That tag name can't be used.", "warning")
                    return
                if len(self.store.tag_names(ctx.guild.id)) >= MAX_TAGS:
                    await reply(ctx, "Tag not created", f"This server already has {MAX_TAGS} tags.", "warning")
                    return
            await self.open_editor(ctx, name)
            return
        parts = split_embed(content)
        if parts is None:
            await reply(ctx, "Tag not created", "Write it as `Title | Text`.", "warning")
            return
        await self.create(ctx, name, *parts)

    @tag.command(name="edit", **meta("tag edit"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def tag_edit(self, ctx, name: str, *, content: str = ""):
        name = clean_name(name)
        tag = self.store.tag(ctx.guild.id, name)
        if tag is None:
            await self.missing(ctx, name)
            return
        if not content:
            await self.open_editor(ctx, name)
            return
        title = ""
        if tag[0] or tag[2]:  # an embed stays an embed, and keeps its title unless a new one is given
            title, content = split_embed(content) or (tag[0], content)
        await self.save(ctx, name, title, content, "updated", tag[2])

    @tag.command(name="set", **meta("tag set"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @app_commands.describe(option="Part of the embed to change", value="Leave empty or use none to remove it")
    async def tag_set(self, ctx, name: str,
                      option: Literal["title", "color", "author", "authoricon", "footer", "footericon",
                                      "image", "thumbnail", "url"],
                      *, value: str = ""):
        name = clean_name(name)
        tag = self.store.tag(ctx.guild.id, name)
        if tag is None:
            await self.missing(ctx, name)
            return
        title, content, options = tag
        value = value.strip()
        if value.lower() == "none":
            value = ""

        problem = None
        if value and option == "color":
            value, _, problem = check_look(value, "")
        elif value and option in ("authoricon", "footericon", "image", "thumbnail", "url"):
            _, value, problem = check_look("", value)
            if problem:
                problem = "Use a link starting with `https://`."
        elif len(value) > 256:
            problem = "Use at most 256 characters."
        if problem:
            await reply(ctx, "Tag not changed", problem, "warning")
            return

        if option == "title":
            title = value
        elif value:
            options[option] = value
        else:
            options.pop(option, None)
        await self.save(ctx, name, title, content, "updated", options)

    @tag.command(name="delete", **meta("tag delete"))
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def tag_delete(self, ctx, name: str):
        name = clean_name(name)
        deleted, triggers = self.store.delete_tag(ctx.guild.id, name)
        if not deleted:
            await self.missing(ctx, name)
            return
        extra = f" Also removed {triggers} trigger(s) that used it." if triggers else ""
        self.bot.dispatch("triggers_changed", ctx.guild.id)
        await reply(ctx, "Tag deleted", f"Tag `{name}` deleted.{extra}", "success")

    @tag.command(name="list", **meta("tag list"))
    @commands.guild_only()
    async def tag_list(self, ctx):
        names = self.store.tag_names(ctx.guild.id)
        text = "  ".join(f"`{name}`" for name in names)
        if len(text) > 4000:
            text = text[:4000].rsplit("  ", 1)[0] + " …"
        await reply(ctx, "Tags", text or "No tags yet.", "brand")

    @tag.autocomplete("name")
    @tag_edit.autocomplete("name")
    @tag_set.autocomplete("name")
    @tag_delete.autocomplete("name")
    async def name_autocomplete(self, interaction, current: str):
        names = self.store.tag_names(interaction.guild_id)
        return [app_commands.Choice(name=n, value=n) for n in names if current.lower() in n][:25]


async def setup(bot):
    await bot.add_cog(Tags(bot))
