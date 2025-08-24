import discord
from discord.ext import commands

class PurgeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="purge")
    @commands.has_permissions(manage_messages=True)
    async def purge(self, ctx, amount: int):
        """Deletes the specified number of messages."""
        if amount <= 0:
            return await ctx.send("Please specify a number greater than 0.")

        deleted = await ctx.channel.purge(limit=amount + 1)  # +1 includes the command itself
        msg = await ctx.send(f"✅ Deleted {len(deleted)-1} message(s).")
        await msg.delete(delay=3)

    @purge.error
    async def purge_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ You need the **Manage Messages** permission to use this command.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("❌ Please specify a valid number of messages to delete.")
        else:
            await ctx.send(f"❌ Error: {error}")

async def setup(bot):
    await bot.add_cog(PurgeCog(bot))
