
from discord.ext import commands


class Prefix(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # !prefix
    @commands.command()
    @commands.guild_only()
    async def prefix(self, ctx, action=None, new_prefix=None):

        guild_id = str(ctx.guild.id)

        # Display current prefix
        if action is None:
            current = self.bot.prefixes.get(
                guild_id,
                self.bot.default_prefix
            )

            await ctx.send(f"Current prefix: `{current}`")
            return

        # Only administrators can change the prefix
        if not ctx.author.guild_permissions.administrator:
            await ctx.send(
                "❌ Only administrators can change the prefix."
            )
            return

        # Validate command format
        if action.lower() != "set" or new_prefix is None:
            await ctx.send(
                "Usage: `!prefix set <new_prefix>`"
            )
            return

        # Validate new prefix
        if (
            len(new_prefix) > 5
            or len(new_prefix) < 1
            or any(char.isspace() for char in new_prefix)
        ):
            await ctx.send(
                "❌ Prefix must contain between 1 and 5 "
                "characters, without spaces."
            )
            return

        # Save new prefix
        self.bot.prefixes[guild_id] = new_prefix
        self.bot.save_prefixes()

        await ctx.send(
            f"✅ Prefix successfully changed to `{new_prefix}`"
        )


async def setup(bot):
    await bot.add_cog(Prefix(bot))
