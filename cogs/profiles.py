import discord
from discord.ext import commands

class ProfileCog(commands.Cog):
    category = "BunWars"

    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.guild_only()
    async def profile(self, ctx, member: discord.Member = None):
        """Show gems, kills, deaths and duel deck."""
        member = member or ctx.author
        cursor = self.bot.db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM user_data WHERE user_id = %s", (member.id,))
        data = cursor.fetchone() or {"gems": 0, "kills": 0, "deaths": 0}

        embed = discord.Embed(title=f"{member.display_name}'s Profile", color=discord.Color.blue())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="💎 Gems", value=data["gems"], inline=True)
        embed.add_field(name="⚔️ Kills", value=data["kills"], inline=True)
        embed.add_field(name="☠️ Deaths", value=data["deaths"], inline=True)

        cursor.execute("SELECT slot1, slot2, slot3 FROM user_deck WHERE user_id = %s", (member.id,))
        deck = cursor.fetchone()
        lines = []
        if deck:
            for i in range(1, 4):
                item_id = deck[f"slot{i}"]
                item = None
                if item_id:
                    cursor.execute("SELECT name, tier, attack, defense FROM loot_items WHERE id = %s", (item_id,))
                    item = cursor.fetchone()
                if item:
                    lines.append(f"🧱 **{item['name']}** ({item['tier']}) - 🗡 {item['attack']} / 🛡 {item['defense']}")
                else:
                    lines.append("❌ *Empty slot*")
        embed.add_field(name="🃏 Duel Deck", inline=False,
                        value="\n".join(lines) if lines else f"No deck set. Use `{ctx.clean_prefix}setdeck <n1> <n2> <n3>`")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(ProfileCog(bot))
