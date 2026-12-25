import os
import json
import asyncio
import datetime
from itertools import cycle

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

from commands.ui import make_embed

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

PREFIX_FILE = "prefixes.json"
DEFAULT_PREFIX = "!"

if os.path.exists(PREFIX_FILE):
    try:
        with open(PREFIX_FILE, "r", encoding="utf-8") as file:
            prefixes = json.load(file)
    except (json.JSONDecodeError, OSError):
        prefixes = {}
else:
    prefixes = {}


def get_prefix(bot, message):
    if message.guild is None:
        return DEFAULT_PREFIX
    return prefixes.get(str(message.guild.id), DEFAULT_PREFIX)


def save_prefixes():
    with open(PREFIX_FILE, "w", encoding="utf-8") as file:
        json.dump(prefixes, file, indent=4)


intents = discord.Intents.default()
intents.message_content = True
intents.members = True

class BoomerContext(commands.Context):
    async def send(self, *args, **kwargs):
        # Prefix-command messages stay public. Slash-command replies are private.
        if self.interaction is not None:
            kwargs.setdefault("ephemeral", True)
        return await super().send(*args, **kwargs)


bot = commands.Bot(
    command_prefix=get_prefix,
    intents=intents,
    help_command=None,
    context_class=BoomerContext
)

bot.launch_time = datetime.datetime.now(datetime.timezone.utc)
bot.prefixes = prefixes
bot.save_prefixes = save_prefixes
bot.default_prefix = DEFAULT_PREFIX

activities = cycle([
    discord.Game(name="over your server"),
    discord.Activity(type=discord.ActivityType.watching, name="the community"),
    discord.Activity(type=discord.ActivityType.listening, name="your commands"),
    discord.Activity(type=discord.ActivityType.competing, name="for the best server")
])


@tasks.loop(seconds=20)
async def change_activity():
    await bot.change_presence(
        activity=next(activities),
        status=discord.Status.online
    )


@change_activity.before_loop
async def before_change_activity():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    if not change_activity.is_running():
        change_activity.start()

    print(f"Bot is online: {bot.user}")
    print(f"Bot ID: {bot.user.id}")
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash command(s).")
    except discord.HTTPException as error:
        print(f"Slash command sync failed: {error}")
    print("--------------------------")


def current_prefix(ctx):
    if ctx.guild:
        return bot.prefixes.get(str(ctx.guild.id), bot.default_prefix)
    return bot.default_prefix


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        attempted = ctx.message.content.split()[0] if ctx.message.content.split() else "command"
        await ctx.send(embed=make_embed(
            ctx,
            "Unknown command",
            f"I don't recognize `{attempted}`.\n"
            f"Use `{current_prefix(ctx)}help` to see the commands available.",
            "error"
        ))
        return

    if isinstance(error, commands.CommandOnCooldown):
        remaining = max(1, round(error.retry_after))
        await ctx.send(embed=make_embed(
            ctx,
            "Command on cooldown",
            f"Please wait **{remaining} second(s)** before using this command again.",
            "warning"
        ))
        return

    if isinstance(error, commands.MissingPermissions):
        permissions = ", ".join(p.replace("_", " ").title() for p in error.missing_permissions)
        await ctx.send(embed=make_embed(
            ctx,
            "Permission required",
            f"You cannot use this command because you are missing:\n**{permissions}**",
            "error"
        ))
        return

    if isinstance(error, commands.BotMissingPermissions):
        permissions = ", ".join(p.replace("_", " ").title() for p in error.missing_permissions)
        await ctx.send(embed=make_embed(
            ctx,
            "Boomer needs more permissions",
            f"I need the following permission(s) to complete this action:\n**{permissions}**\n\n"
            "Ask a server administrator to update my role permissions.",
            "error"
        ))
        return

    if isinstance(error, commands.MissingRequiredArgument):
        command_name = ctx.command.qualified_name if ctx.command else "command"
        usage = ctx.command.usage if ctx.command and ctx.command.usage else None
        usage_text = f"`{current_prefix(ctx)}{command_name} {usage}`" if usage else f"`{current_prefix(ctx)}{command_name}`"
        await ctx.send(embed=make_embed(
            ctx,
            "Missing information",
            f"You're missing **{error.param.name}**.\n\n"
            f"**How to use it:** {usage_text}\n"
            f"Use `{current_prefix(ctx)}help` for more information.",
            "warning"
        ))
        return

    if isinstance(error, commands.BadArgument):
        command_name = ctx.command.qualified_name if ctx.command else "command"
        usage = ctx.command.usage if ctx.command and ctx.command.usage else None
        usage_text = f"`{current_prefix(ctx)}{command_name} {usage}`" if usage else f"`{current_prefix(ctx)}{command_name}`"
        await ctx.send(embed=make_embed(
            ctx,
            "Invalid information",
            f"One or more arguments could not be understood.\n\n"
            f"**Expected format:** {usage_text}",
            "warning"
        ))
        return

    if isinstance(error, commands.NoPrivateMessage):
        await ctx.send(embed=make_embed(
            ctx,
            "Server only command",
            "This command can only be used inside a Discord server.",
            "warning"
        ))
        return

    if isinstance(error, commands.DisabledCommand):
        await ctx.send(embed=make_embed(
            ctx,
            "Command unavailable",
            "This command is currently disabled.",
            "warning"
        ))
        return

    if isinstance(error, commands.CheckFailure):
        await ctx.send(embed=make_embed(
            ctx,
            "You cannot use this command",
            "You don't meet the requirements to run this command.",
            "error"
        ))
        return

    if isinstance(error, commands.CommandInvokeError):
        original = error.original
        print(f"Command error in {ctx.command}: {type(original).__name__}: {original}")

        if isinstance(original, discord.Forbidden):
            description = (
                "Discord blocked this action. Check Boomer's role position "
                "and channel/server permissions."
            )
        elif isinstance(original, discord.NotFound):
            description = "The requested Discord item could not be found. It may have been deleted."
        elif isinstance(original, discord.HTTPException):
            description = "Discord could not complete the request. Please try again in a moment."
        else:
            description = "An unexpected error occurred while running this command. The issue has been logged."

        await ctx.send(embed=make_embed(ctx, "Something went wrong", description, "error"))
        return

    print(f"Unhandled command error: {type(error).__name__}: {error}")
    await ctx.send(embed=make_embed(
        ctx,
        "Unexpected error",
        "Something unexpected happened. Please try again later.",
        "error"
    ))


@bot.tree.error
async def on_slash_command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
    if isinstance(error, discord.app_commands.CommandOnCooldown):
        title = "Command on cooldown"
        description = f"Please wait **{max(1, round(error.retry_after))} second(s)** before trying again."
        color = discord.Color.orange()
    elif isinstance(error, discord.app_commands.MissingPermissions):
        missing = ", ".join(error.missing_permissions)
        title = "Permission required"
        description = f"You are missing: **{missing}**."
        color = discord.Color.red()
    elif isinstance(error, discord.app_commands.BotMissingPermissions):
        missing = ", ".join(error.missing_permissions)
        title = "Boomer needs more permissions"
        description = f"I need: **{missing}**. Ask an administrator to update my role permissions."
        color = discord.Color.red()
    elif isinstance(error, discord.app_commands.CheckFailure):
        title = "You cannot use this command"
        description = "You do not have the required permissions to run this command."
        color = discord.Color.red()
    else:
        original = getattr(error, "original", error)
        print(f"Slash command error: {type(original).__name__}: {original}")
        title = "Something went wrong"
        description = "An unexpected error occurred. Please try again later."
        color = discord.Color.red()

    embed = discord.Embed(title=title, description=description, color=color)
    if bot.user:
        embed.set_author(name="Boomer", icon_url=bot.user.display_avatar.url)
    if interaction.guild:
        embed.set_footer(text=f"{interaction.guild.name} • Boomer")
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def main():
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN is missing from .env")

    async with bot:
        extensions = [
            ("commands.general.hello", "Hello"),
            ("commands.general.ping", "Ping"),
            ("commands.general.info", "Info"),
            ("commands.general.help", "Help"),
            ("commands.levels.levels", "XP / Levels / Leaderboard"),
            ("commands.moderation.clear", "Clear"),
            ("commands.moderation.kick", "Kick"),
            ("commands.moderation.ban", "Ban"),
            ("commands.moderation.mute", "Timeout / Mute"),
            ("commands.moderation.unmute", "Untimeout / Unmute"),
            ("commands.moderation.lock", "Lock"),
            ("commands.moderation.unlock", "Unlock"),
            ("commands.moderation.cooldown", "Cooldown"),
            ("commands.utility.prefix", "Prefix"),
            ("commands.utility.translate", "Translate"),
        ]

        for extension, display_name in extensions:
            await bot.load_extension(extension)
            print(f"Loaded: {display_name}")

        await bot.start(TOKEN)


asyncio.run(main())
