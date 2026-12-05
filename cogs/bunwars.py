import discord
from discord.ext import commands

class GameCmds(commands.Cog):
    category = "BunWars"

    def __init__(self, bot):
        self.bot = bot
        self.pages = self.create_pages()

    def create_pages(self):
        return [
            {
                "title": "🎁 Lootbox & Inventory Commands",
                "color": 0xF1C40F,
                "content": """
📦 `!inventory [page] [@user]`
→ View your (or another user's) inventory. Shows 5 items per page.

🎁 `!pickup`
→ Claim the currently dropped lootbox item in your server.

⚙️ `!setlootchannel #channel`
→ Set the channel where lootboxes will drop. (Admin only)

🕒 `!nextdrop`
→ Check time remaining until the next lootbox drop.

💥 `!forcedrop`
→ Force a lootbox drop immediately. (Admin only)
"""
            },
            {
                "title": "🃏 Duel & Deck Commands",
                "color": 0xE67E22,
                "content": """
🗡️ `!setdeck <item1> <item2> <item3>`
→ Set your duel deck using item numbers from your inventory.

🛒 `!bunshop` / `!bunbuy <item>` / `!bunsell <item>`
→ Daily item shop. Buy with 💎 gems, sell items for half price.

⚔️ `!duel @user`
→ Challenge another user to a duel. Winner gets to steal a weapon!

✅ `!accept`
→ Accept a pending duel request.
"""
            },
            {
                "title": "🏆 Leaderboard Commands",
                "color": 0x9B59B6,
                "content": """
🔪 `!lbkills`
→ Shows the top 10 users ranked by kills.

💀 `!lbdeaths`
→ Shows the top 10 users ranked by deaths.
"""
            },
            {
                "title": "👤 Profile Commands",
                "color": 0x3498DB,
                "content": """
📜 `!profile [@user]`
→ View your (or another user's) profile:
- Gems
- Kills
- Deaths
- Duel Deck
"""
            }
        ]

    @commands.command(name="bunwars")
    async def bunwars(self, ctx, page: int = 1):
        """Guide to the BunWars lootbox and duel game."""
        total = len(self.pages)
        index = page - 1

        if index < 0 or index >= total:
            return await ctx.send(f"❌ Invalid page number. Use a number between 1 and {total}.")

        page_data = self.pages[index]

        embed = discord.Embed(
            title=page_data["title"],
            description=page_data["content"],
            color=page_data["color"]
        )
        embed.set_footer(text=f"Page {page}/{total} — use !bunwars <number> to view another page")

        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(GameCmds(bot))
