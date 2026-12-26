"""Text to speech: speak a message, read a channel aloud, and change the settings."""
import asyncio
import shutil
from collections import defaultdict
from typing import Union

import discord
from discord import app_commands
from discord.ext import commands

from core.config import TTS_DATABASE
from core.ui import bot_name, reply

from ..catalog import meta
from .session import Line, Session
from .speech import clean, voice_names
from .storage import SpeechStore

COOLDOWN = 3  # seconds between "say" commands


def has_listeners(channel):
    return any(not member.bot for member in channel.members)


class TextToSpeech(commands.Cog, name="TTS"):
    def __init__(self, bot):
        self.bot = bot
        self.store = SpeechStore(TTS_DATABASE)
        self.sessions = {}  # guild id -> Session
        self.locks = defaultdict(asyncio.Lock)
        # guild id -> voice channel where someone made the bot leave; no auto-join until it empties
        self.dismissed = {}

    async def cog_unload(self):
        for session in list(self.sessions.values()):
            await session.close()

    def cog_check(self, ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    # ---- Voice connection

    async def release(self, guild_id):
        """Leave the voice channel so another feature (music) can use it."""
        session = self.sessions.get(guild_id)
        if session:
            await session.close()

    async def connect(self, channel):
        """Join a voice channel and start its session."""
        guild_id = channel.guild.id
        voice = await channel.connect(self_deaf=True)
        session = Session(voice, lambda: self.sessions.pop(guild_id, None))
        self.sessions[guild_id] = session
        self.dismissed.pop(guild_id, None)
        return session

    async def auto_join(self, channel):
        """Join without being asked, if nothing stands in the way. Returns the session."""
        guild = channel.guild
        async with self.locks[guild.id]:
            session = self.sessions.get(guild.id)
            if session:
                return session if session.voice.channel == channel else None

            music = self.bot.get_cog("Music")
            permissions = channel.permissions_for(guild.me)
            if (not self.store.server(guild.id).enabled
                    or self.dismissed.get(guild.id) == channel.id
                    or (music and guild.id in music.players)
                    or guild.voice_client  # busy connecting or playing for another feature
                    or not has_listeners(channel)
                    or not (permissions.connect and permissions.speak)
                    or not shutil.which("ffmpeg")):
                return None
            try:
                return await self.connect(channel)
            except (discord.ClientException, asyncio.TimeoutError, RuntimeError) as error:
                print(f"Automatic voice join failed: {error}")
                return None

    async def join_set_channel(self, guild):
        """If the set channel is a voice channel with people in it, join it."""
        channel = guild.get_channel(self.store.server(guild.id).channel_id or 0)
        if isinstance(channel, discord.VoiceChannel):
            await self.auto_join(channel)

    async def join_caller(self, ctx):
        """The session in the caller's channel, or None after explaining why not."""
        if not ctx.author.voice:
            await reply(ctx, "Join a voice channel", "Join a voice channel first.", "warning")
            return None
        channel = ctx.author.voice.channel
        music = self.bot.get_cog("Music")
        permissions = channel.permissions_for(ctx.guild.me)

        async with self.locks[ctx.guild.id]:
            session = self.sessions.get(ctx.guild.id)
            if music and ctx.guild.id in music.players:
                problem = ("Music is playing", f"Music is playing. Use `{ctx.prefix}stop` first, then try again.")
            elif session and session.voice.channel != channel:
                problem = ("Already in use", f"I'm speaking in {session.voice.channel.mention}.")
            elif session:
                self.dismissed.pop(ctx.guild.id, None)
                return session
            elif not (permissions.connect and permissions.speak):
                problem = (f"{bot_name(ctx.bot, ctx.guild)} needs more permissions",
                           f"I need **Connect** and **Speak** in {channel.mention}.")
            elif not shutil.which("ffmpeg"):
                problem = ("FFmpeg is missing", "Install FFmpeg on the computer running the bot.")
            else:
                if ctx.guild.voice_client:  # leftover from a dropped connection
                    await ctx.guild.voice_client.disconnect(force=True)
                try:
                    return await self.connect(channel)
                except (discord.ClientException, asyncio.TimeoutError, RuntimeError) as error:
                    print(f"Voice connection failed: {error}")
                    problem = ("Couldn't join", "I couldn't connect to the voice channel.")

        await reply(ctx, *problem, "warning")
        return None

    async def controlled_session(self, ctx):
        """The session, only if the caller may control it."""
        session = self.sessions.get(ctx.guild.id)
        if session is None:
            await reply(ctx, "Not connected", "I'm not speaking anywhere right now.", "warning")
        elif not (ctx.author.guild_permissions.move_members
                  or (ctx.author.voice and ctx.author.voice.channel == session.voice.channel)):
            await reply(ctx, "Join my channel",
                        f"Join {session.voice.channel.mention} to control me.", "warning")
        else:
            return session
        return None

    def make_line(self, member, text):
        """Apply the member's settings, falling back to the server's voice."""
        user = self.store.user(member.id)
        voice = user.voice or self.store.server(member.guild.id).voice
        return Line(text, voice, user.speed, user.pitch)

    # ---- Speaking

    @commands.hybrid_group(name="tts", aliases=["say"], fallback="say", invoke_without_command=True, **meta("tts"))
    @commands.cooldown(1, COOLDOWN, commands.BucketType.user)
    @app_commands.describe(text="What to say")
    async def tts(self, ctx, *, text: str = None):
        server = self.store.server(ctx.guild.id)
        if not server.enabled:
            await reply(ctx, "Text to speech is off", "An administrator turned text to speech off here.", "warning")
            return
        if not text:
            await reply(ctx, "Text required", f"Add something to say, such as `{ctx.prefix}tts Hello everyone`.", "warning")
            return

        await ctx.defer(ephemeral=True)
        session = await self.join_caller(ctx)
        if session is None:
            return
        text = await commands.clean_content().convert(ctx, text)  # names instead of raw mentions
        spoken = clean(text, server.max_length)
        if session.add(self.make_line(ctx.author, spoken)):
            await reply(ctx, "Speaking", f"Saying: {spoken}", "success")
        else:
            await reply(ctx, "Queue full", "The queue is full. Wait for me to finish a few lines.", "warning")

    @tts.command(name="join", **meta("tts join"))
    async def join(self, ctx):
        await ctx.defer(ephemeral=True)
        session = await self.join_caller(ctx)
        if session:
            await reply(ctx, "Joined", f"Ready to speak in {session.voice.channel.mention}.", "success")

    @tts.command(name="leave", **meta("tts leave"))
    async def leave(self, ctx):
        session = await self.controlled_session(ctx)
        if session:
            self.dismissed[ctx.guild.id] = session.voice.channel.id
            await session.close()
            await reply(ctx, "Left", "I left the voice channel.", "success")

    @tts.command(name="skip", **meta("tts skip"))
    async def skip(self, ctx):
        session = await self.controlled_session(ctx)
        if session:
            skipped = session.skip()
            await reply(ctx, "Skipped" if skipped else "Nothing to skip",
                        "Skipped that line." if skipped else "I'm not saying anything.",
                        "success" if skipped else "warning")

    # ---- Automatic joining, reading and leaving

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            await self.join_set_channel(guild)

    @commands.Cog.listener()
    async def on_message(self, message):
        """Read the set channel aloud, joining the author's voice channel if needed."""
        if message.guild is None or message.author.bot or self.bot.blacklist.blocks(message.author):
            return
        server = self.store.server(message.guild.id)
        if not server.enabled or message.channel.id != server.channel_id:
            return
        author_voice = message.author.voice
        if not author_voice or not author_voice.channel:
            return
        if (await self.bot.get_context(message)).prefix is not None:  # a command, or meant as one
            return
        text = clean(message.clean_content, server.max_length)
        if not text:
            return

        session = self.sessions.get(message.guild.id)
        if session is None:
            # A set voice channel is only joined itself; a text channel follows the author.
            if isinstance(message.channel, discord.VoiceChannel) and author_voice.channel != message.channel:
                return
            session = await self.auto_join(author_voice.channel)
        if session is None or session.voice.channel != author_voice.channel:
            return

        if server.say_names:
            text = f"{message.author.display_name} says: {text}"
        session.add(self.make_line(message.author, text))

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if before.channel == after.channel:  # only mute, deafen and the like
            return
        guild_id = member.guild.id
        session = self.sessions.get(guild_id)

        # A channel that emptied may be auto-joined again next time.
        if (before.channel and self.dismissed.get(guild_id) == before.channel.id
                and not has_listeners(before.channel)):
            del self.dismissed[guild_id]

        if member.id == self.bot.user.id:
            if session and after.channel is None:  # disconnected by a moderator
                self.dismissed[guild_id] = before.channel.id
                await session.close()
            elif session and not has_listeners(after.channel):  # moved to an empty channel
                await session.close()
            return

        if session and not has_listeners(session.voice.channel):
            await session.close()
        if after.channel and after.channel.id == self.store.server(guild_id).channel_id:
            await self.auto_join(after.channel)

    # ---- Personal settings

    @tts.command(name="voice", **meta("tts voice"))
    @app_commands.describe(name="Voice name, such as ar-TN-HediNeural or fr-FR-DeniseNeural")
    async def voice(self, ctx, name: str):
        chosen = await self.find_voice(ctx, name)
        if chosen:
            self.store.set_user(ctx.author.id, "voice", chosen)
            await reply(ctx, "Voice saved", f"I'll read your messages with `{chosen}`.", "success")

    @tts.command(name="voices", **meta("tts voices"))
    @app_commands.describe(language="Language code, such as en, fr, ar or ar-TN")
    async def voices(self, ctx, language: str = "en-US"):
        await ctx.defer(ephemeral=True)
        matches = [n for n in await voice_names() if n.lower().startswith(language.lower())]
        listed = "\n".join(f"`{n}`" for n in matches[:40]) or "No voice matches that language code."
        await reply(ctx, f"Voices for {language} ({len(matches)})", listed, "brand")

    @tts.command(name="speed", **meta("tts speed"))
    @app_commands.describe(percent="-50 (slower) to 100 (faster), 0 is normal")
    async def speed(self, ctx, percent: commands.Range[int, -50, 100]):
        self.store.set_user(ctx.author.id, "speed", percent)
        await reply(ctx, "Speed saved", f"Your speaking speed is now `{percent:+d}%`.", "success")

    @tts.command(name="pitch", **meta("tts pitch"))
    @app_commands.describe(hertz="-50 (deeper) to 50 (higher), 0 is normal")
    async def pitch(self, ctx, hertz: commands.Range[int, -50, 50]):
        self.store.set_user(ctx.author.id, "pitch", hertz)
        await reply(ctx, "Pitch saved", f"Your pitch is now `{hertz:+d} Hz`.", "success")

    @tts.command(name="reset", **meta("tts reset"))
    async def reset(self, ctx):
        self.store.reset_user(ctx.author.id)
        await reply(ctx, "Settings reset", "Your voice, speed and pitch are back to default.", "success")

    @tts.command(name="settings", **meta("tts settings"))
    async def settings(self, ctx):
        user = self.store.user(ctx.author.id)
        server = self.store.server(ctx.guild.id)
        channel = f"<#{server.channel_id}>" if server.channel_id else "Off"
        await reply(
            ctx, "Text to Speech Settings",
            f"**Yours**\nVoice: `{user.voice or 'server default'}`\n"
            f"Speed: `{user.speed:+d}%`\nPitch: `{user.pitch:+d} Hz`\n\n"
            f"**This server**\nEnabled: {'Yes' if server.enabled else 'No'}\n"
            f"Read aloud channel: {channel}\nMaximum length: {server.max_length} characters\n"
            f"Say names: {'Yes' if server.say_names else 'No'}\nDefault voice: `{server.voice}`",
            "brand",
        )

    # ---- Server settings

    async def save_server(self, ctx, column, value, confirmation):
        self.store.set_server(ctx.guild.id, column, value)
        await reply(ctx, "Server setting saved", confirmation, "success")

    @tts.command(name="channel", **meta("tts channel"))
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(channel="Channel to read aloud (leave empty to turn off)")
    async def channel(self, ctx, channel: Union[discord.TextChannel, discord.VoiceChannel] = None):
        if channel is None:
            confirmation = "I no longer read any channel aloud."
        elif isinstance(channel, discord.VoiceChannel):
            confirmation = f"I'll join {channel.mention} when someone is in it, and read its chat aloud."
        else:
            confirmation = f"I'll join you when you write in {channel.mention} from a voice channel."
        await self.save_server(ctx, "channel_id", channel.id if channel else None, confirmation)
        await self.join_set_channel(ctx.guild)

    @tts.command(name="maxlength", **meta("tts maxlength"))
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(characters="20 to 500")
    async def maxlength(self, ctx, characters: commands.Range[int, 20, 500]):
        await self.save_server(ctx, "max_length", characters,
                               f"Messages are cut after {characters} characters.")

    @tts.command(name="names", **meta("tts names"))
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(enabled="Say who wrote each message read aloud")
    async def names(self, ctx, enabled: bool):
        await self.save_server(ctx, "say_names", int(enabled),
                               f"Saying names is now {'on' if enabled else 'off'}.")

    @tts.command(name="toggle", **meta("tts toggle"))
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(enabled="Allow text to speech in this server")
    async def toggle(self, ctx, enabled: bool):
        if not enabled:
            await self.release(ctx.guild.id)
        await self.save_server(ctx, "enabled", int(enabled),
                               f"Text to speech is now {'on' if enabled else 'off'}.")
        if enabled:
            await self.join_set_channel(ctx.guild)

    @tts.command(name="defaultvoice", **meta("tts defaultvoice"))
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(name="Voice for members who haven't chosen one")
    async def defaultvoice(self, ctx, name: str):
        chosen = await self.find_voice(ctx, name)
        if chosen:
            await self.save_server(ctx, "default_voice", chosen, f"The server voice is now `{chosen}`.")

    # ---- Voice names

    async def find_voice(self, ctx, name):
        """The exact voice name, or None after telling the caller it doesn't exist."""
        await ctx.defer(ephemeral=True)
        for voice in await voice_names():
            if voice.lower() == name.lower():
                return voice
        await reply(ctx, "Unknown voice",
                    f"Use `{ctx.prefix}tts voices <language>` to see the names.", "warning")
        return None

    @voice.autocomplete("name")
    @defaultvoice.autocomplete("name")
    async def voice_autocomplete(self, interaction, current: str):
        current = current.lower()
        return [app_commands.Choice(name=name, value=name)
                for name in await voice_names() if current in name.lower()][:25]


async def setup(bot):
    await bot.add_cog(TextToSpeech(bot))
