import discord
from discord.ext import commands
import os

class UserInfo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name='get_usernames')
    @commands.has_permissions(administrator=True)
    async def get_usernames(self, ctx):
        await ctx.send("Collecting usernames, please wait...")

        # Ensure members intent is enabled
        members = ctx.guild.members
        usernames = [member.name for member in members]

        # Write usernames to a file
        file_path = "usernames.txt"
        with open(file_path, "w", encoding="utf-8") as f:
            for username in usernames:
                f.write(username + "\n")

        # Send the file
        await ctx.send("Here is the list of usernames:", file=discord.File(file_path))

        # Optional: delete file after sending
        os.remove(file_path)

async def setup(bot):
    await bot.add_cog(UserInfo(bot))
