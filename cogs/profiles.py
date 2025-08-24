import discord
from discord.ext import commands

class ProfileCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def get_tier_order(self, tier):
        return {
            "legendary": 5,
            "mythic": 4,
            "rare": 3,
            "uncommon": 2,
            "common": 1
        }.get(tier, 0)

    @commands.command()
    async def profile(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

    # Ensure user_data table exists
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_data (
            user_id BIGINT PRIMARY KEY,
            gems INT DEFAULT 0,
            kills INT DEFAULT 0,
            deaths INT DEFAULT 0
        )
    """)

    # Ensure user_deck table exists
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_deck (
            user_id BIGINT PRIMARY KEY,
            slot1 INT,
            slot2 INT,
            slot3 INT,
            FOREIGN KEY (slot1) REFERENCES loot_items(id) ON DELETE SET NULL,
            FOREIGN KEY (slot2) REFERENCES loot_items(id) ON DELETE SET NULL,
            FOREIGN KEY (slot3) REFERENCES loot_items(id) ON DELETE SET NULL
        )
    """)

    # Check if user exists
        cursor.execute("SELECT * FROM user_data WHERE user_id = %s", (member.id,))
        data = cursor.fetchone()

    # If user is not in DB, insert them
        if not data:
            cursor.execute("INSERT INTO user_data (user_id) VALUES (%s)", (member.id,))
            db.commit()
            data = {'gems': 0, 'kills': 0, 'deaths': 0}

        # Build profile embed
        embed = discord.Embed(
            title=f"{member.display_name}'s Profile",
            color=discord.Color.blue()
    )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="💎 Gems", value=data["gems"], inline=True)
        embed.add_field(name="⚔️ Kills", value=data["kills"], inline=True)
        embed.add_field(name="☠️ Deaths", value=data["deaths"], inline=True)

    # Fetch deck data
        cursor.execute("""
        SELECT li.name, li.tier, li.attack, li.defense
        FROM user_deck ud
        LEFT JOIN loot_items li ON li.id IN (ud.slot1, ud.slot2, ud.slot3)
        WHERE ud.user_id = %s
    """, (member.id,))
        deck_items = cursor.fetchall()

        if deck_items:
            deck_display = ""
            for item in deck_items:
                if item["name"]:
                    deck_display += f"🧱 **{item['name']}** ({item['tier']}) - 🗡 {item['attack']} / 🛡 {item['defense']}\n"
                else:
                    deck_display += "❌ *Item missing or deleted*\n"
            embed.add_field(name="🃏 Duel Deck", value=deck_display, inline=False)
        else:
            embed.add_field(name="🃏 Duel Deck", value="No deck set. Use `!setdeck <item1> <item2> <item3>`", inline=False)

        await ctx.send(embed=embed)



async def setup(bot):
    await bot.add_cog(ProfileCog(bot))
