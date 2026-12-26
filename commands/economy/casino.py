"""Slots, blackjack and roulette. (Coin flip lives with the main economy commands.)"""
import discord
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta
from .base import EconomyCog
from .games import SLOTS, Blackjack, check_bet, roulette, spin, total
from .kitchen import MAX_BET, coins


class BlackjackView(discord.ui.View):
    def __init__(self, cog, ctx, game):
        super().__init__(timeout=60)
        self.cog, self.ctx, self.game = cog, ctx, game
        self.message = None
        self.result = None

    def settle(self):
        """Pay once, before any await."""
        self.stop()
        self.cog.playing.discard((self.ctx.guild.id, self.ctx.author.id))
        text, payout = self.game.settle()
        balance = self.cog.wallets.adjust(self.ctx.guild.id, self.ctx.author.id, payout)
        self.result = f"**{text}** Returned {coins(payout)}, balance {coins(balance)}."

    def page(self):
        game = self.game
        dealer = game.dealer if self.result else [game.dealer[0], "?"]
        lines = [f"**Your hand:** {' '.join(game.player)} ({total(game.player)})",
                 f"**Dealer:** {' '.join(dealer)}" + (f" ({total(dealer)})" if self.result else ""),
                 f"**Bet:** {coins(game.bet)}"]
        if self.result:
            lines.append(self.result)
        return make_embed(self.ctx, "Blackjack", "\n".join(lines), "brand")

    async def interaction_check(self, interaction):
        if interaction.user.id == self.ctx.author.id:
            return True
        await interaction.response.send_message("Start your own with `/blackjack`.", ephemeral=True)
        return False

    async def act(self, interaction, action):
        if self.is_finished():
            return await interaction.response.defer()
        action()
        if self.game.done:
            self.settle()
        await interaction.response.edit_message(embed=self.page(), view=None if self.result else self)

    @discord.ui.button(label="Hit", style=discord.ButtonStyle.primary)
    async def hit(self, interaction, button):
        await self.act(interaction, self.game.hit)

    @discord.ui.button(label="Stand", style=discord.ButtonStyle.secondary)
    async def stand(self, interaction, button):
        await self.act(interaction, self.game.stand)

    async def on_timeout(self):
        if self.result:
            return
        self.game.stand()
        self.settle()
        if self.message:
            try:
                await self.message.edit(embed=self.page(), view=None)
            except discord.HTTPException:
                pass


class Casino(EconomyCog):
    def __init__(self, bot):
        super().__init__(bot)
        self.playing = set()

    async def take_bet(self, ctx, bet):
        if not check_bet(bet):
            await reply(ctx, "Casino", f"Bet between 1 and {MAX_BET:,}.", "warning")
            return False
        return await self.attempt(ctx, self.wallets.pay, ctx.author.id, bet) is not None

    @commands.hybrid_command(name="slots", **meta("slots"))
    @commands.guild_only()
    @app_commands.describe(bet="How many noodles to bet")
    async def slots(self, ctx, bet: int):
        if not await self.take_bet(ctx, bet):
            return
        reels, multiplier = spin()
        balance = self.wallets.adjust(ctx.guild.id, ctx.author.id, bet * multiplier)
        outcome = ("Three of a kind!" if multiplier > 1 else
                   "A pair, your bet is returned." if multiplier else "No match.")
        table = "  ".join(f"{symbol * 3} x{pays}" for symbol, pays in SLOTS.items())
        await reply(ctx, "Slots", f"## {' | '.join(reels)}\n{outcome}\n"
                                  f"Returned {coins(bet * multiplier)}, balance {coins(balance)}.\n-# {table}", "brand")

    @commands.hybrid_command(name="blackjack", aliases=["bj"], **meta("blackjack"))
    @commands.guild_only()
    @app_commands.describe(bet="How many noodles to bet")
    async def blackjack(self, ctx, bet: int):
        key = (ctx.guild.id, ctx.author.id)
        if key in self.playing:
            await reply(ctx, "Blackjack", "Finish your current hand first.", "warning")
            return
        self.playing.add(key)
        if not await self.take_bet(ctx, bet):
            self.playing.discard(key)
            return
        view = BlackjackView(self, ctx, Blackjack(bet))
        if view.game.done:
            view.settle()
            await ctx.send(embed=view.page())
        else:
            view.message = await ctx.send(embed=view.page(), view=view)


    @commands.hybrid_command(name="roulette", **meta("roulette"))
    @commands.guild_only()
    @app_commands.describe(bet="How many noodles to bet", pick="red, black, even, odd or a number from 0 to 36")
    async def roulette(self, ctx, bet: int, pick: str):
        pick = pick.lower()
        if pick not in ("red", "black", "even", "odd", *map(str, range(37))):
            await reply(ctx, "Roulette", "Pick red, black, even, odd or a number from 0 to 36.", "warning")
            return
        if not await self.take_bet(ctx, bet):
            return
        number, colour, multiplier = roulette(pick)
        balance = self.wallets.adjust(ctx.guild.id, ctx.author.id, bet * multiplier)
        dot = {"red": "🔴", "black": "⚫", "green": "🟢"}[colour]
        outcome = "You win!" if multiplier else "You lose."
        await reply(ctx, "Roulette", f"## {dot} {number}\n{outcome} You bet on **{pick}**.\n"
                                     f"Returned {coins(bet * multiplier)}, balance {coins(balance)}.", "brand")


async def setup(bot):
    await bot.add_cog(Casino(bot))
