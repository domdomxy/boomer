"""The searchable, paged blacklist."""
import math

import discord

from core.ui import build_embed

PAGE_SIZE = 10


class SearchForm(discord.ui.Modal, title="Search the blacklist"):
    query = discord.ui.TextInput(label="Name, ID, reason, user or server", max_length=100)

    def __init__(self, view):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction):
        self.view.search, self.view.page = self.query.value.strip(), 0
        await self.view.update(interaction)


class BlacklistView(discord.ui.View):
    def __init__(self, bot, owner_id, search=""):
        super().__init__(timeout=180)
        self.bot = bot
        self.owner_id = owner_id
        self.search = search
        self.page = 0
        self.message = None
        self.refresh()

    def matches(self):
        """(id, kind, name, reason) for every entry that contains the search text."""
        blacklist = self.bot.blacklist
        text = self.search.casefold().strip("<@!>")
        found = []
        for target, (kind, reason) in blacklist.entries.items():
            name = blacklist.names.get(target, "")
            if not text or any(text in value.casefold() for value in (str(target), kind, name, reason)):
                found.append((target, kind, name, reason))
        return found

    def page_count(self):
        return max(1, math.ceil(len(self.matches()) / PAGE_SIZE))

    def refresh(self):
        self.page = max(0, min(self.page, self.page_count() - 1))
        self.previous_page.disabled = self.page == 0
        self.next_page.disabled = self.page >= self.page_count() - 1
        self.clear_search.disabled = not self.search

    def make_embed(self):
        found = self.matches()
        header = f"{len(found)} entries"
        if self.search:
            header += f" matching `{self.search.replace('`', '')}`"
        lines = []
        for target, kind, name, reason in found[self.page * PAGE_SIZE:(self.page + 1) * PAGE_SIZE]:
            title = discord.utils.escape_markdown(name) or f"Unknown {kind}"
            line = f"**{title}** ({kind}) `{target}`"
            lines.append(line + (f"\n{discord.utils.escape_markdown(reason)}" if reason else ""))
        body = "\n".join(lines) or ("No matches." if self.search else "Nobody is blacklisted.")
        embed = build_embed(self.bot, None, "Blacklist", f"{header}\n\n{body}"[:4096], "brand")
        embed.set_footer(text=f"Page {self.page + 1} of {self.page_count()}")
        return embed

    async def update(self, interaction):
        self.refresh()
        await interaction.response.edit_message(embed=self.make_embed(), view=self)

    async def interaction_check(self, interaction):
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("Only the bot owner can use this.", ephemeral=True)
        return False

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def previous_page(self, interaction, button):
        self.page -= 1
        await self.update(interaction)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_page(self, interaction, button):
        self.page += 1
        await self.update(interaction)

    @discord.ui.button(label="Search", style=discord.ButtonStyle.primary)
    async def open_search(self, interaction, button):
        await interaction.response.send_modal(SearchForm(self))

    @discord.ui.button(label="Clear search", style=discord.ButtonStyle.secondary)
    async def clear_search(self, interaction, button):
        self.search, self.page = "", 0
        await self.update(interaction)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
