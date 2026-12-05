import discord
from discord.ext import commands

class Leaderboard(commands.Cog):
    category = "BunWars"

    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="lbkills")
    async def lbkills(self, ctx):
        """Top 10 duelists by kills."""
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT user_id, kills 
            FROM user_data 
            ORDER BY kills DESC 
            LIMIT 10
        """)
        results = cursor.fetchall()

        if not results:
            await ctx.send("❌ No data available for kills leaderboard.")
            return

        embed = discord.Embed(title="🏆 Kill Leaderboard", color=discord.Color.red())
        for i, row in enumerate(results, start=1):
            user = self.bot.get_user(row['user_id'])
            name = user.name if user else f"User {row['user_id']}"
            embed.add_field(name=f"{i}. {name}", value=f"Kills: {row['kills']}", inline=False)

        await ctx.send(embed=embed)

    @commands.command(name="lbdeaths")
    async def lbdeaths(self, ctx):
        """Top 10 duelists by deaths."""
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT user_id, deaths 
            FROM user_data 
            ORDER BY deaths DESC 
            LIMIT 10
        """)
        results = cursor.fetchall()

        if not results:
            await ctx.send("❌ No data available for deaths leaderboard.")
            return

        embed = discord.Embed(title="💀 Death Leaderboard", color=discord.Color.dark_gray())
        for i, row in enumerate(results, start=1):
            user = self.bot.get_user(row['user_id'])
            name = user.name if user else f"User {row['user_id']}"
            embed.add_field(name=f"{i}. {name}", value=f"Deaths: {row['deaths']}", inline=False)

        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Leaderboard(bot))
