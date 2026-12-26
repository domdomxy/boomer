"""What every economy cog shares: wallets and the rules gate."""
from discord.ext import commands

from core.ui import reply

from .rules import RULES_VERSION, AgreeView, rules_embed
from .store import EconomyError, Wallets

# Commands that work without agreeing to the rules.
OPEN_COMMANDS = ("economyrules", "gift", "take")


class RulesPending(commands.CheckFailure):
    """The member hasn't agreed to the economy rules yet."""


class EconomyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.wallets = Wallets()

    def cog_check(self, ctx):
        if ctx.guild is None or ctx.command.name in OPEN_COMMANDS:
            return True  # guild_only answers direct messages
        if not self.wallets.has_agreed(ctx.guild.id, ctx.author.id, RULES_VERSION):
            raise RulesPending()
        return True

    async def cog_command_error(self, ctx, error):
        if isinstance(getattr(error, "original", error), RulesPending):
            await self.ask_to_agree(ctx)

    async def ask_to_agree(self, ctx):
        view = AgreeView(self.wallets, ctx.author.id)
        view.message = await ctx.send("Agree to the rules to use the economy.",
                                      embed=rules_embed(ctx.bot, ctx.guild), view=view, ephemeral=True)

    async def attempt(self, ctx, action, *args):
        """Run a wallet action; a refusal is answered here and returns None."""
        try:
            return action(ctx.guild.id, *args)
        except EconomyError as error:
            await reply(ctx, "Noodles", str(error), "warning")
            return None
