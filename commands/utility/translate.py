"""Translate text with the free MyMemory service."""
import asyncio

import aiohttp
from discord import app_commands
from discord.ext import commands

from core.ui import make_embed, reply

from ..catalog import meta
from ..options import language_suggestions

API_URL = "https://api.mymemory.translated.net/get"
MAX_BYTES = 500  # per-request limit of the service
TIMEOUT = aiohttp.ClientTimeout(total=15)


class TranslationError(Exception):
    """The service answered, but could not translate."""


async def fetch_translation(text, source, target):
    params = {"q": text, "langpair": f"{source}|{target}", "mt": "1"}
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        async with session.get(API_URL, params=params) as response:
            response.raise_for_status()
            data = await response.json(content_type=None)

    if data.get("responseStatus") != 200:
        raise TranslationError(data.get("responseDetails")
                               or "The language pair may be invalid or the service may be busy.")
    translated = data.get("responseData", {}).get("translatedText")
    if not translated:
        raise TranslationError("The service returned no translated text.")
    return translated


class Translate(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def replied_text(self, ctx):
        """Text of the message the user replied to, or None."""
        reference = ctx.message.reference
        if reference is None or reference.message_id is None:
            return None
        message = await ctx.channel.fetch_message(reference.message_id)
        return message.content.strip() or None

    @commands.hybrid_command(name="translate", aliases=["tr"], **meta("translate"))
    @commands.cooldown(1, 5, commands.BucketType.user)
    @app_commands.describe(source="Language of your text, e.g. en", target="Language to translate into, e.g. ar",
                           text="Text to translate")
    async def translate(self, ctx, source: str, target: str, *, text: str = None):
        await ctx.defer(ephemeral=True)

        source, target = source.lower(), target.lower()
        if source == target:
            await reply(ctx, "Same language", "Choose two different languages.", "warning")
            return

        text = text or await self.replied_text(ctx)
        if not text:
            await reply(
                ctx, "Text required",
                "Provide text to translate or reply to a message.\n\n"
                f"**Example:** `{self.bot.prefixes.get(ctx.guild)}tr en ar Hello`",
                "warning",
            )
            return
        if len(text.encode("utf-8")) > MAX_BYTES:
            await reply(ctx, "Text is too long",
                        f"The translation service accepts up to **{MAX_BYTES} bytes** per request. "
                        "Please shorten your text.", "warning")
            return

        try:
            translated = await fetch_translation(text, source, target)
        except TranslationError as error:
            await reply(ctx, "Translation unavailable",
                        f"The translation service couldn't complete your request.\n\n**Details:** {error}",
                        "warning")
            return
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            print(f"Translation service error: {type(error).__name__}: {error}")
            await reply(ctx, "Translation service unavailable",
                        "I couldn't connect to the translation service. Please try again in a little while.",
                        "error")
            return

        embed = make_embed(
            ctx, f"Translation | {source} → {target}",
            f"**Original text**\n{text[:900]}\n\n**Translated text**\n{translated[:3000]}",
            "success",
        )
        embed.set_footer(text="Boomer Translate • Powered by MyMemory")
        await ctx.send(embed=embed)

    @translate.autocomplete("source")
    @translate.autocomplete("target")
    async def language_autocomplete(self, interaction, current: str):
        return await language_suggestions(interaction, current)


async def setup(bot):
    await bot.add_cog(Translate(bot))
