import discord
from discord.ext import commands
import re

class Announce(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="announce")
    @commands.is_owner()  # Only bot owner can use
    async def announce(self, ctx, channel: discord.TextChannel, *, content: str):
        """
        Send a stealth embed to a channel as if it's a normal message.
        Supports: ping: @user / ping: username / ping: user_id / ping: @everyone / @here
        """

        ping_target = None

        # Try to extract `ping:` keyword
        ping_match = re.search(r'ping:\s*(.+)$', content)
        if ping_match:
            raw_ping = ping_match.group(1).strip()
            content = content.replace(ping_match.group(0), "").strip()

            # Case 1: Direct mention or special mentions
            if re.match(r"<@!?(\d+)>", raw_ping) or raw_ping in ["@everyone", "@here"]:
                ping_target = raw_ping

            # Case 2: User ID
            elif raw_ping.isdigit():
                user = channel.guild.get_member(int(raw_ping))
                if user:
                    ping_target = user.mention

            # Case 3: Username or nickname (case-insensitive)
            else:
                lower_name = raw_ping.lower()
                for member in channel.guild.members:
                    if (member.name.lower() == lower_name or 
                        (member.nick and member.nick.lower() == lower_name)):
                        ping_target = member.mention
                        break

        # Send ping outside the embed
        if ping_target:
            await channel.send(ping_target)

        # Send message in embed (looking like normal msg)
        embed = discord.Embed(
            description=content,
            color=discord.Color.default()
        )
        await channel.send(embed=embed)
        await ctx.message.add_reaction("✅")

async def setup(bot):
    await bot.add_cog(Announce(bot))
