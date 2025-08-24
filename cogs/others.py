import discord
from discord.ext import commands

class ProfilePicture(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="pfp", help="Shows the profile picture of a user.")
    async def pfp(self, ctx, user: discord.User = None):
        user = user or ctx.author  # Default to the command invoker if no user is mentioned

        embed = discord.Embed(
            title=f"{user.name}'s Profile Picture",
            color=discord.Color.blurple()
        )
        embed.set_image(url=user.display_avatar.url)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)

        await ctx.send(embed=embed)

    @commands.command(name="id", help="Get the ID of a user or role.")
    async def get_id(self, ctx, *, target: str = None):
        if not target:
            return await ctx.send("❌ Please mention a user or provide a role name.")

        # Try to get a user mention first
        if ctx.message.mentions:
            user = ctx.message.mentions[0]
            embed = discord.Embed(
                title="👤 User ID",
                description=f"**{user}** → `{user.id}`",
                color=discord.Color.green()
            )
            return await ctx.send(embed=embed)

        # Try to find role by name (case-insensitive, supports spaces/emojis)
        role = discord.utils.find(lambda r: r.name.lower() == target.lower(), ctx.guild.roles)
        if role:
            embed = discord.Embed(
                title="🎭 Role ID",
                description=f"**{role.name}** → `{role.id}`",
                color=discord.Color.orange()
            )
            return await ctx.send(embed=embed)

        await ctx.send("❌ Could not find a user or role with that name or mention.")

async def setup(bot):
    await bot.add_cog(ProfilePicture(bot))
