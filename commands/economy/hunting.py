"""The hunting game: buy weapons, aim with the buttons, shoot."""
import time
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta
from .base import EconomyCog
from .games import ANIMALS, DURABILITY, WEAPONS, Hunt
from .hunt_art import render
from .kitchen import coins

Weapon = Literal["slingshot", "bow", "shotgun", "rifle"]


class HuntView(discord.ui.View):
    def __init__(self, cog, ctx, hunt, left=None):
        super().__init__(timeout=90)
        self.cog, self.ctx, self.hunt, self.left = cog, ctx, hunt, left
        self.message = None

    def page(self):
        hunt = self.hunt
        lines = [hunt.note, f"**Weapon:** {hunt.weapon}  |  **Shots:** {hunt.shots}  |  **Turns:** {hunt.turns}"]
        if self.left == 0:
            lines.append(f"Your {hunt.weapon} is worn out: this is its last hunt.")
        elif self.left is not None:
            lines.append(f"Your {hunt.weapon} has {self.left} hunt(s) left after this one.")
        if hunt.state == "hit":
            lines.append(f"You earned {coins(hunt.pay)}.")
        embed = make_embed(self.ctx, "The hunt", "\n".join(lines), "brand")
        embed.set_image(url="attachment://hunt.png")
        return embed, discord.File(render(hunt), "hunt.png")

    async def interaction_check(self, interaction):
        if interaction.user.id == self.ctx.author.id:
            return True
        await interaction.response.send_message("Start your own with `/hunt`.", ephemeral=True)
        return False

    def finish(self):
        self.stop()
        self.cog.hunting.discard((self.ctx.guild.id, self.ctx.author.id))

    async def act(self, interaction, action, *args):
        if self.is_finished():
            return await interaction.response.defer()
        action(*args)
        if self.hunt.state != "playing":
            if self.hunt.pay:  # paid before any await, so it can't be paid twice
                self.cog.wallets.trophy(self.ctx.guild.id, self.ctx.author.id, self.hunt.animal, self.hunt.pay)
            self.finish()
        embed, file = self.page()
        await interaction.response.edit_message(
            embed=embed, attachments=[file], view=None if self.is_finished() else self)

    async def on_timeout(self):
        self.finish()
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass

    # Laid out like a controller: up on the first row, left / shoot / right, then down.
    @discord.ui.button(label="\u200b", disabled=True, row=0)
    async def pad_left(self, interaction, button):
        pass

    @discord.ui.button(emoji="⬆️", row=0)
    async def up(self, interaction, button):
        await self.act(interaction, self.hunt.move, 0, -1)

    @discord.ui.button(emoji="⬅️", row=1)
    async def left(self, interaction, button):
        await self.act(interaction, self.hunt.move, -1, 0)

    @discord.ui.button(label="Shoot", emoji="🎯", style=discord.ButtonStyle.danger, row=1)
    async def fire(self, interaction, button):
        await self.act(interaction, self.hunt.shoot)

    @discord.ui.button(emoji="➡️", row=1)
    async def right(self, interaction, button):
        await self.act(interaction, self.hunt.move, 1, 0)

    @discord.ui.button(label="\u200b", disabled=True, row=2)
    async def pad_bottom(self, interaction, button):
        pass

    @discord.ui.button(emoji="⬇️", row=2)
    async def down(self, interaction, button):
        await self.act(interaction, self.hunt.move, 0, 1)


class Hunting(EconomyCog):
    def __init__(self, bot):
        super().__init__(bot)
        self.hunting = set()  # (guild, member) with a hunt on screen

    @commands.hybrid_command(name="hunt", **meta("hunt"))
    @commands.guild_only()
    async def hunt(self, ctx):
        key = (ctx.guild.id, ctx.author.id)
        if key in self.hunting:
            await reply(ctx, "Hunt", "Finish your current hunt first.", "warning")
            return
        result = await self.attempt(ctx, self.wallets.start_hunt, ctx.author.id, time.time())
        if result is None:
            return
        weapon, left = result
        self.hunting.add(key)
        try:
            view = HuntView(self, ctx, Hunt(weapon), left)
            embed, file = view.page()
            view.message = await ctx.send(embed=embed, file=file, view=view)
        except Exception:
            self.hunting.discard(key)
            raise

    @commands.hybrid_command(name="armory", aliases=["weapons"], **meta("armory"))
    @commands.guild_only()
    async def armory(self, ctx):
        wallet = self.wallets.wallet(ctx.guild.id, ctx.author.id)
        lines = []
        for name, (price, shots, accuracy, spread) in WEAPONS.items():
            status = ("equipped" if name == wallet["weapon"] else
                      "owned" if name in wallet["weapons"] else coins(price))
            reach = ", also reaches the next square" if spread else ""
            if name not in DURABILITY:
                reach += ", never breaks"
            elif name in wallet["weapons"]:
                reach += f", {wallet['uses'].get(name, DURABILITY[name])} hunts left"
            else:
                reach += f", lasts {DURABILITY[name]} hunts"
            lines.append(f"**{name.title()}**: {shots} shots, {accuracy:.0%} accurate{reach} ({status})")
        trophies = ", ".join(f"{n} {wallet['trophies'][n]}" for n in ANIMALS if n in wallet["trophies"])
        lines.append(f"\n**Your trophies:** {trophies or 'none yet'}")
        lines.append(f"`{self.bot.prefixes.get(ctx.guild)}arm <weapon>` buys or equips one.")
        await reply(ctx, "Armory", "\n".join(lines), "brand")

    @commands.hybrid_command(name="arm", **meta("arm"))
    @commands.guild_only()
    @app_commands.describe(weapon="Weapon to buy or equip")
    async def arm(self, ctx, weapon: Weapon):
        price = await self.attempt(ctx, self.wallets.arm, ctx.author.id, weapon)
        if price is not None:
            cost = f" for {coins(price)}" if price else ""
            await reply(ctx, "Armory", f"Your {weapon} is equipped{cost}.", "success")


async def setup(bot):
    await bot.add_cog(Hunting(bot))
