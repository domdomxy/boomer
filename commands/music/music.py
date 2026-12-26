"""Play songs in a voice channel."""
import asyncio
import shutil
from collections import defaultdict

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import bot_name, reply

from ..catalog import meta
from .player import MAX_QUEUE, Player
from .queue_view import QueueView
from .source import SongError, find_track

ALONE_TIMEOUT = 60  # seconds with no listeners before leaving


class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.players = {}  # guild id -> Player
        self.locks = defaultdict(asyncio.Lock)

    async def cog_unload(self):
        for player in list(self.players.values()):
            await player.close()

    async def get_player(self, ctx, channel):
        """The server's player, joining the caller's channel if needed."""
        async with self.locks[ctx.guild.id]:
            player = self.players.get(ctx.guild.id)
            if player:
                return player
            tts = self.bot.get_cog("TTS")
            if tts:  # only one voice connection per server, and music takes it over
                await tts.release(ctx.guild.id)
            if ctx.guild.voice_client:  # leftover from a dropped connection
                await ctx.guild.voice_client.disconnect(force=True)
            voice = await channel.connect(self_deaf=True)
            player = Player(self.bot, voice, ctx.channel,
                            lambda: self.players.pop(ctx.guild.id, None))
            self.players[ctx.guild.id] = player
            return player

    async def active_player(self, ctx):
        """The player, only if something is on and the caller is listening."""
        player = self.players.get(ctx.guild.id)
        if player is None:
            await reply(ctx, "Nothing playing", "I'm not playing anything right now.", "warning")
        elif not (ctx.author.guild_permissions.move_members  # moderators can step in from anywhere
                  or (ctx.author.voice and ctx.author.voice.channel == player.voice.channel)):
            await reply(ctx, "Join my channel",
                        f"Join {player.voice.channel.mention} to control the music.", "warning")
        else:
            return player
        return None

    @commands.hybrid_command(name="play", aliases=["p"], **meta("play"))
    @commands.guild_only()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @app_commands.describe(query="Song name, or a YouTube / SoundCloud link")
    async def play(self, ctx, *, query: str):
        if not ctx.author.voice:
            await reply(ctx, "Join a voice channel", "Join a voice channel first.", "warning")
            return
        channel = ctx.author.voice.channel
        player = self.players.get(ctx.guild.id)
        if player and player.voice.channel != channel:
            await reply(ctx, "Already in use",
                        f"I'm playing in {player.voice.channel.mention}.", "warning")
            return
        permissions = channel.permissions_for(ctx.guild.me)
        if not (permissions.connect and permissions.speak):
            await reply(ctx, f"{bot_name(ctx.bot, ctx.guild)} needs more permissions",
                        f"I need **Connect** and **Speak** in {channel.mention}.", "error")
            return
        if not shutil.which("ffmpeg"):
            await reply(ctx, "FFmpeg is missing",
                        "Install FFmpeg on the computer running the bot, then restart it.", "error")
            return

        await ctx.defer(ephemeral=True)
        # Search while joining, so the two waits overlap.
        search = asyncio.create_task(find_track(query, ctx.author.display_name))
        try:
            player = await self.get_player(ctx, channel)
            track = await search
        except SongError as error:
            player = self.players.get(ctx.guild.id)
            if player and not (player.current or player.queue):
                await player.close()  # nothing to play, so don't linger
            await reply(ctx, "Can't play that", str(error), "warning")
            return
        except (discord.ClientException, asyncio.TimeoutError, RuntimeError) as error:
            search.cancel()
            print(f"Voice connection failed: {error}")
            await reply(ctx, "Couldn't join",
                        "I couldn't connect to the voice channel. Check the bot's terminal.", "error")
            return

        if self.players.get(ctx.guild.id) is not player:  # stopped while searching
            await reply(ctx, "Cancelled", "The player was stopped before the song loaded.", "warning")
            return
        if len(player.queue) >= MAX_QUEUE:
            await reply(ctx, "Queue full", f"The queue holds {MAX_QUEUE} songs.", "warning")
            return
        player.channel = ctx.channel
        player.add(track)
        await reply(ctx, "Added to the queue", f"Added to the queue: {track.link} `{track.length}`", "success")

    @commands.hybrid_command(name="pause", **meta("pause"))
    @commands.guild_only()
    async def pause(self, ctx):
        player = await self.active_player(ctx)
        if not player:
            return
        if player.voice.is_paused():
            await reply(ctx, "Already paused", "The music is already paused.", "warning")
            return
        if not player.voice.is_playing():
            await reply(ctx, "Nothing to pause", "No song is playing right now.", "warning")
            return
        player.voice.pause()
        await reply(ctx, "Paused", f"Paused. Use `{ctx.prefix}resume` to continue.")

    @commands.hybrid_command(name="resume", aliases=["unpause"], **meta("resume"))
    @commands.guild_only()
    async def resume(self, ctx):
        player = await self.active_player(ctx)
        if not player:
            return
        if not player.voice.is_paused():
            await reply(ctx, "Not paused", "There's nothing to resume.", "warning")
            return
        player.voice.resume()
        await reply(ctx, "Resumed", "Resumed the music.", "success")

    @commands.hybrid_command(name="skip", aliases=["s"], **meta("skip"))
    @commands.guild_only()
    async def skip(self, ctx):
        player = await self.active_player(ctx)
        if not player:
            return
        if player.skip():
            await reply(ctx, "Skipped", "Skipped.", "success")
        else:
            await reply(ctx, "Nothing to skip", "No song is playing yet.", "warning")

    @commands.hybrid_command(name="stop", aliases=["leave", "dc"], **meta("stop"))
    @commands.guild_only()
    async def stop(self, ctx):
        player = await self.active_player(ctx)
        if player:
            await player.close()
            await reply(ctx, "Stopped", "Cleared the queue and left the channel.", "success")

    @commands.hybrid_command(name="queue", aliases=["q", "np"], **meta("queue"))
    @commands.guild_only()
    async def show_queue(self, ctx):
        player = self.players.get(ctx.guild.id)
        if not player or not (player.current or player.queue):
            await reply(ctx, "Queue", "The queue is empty.")
            return
        view = QueueView(self.bot, ctx.guild, self.players, ctx.author.id)
        view.message = await ctx.send(embed=view.make_embed(), view=view)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        player = self.players.get(member.guild.id)
        if not player:
            return
        if member.id == self.bot.user.id and after.channel is None:  # disconnected by someone
            await player.close()
            return
        if before.channel == after.channel or any(not m.bot for m in player.voice.channel.members):
            return
        await asyncio.sleep(ALONE_TIMEOUT)
        if (self.players.get(member.guild.id) is player
                and not any(not m.bot for m in player.voice.channel.members)):
            await player.close()


async def setup(bot):
    await bot.add_cog(Music(bot))
