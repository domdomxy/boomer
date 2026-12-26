"""Noodles: claim daily, cook dishes, fill the recipe book and upgrade your stall."""
import time
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta
from ..levels.progression import calculate_level, progress_for
from . import kitchen
from .games import HUNT_WAIT
from .kitchen import coins
from .base import EconomyCog
from .rules import RULES_VERSION, rules_embed


class Economy(EconomyCog):
    @commands.hybrid_command(name="economyrules", aliases=["erules"], **meta("economyrules"))
    @commands.guild_only()
    async def economyrules(self, ctx):
        if self.wallets.has_agreed(ctx.guild.id, ctx.author.id, RULES_VERSION):
            await ctx.send(embed=rules_embed(ctx.bot, ctx.guild))
        else:
            await self.ask_to_agree(ctx)

    @commands.hybrid_command(name="daily", **meta("daily"))
    @commands.guild_only()
    async def daily(self, ctx):
        result = await self.attempt(ctx, self.wallets.daily, ctx.author.id, time.time())
        if result is None:
            return
        reward, streak, balance = result
        to_bonus = 7 - streak % 7
        await reply(ctx, "Daily bowl",
                    f"You claimed {coins(reward)}.\n"
                    f"**Streak:** {streak} day(s), weekly bonus in {to_bonus}\n"
                    f"**Balance:** {coins(balance)}", "brand")

    @commands.hybrid_command(name="cook", **meta("cook"))
    @commands.guild_only()
    async def cook(self, ctx):
        result = await self.attempt(ctx, self.wallets.cook, ctx.author.id, time.time())
        if result is None:
            return
        lines = [f"You cooked **{result['dish']}** ({result['rarity']}).",
                 f"**Earned:** {coins(result['pay'])}"]
        if result["new"]:
            lines.append(f"**New recipe:** {coins(result['bonus'])} bonus "
                         f"({result['found']}/{len(kitchen.DISHES)} found)")
        if result["goal"]:
            lines.append(f"**Daily goal done:** {coins(result['goal'])} bonus")
        lines += [f"**Balance:** {coins(result['balance'])}", f"**Next cook:** <t:{int(result['next']) + 1}:R>"]
        await reply(ctx, "Order up", "\n".join(lines), "brand")

    @commands.hybrid_command(name="balance", aliases=["bal", "noodles"], **meta("balance"))
    @commands.guild_only()
    async def balance(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        wallet = self.wallets.wallet(ctx.guild.id, member.id)
        upgrades = ", ".join(f"{kitchen.UPGRADES[key][0]} {level}"
                             for key, level in wallet["upgrades"].items()) or "None yet"
        place = self.wallets.place(ctx.guild.id, member.id)
        await reply(ctx, f"{member.display_name}'s stall",
                    f"**Balance:** {coins(wallet['balance'])}\n"
                    f"**Server rank:** {f'#{place}' if place else 'Unranked'}\n"
                    f"**Daily streak:** {wallet['streak']}\n"
                    f"**Recipes:** {len(wallet['dishes'])}/{len(kitchen.DISHES)}\n"
                    f"**Upgrades:** {upgrades}", "brand")

    @commands.hybrid_command(name="profile", aliases=["me"], **meta("profile"))
    @commands.guild_only()
    @app_commands.describe(member="Whose profile (yours if empty)")
    async def profile(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        wallet = self.wallets.wallet(ctx.guild.id, member.id)
        place = self.wallets.place(ctx.guild.id, member.id)
        embed = make_embed(ctx, f"{member.display_name}'s profile", None, "brand")
        embed.set_thumbnail(url=member.display_avatar.url)

        levels = self.bot.get_cog("Levels")
        if levels:
            xp = levels.store.total_xp(ctx.guild.id, member.id)
            level = calculate_level(xp)
            current, needed = progress_for(xp, level)
            embed.add_field(name="Level", value=f"**{level}** ({current:,}/{needed:,} XP)")
        embed.add_field(name="Balance", value=coins(wallet["balance"]))
        embed.add_field(name="Rich rank", value=f"#{place}" if place else "Unranked")
        embed.add_field(name="Daily streak", value=f"{wallet['streak']} day(s)")
        embed.add_field(name="Recipes", value=f"{len(wallet['dishes'])}/{len(kitchen.DISHES)}")
        left = wallet["uses"].get(wallet["weapon"])
        embed.add_field(name="Weapon", value=wallet["weapon"].title() + (f" ({left} hunts left)" if left else ""))
        upgrades = ", ".join(f"{kitchen.UPGRADES[key][0]} {level}" for key, level in wallet["upgrades"].items())
        embed.add_field(name="Upgrades", value=upgrades or "None yet", inline=False)
        trophies = ", ".join(f"{name} {count}" for name, count in wallet["trophies"].items())
        embed.add_field(name="Trophies", value=trophies or "None yet", inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="recipes", aliases=["book"], **meta("recipes"))
    @commands.guild_only()
    async def recipes(self, ctx):
        found = self.wallets.wallet(ctx.guild.id, ctx.author.id)["dishes"]
        lines = []
        for rarity in kitchen.RARITIES:
            dishes = [name if name in found else "???"
                      for name, kind in kitchen.DISHES.items() if kind == rarity]
            lines.append(f"**{rarity}:** {', '.join(dishes)}")
        lines.append(f"\nFill the book for a {coins(kitchen.BOOK_BONUS)} bonus.")
        await reply(ctx, f"Recipe book ({len(found)}/{len(kitchen.DISHES)})", "\n".join(lines), "brand")

    @commands.hybrid_command(name="shop", **meta("shop"))
    @commands.guild_only()
    async def shop(self, ctx):
        owned = self.wallets.wallet(ctx.guild.id, ctx.author.id)["upgrades"]
        lines = []
        for key, (name, effect, prices) in kitchen.UPGRADES.items():
            level = owned.get(key, 0)
            price = coins(prices[level]) if level < len(prices) else "maxed"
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
            await reply(ctx, "Upgraded", f"{name} is now level {level}. You have {coins(balance)} left.",
                        "success")

    @commands.hybrid_command(name="give", **meta("give"))
    @commands.guild_only()
    @app_commands.describe(member="Who gets the noodles", amount="How many")
    async def give(self, ctx, member: discord.Member, amount: int):
        if member.bot or member == ctx.author or amount < 1:
            await reply(ctx, "Noodles", "Give at least 1 noodle to another person, not a bot.", "warning")
            return
        if not self.wallets.has_agreed(ctx.guild.id, member.id, RULES_VERSION):
            await reply(ctx, "Noodles", f"{member.mention} hasn't agreed to the economy rules yet.", "warning")
            return
        balance = await self.attempt(ctx, self.wallets.give, ctx.author.id, member.id, amount)
        if balance is not None:
            await reply(ctx, "Noodles shared",
                        f"You gave {member.mention} {coins(amount)}. You have {coins(balance)} left.", "success")

    @commands.hybrid_command(name="rich", aliases=["richest"], **meta("rich"))
    @commands.guild_only()
    async def rich(self, ctx):
        rows = self.wallets.richest(ctx.guild.id)
        lines = [f"**{place}.** <@{user}>: {coins(balance)}" for place, (user, balance) in enumerate(rows, 1)]
        mine = self.wallets.place(ctx.guild.id, ctx.author.id)
        if mine and mine > len(rows):
            lines.append(f"\nYou are **#{mine}**.")
        await reply(ctx, "Richest stalls", "\n".join(lines) or "No noodles yet.", "brand")

    @commands.hybrid_command(name="cooldowns", aliases=["cd"], **meta("cooldowns"))
    @commands.guild_only()
    async def cooldowns(self, ctx):
        wallet = self.wallets.wallet(ctx.guild.id, ctx.author.id)
        now = time.time()

        def state(ready):
            return "ready now" if now >= ready else f"<t:{int(ready) + 1}:R>"

        await reply(ctx, "Cooldowns",
                    f"**Daily:** {state(wallet['daily_at'] + kitchen.DAILY_WAIT)}\n"
                    f"**Cook:** {state(wallet['cooked_at'] + kitchen.cook_wait(wallet['upgrades']))}\n"
                    f"**Deliver:** {state(wallet['delivered_at'] + kitchen.DELIVER_WAIT)}\n"
                    f"**Hunt:** {state(wallet['hunted_at'] + HUNT_WAIT)}\n"
                    f"**Daily goal:** {min(kitchen.goal_progress(wallet, now), kitchen.GOAL_COOKS)}"
                    f"/{kitchen.GOAL_COOKS} dishes cooked", "brand")

    @commands.hybrid_command(name="deliver", **meta("deliver"))
    @commands.guild_only()
    async def deliver(self, ctx):
        result = await self.attempt(ctx, self.wallets.deliver, ctx.author.id, time.time())
        if result:
            pay, balance = result
            await reply(ctx, "Delivery", f"You delivered an order and earned {coins(pay)}. "
                                         f"You now have {coins(balance)}.", "success")

    @commands.hybrid_command(name="coinflip", aliases=["cf"], **meta("coinflip"))
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.member)
    @app_commands.describe(bet="How many noodles to bet", guess="Heads or tails")
    async def coinflip(self, ctx, bet: int, guess: Literal["heads", "tails"] = "heads"):
        result = await self.attempt(ctx, self.wallets.coinflip, ctx.author.id, bet, guess)
        if result:
            side, won, balance = result
            await reply(ctx, "Coin flip", f"It's **{side}**. You {'won' if won else 'lost'} {coins(bet)} "
                                          f"and now have {coins(balance)}.", "success" if won else "info")

    async def change_balance(self, ctx, member, amount, sign):
        if member.bot or not 1 <= amount <= 1_000_000_000:
            await reply(ctx, "Noodles", "Pick a person and an amount from 1 to 1,000,000,000.", "warning")
            return
        balance = self.wallets.adjust(ctx.guild.id, member.id, sign * amount)
        action = f"Gave {coins(amount)} to" if sign > 0 else f"Took up to {coins(amount)} from"
        await reply(ctx, "Noodles", f"{action} {member.mention}. Balance: {coins(balance)}.", "success")

    @commands.hybrid_command(name="gift", hidden=True, **meta("gift"))
    @app_commands.default_permissions(administrator=True)
    @commands.guild_only()
    @commands.is_owner()
    async def gift(self, ctx, member: discord.Member, amount: int):
        await self.change_balance(ctx, member, amount, 1)

    @commands.hybrid_command(name="take", hidden=True, **meta("take"))
    @app_commands.default_permissions(administrator=True)
    @commands.guild_only()
    @commands.is_owner()
    async def take(self, ctx, member: discord.Member, amount: int):
        await self.change_balance(ctx, member, amount, -1)


async def setup(bot):
    await bot.add_cog(Economy(bot))
