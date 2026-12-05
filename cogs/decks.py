import discord
from discord.ext import commands

class Deck(commands.Cog):
    category = "BunWars"

    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="setdeck")
    async def set_deck(self, ctx, idx1: int, idx2: int, idx3: int):
        """Pick 3 items from your inventory by number for duels, e.g. setdeck 1 2 3."""
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        
        cursor.execute("""
            SELECT li.id, li.name, li.tier, ui.count
            FROM user_inventory ui
            JOIN loot_items li ON ui.item_id = li.id
            WHERE ui.user_id = %s
        """, (ctx.author.id,))
        items = cursor.fetchall()

        if not items:
            await ctx.send("❌ You have no items in your inventory.")
            return

        
        tier_order = {'legendary': 5, 'mythic': 4, 'rare': 3, 'uncommon': 2, 'common': 1}
        items.sort(key=lambda i: (-tier_order.get(i['tier'], 0), i['name']))

        indexes = [idx1, idx2, idx3]
        if any(i < 1 or i > len(items) for i in indexes):
            await ctx.send("❌ One or more numbers are out of range. Check your inventory with `!inventory`.")
            return
        selected = [items[i - 1] for i in indexes]
        for item in selected:
            if sum(1 for other in selected if other["id"] == item["id"]) > item["count"]:
                await ctx.send(f"❌ You only own {item['count']}x **{item['name']}**.")
                return

        item_ids = [i["id"] for i in selected]
        cursor.execute("""
            INSERT INTO user_deck (user_id, slot1, slot2, slot3)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                slot1 = VALUES(slot1),
                slot2 = VALUES(slot2),
                slot3 = VALUES(slot3)
        """, (ctx.author.id, *item_ids))
        db.commit()

        await ctx.send(f"✅ Your duel deck has been set to: **{selected[0]['name']}**, **{selected[1]['name']}**, **{selected[2]['name']}**.")

async def setup(bot):
    await bot.add_cog(Deck(bot))
