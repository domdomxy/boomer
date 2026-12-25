import datetime
import discord
from discord.ext import commands
from ..ui import make_embed
from .common import ModerationTools


class Cooldown(ModerationTools, commands.Cog):
    def __init__(self, bot):
        self.setup_moderation(bot)

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def cooldown(self, ctx, action=None, *args):
        channel = ctx.channel

        # Also allow: !cooldown #general
        if action and (action.startswith("<#") or action.startswith("#")):
            channel = self.get_target_channel(ctx, action)
            action = None

        if args and (args[0].startswith("<#") or args[0].startswith("#")):
            channel = self.get_target_channel(ctx, args[0])
            args = args[1:]

        if channel is None:
            await ctx.send(embed=make_embed(
                ctx, "Channel not found",
                "I couldn't find that text channel. Check the channel name or mention.",
                "error"
            ))
            return

        if action is None:
            delay = channel.slowmode_delay
            await ctx.send(embed=make_embed(
                ctx,
                "Slowmode status",
                f"**Channel:** {channel.mention}\n"
                f"**Current slowmode:** {'Disabled' if delay == 0 else self.format_duration(delay)}",
                "info"
            ))
            return

        if action.lower() == "reset" and not args:
            await channel.edit(slowmode_delay=0)
            await ctx.send(embed=make_embed(
                ctx, "Slowmode disabled",
                f"Slowmode has been disabled in {channel.mention}.",
                "success"
            ))
            return

        if action.lower() == "set" and len(args) == 1:
            seconds = self.parse_duration(args[0])
            if seconds is None or seconds > 21600:
                await ctx.send(embed=make_embed(
                    ctx, "Invalid slowmode duration",
                    "Choose a duration between **1 second and 6 hours**.\n"
                    f"Example: `{self.prefix(ctx)}cooldown set 30s`",
                    "warning"
                ))
                return

            await channel.edit(slowmode_delay=seconds)
            await ctx.send(embed=make_embed(
                ctx, "Slowmode updated",
                f"**Channel:** {channel.mention}\n"
                f"**New slowmode:** {self.format_duration(seconds)}",
                "success"
            ))
            return

        await ctx.send(embed=make_embed(
            ctx,
            "Incorrect command usage",
            f"**Check slowmode:** `{self.prefix(ctx)}cooldown [#channel]`\n"
            f"**Set slowmode:** `{self.prefix(ctx)}cooldown set [#channel] 30s`\n"
            f"**Reset slowmode:** `{self.prefix(ctx)}cooldown reset [#channel]`",
            "warning"
        ))

    @discord.app_commands.command(name="cooldown", description="Check, set, or reset a channel’s slowmode.")
    @discord.app_commands.guild_only()
    @discord.app_commands.checks.has_permissions(manage_channels=True)
    @discord.app_commands.checks.bot_has_permissions(manage_channels=True)
    @discord.app_commands.describe(action="Choose status, set, or reset", channel="The channel to edit (defaults to this channel)", duration="Slowmode duration, such as 30s or 5m")
    @discord.app_commands.choices(action=[discord.app_commands.Choice(name="Status", value="status"), discord.app_commands.Choice(name="Set", value="set"), discord.app_commands.Choice(name="Reset", value="reset")])
    async def cooldown_slash(self, interaction: discord.Interaction, action: discord.app_commands.Choice[str], channel: discord.TextChannel = None, duration: str = None):
        target = channel or interaction.channel
        if action.value == "status":
            delay = target.slowmode_delay
            text = "Disabled" if delay == 0 else self.format_duration(delay)
            title, desc, color = "Slowmode status", f"**Channel:** {target.mention}\n**Current slowmode:** {text}", discord.Color.blurple()
        elif action.value == "reset":
            await target.edit(slowmode_delay=0)
            title, desc, color = "Slowmode disabled", f"Slowmode has been disabled in {target.mention}.", discord.Color.green()
        else:
            seconds = self.parse_duration(duration or "")
            if seconds is None or seconds > 21600:
                await interaction.response.send_message("Choose a duration between 1 second and 6 hours, for example `30s` or `5m`.", ephemeral=True)
                return
            await target.edit(slowmode_delay=seconds)
            title, desc, color = "Slowmode updated", f"**Channel:** {target.mention}\n**New slowmode:** {self.format_duration(seconds)}", discord.Color.green()
        await interaction.response.send_message(embed=discord.Embed(title=title, description=desc, color=color), ephemeral=True)


Cooldown.cooldown.category = 'Moderation'
Cooldown.cooldown.usage = '[#channel] | set [#channel] <duration> | reset [#channel]'
Cooldown.cooldown.help = 'Checks, sets or resets a channel slowmode cooldown.'
Cooldown.cooldown.extras = {'permissions': 'Manage Channels', 'examples': ['{prefix}cooldown', '{prefix}cooldown set #general 30s', '{prefix}cooldown reset #general']}

async def setup(bot):
    await bot.add_cog(Cooldown(bot))
