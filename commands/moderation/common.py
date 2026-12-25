import asyncio
import re
import discord
from ..ui import make_embed


class ModerationTools:
    def setup_moderation(self, bot):
        self.bot = bot
        if not hasattr(bot, "_boomer_lock_tasks"):
            bot._boomer_lock_tasks = {}
            bot._boomer_lock_original_permissions = {}
        self.lock_tasks = bot._boomer_lock_tasks
        self.lock_original_permissions = bot._boomer_lock_original_permissions

    def prefix(self, ctx):
        if ctx.guild:
            return self.bot.prefixes.get(str(ctx.guild.id), self.bot.default_prefix)
        return self.bot.default_prefix

    def parse_duration(self, duration):
        match = re.fullmatch(r"(\d+)(s|m|h|d)", duration.lower())
        if not match:
            return None

        amount = int(match.group(1))
        unit = match.group(2)
        multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
        seconds = amount * multipliers[unit]
        return seconds if seconds > 0 else None

    def format_duration(self, seconds):
        units = [("d", 86400), ("h", 3600), ("m", 60), ("s", 1)]
        parts = []
        for suffix, size in units:
            amount, seconds = divmod(seconds, size)
            if amount:
                parts.append(f"{amount}{suffix}")
        return " ".join(parts) or "0s"

    def get_target_channel(self, ctx, argument=None):
        if not argument:
            return ctx.channel

        match = re.fullmatch(r"<#(\d+)>", argument)
        if match:
            channel = ctx.guild.get_channel(int(match.group(1)))
            return channel if isinstance(channel, discord.TextChannel) else None

        channel_name = argument.lstrip("#").lower()
        for channel in ctx.guild.text_channels:
            if channel.name.lower() == channel_name:
                return channel
        return None

    def cancel_lock_timer(self, channel_id):
        task = self.lock_tasks.pop(channel_id, None)
        if task and not task.done():
            task.cancel()

    async def temporary_permission(self, channel, permission, duration):
        channel_id = channel.id
        role = channel.guild.default_role

        if channel_id not in self.lock_original_permissions:
            self.lock_original_permissions[channel_id] = channel.overwrites_for(role).send_messages

        overwrite = channel.overwrites_for(role)
        overwrite.send_messages = permission
        await channel.set_permissions(
            role,
            overwrite=overwrite,
            reason="Temporary channel permission change"
        )

        self.cancel_lock_timer(channel_id)
        task = asyncio.create_task(
            self.restore_permission_after(
                channel, duration, self.lock_original_permissions[channel_id]
            )
        )
        self.lock_tasks[channel_id] = task

    async def restore_permission_after(self, channel, duration, original):
        channel_id = channel.id
        current_task = asyncio.current_task()

        try:
            await asyncio.sleep(duration)
            role = channel.guild.default_role
            overwrite = channel.overwrites_for(role)
            overwrite.send_messages = original

            await channel.set_permissions(
                role,
                overwrite=overwrite,
                reason="Temporary channel permission expired"
            )

            state = "locked" if original is False else "unlocked"
            embed = make_embed(
                type("TimerContext", (), {
                    "bot": self.bot,
                    "guild": channel.guild
                })(),
                "Temporary channel change expired",
                f"{channel.mention} has been **{state}** again. Its previous permission setting has been restored.",
                "info"
            )
            await channel.send(embed=embed)

        except asyncio.CancelledError:
            return
        except discord.HTTPException as error:
            print(f"Could not restore permissions in {channel.id}: {error}")
        finally:
            if self.lock_tasks.get(channel_id) is current_task:
                self.lock_tasks.pop(channel_id, None)
                self.lock_original_permissions.pop(channel_id, None)

    def parse_channel_duration_args(self, ctx, args):
        channel = ctx.channel
        duration = None
        channel_seen = False

        for argument in args:
            if argument.startswith("<#") or argument.startswith("#"):
                if channel_seen:
                    return None, None, "You can specify only one channel."
                channel = self.get_target_channel(ctx, argument)
                channel_seen = True
                if channel is None:
                    return None, None, "I couldn't find that text channel."
            else:
                if duration is not None:
                    return None, None, "You provided more than one duration."
                duration = argument

        return channel, duration, None
