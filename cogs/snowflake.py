import discord
from discord.ext import commands
from datetime import datetime, timezone

class SnowflakeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="snowflake")
    async def snowflake_diff(self, ctx, id1: int, id2: int):
        """
        Calculates the time difference between two Discord snowflakes.
        Usage: !snowflake <id1> <id2>
        """
        def snowflake_to_datetime(snowflake: int) -> datetime:
            discord_epoch = 1420070400000
            timestamp = ((snowflake >> 22) + discord_epoch) / 1000
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)

        try:
            time1 = snowflake_to_datetime(id1)
            time2 = snowflake_to_datetime(id2)
            delta = abs(time1 - time2)

            embed = discord.Embed(
                title="🧊 Snowflake Time Difference",
                color=discord.Color.blue()
            )
            embed.add_field(name="ID 1 Timestamp", value=f"`{time1}`", inline=False)
            embed.add_field(name="ID 2 Timestamp", value=f"`{time2}`", inline=False)
            embed.add_field(name="Time Difference", value=f"**{delta}**", inline=False)

            await ctx.send(embed=embed)

        except Exception as e:
            await ctx.send(f"❌ Error: {e}")

async def setup(bot):
    await bot.add_cog(SnowflakeCog(bot))
