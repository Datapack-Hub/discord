import discord
import utils
import variables

class RecapButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Get your 2026 Helper Recap",
            style=discord.ButtonStyle.primary,
            custom_id="persistent_container:click_me",
        )

    async def callback(self, inter: discord.Interaction):
        token = utils.encrypt_user_id(inter.user.id)
        url = f"https://datapackhub.net/recap/{token}"
        from modules.stats.components.views import RecapView
        
        await inter.response.send_message(
            view=RecapView(url),
            ephemeral=True
        )