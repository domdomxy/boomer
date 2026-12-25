"""The queue menu: pick a song to play now, and page through the list."""
import math

import discord

from core.ui import build_embed

PAGE_SIZE = 10


class QueueView(discord.ui.View):
    def __init__(self, bot, guild, players, owner_id):
        super().__init__(timeout=180)
        self.bot = bot
        self.guild = guild
        self.players = players  # the cog's live dict, so a closed player is noticed
        self.owner_id = owner_id
        self.page = 0
        self.message = None
        self.refresh()

    @property
    def player(self):
        return self.players.get(self.guild.id)

    def upcoming(self):
        return list(self.player.queue) if self.player else []

    def page_count(self):
        return max(1, math.ceil(len(self.upcoming()) / PAGE_SIZE))

    def page_tracks(self):
        start = self.page * PAGE_SIZE
        return self.upcoming()[start:start + PAGE_SIZE]

    def refresh(self):
        """Rebuild the controls to match the queue as it is now."""
        self.page = max(0, min(self.page, self.page_count() - 1))
        self.clear_items()
        tracks = self.page_tracks()
        if tracks:
            menu = discord.ui.Select(
                placeholder="Choose a song to play now",
                options=[
                    discord.SelectOption(label=track.title[:100], value=str(id(track)),
                                         description=f"{track.length} • {track.requester}"[:100])
                    for track in tracks
                ],
                row=0,
            )
            menu.callback = self.choose_song
            self.add_item(menu)
        self.add_button("Previous", discord.ButtonStyle.secondary, self.previous_page,
                        self.page == 0)
        self.add_button("Next", discord.ButtonStyle.primary, self.next_page,
                        self.page >= self.page_count() - 1)

    def add_button(self, label, style, callback, disabled):
        button = discord.ui.Button(label=label, style=style, disabled=disabled, row=1)
        button.callback = callback
        self.add_item(button)

    def make_embed(self, notice=None):
        player = self.player
        lines = [notice, ""] if notice else []
        if player and player.current:
            lines += [f"**Now:** {player.current.link} `{player.current.length}`", ""]
        start = self.page * PAGE_SIZE
        lines += [f"**{number}.** {track.link} `{track.length}`"
                  for number, track in enumerate(self.page_tracks(), start=start + 1)]
        if not self.upcoming():
            lines.append("Nothing else is queued.")
        embed = build_embed(self.bot, self.guild, "Queue", "\n".join(lines), "brand")
        embed.set_footer(text=f"Page {self.page + 1} of {self.page_count()}")
        return embed

    async def update(self, interaction, notice=None):
        self.refresh()
        await interaction.response.edit_message(embed=self.make_embed(notice), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this queue can use it.", ephemeral=True)
            return False
        return True

    async def choose_song(self, interaction):
        player = self.player
        voice = interaction.user.voice
        if player and (not voice or voice.channel != player.voice.channel):
            await interaction.response.send_message(
                f"Join {player.voice.channel.mention} to control the music.", ephemeral=True)
            return
        chosen = interaction.data["values"][0]
        track = next((t for t in self.upcoming() if str(id(t)) == chosen), None)
        if track is None:
            await self.update(interaction, "That song is no longer in the queue.")
            return
        player.play_now(track)
        self.page = 0
        await self.update(interaction, f"Playing {track.link} now.")

    async def previous_page(self, interaction):
        self.page -= 1
        await self.update(interaction)

    async def next_page(self, interaction):
        self.page += 1
        await self.update(interaction)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
