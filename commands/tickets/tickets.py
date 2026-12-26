"""Support tickets: a private channel for each request."""
import discord
from discord import app_commands
from discord.ext import commands

from core.ui import reply

from ..catalog import meta
from .editor import PanelEditor
from .panel import button_label, panel_embed
from .service import TicketError, TicketService
from .store import TicketStore
from .views import ClosedControls, PanelView, TicketControls

admin = commands.has_guild_permissions(administrator=True)


class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = TicketStore()
        self.service = TicketService(bot, self.store)

    async def cog_load(self):
        self.panel = PanelView(self.service)
        self.service.make_panel = lambda guild_id: PanelView(self.service, button_label(self.service.store, guild_id))
        self.service.controls = TicketControls(self.service)
        self.service.closed_controls = ClosedControls(self.service)
        for view in (self.panel, self.service.controls, self.service.closed_controls):
            self.bot.add_view(view)

    async def perform(self, ctx, action):
        await ctx.defer(ephemeral=True)
        try:
            answer = await action
        except TicketError as error:
            await reply(ctx, "Tickets", str(error), "warning")
            return
        if answer:
            await reply(ctx, "Tickets", answer, "success")

    def forget_panel(self, guild_id, message_ids):
        """Stop tracking the panel once its message is deleted."""
        location = guild_id and self.store.panel_location(guild_id)
        if location and location[1] in message_ids:
            self.store.save_panel_location(guild_id, None, None)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        self.forget_panel(payload.guild_id, {payload.message_id})

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        self.forget_panel(payload.guild_id, payload.message_ids)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        self.store.remove(channel.id)

    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Someone who left before their ticket was closed must not see it again."""
        for channel_id in self.store.closed_channels_of(member.guild.id, member.id):
            channel = member.guild.get_channel(channel_id)
            if channel:
                try:
                    await self.service.hide_from(channel, member)
                except discord.HTTPException as error:
                    print(f"Could not hide ticket {channel_id}: {error}")

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        ticket = self.store.open_ticket(member.guild.id, member.id)
        channel = ticket and member.guild.get_channel(ticket["channel_id"])
        if channel:
            try:
                await channel.send(f"{member} left the server. Staff can close this ticket.")
            except discord.HTTPException:
                pass

    @commands.hybrid_group(aliases=["tickets"], invoke_without_command=True, **meta("ticket"))
    @commands.guild_only()
    async def ticket(self, ctx):
        prefix = self.bot.prefixes.get(ctx.guild)
        lines = [f"Open one with `{prefix}ticket open <subject>`."]
        if self.service.is_staff(ctx.author):
            waiting = [f"<#{row['channel_id']}> {'claimed by <@%d>' % row['claimer_id'] if row['claimer_id'] else 'unclaimed'}"
                       for row in self.store.open_tickets_of(ctx.guild.id)]
            lines += ["", f"**Open tickets ({len(waiting)})**", *waiting[:20]]
        await reply(ctx, "Tickets", "\n".join(lines))

    @ticket.command(name="setup", **meta("ticket setup"))
    @commands.guild_only()
    @admin
    @commands.bot_has_guild_permissions(manage_channels=True, manage_roles=True)
    @app_commands.describe(staff="Role that answers tickets", channel="Where to post the button")
    async def setup_panel(self, ctx, staff: discord.Role, channel: discord.TextChannel = None):
        channel = channel or ctx.channel
        if staff.is_default() or staff.managed:
            await reply(ctx, "Tickets", "Pick a normal role for the ticket staff.", "warning")
            return
        allowed = channel.permissions_for(ctx.guild.me)
        if not (allowed.view_channel and allowed.send_messages and allowed.embed_links):
            await reply(ctx, "Tickets", f"I can't post embeds in {channel.mention}.", "warning")
            return
        await ctx.defer(ephemeral=True)
        settings = self.store.settings(ctx.guild.id)
        category = settings and ctx.guild.get_channel(settings["category_id"] or 0)
        if category is None:
            category = (discord.utils.get(ctx.guild.categories, name="Tickets")
                        or await ctx.guild.create_category("Tickets", reason="Ticket setup"))
        self.store.configure(ctx.guild.id, category.id, staff.id)
        message = await channel.send(embed=panel_embed(self.bot, ctx.guild, self.store),
                                     view=self.service.make_panel(ctx.guild.id))
        self.store.save_panel_location(ctx.guild.id, channel.id, message.id)
        await reply(ctx, "Tickets", f"Ticket button posted in {channel.mention}.", "success")

    @ticket.command(name="panel", **meta("ticket panel"))
    @commands.guild_only()
    async def edit_panel(self, ctx):
        if not self.service.is_staff(ctx.author):
            await reply(ctx, "Tickets", "Only the ticket staff can do that.", "warning")
            return
        # Forms only open from a button or slash command, so prefix users get the same buttons.
        await ctx.send("Change the ticket panel or the message inside new tickets:", view=PanelEditor(self.service))

    @ticket.command(name="transcripts", **meta("ticket transcripts"))
    @commands.guild_only()
    @admin
    @app_commands.describe(channel="Private channel for transcripts (leave empty to turn off)")
    async def transcripts(self, ctx, channel: discord.TextChannel = None):
        if self.store.settings(ctx.guild.id) is None:
            await reply(ctx, "Tickets", "Run `ticket setup` first.", "warning")
            return
        if channel and channel.permissions_for(ctx.guild.default_role).view_channel:
            await reply(ctx, "Tickets", "Everyone can see that channel. Pick a private one.", "warning")
            return
        self.store.set_transcripts(ctx.guild.id, channel and channel.id)
        answer = f"Transcripts will go to {channel.mention}." if channel else "Transcripts are off."
        await reply(ctx, "Tickets", answer, "success")

    @ticket.command(name="disable", **meta("ticket disable"))
    @commands.guild_only()
    @admin
    async def disable(self, ctx):
        self.store.disable(ctx.guild.id)
        await reply(ctx, "Tickets", "New tickets are off. Run `ticket setup` to turn them on.", "success")

    @ticket.command(name="open", **meta("ticket open"))
    @commands.guild_only()
    @commands.cooldown(1, 30, commands.BucketType.member)
    async def open_ticket(self, ctx, *, subject: str = ""):
        await self.perform(ctx, self.service.open(ctx.author, subject))

    @ticket.command(name="claim", **meta("ticket claim"))
    @commands.guild_only()
    async def claim(self, ctx):
        await self.perform(ctx, self.service.claim(ctx.channel, ctx.author))

    @ticket.command(name="unclaim", **meta("ticket unclaim"))
    @commands.guild_only()
    async def unclaim(self, ctx):
        await self.perform(ctx, self.service.unclaim(ctx.channel, ctx.author))

    @ticket.command(name="close", **meta("ticket close"))
    @commands.guild_only()
    async def close(self, ctx, *, reason: str = ""):
        await self.perform(ctx, self.service.close(ctx.channel, ctx.author, reason))

    @ticket.command(name="reopen", **meta("ticket reopen"))
    @commands.guild_only()
    async def reopen(self, ctx):
        await self.perform(ctx, self.service.reopen(ctx.channel, ctx.author))

    @ticket.command(name="delete", **meta("ticket delete"))
    @commands.guild_only()
    async def delete(self, ctx):
        await self.perform(ctx, self.service.delete(ctx.channel, ctx.author))

    @ticket.command(name="add", **meta("ticket add"))
    @commands.guild_only()
    async def add(self, ctx, member: discord.Member):
        await self.perform(ctx, self.service.set_member(ctx.channel, ctx.author, member, True))

    @ticket.command(name="remove", **meta("ticket remove"))
    @commands.guild_only()
    async def remove(self, ctx, member: discord.Member):
        await self.perform(ctx, self.service.set_member(ctx.channel, ctx.author, member, False))


async def setup(bot):
    await bot.add_cog(Tickets(bot))
