"""Noodles: claim daily, cook dishes, fill the recipe book and upgrade your stall."""
import time
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import reply

from ..catalog import meta
from . import kitchen
from .store import EconomyError, Wallets


class Economy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.wallets = Wallets()

    async def attempt(self, ctx, action, *args):
        """Run a wallet action; a refusal is answered here and returns None."""
        try:
            return action(ctx.guild.id, *args)
        except EconomyError as error:
            await reply(ctx, "Noodles", str(error), "warning")
            return None

    @commands.hybrid_command(name="daily", **meta("daily"))
    @commands.guild_only()
    async def daily(self, ctx):
        result = await self.attempt(ctx, self.wallets.daily, ctx.author.id, time.time())
        if result is None:
            return
        reward, streak, balance = result
        to_bonus = 7 - streak % 7
        await reply(ctx, "Daily bowl",
                    f"You claimed **{reward:,} noodles**.\n"
                    f"**Streak:** {streak} day(s), weekly bonus in {to_bonus}\n"
                    f"**Balance:** {balance:,}", "brand")

    @commands.hybrid_command(name="cook", **meta("cook"))
    @commands.guild_only()
    async def cook(self, ctx):
        result = await self.attempt(ctx, self.wallets.cook, ctx.author.id, time.time())
        if result is None:
            return
        lines = [f"You cooked **{result['dish']}** ({result['rarity']}).",
                 f"**Earned:** {result['pay']:,} noodles"]
        if result["new"]:
            lines.append(f"**New recipe:** +{result['bonus']:,} bonus "
                         f"({result['found']}/{len(kitchen.DISHES)} found)")
        lines += [f"**Balance:** {result['balance']:,}", f"**Next cook:** <t:{int(result['next']) + 1}:R>"]
        await reply(ctx, "Order up", "\n".join(lines), "brand")

    @commands.hybrid_command(name="balance", aliases=["bal", "noodles"], **meta("balance"))
    @commands.guild_only()
    async def balance(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        wallet = self.wallets.wallet(ctx.guild.id, member.id)
        upgrades = ", ".join(f"{kitchen.UPGRADES[key][0]} {level}"
                             for key, level in wallet["upgrades"].items()) or "None yet"
        await reply(ctx, f"{member.display_name}'s stall",
                    f"**Noodles:** {wallet['balance']:,}\n"
                    f"**Daily streak:** {wallet['streak']}\n"
                    f"**Recipes:** {len(wallet['dishes'])}/{len(kitchen.DISHES)}\n"
                    f"**Upgrades:** {upgrades}", "brand")

    @commands.hybrid_command(name="recipes", aliases=["book"], **meta("recipes"))
    @commands.guild_only()
    async def recipes(self, ctx):
        found = self.wallets.wallet(ctx.guild.id, ctx.author.id)["dishes"]
        lines = []
        for rarity in kitchen.RARITIES:
            dishes = [name if name in found else "???"
                      for name, kind in kitchen.DISHES.items() if kind == rarity]
            lines.append(f"**{rarity}:** {', '.join(dishes)}")
        lines.append(f"\nFill the book for a **{kitchen.BOOK_BONUS:,} noodle** bonus.")
        await reply(ctx, f"Recipe book ({len(found)}/{len(kitchen.DISHES)})", "\n".join(lines), "brand")

    @commands.hybrid_command(name="shop", **meta("shop"))
    @commands.guild_only()
    async def shop(self, ctx):
        owned = self.wallets.wallet(ctx.guild.id, ctx.author.id)["upgrades"]
        lines = []
        for key, (name, effect, prices) in kitchen.UPGRADES.items():
            level = owned.get(key, 0)
            price = f"{prices[level]:,} noodles" if level < len(prices) else "maxed"
            lines.append(f"**{name}** (`{key}`) level {level}/{len(prices)}\n{effect}, {price}")
        lines.append(f"\nBuy with `{self.bot.prefixes.get(ctx.guild)}buy <item>`.")
        await reply(ctx, "Stall upgrades", "\n".join(lines), "brand")

    @commands.hybrid_command(name="buy", **meta("buy"))
    @commands.guild_only()
    @app_commands.describe(item="Upgrade to buy")
    async def buy(self, ctx, item: Literal["pot", "stove", "chopsticks"]):
        result = await self.attempt(ctx, self.wallets.buy, ctx.author.id, item)
        if result:
            name, level, balance = result
            await reply(ctx, "Upgraded", f"{name} is now level {level}. You have {balance:,} noodles left.",
                        "success")

    @commands.hybrid_command(name="give", **meta("give"))
    @commands.guild_only()
    @app_commands.describe(member="Who gets the noodles", amount="How many")
    async def give(self, ctx, member: discord.Member, amount: int):
        if member.bot or member == ctx.author or amount < 1:
            await reply(ctx, "Noodles", "Give at least 1 noodle to another person, not a bot.", "warning")
            return
        balance = await self.attempt(ctx, self.wallets.give, ctx.author.id, member.id, amount)
        if balance is not None:
            await reply(ctx, "Noodles shared",
                        f"You gave {member.mention} {amount:,} noodles. You have {balance:,} left.", "success")

    @commands.hybrid_command(name="rich", aliases=["richest"], **meta("rich"))
    @commands.guild_only()
    async def rich(self, ctx):
        rows = self.wallets.richest(ctx.guild.id)
        lines = [f"**{place}.** <@{user}>: {balance:,}" for place, (user, balance) in enumerate(rows, 1)]
        await reply(ctx, "Richest stalls", "\n".join(lines) or f"No noodles yet.", "brand")


async def setup(bot):
    await bot.add_cog(Economy(bot))
