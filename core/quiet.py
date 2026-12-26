"""Stays silent when someone repeats a command they've already been told to wait for."""
import time

import discord


class Quiet:
    def __init__(self):
        self.until = {}  # key -> when the bot may speak about it again

    def already_told(self, key, wait, now=None):
        """True if a notice for this key is still running. Otherwise start one."""
        now = time.monotonic() if now is None else now
        if self.until.get(key, 0) > now:
            return True
        self.until[key] = now + wait
        return False


async def ignore(ctx):
    """Do nothing. A slash command must be acknowledged, so do that and remove it."""
    if ctx.interaction is None or ctx.interaction.response.is_done():
        return
    try:
        await ctx.interaction.response.defer(ephemeral=True, thinking=True)
        await ctx.interaction.delete_original_response()
    except discord.HTTPException:
        pass
