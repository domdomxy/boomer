"""XP earning, rank and leaderboard commands, and level role rewards."""
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from core.config import LEVELS_DATABASE
from core.ui import build_embed, reply

from ..catalog import meta
from .cards import create_rank_card
from .leaderboard import LeaderboardView
from .progression import calculate_level, message_xp, normalize, progress_for
from .storage import LevelStore


class Levels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = LevelStore(LEVELS_DATABASE)
        self.last_text = {}  # (guild, user) -> last rewarded message, normalized

    # ---- Earning XP

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.guild is None or message.author.bot or self.bot.blacklist.blocks(message.author):
            return
        if (await self.bot.get_context(message)).valid:  # commands earn nothing
            return

        guild_id, user_id = message.guild.id, message.author.id
        if not self.store.is_enabled(guild_id):
            return

        # No cooldown: every message counts right away, but copy-pasting the same one doesn't.
        text = normalize(message.content)
        if text and text == self.last_text.get((guild_id, user_id)):
            return

        amount = message_xp(message.content, bool(message.attachments))
        if not amount:
            return
        self.last_text[(guild_id, user_id)] = text

        old_level = calculate_level(self.store.total_xp(guild_id, user_id))
        self.store.add_xp(guild_id, user_id, amount)
        new_level = calculate_level(self.store.total_xp(guild_id, user_id))
        if new_level > old_level:
            await self.announce_level_up(message, new_level, amount)

    async def announce_level_up(self, message, new_level, amount):
        member = message.author
        description = (f"Congratulations {member.mention}! You reached **Level {new_level}**!\n"
                       f"You earned **{amount} XP**.")

        unlocked = await self.award_roles(member, new_level)
        if unlocked:
            lines = "\n".join(f"Level {level}: {role.mention}" for level, role in unlocked)
            description += f"\n\n**Level rewards unlocked:**\n{lines}"

        embed = build_embed(self.bot, message.guild, "Level Up!", description, "success")
        try:
            await message.channel.send(embed=embed)
        except discord.HTTPException as error:
            print(f"Could not send level-up message: {error}")

    async def award_roles(self, member, new_level):
        """Give every reward earned so far that the member lacks. Returns what was added."""
        added = []
        for level, role_id in self.store.rewards(member.guild.id):
            if level > new_level:
                continue
            role = member.guild.get_role(role_id)
            if role is None or role in member.roles:
                continue
            if role >= member.guild.me.top_role:
                print(f"Cannot assign level reward role {role_id} in guild {member.guild.id}: role hierarchy.")
                continue
            try:
                await member.add_roles(role, reason=f"Reached level {level}")
                added.append((level, role))
            except discord.HTTPException as error:
                print(f"Could not assign level reward role {role_id}: {error}")
        return added

    # ---- Rank and leaderboard

    @commands.hybrid_command(name="rank", aliases=["level"], **meta("rank"))
    @commands.guild_only()
    @app_commands.describe(member="Member to look up (defaults to you)")
    async def rank(self, ctx, member: discord.Member = None):
        await ctx.defer(ephemeral=True)
        member = member or ctx.author
        total_xp = self.store.total_xp(ctx.guild.id, member.id)
        level = calculate_level(total_xp)
        current, needed = progress_for(total_xp, level)
        position, _ = self.store.standing(ctx.guild.id, member.id)
        weekly_position, weekly_xp = self.store.standing(ctx.guild.id, member.id, "weekly")

        image = await create_rank_card(
            member, level, current, needed, (position, weekly_position, weekly_xp))
        await ctx.send(file=discord.File(image, filename="rank.png"))

    @commands.hybrid_command(name="leaderboard", aliases=["lb", "top"], **meta("leaderboard"))
    @commands.guild_only()
    @app_commands.describe(period="Which ranking to open (defaults to overall)")
    async def leaderboard(self, ctx, period: Literal["weekly", "monthly", "overall"] = "overall"):
        await ctx.defer(ephemeral=True)
        view = LeaderboardView(self.store, ctx.guild, ctx.author.id, period)
        view.message = await ctx.send(file=await view.make_page_file(), view=view)

    # ---- XP system settings

    @commands.hybrid_group(invoke_without_command=True, **meta("levels"))
    @commands.guild_only()
    async def levels(self, ctx):
        status = "enabled" if self.store.is_enabled(ctx.guild.id) else "disabled"
        await reply(
            ctx, "Level System",
            f"The XP and ranking system is currently **{status}**.\n"
            f"Use `{ctx.prefix}levels enable` or `{ctx.prefix}levels disable` to change it.",
        )

    @levels.command(name="enable", **meta("levels enable"))
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def levels_enable(self, ctx):
        if self.store.is_enabled(ctx.guild.id):
            await reply(ctx, "Already enabled", "The level system is already enabled.", "warning")
            return
        self.store.set_enabled(ctx.guild.id, True)
        await reply(ctx, "Level System Enabled",
                    "Level system enabled.", "success")

    @levels.command(name="disable", **meta("levels disable"))
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def levels_disable(self, ctx):
        if not self.store.is_enabled(ctx.guild.id):
            await reply(ctx, "Already disabled", "The level system is already disabled.", "warning")
            return
        self.store.set_enabled(ctx.guild.id, False)
        await reply(
            ctx, "Level System Disabled",
            "Level system disabled. Existing XP and rewards are saved.",
            "warning",
        )

    @levels.command(name="status", **meta("levels status"))
    @commands.guild_only()
    async def levels_status(self, ctx):
        status = "enabled" if self.store.is_enabled(ctx.guild.id) else "disabled"
        await reply(ctx, "Level System Status", f"The level system is **{status}**.")

    # ---- Role rewards

    @commands.hybrid_group(aliases=["levelrewards"], invoke_without_command=True, **meta("levelreward"))
    @commands.guild_only()
    async def levelreward(self, ctx):
        await reply(
            ctx, "Level Rewards",
            f"Use `{ctx.prefix}levelreward add <level> @role` to add a reward.\n"
            f"Use `{ctx.prefix}levelreward remove <level> [@role]` to remove rewards.\n"
            f"Use `{ctx.prefix}levelreward list` to view configured rewards.",
        )

    @levelreward.command(name="add", **meta("levelreward add"))
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    @app_commands.describe(level="Level that unlocks the role (1-10000)", role="Role to give")
    async def levelreward_add(self, ctx, level: int, role: discord.Role):
        if not 1 <= level <= 10000:
            await reply(ctx, "Invalid level", "Choose a level between 1 and 10000.", "warning")
            return
        if not self.store.add_reward(ctx.guild.id, level, role.id):
            await reply(ctx, "Already added",
                        f"{role.mention} is already a reward for **Level {level}**.", "warning")
            return
        await reply(
            ctx, "Level Reward Added",
            f"Members who reach **Level {level}** will receive {role.mention}.",
            "success",
        )

    @levelreward.command(name="remove", **meta("levelreward remove"))
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    @app_commands.describe(level="Level to remove rewards from", role="Specific role (leave empty to remove all)")
    async def levelreward_remove(self, ctx, level: int, role: discord.Role = None):
        if level < 1:
            await reply(ctx, "Invalid level", "The level must be at least 1.", "warning")
            return
        if self.store.remove_rewards(ctx.guild.id, level, role.id if role else None):
            target = role.mention if role else "all rewards"
            await reply(ctx, "Level Rewards Updated",
                        f"Removed {target} from the reward list for **Level {level}**.", "success")
        else:
            await reply(ctx, "Level Rewards Updated",
                        f"No matching reward was configured for **Level {level}**.", "warning")

    @levelreward.command(name="list", **meta("levelreward list"))
    @commands.guild_only()
    async def levelreward_list(self, ctx):
        grouped = {}
        for level, role_id in self.store.rewards(ctx.guild.id):
            role = ctx.guild.get_role(role_id)
            grouped.setdefault(level, []).append(role.mention if role else f"Deleted role (`{role_id}`)")

        lines = [f"**Level {level}:** {', '.join(roles)}" for level, roles in grouped.items()]
        await reply(ctx, "Configured Level Rewards",
                    "\n".join(lines) or "No level rewards have been configured yet.", "brand")


async def setup(bot):
    await bot.add_cog(Levels(bot))
