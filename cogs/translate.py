import discord
import aiohttp
from discord.ext import commands


class Translate(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="translate", aliases=["tr"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def translate(self, ctx, source: str, target: str, *, text: str = None):

        # If no text was provided, check for a replied-to message
        if not text:
            if ctx.message.reference is None:
                await ctx.send(
                    "❌ Please provide text or reply to a message.\n"
                    "Example: `.tr en ar Hello`"
                )
                return

            try:
                replied_message = await ctx.channel.fetch_message(
                    ctx.message.reference.message_id
                )
                text = replied_message.content

            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                await ctx.send("❌ I couldn't read the replied-to message.")
                return

            if not text.strip():
                await ctx.send("❌ The replied-to message contains no text.")
                return

        if len(text.encode("utf-8")) > 500:
            await ctx.send("❌ Text is too long. Maximum: 500 bytes.")
            return

        url = "https://api.mymemory.translated.net/get"

        params = {
            "q": text,
            "langpair": f"{source}|{target}",
            "mt": "1"
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params) as response:

                    data = await response.json()

                    if data.get("responseStatus") != 200:
                        await ctx.send(
                            "❌ Translation failed: " +
                            data.get("responseDetails", "Unknown error")
                        )
                        return

                    translated = data["responseData"]["translatedText"]

                    await ctx.send(
                        f"🌍 **Translation: {source} → {target}**\n"
                        f"```{translated}```"
                    )

        except Exception as e:
            print(f"Translation error: {type(e).__name__}: {e}")
            await ctx.send("❌ Translation service unavailable.")


async def setup(bot):
    await bot.add_cog(Translate(bot))
