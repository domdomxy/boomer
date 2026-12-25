import asyncio
import aiohttp
import discord
from discord.ext import commands
from ..ui import make_embed


class Translate(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="translate", aliases=["tr"], description='Translate text or a replied-to message between languages.')
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def translate(self, ctx, source: str, target: str, *, text: str = None):

        if not text:
            if ctx.message.reference is None or ctx.message.reference.message_id is None:
                await ctx.send(embed=make_embed(
                    ctx,
                    "Text required",
                    f"Provide text to translate or reply to a message.\n\n"
                    f"**Example:** `{self.bot.prefixes.get(str(ctx.guild.id), self.bot.default_prefix) if ctx.guild else self.bot.default_prefix}tr en ar Hello`",
                    "warning"
                ))
                return

            try:
                replied_message = await ctx.channel.fetch_message(
                    ctx.message.reference.message_id
                )
                text = replied_message.content

            except discord.NotFound:
                await ctx.send(embed=make_embed(
                    ctx, "Message not found",
                    "I couldn't find the message you replied to. It may have been deleted.",
                    "error"
                ))
                return
            except discord.Forbidden:
                await ctx.send(embed=make_embed(
                    ctx, "Cannot read message",
                    "I don't have permission to read the replied-to message.",
                    "error"
                ))
                return
            except discord.HTTPException:
                await ctx.send(embed=make_embed(
                    ctx, "Discord request failed",
                    "I couldn't retrieve that message. Please try again.",
                    "error"
                ))
                return

            if not text or not text.strip():
                await ctx.send(embed=make_embed(
                    ctx, "No text found",
                    "The message you replied to doesn't contain readable text.",
                    "warning"
                ))
                return

        if len(text.encode("utf-8")) > 500:
            await ctx.send(embed=make_embed(
                ctx,
                "Text is too long",
                "The translation service accepts up to **500 bytes** per request. Please shorten your text.",
                "warning"
            ))
            return

        url = "https://api.mymemory.translated.net/get"
        params = {
            "q": text,
            "langpair": f"{source}|{target}",
            "mt": "1"
        }

        try:
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, params=params) as response:
                    if response.status != 200:
                        raise RuntimeError(f"Translation service returned HTTP {response.status}")
                    data = await response.json(content_type=None)

            if data.get("responseStatus") != 200:
                details = data.get("responseDetails") or "The language pair may be invalid or the service may be busy."
                await ctx.send(embed=make_embed(
                    ctx,
                    "Translation unavailable",
                    f"The translation service couldn't complete your request.\n\n**Details:** {details}",
                    "warning"
                ))
                return

            translated = data.get("responseData", {}).get("translatedText")
            if not translated:
                await ctx.send(embed=make_embed(
                    ctx,
                    "Empty translation",
                    "The translation service returned no translated text. Please try again.",
                    "warning"
                ))
                return

            embed = make_embed(
                ctx,
                f"Translation | {source} → {target}",
                f"**Original text**\n{text[:900]}\n\n"
                f"**Translated text**\n{translated[:3500]}",
                "success"
            )
            embed.set_footer(text="Boomer Translate • Powered by MyMemory")
            await ctx.send(embed=embed)

        except (aiohttp.ClientError, asyncio.TimeoutError, RuntimeError) as error:
            print(f"Translation service error: {type(error).__name__}: {error}")
            await ctx.send(embed=make_embed(
                ctx,
                "Translation service unavailable",
                "I couldn't connect to the translation service. Please try again in a little while.",
                "error"
            ))
        except Exception as error:
            print(f"Unexpected translation error: {type(error).__name__}: {error}")
            await ctx.send(embed=make_embed(
                ctx,
                "Translation failed",
                "An unexpected problem occurred while translating your text.",
                "error"
            ))

Translate.translate.category = 'Utility'
Translate.translate.usage = '<source> <target> [text]'
Translate.translate.help = 'Translates provided text, or the message you replied to, using language codes.'
Translate.translate.extras = {'permissions': 'Everyone', 'examples': ['{prefix}tr en ar Hello', 'Reply to a message with: {prefix}tr en ar']}

async def setup(bot):
    await bot.add_cog(Translate(bot))
