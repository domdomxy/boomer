import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Unlock(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def unlock(self, ctx, *args):
        channel, duration, problem = self.parse_channel_duration_args(ctx, args)

        if problem:
            await ctx.send(embed=make_embed(ctx, "Cannot unlock channel", problem, "warning"))
            return

        if duration:
            seconds = self.parse_duration(duration)
            if seconds is None:
                await ctx.send(embed=make_embed(
                    ctx, "Invalid duration",
                    f"Use a duration such as `30s`, `10m`, `2h` or `1d`.\n"
                    f"Example: `{self.prefix(ctx)}unlock #general 5m`",
                    "warning"
                ))
                return

            await self.temporary_permission(channel, True, seconds)
            await ctx.send(embed=make_embed(
                ctx, "Channel unlocked temporarily",
                f"**Channel:** {channel.mention}\n"
                f"**Duration:** {self.format_duration(seconds)}\n"
                f"**Action:** The previous permission setting will be restored automatically.",
                "success"
            ))
            return

        self.cancel_lock_timer(channel.id)
        role = ctx.guild.default_role
        overwrite = channel.overwrites_for(role)
        overwrite.send_messages = None
        await channel.set_permissions(role, overwrite=overwrite, reason=f"Channel unlocked by {ctx.author}")
        self.lock_original_permissions.pop(channel.id, None)

        await ctx.send(embed=make_embed(
            ctx, "Channel unlocked",
            f"{channel.mention} has been unlocked. The @everyone send-message restriction has been removed.",
            "success"
        ))

    @discord.app_commands.command(name="unlock", description="Unlock a text channel, optionally for a set duration.")
    @discord.app_commands.guild_only()
    @discord.app_commands.checks.has_permissions(manage_channels=True)
    @discord.app_commands.checks.bot_has_permissions(manage_channels=True)
    async def unlock_slash(self, interaction: discord.Interaction, channel: discord.TextChannel = None, duration: str = None):
        target = channel or interaction.channel
        if duration:
            seconds = self.parse_duration(duration)
            if seconds is None:
                await interaction.response.send_message("Use a duration such as `30s`, `10m`, `2h` or `1d`.", ephemeral=True)
                return
            await self.temporary_permission(target, True, seconds)
            desc = f"{target.mention} is unlocked for **{self.format_duration(seconds)}**. Its previous permissions will be restored automatically."
        else:
            self.cancel_lock_timer(target.id)
            role = interaction.guild.default_role
            overwrite = target.overwrites_for(role)
            overwrite.send_messages = None
            await target.set_permissions(role, overwrite=overwrite, reason=f"Channel unlocked by {interaction.user}")
            self.lock_original_permissions.pop(target.id, None)
            desc = f"{target.mention} has been unlocked. The @everyone send-message restriction has been removed."
        await interaction.response.send_message(embed=discord.Embed(title="Channel unlocked", description=desc, color=discord.Color.green()), ephemeral=True)


Unlock.unlock.category = 'Moderation'
Unlock.unlock.usage = '[#channel] [duration]'
Unlock.unlock.help = 'Unlocks a text channel. Optionally restores its previous permission after a duration.'
Unlock.unlock.extras = {'permissions': 'Manage Channels', 'examples': ['{prefix}unlock #general', '{prefix}unlock #general 5m']}

async def setup(bot):
    await bot.add_cog(Unlock(bot))
