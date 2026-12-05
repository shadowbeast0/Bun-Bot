import io

import discord
from discord.ext import commands


class UserInfo(commands.Cog):
    category = "Server Setup"

    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="get_usernames", aliases=["usernames"])
    @commands.has_permissions(administrator=True)
    async def get_usernames(self, ctx):
        """Download a text file with every member's username."""
        names = "\n".join(sorted(m.name for m in ctx.guild.members))
        file = discord.File(io.BytesIO(names.encode("utf-8")), filename=f"{ctx.guild.id}-usernames.txt")
        await ctx.send(f"📄 {ctx.guild.member_count} members:", file=file)


async def setup(bot):
    await bot.add_cog(UserInfo(bot))
