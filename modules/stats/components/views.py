import discord
from modules.stats.components.buttons import RecapButton

class GetRecapView(discord.ui.DesignerView):
    def __init__(self):
        super().__init__(timeout=None)

        container = discord.ui.Container(
            discord.ui.TextDisplay("### 2026 Helper Recap\nClick the button to generate your 2026 Helper Recap. You'll get a special link to view it on our website, `datapackhub.net`."),
            discord.ui.ActionRow(RecapButton())
        )
        self.add_item(container)

class RecapView(discord.ui.DesignerView):
    def __init__(self, url: str):
        super().__init__(timeout=None)

        container = discord.ui.Container(
            discord.ui.TextDisplay(f"Here's your personal 2026 Helper Recap!\n{url}"),
        )
        self.add_item(container)