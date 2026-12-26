"""Join to create: members get their own temporary voice channel and control it."""
import asyncio
import time
from collections import defaultdict

import discord
from discord import app_commands
from discord.ext import commands

from core.config import ROOMS_DATABASE
from core.ui import build_embed, reply

from ..catalog import meta
from .rooms_panel import RoomPanel
from .rooms_store import RoomStore

HUB_NAME = "➕ Join to create"
RENAME_WINDOW = 600  # Discord allows two channel renames per 10 minutes
BOT_NEEDS = ("manage_channels", "manage_roles", "move_members", "connect")


def has_people(channel):
    return any(not member.bot for member in channel.members)


class RoomError(Exception):
    """A message that is safe to show to the member."""


class VoiceRooms(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = RoomStore(ROOMS_DATABASE)
        self.locks = defaultdict(asyncio.Lock)
        self.renames = defaultdict(list)  # channel id -> times of recent renames
        self.panel = RoomPanel(self)

    async def cog_load(self):
        self.bot.add_view(self.panel)

    def cog_unload(self):
        self.panel.stop()

    def cog_check(self, ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    # ---- Creating and removing rooms

    async def create_room(self, member, hub):
        guild = member.guild
        async with self.locks[guild.id]:
            if not member.voice or member.voice.channel != hub:  # left while waiting
                return

            # One room each: send them back to the one they already have.
            for channel_id, owner_id in self.store.rooms(guild.id):
                room = guild.get_channel(channel_id)
                if owner_id == member.id and room:
                    await member.move_to(room)
                    return

            name, limit = self.store.preferences(guild.id, member.id)
            overwrites = dict(hub.overwrites)
            for target, allowed in ((member, ("view_channel", "connect")),
                                    (guild.me, ("view_channel", *BOT_NEEDS))):
                overwrite = overwrites.get(target, discord.PermissionOverwrite())
                overwrite.update(**{permission: True for permission in allowed})
                overwrites[target] = overwrite

            room = await guild.create_voice_channel(
                name or f"{member.display_name}'s channel"[:100],
                category=hub.category, overwrites=overwrites,
                user_limit=limit or 0, reason=f"Voice room for {member}")
            self.store.save_room(room.id, guild.id, member.id)

            try:
                await member.move_to(room)
            except discord.HTTPException:  # they disconnected in the meantime
                await self.delete_room(room)
                return

            try:
                await room.send(member.mention, embed=build_embed(
                    self.bot, guild, "Your voice channel",
                    "Use the buttons below, or `/vc` commands, to set it up. "
                    "Only the owner can change it, and it is deleted when everyone leaves.",
                    "brand"), view=self.panel)
            except discord.HTTPException as error:
                print(f"Could not send the room panel: {error}")

    async def delete_room(self, room):
        try:
            await room.delete(reason="Voice room is empty")
        except discord.NotFound:
            pass
        except discord.HTTPException as error:
            print(f"Could not delete voice room {room.id}: {error}")
            return  # keep the record so it is retried later
        self.store.forget_room(room.id)
        self.renames.pop(room.id, None)

    async def try_create(self, member, hub):
        try:
            await self.create_room(member, hub)
        except discord.HTTPException as error:
            print(f"Could not create a voice room in {member.guild.id}: {error}")

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if before.channel == after.channel:
            return
        if before.channel and self.store.owner(before.channel.id) and not has_people(before.channel):
            await self.delete_room(before.channel)
        if after.channel and not member.bot and not self.bot.blacklist.blocks(member) and after.channel.id == self.store.hub(member.guild.id):
            await self.try_create(member, after.channel)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        self.store.forget_room(channel.id)
        if channel.id == self.store.hub(channel.guild.id):
            self.store.set_hub(channel.guild.id, None)

    @commands.Cog.listener()
    async def on_ready(self):
        """Catch up on what happened while the bot was offline."""
        for guild in self.bot.guilds:
            for channel_id, _ in self.store.rooms(guild.id):
                room = guild.get_channel(channel_id)
                if room is None:
                    self.store.forget_room(channel_id)
                elif not has_people(room):
                    await self.delete_room(room)
            hub = guild.get_channel(self.store.hub(guild.id) or 0)
            for member in list(hub.members) if hub else []:
                if not member.bot:
                    await self.try_create(member, hub)

    # ---- Actions shared by the commands and the buttons
    # Each takes (room, member, value) and returns the confirmation text.

    def owned_room(self, member):
        room = member.voice.channel if member.voice else None
        if room is None or self.store.owner(room.id) is None:
            raise RoomError("Join your voice channel first.")
        if self.store.owner(room.id) != member.id:
            raise RoomError("Only the owner of this channel can change it.")
        return room

    async def change_access(self, room, permission, blocked):
        """Deny a permission to @everyone, or restore what the hub channel gives."""
        everyone = room.guild.default_role
        hub = room.guild.get_channel(self.store.hub(room.guild.id) or 0)
        original = getattr(hub.overwrites_for(everyone), permission) if hub else None

        # People already inside keep access.
        if blocked:
            for person in room.members:
                await self.allow(room, person)
        overwrite = room.overwrites_for(everyone)
        setattr(overwrite, permission, False if blocked else original)
        await room.set_permissions(everyone, overwrite=overwrite)

    async def allow(self, room, person):
        overwrite = room.overwrites_for(person)
        overwrite.update(view_channel=True, connect=True)
        await room.set_permissions(person, overwrite=overwrite)

    async def set_locked(self, room, member, locked):
        await self.change_access(room, "connect", locked)
        return "Locked. Use `/vc permit` to let someone in." if locked else "Unlocked."

    async def set_hidden(self, room, member, hidden):
        await self.change_access(room, "view_channel", hidden)
        return "Hidden from the channel list." if hidden else "Visible again."

    async def rename(self, room, member, name):
        name = name.strip()[:100]
        if not name:
            raise RoomError("The name can't be empty.")
        now = time.monotonic()
        recent = [moment for moment in self.renames[room.id] if now - moment < RENAME_WINDOW]
        if len(recent) >= 2:
            wait = int((RENAME_WINDOW - (now - recent[0])) // 60) + 1
            raise RoomError(f"Discord allows two renames per 10 minutes. Try again in {wait} min.")
        await room.edit(name=name)
        self.renames[room.id] = recent + [now]
        self.store.remember(room.guild.id, member.id, "name", name)
        return f"Renamed to **{discord.utils.escape_markdown(name)}**. I'll remember it for next time."

    async def set_limit(self, room, member, value):
        if not str(value).isdigit() or int(value) > 99:
            raise RoomError("Choose a number from 0 to 99.")
        limit = int(value)
        await room.edit(user_limit=limit)
        self.store.remember(room.guild.id, member.id, "user_limit", limit)
        return f"Member limit set to {limit}." if limit else "Member limit removed."

    async def permit(self, room, member, person):
        await self.allow(room, person)
        return f"{person.mention} can now join."

    async def remove(self, room, member, person):
        permissions = person.guild_permissions
        if person.id in (member.id, self.bot.user.id) or permissions.administrator or permissions.move_members:
            raise RoomError("You can't remove that member.")
        overwrite = room.overwrites_for(person)
        overwrite.update(connect=False)
        await room.set_permissions(person, overwrite=overwrite)
        if person.voice and person.voice.channel == room:
            await person.move_to(None)
        return f"{person.mention} was removed and can't rejoin."

    async def transfer(self, room, member, person):
        if person.bot or person not in room.members:
            raise RoomError("The new owner must be a person in your channel.")
        await self.allow(room, person)
        self.store.save_room(room.id, room.guild.id, person.id)
        return f"{person.mention} now owns this channel."

    async def run(self, member, action, value):
        """Run an owner-only action and return (message, kind)."""
        try:
            room = self.owned_room(member)
            return await action(room, member, value), "success"
        except RoomError as error:
            return str(error), "warning"
        except discord.Forbidden:
            return "I'm missing permissions for that. Check my role.", "error"

    async def press(self, interaction, action, value):
        """The button and popup version of run."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        # Acts on the room the presser is in, so it also works when posted by /vc elsewhere.
        message, _ = await self.run(interaction.user, action, value)
        await interaction.followup.send(message, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    async def command(self, ctx, action, value):
        await ctx.defer(ephemeral=True)
        message, kind = await self.run(ctx.author, action, value)
        await reply(ctx, "Voice Channel", message, kind)

    # ---- Commands

    @commands.hybrid_group(name="vc", fallback="panel", invoke_without_command=True, **meta("vc"))
    async def vc(self, ctx):
        try:
            self.owned_room(ctx.author)
        except RoomError as error:
            await reply(ctx, "Voice Channel", str(error), "warning")
            return
        await ctx.send("Channel controls:", view=self.panel)

    @vc.command(name="name", **meta("vc name"))
    @app_commands.describe(name="New channel name")
    async def vc_name(self, ctx, *, name: str):
        await self.command(ctx, self.rename, name)

    @vc.command(name="limit", **meta("vc limit"))
    @app_commands.describe(members="0 to 99, 0 means no limit")
    async def vc_limit(self, ctx, members: int):
        await self.command(ctx, self.set_limit, members)

    @vc.command(name="lock", **meta("vc lock"))
    async def vc_lock(self, ctx):
        await self.command(ctx, self.set_locked, True)

    @vc.command(name="unlock", **meta("vc unlock"))
    async def vc_unlock(self, ctx):
        await self.command(ctx, self.set_locked, False)

    @vc.command(name="hide", **meta("vc hide"))
    async def vc_hide(self, ctx):
        await self.command(ctx, self.set_hidden, True)

    @vc.command(name="show", **meta("vc show"))
    async def vc_show(self, ctx):
        await self.command(ctx, self.set_hidden, False)

    @vc.command(name="permit", **meta("vc permit"))
    @app_commands.describe(person="Who may join even when it is locked or hidden")
    async def vc_permit(self, ctx, person: discord.Member):
        await self.command(ctx, self.permit, person)

    @vc.command(name="remove", **meta("vc remove"))
    @app_commands.describe(person="Who to disconnect and block")
    async def vc_remove(self, ctx, person: discord.Member):
        await self.command(ctx, self.remove, person)

    @vc.command(name="transfer", **meta("vc transfer"))
    @app_commands.describe(person="The new owner")
    async def vc_transfer(self, ctx, person: discord.Member):
        await self.command(ctx, self.transfer, person)

    @vc.command(name="claim", **meta("vc claim"))
    async def vc_claim(self, ctx):
        room = ctx.author.voice.channel if ctx.author.voice else None
        owner_id = self.store.owner(room.id) if room else None
        if owner_id is None:
            await reply(ctx, "Voice Channel", "Join a member's voice channel first.", "warning")
        elif any(member.id == owner_id for member in room.members):
            await reply(ctx, "Voice Channel", "The owner is still here.", "warning")
        else:
            await self.allow(room, ctx.author)
            self.store.save_room(room.id, ctx.guild.id, ctx.author.id)
            await reply(ctx, "Voice Channel", "This channel is yours now.", "success")

    @vc.command(name="reset", **meta("vc reset"))
    async def vc_reset(self, ctx):
        self.store.reset_preferences(ctx.guild.id, ctx.author.id)
        await reply(ctx, "Voice Channel", "Your saved name and limit are cleared.", "success")

    # ---- Server setup

    @vc.command(name="setup", **meta("vc setup"))
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(channel="Existing voice channel to use (leave empty to create one)")
    async def vc_setup(self, ctx, channel: discord.VoiceChannel = None):
        permissions = ctx.guild.me.guild_permissions
        missing = [name.replace("_", " ").title() for name in BOT_NEEDS if not getattr(permissions, name)]
        if missing:
            await reply(ctx, "Voice Channel", f"I need these permissions first: {', '.join(missing)}.", "error")
            return
        await ctx.defer(ephemeral=True)
        channel = channel or await ctx.guild.create_voice_channel(HUB_NAME)
        if self.store.owner(channel.id):
            await reply(ctx, "Voice Channel", "A member's temporary channel can't be used.", "warning")
            return
        self.store.set_hub(ctx.guild.id, channel.id)
        await reply(ctx, "Voice Channel",
                    f"Done. Joining {channel.mention} now creates a personal channel.", "success")

    @vc.command(name="disable", **meta("vc disable"))
    @commands.has_permissions(manage_guild=True)
    async def vc_disable(self, ctx):
        self.store.set_hub(ctx.guild.id, None)
        await reply(ctx, "Voice Channel", "Personal channels are turned off.", "success")


async def setup(bot):
    await bot.add_cog(VoiceRooms(bot))
