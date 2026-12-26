"""Translate typed text, a replied message, or any message from its Apps menu."""
import discord
from discord import app_commands
from discord.ext import commands

from core.ui import bot_name, make_embed, reply

from ..catalog import meta
from ..options import language_suggestions
from . import languages, translator

DEFAULT_TARGET = "en"
MAX_CHARS = 2000
# Codes that are also common English words: never read as the second code of "en ar".
ENGLISH_WORDS = {"am", "he", "hi", "id", "in", "is", "it", "no"}


def parse_languages(to, text, allow_two_codes):
    """Work out (source, target, text) from what was typed.

    Accepts "fr text", "en>fr text", the older "en fr text", or just text.
    """
    if not to:
        return None, DEFAULT_TARGET, text

    source_word, separator, target_word = to.partition(">")
    if separator:
        source, target = languages.find(source_word), languages.find(target_word)
        if not source or not target:
            raise translator.TranslationError(f"I don't know one of the languages in `{to}`.")
        return source, target, text

    target = languages.find(to)
    if target is None:  # the first word is part of the text
        return None, DEFAULT_TARGET, f"{to} {text or ''}".strip()

    first, _, rest = (text or "").partition(" ")
    second = languages.find(first)
    if allow_two_codes and second and first.lower() not in ENGLISH_WORDS and len(first) <= 5:
        return target, second, rest.strip() or None
    return None, target, text


class Translate(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.menu = app_commands.ContextMenu(name="Translate", callback=self.translate_message)
        self.menu.add_check(app_commands.checks.cooldown(1, 5))
        self.menu.error(self.menu_error)

    async def cog_load(self):
        self.bot.tree.add_command(self.menu)

    async def cog_unload(self):
        self.bot.tree.remove_command(self.menu.name, type=self.menu.type)

    async def replied_text(self, ctx):
        """Text of the message the user replied to, or None."""
        reference = ctx.message.reference
        if reference is None or reference.message_id is None:
            return None
        message = await ctx.channel.fetch_message(reference.message_id)
        return message.clean_content.strip() or None

    async def build_result(self, guild, text, target, source=None):
        """Translate and lay out the answer. Returns an embed."""
        if len(text) > MAX_CHARS:
            raise translator.TranslationError(f"Keep it under {MAX_CHARS} characters.")
        translated, detected, service = await translator.translate(text, target, source)

        origin = languages.name_of(detected) if detected else "Detected language"
        if detected == target:
            title = f"Already in {languages.name_of(target)}"
        else:
            title = f"{origin} → {languages.name_of(target)}"

        embed = discord.Embed(title=title, description=translated[:4000], color=discord.Color.blurple())
        original = text if len(text) <= 1000 else f"{text[:1000]}…"
        embed.add_field(name="Original", value=original, inline=False)
        embed.set_footer(text=f"{bot_name(self.bot, guild)} Translate • {service}")
        return embed

    @commands.hybrid_command(name="translate", aliases=["tr"], **meta("translate"))
    @commands.cooldown(1, 5, commands.BucketType.user)
    @app_commands.describe(to="Target language such as fr, or en>fr to set the source",
                           text="Text to translate (the source language is detected)")
    async def translate(self, ctx, to: str = None, *, text: str = None):
        await ctx.defer(ephemeral=True)
        try:
            source, target, text = parse_languages(to, text, allow_two_codes=ctx.interaction is None)
            text = text or await self.replied_text(ctx)
            if not text:
                prefix = self.bot.prefixes.get(ctx.guild)
                await reply(ctx, "Text required",
                            f"Add some text or reply to a message, such as `{prefix}tr fr Hello`.", "warning")
                return
            embed = await self.build_result(ctx.guild, text, target, source)
        except translator.TranslationError as error:
            await ctx.send(embed=make_embed(ctx, "Translation unavailable", str(error), "warning"))
            return
        await ctx.send(embed=embed)

    @translate.autocomplete("to")
    async def language_autocomplete(self, interaction, current: str):
        return await language_suggestions(interaction, current)

    async def translate_message(self, interaction: discord.Interaction, message: discord.Message):
        """Apps → Translate: privately, into the language of the person's Discord app."""
        toggles = self.bot.get_cog("Toggles")
        if toggles and interaction.guild and not toggles.allows(
                interaction.channel, "translate", "utility"):
            await interaction.response.send_message("This command is turned off here.", ephemeral=True)
            return
        text = message.clean_content.strip()
        if not text:
            await interaction.response.send_message("That message has no text.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        locale = str(interaction.locale)
        target = languages.find(locale) or languages.find(locale.split("-")[0]) or DEFAULT_TARGET
        try:
            embed = await self.build_result(interaction.guild, text, target)
        except translator.TranslationError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        await interaction.followup.send(embed=embed, ephemeral=True)

    async def menu_error(self, interaction, error):
        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"Please wait {max(1, round(error.retry_after))} second(s)."
        else:
            print(f"Translate menu failed: {type(error).__name__}: {error}")
            message = "I couldn't translate that message."
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send(message, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Translate(bot))
