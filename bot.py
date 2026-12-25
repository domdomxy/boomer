
import os
import json
import asyncio
import discord

from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

# Prefix configuration
PREFIX_FILE = "prefixes.json"
DEFAULT_PREFIX = "!"

# Load saved prefixes
if os.path.exists(PREFIX_FILE):
    with open(PREFIX_FILE, "r", encoding="utf-8") as file:
        prefixes = json.load(file)
else:
    prefixes = {}


# Get the prefix for each server
def get_prefix(bot, message):

    if message.guild is None:
        return DEFAULT_PREFIX

    return prefixes.get(str(message.guild.id), DEFAULT_PREFIX)


# Save prefixes to JSON
def save_prefixes():
    with open(PREFIX_FILE, "w", encoding="utf-8") as file:
        json.dump(prefixes, file, indent=4)


# Configure intents
intents = discord.Intents.default()
intents.message_content = True
intents.members = True


# Create bot
bot = commands.Bot(
    command_prefix=get_prefix,
    intents=intents,
    help_command=None
)

# Make prefixes accessible to Cogs
bot.prefixes = prefixes
bot.save_prefixes = save_prefixes
bot.default_prefix = DEFAULT_PREFIX


@bot.event
async def on_ready():
    print(f"Bot is online: {bot.user}")
    print(f"Bot ID: {bot.user.id}")
    print("--------------------------")


# Global error handler
@bot.event
async def on_command_error(ctx, error):

    if isinstance(error, commands.CommandNotFound):
        return

    elif isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ You don't have permission to use this command.")

    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ Boomer is missing the required permissions.")

    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("❌ Missing argument. Check the command format.")

    elif isinstance(error, commands.BadArgument):
        await ctx.send("❌ Invalid argument.")

    elif isinstance(error, commands.CommandInvokeError):
        original = error.original

        if isinstance(original, discord.Forbidden):
            await ctx.send("❌ Discord refused this action. Check permissions.")
        else:
            print(f"Command error: {original}")
            await ctx.send("❌ Something went wrong.")

    else:
        print(f"Unexpected error: {error}")


# Load extensions
async def main():

    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN is missing from .env")

    async with bot:

        await bot.load_extension("cogs.general")
        print("Loaded: General")

        await bot.load_extension("cogs.moderation")
        print("Loaded: Moderation")

        await bot.load_extension("cogs.prefix")
        print("Loaded: Prefix")

        await bot.load_extension("cogs.translate")
        print("Loaded: Translate")

        await bot.start(TOKEN)


asyncio.run(main())
