"""The rules members accept before they can use the economy."""
import discord

from core.ui import build_embed

# Raise this after changing the rules, and everyone is asked to agree again.
RULES_VERSION = 1
RULES = (
    "Play with your own account only. No alts to farm or funnel coins.",
    "No scripts, macros or self-bots to run commands for you.",
    "Don't sell or trade coins for real money, Nitro or anything outside the bot.",
    "Report bugs to the staff instead of using them.",
    "Coins have no real value. Staff can reset them if these rules are broken.",
)


def rules_embed(bot, guild):
    lines = "\n".join(f"**{number}.** {rule}" for number, rule in enumerate(RULES, 1))
    return build_embed(bot, guild, "Economy rules", lines, "brand")


class AgreeView(discord.ui.View):
    def __init__(self, wallets, member_id):
        super().__init__(timeout=180)
        self.wallets = wallets
        self.member_id = member_id
        self.message = None

    async def interaction_check(self, interaction):
        if interaction.user.id == self.member_id:
            return True
        await interaction.response.send_message(
            "Run an economy command to get your own copy of the rules.", ephemeral=True)
        return False

    async def finish(self, interaction, text):
        self.stop()
        await interaction.response.edit_message(content=text, view=None)

    @discord.ui.button(label="I agree", style=discord.ButtonStyle.success)
    async def agree(self, interaction, button):
        self.wallets.agree(interaction.guild_id, interaction.user.id, RULES_VERSION)
        await self.finish(interaction, "You're in. Run your command again, or start with `/daily`.")

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.secondary)
    async def decline(self, interaction, button):
        await self.finish(interaction, "No problem. You can agree later by running any economy command.")

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass
