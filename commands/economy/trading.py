"""Members sell weapons and hunting trophies to each other for noodles."""
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta
from .base import EconomyCog
from .confirm import confirm
from .kitchen import coins
from .rules import RULES_VERSION
from .store import EconomyError

Item = Literal["bow", "shotgun", "rifle", "rabbit", "duck", "deer", "boar", "stag"]


class TradeView(discord.ui.View):
    def __init__(self, cog, ctx, buyer, item, price, amount):
        super().__init__(timeout=120)
        self.cog, self.ctx, self.buyer = cog, ctx, buyer
        self.item, self.price, self.amount = item, price, amount
        self.message = None

    async def interaction_check(self, interaction):
        allowed = {self.buyer.id, self.ctx.author.id}
        if interaction.user.id in allowed:
            return True
        await interaction.response.send_message("This offer isn't for you.", ephemeral=True)
        return False

    async def close(self, interaction, text):
        self.stop()
        await interaction.response.edit_message(
            content=text, embed=None, view=None, allowed_mentions=discord.AllowedMentions.none())

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.success)
    async def accept(self, interaction, button):
        if interaction.user.id != self.buyer.id:
            return await interaction.response.send_message("Only the buyer can accept.", ephemeral=True)
        if self.is_finished():
            return await interaction.response.defer()
        try:  # no await before this, so one offer can't be accepted twice
            self.cog.wallets.trade(self.ctx.guild.id, self.ctx.author.id, self.buyer.id,
                                   self.item, self.price, self.amount)
        except EconomyError as error:
            return await interaction.response.send_message(str(error), ephemeral=True)
        await self.close(interaction, f"{self.buyer.mention} bought {self.amount} {self.item} from "
                                      f"{self.ctx.author.mention} for {coins(self.price)}.")

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.secondary)
    async def decline(self, interaction, button):
        await self.close(interaction, "The trade was cancelled.")

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(content="The trade offer expired.", embed=None, view=None)
            except discord.HTTPException:
                pass


class Trading(EconomyCog):
    @commands.hybrid_command(name="trade", aliases=["sell"], **meta("trade"))
    @commands.guild_only()
    @app_commands.describe(member="Buyer", item="What you're selling", price="Total price in noodles",
                           amount="How many (trophies only)")
    async def trade(self, ctx, member: discord.Member, item: Item, price: int, amount: int = 1):
        if member.bot or member == ctx.author:
            problem = "Trade with another person, not yourself or a bot."
        elif not self.wallets.has_agreed(ctx.guild.id, member.id, RULES_VERSION):
            problem = f"{member.mention} hasn't agreed to the economy rules yet."
        elif not (1 <= price <= 1_000_000_000 and 1 <= amount <= 1000):
            problem = "Use a price of at least 1 and an amount from 1 to 1,000."
        else:
            problem = None
        if problem:
            await reply(ctx, "Trade", problem, "warning")
            return
        try:
            self.wallets.check_trade(ctx.guild.id, ctx.author.id, member.id, item, amount)
        except EconomyError as error:
            await reply(ctx, "Trade", str(error), "warning")
            return
        if not await confirm(ctx, "Confirm your offer",
                             f"Offer **{amount} {item}** to {member.mention} for {coins(price)}?"):
            return
        view = TradeView(self, ctx, member, item, price, amount)
        left = self.wallets.wallet(ctx.guild.id, ctx.author.id)["uses"].get(item)
        wear = f" ({left} hunts left)" if left else ""
        embed = make_embed(ctx, "Trade offer", f"{ctx.author.mention} offers **{amount} {item}**{wear}\n"
                                               f"to {member.mention} for {coins(price)}.", "brand")
        # Slash replies must be public here, or the buyer would never see the offer.
        view.message = await ctx.send(member.mention, embed=embed, view=view, ephemeral=False)


async def setup(bot):
    await bot.add_cog(Trading(bot))
