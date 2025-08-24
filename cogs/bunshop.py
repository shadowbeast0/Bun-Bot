import discord
from discord.ext import commands
import random
import datetime

class BunShop(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="bunshop")
    async def bunshop(self, ctx):
        """Displays the daily bun shop."""
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        today = datetime.datetime.utcnow().date().isoformat()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bun_shop (
                date DATE PRIMARY KEY,
                item_ids TEXT
            )
        """)

        cursor.execute("SELECT item_ids FROM bun_shop WHERE date = %s", (today,))
        result = cursor.fetchone()

        if result:
            item_ids = list(map(int, result['item_ids'].split(',')))
        else:
            # Generate new daily items
            cursor.execute("SELECT id FROM loot_items")
            all_ids = [row['id'] for row in cursor.fetchall()]
            item_ids = random.sample(all_ids, min(5, len(all_ids)))
            cursor.execute(
                "REPLACE INTO bun_shop (date, item_ids) VALUES (%s, %s)",
                (today, ','.join(map(str, item_ids)))
            )
            db.commit()

        # Fetch item details
        format_ids = ','.join(['%s'] * len(item_ids))
        cursor.execute(f"SELECT * FROM loot_items WHERE id IN ({format_ids})", item_ids)
        items = cursor.fetchall()

        tier_prices = {
            'common': 25,
            'uncommon': 50,
            'rare': 100,
            'mythic': 200,
            'legendary': 400
        }

        embed = discord.Embed(title="🍬 Bun Shop (Daily)", color=discord.Color.purple())
        for item in items:
            price = tier_prices.get(item['tier'], 100)
            embed.add_field(
                name=f"{item['name']} ({item['tier'].title()}) - {price} 💎",
                value=f"🗡️ {item['attack']} | 🛡️ {item['defense']}\n{item['description']}",
                inline=False
            )

        embed.set_footer(text="Use !bunbuy <item name> to purchase with 💎 gems.")
        await ctx.send(embed=embed)

    @commands.command(name="bunbuy")
    async def bunbuy(self, ctx, *, item_name):
        """Buys an item from the bun shop."""
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        today = datetime.datetime.utcnow().date().isoformat()
        cursor.execute("SELECT item_ids FROM bun_shop WHERE date = %s", (today,))
        shop = cursor.fetchone()

        if not shop:
            await ctx.send("❌ Bun shop is currently unavailable.")
            return

        item_ids = list(map(int, shop['item_ids'].split(',')))
        format_ids = ','.join(['%s'] * len(item_ids))
        cursor.execute(f"SELECT * FROM loot_items WHERE id IN ({format_ids})", item_ids)
        items = cursor.fetchall()

        item = next((i for i in items if i['name'].lower() == item_name.lower().strip()), None)
        if not item:
            await ctx.send("❌ That item is not available in today's bun shop.")
            return

        tier_prices = {
            'common': 25,
            'uncommon': 50,
            'rare': 100,
            'mythic': 200,
            'legendary': 400
        }
        price = tier_prices.get(item['tier'], 100)

        # Check user gems
        cursor.execute("SELECT gems FROM user_data WHERE user_id = %s", (ctx.author.id,))
        user = cursor.fetchone()
        if not user or user['gems'] < price:
            await ctx.send("❌ You do not have enough 💎 gems.")
            return

        # Deduct and add item
        cursor.execute("UPDATE user_data SET gems = gems - %s WHERE user_id = %s", (price, ctx.author.id))

        cursor.execute(
            "SELECT count FROM user_inventory WHERE user_id = %s AND item_id = %s",
            (ctx.author.id, item['id'])
        )
        inv = cursor.fetchone()
        if inv:
            cursor.execute("UPDATE user_inventory SET count = count + 1 WHERE user_id = %s AND item_id = %s",
                           (ctx.author.id, item['id']))
        else:
            cursor.execute("INSERT INTO user_inventory (user_id, item_id, count) VALUES (%s, %s, 1)",
                           (ctx.author.id, item['id']))

        db.commit()
        # Remove the bought item from shop
        item_ids.remove(item['id'])

# Get all possible item IDs
        cursor.execute("SELECT id FROM loot_items")
        all_ids = [row['id'] for row in cursor.fetchall()]

# Filter out already in shop
        available_ids = [i for i in all_ids if i not in item_ids]

# Pick a new item if available
        if available_ids:
            new_item_id = random.choice(available_ids)
            item_ids.append(new_item_id)
        else:
    # If no new item available, just keep current
            item_ids.append(item['id'])

# Update the shop entry
        cursor.execute(
    "UPDATE bun_shop SET item_ids = %s WHERE date = %s",
    (','.join(map(str, item_ids)), today)
)

        db.commit()
        await ctx.send(f"✅ You bought **{item['name']}** for {price} 💎!\n🛍️ The shop has been updated with a new item!")


    @commands.command(name="bunsell")
    async def bunsell(self, ctx, *, item_name):
        """Sell an item from your inventory for gems."""
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        # Find the item by name
        cursor.execute("SELECT * FROM loot_items WHERE LOWER(name) = %s", (item_name.lower().strip(),))
        item = cursor.fetchone()

        if not item:
            await ctx.send("❌ That item does not exist.")
            return

        # Check if the user has it
        cursor.execute(
            "SELECT count FROM user_inventory WHERE user_id = %s AND item_id = %s",
            (ctx.author.id, item['id'])
        )
        inv = cursor.fetchone()

        if not inv or inv['count'] < 1:
            await ctx.send("❌ You don't own that item.")
            return

        # Sell value
        tier_prices = {
            'common': 25,
            'uncommon': 50,
            'rare': 100,
            'mythic': 200,
            'legendary': 400
        }
        sell_price = tier_prices.get(item['tier'], 100) // 2

        # Update user gems
        cursor.execute("UPDATE user_data SET gems = gems + %s WHERE user_id = %s", (sell_price, ctx.author.id))

        # Update inventory
        if inv['count'] > 1:
            cursor.execute(
                "UPDATE user_inventory SET count = count - 1 WHERE user_id = %s AND item_id = %s",
                (ctx.author.id, item['id'])
            )
        else:
            cursor.execute(
                "DELETE FROM user_inventory WHERE user_id = %s AND item_id = %s",
                (ctx.author.id, item['id'])
            )

        # Remove from deck if it's in user's active deck
        cursor.execute("""
            UPDATE user_deck
            SET 
                slot1 = IF(slot1 = %s, NULL, slot1),
                slot2 = IF(slot2 = %s, NULL, slot2),
                slot3 = IF(slot3 = %s, NULL, slot3)
            WHERE user_id = %s
        """, (item['id'], item['id'], item['id'], ctx.author.id))

        db.commit()
        await ctx.send(f"✅ You sold **{item['name']}** for {sell_price} 💎 gems.")

async def setup(bot):
    await bot.add_cog(BunShop(bot))
