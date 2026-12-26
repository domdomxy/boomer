"""Noodles: claim daily, cook dishes, fill the recipe book and upgrade your stall."""
import time
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta
from . import kitchen, ranks
from .kitchen import coins
from .base import EconomyCog
from .confirm import confirm
from .profile import open_profile
from .shop import ShopView, offers, purchase
from .tabs import send_tabs
from .store import EconomyError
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
                    f"**Global rank:** {f'#{place}' if place else 'Unranked'}\n"
                    f"**Daily streak:** {wallet['streak']}\n"
                    f"**Recipes:** {len(wallet['dishes'])}/{len(kitchen.DISHES)}\n"
                    f"**Upgrades:** {upgrades}", "brand")

    @commands.hybrid_command(name="profile", aliases=["me"], **meta("profile"))
    @commands.guild_only()
    @app_commands.describe(member="Whose profile (yours if empty)")
    async def profile(self, ctx, member: discord.Member = None):
        await open_profile(ctx, self.wallets, member or ctx.author)

    @commands.hybrid_command(name="recipes", aliases=["book"], **meta("recipes"))
    @commands.guild_only()
    async def recipes(self, ctx):
        await open_profile(ctx, self.wallets, ctx.author, "kitchen")

    @commands.hybrid_command(name="shop", **meta("shop"))
    @commands.guild_only()
    @app_commands.describe(category="Which shelf to open")
    async def shop(self, ctx, category: Literal["weapons", "kitchen"] = "weapons"):
        view = ShopView(self.bot, self.wallets, ctx.guild, ctx.author.id, category)
        view.message = await ctx.send(embed=view.embed(), view=view)

    @commands.hybrid_command(name="buy", **meta("buy"))
    @commands.guild_only()
    @app_commands.describe(item="Weapon or kitchen tool to buy")
    async def buy(self, ctx, item: Literal["bow", "shotgun", "rifle", "pot", "stove", "chopsticks"]):
        category = "kitchen" if item in kitchen.UPGRADES else "weapons"
        if category == "weapons" and item in self.wallets.wallet(ctx.guild.id, ctx.author.id)["weapons"]:
            await reply(ctx, "Already yours", f"Use `{self.bot.prefixes.get(ctx.guild)}arm {item}` to equip it.",
                        "warning")
            return
        offer = offers(self.wallets.wallet(ctx.guild.id, ctx.author.id), category)[item]
        name = offer.name
        if offer.action == "buy" and not await confirm(
                ctx, "Confirm purchase", f"Buy **{name}** for {coins(offer.price)}?"):
            return
        if offers(self.wallets.wallet(ctx.guild.id, ctx.author.id), category)[item] != offer:
            await reply(ctx, "Noodles", "Your stall changed, so run the command again.", "warning")
            return
        try:
            purchase(self.wallets, ctx.guild.id, ctx.author.id, category, item)
        except EconomyError as error:
            await reply(ctx, "Noodles", str(error), "warning")
            return
        balance = self.wallets.wallet(ctx.guild.id, ctx.author.id)["balance"]
        await reply(ctx, "Bought", f"{name} is yours. You have {coins(balance)} left.", "success")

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
        have = self.wallets.wallet(ctx.guild.id, ctx.author.id)["balance"]
        if amount > have:
            await reply(ctx, "Noodles", f"You only have {coins(have)}.", "warning")
            return
        if not await confirm(ctx, "Confirm gift", f"Give {coins(amount)} to {member.mention}?\n"
                                                  f"You'll have {coins(have - amount)} left."):
            return
        balance = await self.attempt(ctx, self.wallets.give, ctx.author.id, member.id, amount)
        if balance is not None:
            await reply(ctx, "Noodles shared",
                        f"You gave {member.mention} {coins(amount)}. You have {coins(balance)} left.", "success")

    @commands.hybrid_command(name="rich", aliases=["richest"], **meta("rich"))
    @commands.guild_only()
    async def rich(self, ctx):
        def render(key):
            if key == "coins":
                rows = self.wallets.richest(ctx.guild.id)
                lines = [f"**{place}.** <@{user}>: {coins(balance)}" for place, (user, balance) in enumerate(rows, 1)]
                mine = self.wallets.place(ctx.guild.id, ctx.author.id)
                if mine and mine > len(rows):
                    lines.append(f"\nYou are **#{mine}**.")
                return make_embed(ctx, "Richest stalls", "\n".join(lines) or "No noodles yet.", "brand")
            rows = self.wallets.top_xp()
            lines = [f"**{place}.** <@{user}>: level {ranks.level_of(xp)} ({xp:,} XP)"
                     for place, (user, xp) in enumerate(rows, 1)]
            return make_embed(ctx, "Top economy levels", "\n".join(lines) or "No one has worked yet.", "brand")

        tabs = {"coins": ("Richest", "Most noodles"), "level": ("Economy level", "Most work done")}
        await send_tabs(ctx, tabs, render, "coins")

    @commands.hybrid_command(name="cooldowns", aliases=["cd"], **meta("cooldowns"))
    @commands.guild_only()
    async def cooldowns(self, ctx):
        await open_profile(ctx, self.wallets, ctx.author, "cooldowns")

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
    @commands.cooldown(1, 5, commands.BucketType.user)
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
        have = self.wallets.wallet(ctx.guild.id, member.id)["balance"]
        question = (f"Give {coins(amount)} to {member.mention}?" if sign > 0
                    else f"Take {coins(min(amount, have))} from {member.mention}?")
        if not await confirm(ctx, "Confirm balance change",
                             f"{question}\nTheir balance is {coins(have)}."):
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
