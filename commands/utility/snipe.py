"""Show recently deleted messages in a channel. Kept in memory only, never saved to disk."""
import discord
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta

KEEP = 600  # seconds a deleted message stays available
LIMIT = 25  # deleted messages remembered per channel
PAGE_SIZE = 5


def attachment_names(message):
    names = [file.filename for file in message.attachments]
    names += [sticker.name for sticker in message.stickers]
    return discord.utils.escape_markdown(", ".join(names))


def list_embed(ctx, entries, page, page_count):
    embed = make_embed(ctx, "Recently deleted messages", "", "brand")
    for message, deleted_at in entries[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]:
        content = message.content
        if len(content) > 700:  # five of these must fit in one embed
            content = content[:700] + "…"
        lines = [content or "*No text*"]
        files = attachment_names(message)
        if files:
            lines.append(f"Attachments: {files[:150]}")
        lines.append(f"Deleted {discord.utils.format_dt(deleted_at, 'R')}")
        embed.add_field(name=message.author.display_name, value="\n".join(lines), inline=False)
    embed.set_footer(text=f"Page {page + 1} of {page_count} • {len(entries)} message(s)")
    return embed


class SnipeList(discord.ui.View):
    """Back / Next buttons. Reads the live list, so clearing or expiry applies right away."""

    def __init__(self, cog, ctx):
        super().__init__(timeout=120)
        self.cog = cog
        self.ctx = ctx
        self.page = 0
        self.message = None

    def render(self):
        """The embed for the current page, or None when nothing is left."""
        entries = self.cog.recent(self.ctx.channel.id)
        if not entries:
            return None
        page_count = -(-len(entries) // PAGE_SIZE)
        self.page = min(max(self.page, 0), page_count - 1)
        self.back_button.disabled = self.page == 0
        self.next_button.disabled = self.page == page_count - 1
        return list_embed(self.ctx, entries, self.page, page_count)

    async def turn(self, interaction, step):
        self.page += step
        embed = self.render()
        if embed is None:
            self.stop()
            await interaction.response.edit_message(
                content="Those messages are no longer available.", embed=None, view=None)
            return
        await interaction.response.edit_message(embed=embed, view=self)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the person who opened this list can use these controls.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Back", style=discord.ButtonStyle.secondary)
    async def back_button(self, interaction, button):
        await self.turn(interaction, -1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction, button):
        await self.turn(interaction, 1)

    async def on_timeout(self):
        for button in self.children:
            button.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Snipe(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.deleted = {}  # channel -> [(message, time it was deleted)], newest first

    def recent(self, channel_id):
        """The channel's deleted messages that haven't expired."""
        now = discord.utils.utcnow()
        entries = [entry for entry in self.deleted.get(channel_id, [])
                   if (now - entry[1]).total_seconds() <= KEEP]
        self.deleted[channel_id] = entries
        return entries

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        # Bulk deletes (!clear, ban cleanup) use another event, so they are never kept.
        if message.guild is None or message.author.bot:
            return
        entries = self.recent(message.channel.id)
        self.deleted[message.channel.id] = [(message, discord.utils.utcnow()), *entries][:LIMIT]

    async def nothing(self, ctx):
        await reply(ctx, "Nothing to snipe",
                    "No message was deleted here in the last 10 minutes.", "warning")

    @commands.hybrid_group(fallback="latest", invoke_without_command=True, **meta("snipe"))
    @commands.guild_only()
    async def snipe(self, ctx):
        entries = self.recent(ctx.channel.id)
        if not entries:
            await self.nothing(ctx)
            return

        message, deleted_at = entries[0]
        embed = make_embed(ctx, "Sniped message", message.content[:4000] or "*No text*", "brand")
        embed.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        embed.timestamp = deleted_at
        files = attachment_names(message)
        if files:
            embed.add_field(name="Attachments", value=files[:1024])
        await ctx.send(embed=embed)

    @snipe.command(name="list", **meta("snipe list"))
    @commands.guild_only()
    async def snipe_list(self, ctx):
        view = SnipeList(self, ctx)
        embed = view.render()
        if embed is None:
            await self.nothing(ctx)
            return
        view.message = await ctx.send(embed=embed, view=view)

    @snipe.command(name="clear", **meta("snipe clear"))
    @app_commands.default_permissions(manage_messages=True)
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def snipe_clear(self, ctx):
        if self.recent(ctx.channel.id):
            del self.deleted[ctx.channel.id]
            await reply(ctx, "Snipe cleared",
                        "Snipe cleared for this channel.", "success")
        else:
            await reply(ctx, "Nothing to clear", "There are no saved messages in this channel.", "warning")


async def setup(bot):
    await bot.add_cog(Snipe(bot))
