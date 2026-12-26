"""A message with a menu that switches between pages."""
import discord


class TabView(discord.ui.View):
    def __init__(self, owner_id, tabs, render, selected):
        """tabs: {key: (label, description)}. render(key) returns that page's embed."""
        super().__init__(timeout=180)
        self.owner_id, self.render, self.message = owner_id, render, None
        self.menu = discord.ui.Select(options=[
            discord.SelectOption(label=label, value=key, description=text, default=key == selected)
            for key, (label, text) in tabs.items()])
        self.menu.callback = self.switch
        self.add_item(self.menu)

    async def interaction_check(self, interaction):
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("Run the command yourself to browse.", ephemeral=True)
        return False

    async def switch(self, interaction):
        selected = interaction.data["values"][0]
        for option in self.menu.options:
            option.default = option.value == selected
        await interaction.response.edit_message(embed=self.render(selected), view=self)

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass


async def send_tabs(ctx, tabs, render, selected):
    view = TabView(ctx.author.id, tabs, render, selected)
    view.message = await ctx.send(embed=render(selected), view=view)
