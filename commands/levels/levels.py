import math
import os
import random
import sqlite3
import time
from contextlib import contextmanager

import discord
from discord.ext import commands

from ..ui import make_embed
from .cards import create_leaderboard_card, create_rank_card


XP_MIN = 15
XP_MAX = 25
XP_COOLDOWN = 60
PAGE_SIZE = 10


def xp_required_for_level(level: int) -> int:
    """Total XP required to reach a level."""
    if level <= 0:
        return 0
    return 100 * level + 25 * level * (level - 1)


def calculate_level(total_xp: int) -> int:
    level = 0
    while total_xp >= xp_required_for_level(level + 1):
        level += 1
    return level


def progress_for(total_xp: int, level: int):
    current_floor = xp_required_for_level(level)
    next_floor = xp_required_for_level(level + 1)
    earned = max(0, total_xp - current_floor)
    needed = next_floor - current_floor
    return earned, needed



class LeaderboardView(discord.ui.View):
    def __init__(self, cog, guild, owner_id, page=0):
        super().__init__(timeout=120)
        self.cog = cog
        self.guild = guild
        self.owner_id = owner_id
        self.page = page
        self.message = None
        self.update_buttons()

    def update_buttons(self):
        self.previous_button.disabled = self.page <= 0
        total = self.cog.count_ranked_members(self.guild.id)
        last_page = max(0, math.ceil(total / PAGE_SIZE) - 1)
        self.next_button.disabled = self.page >= last_page

    async def make_page_file(self):
        rows = self.cog.get_leaderboard(self.guild.id, self.page)
        total = self.cog.count_ranked_members(self.guild.id)
        image_buffer = await create_leaderboard_card(
            self.guild, rows, self.page, total, PAGE_SIZE
        )
        return discord.File(image_buffer, filename="leaderboard.png")

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this leaderboard can use these buttons.",
                ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(0, self.page - 1)
        self.update_buttons()
        await interaction.response.edit_message(
            attachments=[await self.make_page_file()], embed=None, view=self
        )

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page += 1
        self.update_buttons()
        await interaction.response.edit_message(
            attachments=[await self.make_page_file()], embed=None, view=self
        )

    async def on_timeout(self):
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Levels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.last_xp_award = {}
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.database_path = os.path.join(root, "levels.db")
        self.initialize_database()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize_database(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS member_xp (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    total_xp INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS level_rewards (
                    guild_id INTEGER NOT NULL,
                    level INTEGER NOT NULL,
                    role_id INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, level, role_id)
                )
            """)

    def levels_enabled(self, guild_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT enabled FROM guild_settings WHERE guild_id = ?",
                (guild_id,)
            ).fetchone()
        return True if row is None else bool(row[0])

    def set_levels_enabled(self, guild_id, enabled):
        with self.connect() as db:
            db.execute("""
                INSERT INTO guild_settings (guild_id, enabled)
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET enabled = excluded.enabled
            """, (guild_id, int(enabled)))

    def get_total_xp(self, guild_id, user_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT total_xp FROM member_xp WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            ).fetchone()
        return int(row[0]) if row else 0

    def add_xp(self, guild_id, user_id, amount):
        with self.connect() as db:
            db.execute("""
                INSERT INTO member_xp (guild_id, user_id, total_xp)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id, user_id)
                DO UPDATE SET total_xp = total_xp + excluded.total_xp
            """, (guild_id, user_id, amount))

    def get_leaderboard(self, guild_id, page):
        offset = page * PAGE_SIZE
        with self.connect() as db:
            return db.execute("""
                SELECT user_id, total_xp
                FROM member_xp
                WHERE guild_id = ?
                ORDER BY total_xp DESC, user_id ASC
                LIMIT ? OFFSET ?
            """, (guild_id, PAGE_SIZE, offset)).fetchall()

    def count_ranked_members(self, guild_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT COUNT(*) FROM member_xp WHERE guild_id = ?",
                (guild_id,)
            ).fetchone()
        return int(row[0]) if row else 0

    def get_member_position(self, guild_id, user_id, total_xp):
        with self.connect() as db:
            row = db.execute("""
                SELECT COUNT(*) FROM member_xp
                WHERE guild_id = ?
                  AND (total_xp > ? OR (total_xp = ? AND user_id < ?))
            """, (guild_id, total_xp, total_xp, user_id)).fetchone()
        return int(row[0]) + 1 if row else None

    def add_level_reward(self, guild_id, level, role_id):
        with self.connect() as db:
            db.execute("""
                INSERT OR IGNORE INTO level_rewards (guild_id, level, role_id)
                VALUES (?, ?, ?)
            """, (guild_id, level, role_id))

    def remove_level_rewards(self, guild_id, level, role_id=None):
        with self.connect() as db:
            if role_id is None:
                cursor = db.execute(
                    "DELETE FROM level_rewards WHERE guild_id = ? AND level = ?",
                    (guild_id, level)
                )
            else:
                cursor = db.execute(
                    "DELETE FROM level_rewards WHERE guild_id = ? AND level = ? AND role_id = ?",
                    (guild_id, level, role_id)
                )
            return cursor.rowcount

    def get_level_rewards(self, guild_id, level=None):
        with self.connect() as db:
            if level is None:
                return db.execute("""
                    SELECT level, role_id FROM level_rewards
                    WHERE guild_id = ? ORDER BY level ASC, role_id ASC
                """, (guild_id,)).fetchall()
            return db.execute("""
                SELECT role_id FROM level_rewards
                WHERE guild_id = ? AND level = ? ORDER BY role_id ASC
            """, (guild_id, level)).fetchall()

    async def award_level_roles(self, member, old_level, new_level):
        rewards = []
        for level in range(old_level + 1, new_level + 1):
            rewards.extend((level, row[0]) for row in self.get_level_rewards(member.guild.id, level))

        if not rewards:
            return []

        added = []
        bot_member = member.guild.me
        for level, role_id in rewards:
            role = member.guild.get_role(role_id)
            if role is None or role in member.roles:
                continue
            if bot_member is None or role >= bot_member.top_role:
                print(f"Cannot assign level reward role {role_id} in guild {member.guild.id}: role hierarchy.")
                continue
            try:
                await member.add_roles(role, reason=f"Reached level {level}")
                added.append((level, role))
            except (discord.Forbidden, discord.HTTPException) as error:
                print(f"Could not assign level reward role {role_id}: {error}")
        return added

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.guild is None or message.author.bot:
            return
        if len(message.content.strip()) < 5:
            return

        # Do not award XP for bot commands.
        context = await self.bot.get_context(message)
        if context.valid:
            return

        guild_id = message.guild.id
        user_id = message.author.id
        if not self.levels_enabled(guild_id):
            return

        now = time.monotonic()
        cooldown_key = (guild_id, user_id)
        previous = self.last_xp_award.get(cooldown_key, 0)
        if now - previous < XP_COOLDOWN:
            return

        self.last_xp_award[cooldown_key] = now
        amount = random.randint(XP_MIN, XP_MAX)
        old_total = self.get_total_xp(guild_id, user_id)
        old_level = calculate_level(old_total)
        self.add_xp(guild_id, user_id, amount)
        new_total = old_total + amount
        new_level = calculate_level(new_total)

        if new_level > old_level:
            member = message.author
            added_roles = await self.award_level_roles(member, old_level, new_level)
            description = (
                f"Congratulations {member.mention}! You reached **Level {new_level}**!\n"
                f"You earned **{amount} XP**."
            )
            if added_roles:
                role_lines = "\n".join(f"Level {level}: {role.mention}" for level, role in added_roles)
                description += f"\n\n**Level rewards unlocked:**\n{role_lines}"

            embed = discord.Embed(
                title="🎉 Level Up!",
                description=description,
                color=discord.Color.from_rgb(46, 204, 113)
            )
            embed.set_author(name="Boomer", icon_url=self.bot.user.display_avatar.url)
            embed.set_footer(text=f"{message.guild.name} • Boomer")
            try:
                await message.channel.send(embed=embed)
            except discord.HTTPException as error:
                print(f"Could not send level-up message: {error}")

    @commands.hybrid_command(name="rank", aliases=["level"], description="Show your rank or another member’s rank in this server.")
    @commands.guild_only()
    async def rank(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        total_xp = self.get_total_xp(ctx.guild.id, member.id)
        level = calculate_level(total_xp)
        current, needed = progress_for(total_xp, level)
        rank_position = self.get_member_position(ctx.guild.id, member.id, total_xp) if total_xp > 0 else None
        total_members = self.count_ranked_members(ctx.guild.id)
        image_buffer = await create_rank_card(
            ctx.guild, member, total_xp, level, current, needed,
            rank_position, total_members
        )
        await ctx.send(file=discord.File(image_buffer, filename="rank.png"))

    @commands.hybrid_command(name="leaderboard", aliases=["lb", "top"], description="View the server XP leaderboard, 10 members per page.")
    @commands.guild_only()
    async def leaderboard(self, ctx):
        view = LeaderboardView(self, ctx.guild, ctx.author.id)
        view.message = await ctx.send(file=await view.make_page_file(), view=view)

    @commands.hybrid_group(name="levels", invoke_without_command=True, description="View and manage this server’s XP system.")
    @commands.guild_only()
    async def levels(self, ctx):
        enabled = self.levels_enabled(ctx.guild.id)
        status = "enabled" if enabled else "disabled"
        await ctx.send(embed=make_embed(
            ctx, "Level System",
            f"The XP and ranking system is currently **{status}**.\n"
            f"Use `{ctx.prefix}levels enable` or `{ctx.prefix}levels disable` to change it.",
            "info"
        ))

    @levels.command(name="enable", description="Enable XP earning in this server.")
    @commands.has_permissions(administrator=True)
    async def levels_enable(self, ctx):
        self.set_levels_enabled(ctx.guild.id, True)
        await ctx.send(embed=make_embed(
            ctx, "Level System Enabled",
            "Members can now earn XP and appear on the leaderboard.",
            "success"
        ))

    @levels.command(name="disable", description="Disable XP earning without deleting saved progress.")
    @commands.has_permissions(administrator=True)
    async def levels_disable(self, ctx):
        self.set_levels_enabled(ctx.guild.id, False)
        await ctx.send(embed=make_embed(
            ctx, "Level System Disabled",
            "XP collection and level-up announcements are now paused. Existing XP and rewards are saved and will remain available when you enable the system again.",
            "warning"
        ))

    @levels.command(name="status", description="Check whether the XP system is enabled.")
    async def levels_status(self, ctx):
        status = "enabled" if self.levels_enabled(ctx.guild.id) else "disabled"
        await ctx.send(embed=make_embed(ctx, "Level System Status", f"The system is **{status}**.", "info"))

    @commands.hybrid_group(name="levelreward", aliases=["levelrewards"], invoke_without_command=True, description="Configure automatic role rewards for level milestones.")
    @commands.guild_only()
    async def levelreward(self, ctx):
        await ctx.send(embed=make_embed(
            ctx, "Level Rewards",
            f"Use `{ctx.prefix}levelreward add <level> @role` to add a reward.\n"
            f"Use `{ctx.prefix}levelreward remove <level> [@role]` to remove rewards.\n"
            f"Use `{ctx.prefix}levelreward list` to view configured rewards.",
            "info"
        ))

    @levelreward.command(name="add", description="Give a role to members when they reach a level.")
    @commands.has_permissions(administrator=True)
    async def levelreward_add(self, ctx, level: int, role: discord.Role):
        if level < 1 or level > 10000:
            await ctx.send(embed=make_embed(ctx, "Invalid level", "Choose a level between 1 and 10000.", "warning"))
            return
        self.add_level_reward(ctx.guild.id, level, role.id)
        await ctx.send(embed=make_embed(
            ctx, "Level Reward Added",
            f"Members who reach **Level {level}** will receive {role.mention}.\n"
            "You can add more than one reward to the same level.",
            "success"
        ))

    @levelreward.command(name="remove", description="Remove a role reward from a level.")
    @commands.has_permissions(administrator=True)
    async def levelreward_remove(self, ctx, level: int, role: discord.Role = None):
        if level < 1:
            await ctx.send(embed=make_embed(ctx, "Invalid level", "The level must be at least 1.", "warning"))
            return
        removed = self.remove_level_rewards(ctx.guild.id, level, role.id if role else None)
        if removed:
            target = role.mention if role else "all rewards"
            description = f"Removed {target} from the reward list for **Level {level}**."
        else:
            description = f"No matching reward was configured for **Level {level}**."
        await ctx.send(embed=make_embed(ctx, "Level Rewards Updated", description, "success" if removed else "warning"))

    @levelreward.command(name="list", description="List all configured level role rewards.")
    async def levelreward_list(self, ctx):
        rewards = self.get_level_rewards(ctx.guild.id)
        if not rewards:
            description = "No level rewards have been configured yet."
        else:
            grouped = {}
            for level, role_id in rewards:
                grouped.setdefault(level, []).append(role_id)
            lines = []
            for level, role_ids in grouped.items():
                role_mentions = []
                for role_id in role_ids:
                    role = ctx.guild.get_role(role_id)
                    role_mentions.append(role.mention if role else f"Deleted role (`{role_id}`)")
                lines.append(f"**Level {level}:** {', '.join(role_mentions)}")
            description = "\n".join(lines)
        await ctx.send(embed=make_embed(ctx, "Configured Level Rewards", description, "brand"))


Levels.rank.category = "Levels"
Levels.rank.usage = "[@member]"
Levels.rank.brief = "Shows your level, XP and progress."
Levels.rank.help = "Shows your current rank or another member's rank in this server."
Levels.rank.extras = {"permissions": "Everyone", "examples": ["{prefix}rank", "{prefix}rank @member"]}

Levels.leaderboard.category = "Levels"
Levels.leaderboard.usage = ""
Levels.leaderboard.brief = "Shows the server XP leaderboard."
Levels.leaderboard.help = "Displays the server leaderboard with 10 members per page and Previous/Next buttons."
Levels.leaderboard.extras = {"permissions": "Everyone", "examples": ["{prefix}leaderboard", "{prefix}lb"]}

Levels.levels.category = "Levels"
Levels.levels.usage = "[enable|disable|status]"
Levels.levels.brief = "Checks or changes the XP system status."
Levels.levels.help = "Shows whether XP is enabled. Administrators can enable or disable XP collection."
Levels.levels.extras = {"permissions": "Everyone to view; Administrator to enable/disable", "examples": ["{prefix}levels", "{prefix}levels enable", "{prefix}levels disable", "{prefix}levels status"]}

Levels.levels_enable.category = "Levels"
Levels.levels_enable.usage = ""
Levels.levels_enable.brief = "Enables XP and ranking."
Levels.levels_enable.help = "Enables XP collection and level-up announcements for this server."
Levels.levels_enable.extras = {"permissions": "Administrator", "examples": ["{prefix}levels enable"]}

Levels.levels_disable.category = "Levels"
Levels.levels_disable.usage = ""
Levels.levels_disable.brief = "Disables XP and ranking."
Levels.levels_disable.help = "Pauses XP collection and level-up announcements without deleting saved XP or rewards."
Levels.levels_disable.extras = {"permissions": "Administrator", "examples": ["{prefix}levels disable"]}

Levels.levels_status.category = "Levels"
Levels.levels_status.usage = ""
Levels.levels_status.brief = "Shows whether the XP system is enabled."
Levels.levels_status.help = "Displays the current XP system status."
Levels.levels_status.extras = {"permissions": "Everyone", "examples": ["{prefix}levels status"]}

Levels.levelreward.category = "Levels"
Levels.levelreward.usage = "[add|remove|list]"
Levels.levelreward.brief = "Manages level-up role rewards."
Levels.levelreward.help = "Shows how to configure automatic role rewards for reaching levels."
Levels.levelreward.extras = {"permissions": "Everyone to view help; Administrator to change rewards", "examples": ["{prefix}levelreward add 10 @Member", "{prefix}levelreward remove 10", "{prefix}levelreward list"]}

Levels.levelreward_add.category = "Levels"
Levels.levelreward_add.usage = "<level> @role"
Levels.levelreward_add.brief = "Adds a role reward for a level."
Levels.levelreward_add.help = "Automatically gives the selected role to members who reach the configured level."
Levels.levelreward_add.extras = {"permissions": "Administrator", "examples": ["{prefix}levelreward add 5 @Member", "{prefix}levelreward add 10 @Veteran"]}

Levels.levelreward_remove.category = "Levels"
Levels.levelreward_remove.usage = "<level> [@role]"
Levels.levelreward_remove.brief = "Removes one or all rewards from a level."
Levels.levelreward_remove.help = "Remove a specific role reward, or omit the role to remove every reward configured for that level."
Levels.levelreward_remove.extras = {"permissions": "Administrator", "examples": ["{prefix}levelreward remove 10", "{prefix}levelreward remove 10 @Veteran"]}

Levels.levelreward_list.category = "Levels"
Levels.levelreward_list.usage = ""
Levels.levelreward_list.brief = "Lists all configured level rewards."
Levels.levelreward_list.help = "Shows every level and the roles that will be assigned when members reach it."
Levels.levelreward_list.extras = {"permissions": "Everyone", "examples": ["{prefix}levelreward list"]}


async def setup(bot):
    await bot.add_cog(Levels(bot))

