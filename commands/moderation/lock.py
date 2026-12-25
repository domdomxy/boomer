import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Lock(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def lock(self, ctx, *args):
        channel, duration, problem = self.parse_channel_duration_args(ctx, args)

        if problem:
            await ctx.send(embed=make_embed(ctx, "Cannot lock channel", problem, "warning"))
            return

        if duration:
            seconds = self.parse_duration(duration)
            if seconds is None:
                await ctx.send(embed=make_embed(
                    ctx, "Invalid duration",
                    f"Use a duration such as `30s`, `10m`, `2h` or `1d`.\n"
                    f"Example: `{self.prefix(ctx)}lock #general 5m`",
                    "warning"
                ))
                return

            await self.temporary_permission(channel, False, seconds)
            await ctx.send(embed=make_embed(
                ctx, "Channel locked temporarily",
                f"**Channel:** {channel.mention}\n"
                f"**Duration:** {self.format_duration(seconds)}\n"
                f"**Action:** The previous permission setting will be restored automatically.",
                "success"
            ))
            return

        self.cancel_lock_timer(channel.id)
        role = ctx.guild.default_role
        overwrite = channel.overwrites_for(role)
        overwrite.send_messages = False
        await channel.set_permissions(role, overwrite=overwrite, reason=f"Channel locked by {ctx.author}")
        self.lock_original_permissions.pop(channel.id, None)

        await ctx.send(embed=make_embed(
            ctx, "Channel locked",
            f"{channel.mention} has been locked. @everyone can no longer send messages.",
            "success"
        ))

    @discord.app_commands.command(name="lock", description="Lock a text channel, optionally for a set duration.")
    @discord.app_commands.guild_only()
    @discord.app_commands.checks.has_permissions(manage_channels=True)
    @discord.app_commands.checks.bot_has_permissions(manage_channels=True)
    async def lock_slash(self, interaction: discord.Interaction, channel: discord.TextChannel = None, duration: str = None):
        target = channel or interaction.channel
        if duration:
            seconds = self.parse_duration(duration)
            if seconds is None:
                await interaction.response.send_message("Use a duration such as `30s`, `10m`, `2h` or `1d`.", ephemeral=True)
                return
            await self.temporary_permission(target, False, seconds)
            desc = f"{target.mention} is locked for **{self.format_duration(seconds)}**. Its previous permissions will be restored automatically."
        else:
            self.cancel_lock_timer(target.id)
            role = interaction.guild.default_role
            overwrite = target.overwrites_for(role)
            overwrite.send_messages = False
            await target.set_permissions(role, overwrite=overwrite, reason=f"Channel locked by {interaction.user}")
            self.lock_original_permissions.pop(target.id, None)
            desc = f"{target.mention} has been locked. @everyone can no longer send messages."
        await interaction.response.send_message(embed=discord.Embed(title="Channel locked", description=desc, color=discord.Color.green()), ephemeral=True)


Lock.lock.category = 'Moderation'
Lock.lock.usage = '[#channel] [duration]'
Lock.lock.help = 'Locks a text channel. Optionally restores its previous permission after a duration.'
Lock.lock.extras = {'permissions': 'Manage Channels', 'examples': ['{prefix}lock #general', '{prefix}lock #general 5m']}

async def setup(bot):
    await bot.add_cog(Lock(bot))
