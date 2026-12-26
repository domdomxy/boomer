"""What every economy cog shares: wallets and the rules gate."""
import time

from discord.ext import commands

from core.quiet import Quiet, ignore
from core.ui import reply

from . import ranks
from .kitchen import coins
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
        self.quiet = Quiet()

    def cog_check(self, ctx):
        if ctx.guild is None or ctx.command.name in OPEN_COMMANDS:
            return True  # guild_only answers direct messages
        if not self.wallets.has_agreed(ctx.guild.id, ctx.author.id, RULES_VERSION):
            raise RulesPending()
        return True

    async def cog_command_error(self, ctx, error):
        if isinstance(getattr(error, "original", error), RulesPending):
            await self.ask_to_agree(ctx)

    def economy_level(self, ctx):
        return ranks.level_of(self.wallets.wallet(ctx.guild.id, ctx.author.id)["xp"])

    async def cog_before_invoke(self, ctx):
        if ctx.guild:
            ctx.economy_level = self.economy_level(ctx)

    async def cog_after_invoke(self, ctx):
        if ctx.guild:
            await self.announce_level(ctx, ctx.economy_level)

    async def announce_level(self, ctx, before):
        level = self.economy_level(ctx)
        if level > before:
            bonus = sum(range(before + 1, level + 1)) * ranks.LEVEL_BONUS
            await reply(ctx, "Economy level up",
                        f"{ctx.author.mention} reached **economy level {level}** and earned {coins(bonus)}.",
                        "success")

    async def ask_to_agree(self, ctx):
        view = AgreeView(self.wallets, ctx.author.id)
        view.message = await ctx.send("Agree to the rules to use the economy.",
                                      embed=rules_embed(ctx.bot, ctx.guild), view=view, ephemeral=True)

    async def attempt(self, ctx, action, *args):
        """Run a wallet action; a refusal is answered here and returns None."""
        try:
            return action(ctx.guild.id, *args)
        except EconomyError as error:
            options = {}
            if error.until:  # a cooldown notice goes away once the cooldown is over
                wait = max(1, error.until - time.time())
                key = (ctx.guild.id, ctx.author.id, ctx.command.qualified_name)
                if self.quiet.already_told(key, wait):
                    await ignore(ctx)
                    return None
                options["delete_after"] = wait
            await reply(ctx, "Noodles", str(error), "warning", **options)
            return None
