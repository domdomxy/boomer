"""One place that turns command errors (prefix and slash) into friendly replies."""
import discord
from discord import app_commands
from discord.ext import commands

from .quiet import Quiet, ignore
from .ui import bot_name, reply


def _permission_names(permissions):
    return ", ".join(name.replace("_", " ").title() for name in permissions)


def _unwrap(error):
    """Peel off the wrappers discord.py adds around the real error."""
    while isinstance(error, (commands.HybridCommandError, commands.CommandInvokeError,
                             app_commands.CommandInvokeError)):
        error = error.original
    return error


def _usage(ctx):
    command = ctx.command
    return f"{ctx.bot.prefixes.get(ctx.guild)}{command.qualified_name} {command.usage or ''}".strip()


def _describe(ctx, error):
    """Return (title, description, kind) for an error."""
    prefix = ctx.bot.prefixes.get(ctx.guild)

    if isinstance(error, commands.CommandNotFound):
        # "!!!" or "! wow" is chat, not a mistyped command.
        typed = ctx.message.content[len(ctx.prefix):]
        if not typed[:1].isalnum():
            return None
        attempted = ctx.message.content.split()[0]
        return ("Unknown command",
                f"I don't recognize `{attempted}`.\nUse `{prefix}help` to see the commands available.",
                "error")
    if isinstance(error, commands.CommandOnCooldown):
        return ("Command on cooldown",
                f"Please wait **{max(1, round(error.retry_after))} second(s)** before using this command again.",
                "warning")
    if isinstance(error, commands.MissingPermissions):
        return ("Permission required",
                "You cannot use this command because you are missing:\n"
                f"**{_permission_names(error.missing_permissions)}**",
                "error")
    if isinstance(error, commands.BotMissingPermissions):
        return (f"{bot_name(ctx.bot, ctx.guild)} needs more permissions",
                "I need the following permission(s) to complete this action:\n"
                f"**{_permission_names(error.missing_permissions)}**\n\n"
                "Ask a server administrator to update my role permissions.",
                "error")
    if isinstance(error, commands.MissingRequiredArgument):
        return ("Missing information",
                f"You're missing **{error.param.name}**.\n\n"
                f"**How to use it:** `{_usage(ctx)}`\n"
                f"Use `{prefix}help` for more information.",
                "warning")
    if isinstance(error, commands.MemberNotFound):
        return ("Member not found",
                "I couldn't find that member. Pick them from the list Discord shows when you type `@`.",
                "warning")
    if isinstance(error, (commands.BadArgument, commands.BadUnionArgument,
                          commands.BadLiteralArgument, app_commands.TransformerError)):
        return ("Invalid information",
                f"One or more arguments could not be understood.\n\n**Expected format:** `{_usage(ctx)}`",
                "warning")
    if isinstance(error, commands.NotOwner):
        return ("Owner only", "Only the bot owner can use this command.", "error")
    if isinstance(error, commands.NoPrivateMessage):
        return ("Server only command", "This command can only be used inside a Discord server.", "warning")
    if isinstance(error, commands.DisabledCommand):
        return ("Command unavailable", "This command is currently disabled.", "warning")
    # Raised by commands.moderation.toggles; matched by name so core doesn't import a cog.
    if type(error).__name__ == "CommandOff":
        return ("Command turned off", "This command is turned off here.", "warning")
    if type(error).__name__ == "SlowDown":
        if not error.warn and ctx.interaction is None:
            return None  # stay quiet, so the warnings don't become spam
        return ("Slow down",
                f"You're using commands too fast. Wait **{int(error.retry_after) + 1} seconds**.", "warning")
    # The economy cog answers this one with its rules.
    if type(error).__name__ == "RulesPending":
        return None
    if isinstance(error, commands.CheckFailure):
        return ("You cannot use this command", "You don't meet the requirements to run this command.", "error")

    print(f"Command error in {ctx.command}: {type(error).__name__}: {error}")
    if isinstance(error, discord.Forbidden):
        description = "Discord blocked this action. Check my role position and channel/server permissions."
    elif isinstance(error, discord.NotFound):
        description = "The requested Discord item could not be found. It may have been deleted."
    elif isinstance(error, discord.HTTPException):
        description = "Discord could not complete the request. Please try again in a moment."
    else:
        description = "An unexpected error occurred while running this command. The issue has been logged."
    return ("Something went wrong", description, "error")


class ErrorHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.quiet = Quiet()

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        answer = _describe(ctx, _unwrap(error))
        if answer:
            # "Wait N seconds" notices are removed once the wait is over.
            wait = getattr(_unwrap(error), "retry_after", None)
            options = {}
            if wait:
                # The spam limit covers every command; other cooldowns are per command.
                name = None if type(_unwrap(error)).__name__ == "SlowDown" else ctx.command.qualified_name
                if self.quiet.already_told((ctx.author.id, ctx.guild and ctx.guild.id, name), wait):
                    await ignore(ctx)
                    return
                options["delete_after"] = max(1, wait)
            await reply(ctx, *answer, **options)


async def setup(bot):
    await bot.add_cog(ErrorHandler(bot))
