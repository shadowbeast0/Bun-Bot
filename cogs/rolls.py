import discord
from discord.ext import commands
import random

class RollCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_match = {}  # {guild_id: {"target": int, "max": int, "winner": None}}

    @commands.command()
    async def roll(self, ctx, max_number: int):
        """Roll a random number between 1 and max_number"""
        if max_number <= 1:
            return await ctx.send("❌ The maximum number must be greater than 1.")
        result = random.randint(1, max_number)
        embed = discord.Embed(
            title="🎲 Dice Rolled!",
            description=f"**{ctx.author.mention}** rolled a **{result}** out of **{max_number}**!",
            color=discord.Color.blurple()
        )
        await ctx.send(embed=embed)

        match = self.active_match.get(ctx.guild.id)
        if match and match["winner"] is None and max_number == match["max"] and result == match["target"]:
            match["winner"] = ctx.author
            win_embed = discord.Embed(
                title="🎉 Roll Match Winner!",
                description=f"**{ctx.author.mention}** rolled the matching number: **{match['target']}**!",
                color=discord.Color.green()
            )
            await ctx.send(embed=win_embed)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def rollmatch(self, ctx, max_number: int):
        """Admin command: start a roll match game"""
        if max_number <= 1:
            return await ctx.send("❌ The maximum number must be greater than 1.")
        target = random.randint(1, max_number)
        self.active_match[ctx.guild.id] = {
            "target": target,
            "max": max_number,
            "winner": None
        }
        embed = discord.Embed(
            title="🎯 Roll Match Started!",
            description=f"A number between **1** and **{max_number}** has been chosen.\n"
                        f"Use `!roll {max_number}` to try your luck!",
            color=discord.Color.orange()
        )
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(RollCog(bot))
