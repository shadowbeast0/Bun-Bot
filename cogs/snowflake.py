import discord
from discord.ext import commands


class SnowflakeCog(commands.Cog):
    category = "Info"

    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="snowflake")
    async def snowflake_diff(self, ctx, id1: int, id2: int):
        """Show the time between two Discord IDs (messages, users, etc.)."""
        time1 = discord.utils.snowflake_time(id1)
        time2 = discord.utils.snowflake_time(id2)
        delta = abs(time1 - time2)
        embed = discord.Embed(title="🧊 Snowflake Time Difference", color=discord.Color.blue())
        embed.add_field(name="ID 1", value=discord.utils.format_dt(time1, "F"), inline=False)
        embed.add_field(name="ID 2", value=discord.utils.format_dt(time2, "F"), inline=False)
        embed.add_field(name="Difference", value=f"**{delta}**", inline=False)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(SnowflakeCog(bot))
