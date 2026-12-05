from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands


class Purge(commands.Cog):
    category = "Moderation"

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(aliases=["clear", "prune"])
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    @commands.guild_only()
    @app_commands.describe(amount="How many messages to check (1-1000)", member="Only delete this member's messages")
    async def purge(self, ctx, amount: int, member: Optional[discord.Member] = None):
        """Bulk delete recent messages, optionally only from one member."""
        if not 1 <= amount <= 1000:
            return await ctx.send("❌ Pick a number between 1 and 1000.", ephemeral=True)
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        check = (lambda m: m.author == member) if member else (lambda m: True)
        before = ctx.message if not ctx.interaction else None
        cutoff = discord.utils.utcnow() - timedelta(days=14)
        deleted = await ctx.channel.purge(limit=amount, check=check, before=before, after=cutoff, oldest_first=False,
                                          reason=f"Purge by {ctx.author}")
        if not ctx.interaction:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass
        who = f" from {member.display_name}" if member else ""
        text = f"🧹 Deleted {len(deleted)} message(s){who}."
        if ctx.interaction:
            await ctx.send(text, ephemeral=True)
        else:
            await ctx.send(text, delete_after=4)


async def setup(bot):
    await bot.add_cog(Purge(bot))
