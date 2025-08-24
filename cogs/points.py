import discord
from discord.ext import commands
from datetime import datetime
import os
import mysql.connector
import json

# Establish SQL connection
sql_db = mysql.connector.connect(
    user=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    host=os.getenv("MYSQL_HOST"),
    database=os.getenv("MYSQL_DB"),
    charset='utf8mb4'
)
sql_cursor = sql_db.cursor(dictionary=True)
def ensure_emoji_support():
    alter_statements = [
        "ALTER TABLE shop_items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci",
        "ALTER TABLE shop_items MODIFY item VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci",
        "ALTER TABLE purchases MODIFY item VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    ]
    for statement in alter_statements:
        try:
            sql_cursor.execute(statement)
        except mysql.connector.Error as e:
            print(f"Warning while altering table: {e}")
    sql_db.commit()


def initialize_points_db():
    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_points (
            user_id BIGINT,
            guild_id BIGINT,
            points INT DEFAULT 0,
            PRIMARY KEY (user_id, guild_id)
        ) CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci
    """)

    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS shop_items (
            guild_id BIGINT,
            item VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
            cost INT,
            PRIMARY KEY (guild_id, item)
        ) CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci
    """)

    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchases (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT,
            guild_id BIGINT,
            item VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
            cost INT,
            timestamp DATETIME
        ) CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci
    """)

    sql_db.commit()

class PointSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def is_admin():
        async def predicate(ctx):
            return ctx.author.guild_permissions.administrator
        return commands.check(predicate)

    # --- Admin Commands ---
    @commands.command()
    @is_admin()
    async def addpoints(self, ctx, member: discord.Member, amount: int):
        if amount < 0:
            return await ctx.send("❌ You cannot add a negative amount.")
        sql_cursor.execute("""
            INSERT INTO user_points (user_id, guild_id, points)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE points = points + %s
        """, (member.id, ctx.guild.id, amount, amount))
        sql_db.commit()
        await ctx.send(f"✅ Added `{amount}` points to {member.mention}")

    @commands.command()
    @is_admin()
    async def removepoints(self, ctx, member: discord.Member, amount: int):
        if amount < 0:
            return await ctx.send("❌ You cannot remove a negative amount.")
        sql_cursor.execute("SELECT points FROM user_points WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        result = sql_cursor.fetchone()
        new_balance = max(0, (result['points'] if result else 0) - amount)
        sql_cursor.execute("""
            INSERT INTO user_points (user_id, guild_id, points)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE points = %s
        """, (member.id, ctx.guild.id, new_balance, new_balance))
        sql_db.commit()
        await ctx.send(f"✅ Removed `{amount}` points from {member.mention} (new balance: {new_balance})")

    @commands.command()
    @is_admin()
    async def resetpoints(self, ctx, member: discord.Member):
        sql_cursor.execute("""
            INSERT INTO user_points (user_id, guild_id, points)
            VALUES (%s, %s, 0)
            ON DUPLICATE KEY UPDATE points = 0
        """, (member.id, ctx.guild.id))
        sql_db.commit()
        await ctx.send(f"🔁 Reset points for {member.mention} to 0")

    @commands.command()
    @is_admin()
    async def resetallpoints(self, ctx):
        sql_cursor.execute("UPDATE user_points SET points = 0 WHERE guild_id = %s", (ctx.guild.id,))
        sql_db.commit()
        await ctx.send("🧹 Reset all user points in this server to 0.")

    @commands.command()
    @is_admin()
    async def setshopitem(self, ctx, item: str, cost: int):
        if cost < 0:
            return await ctx.send("❌ Item cost must be non-negative.")
        sql_cursor.execute("""
            INSERT INTO shop_items (guild_id, item, cost)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE cost = %s
        """, (ctx.guild.id, item, cost, cost))
        sql_db.commit()
        await ctx.send(f"🛍️ Added/Updated item `{item}` with cost `{cost}` points")

    @commands.command()
    @is_admin()
    async def removeshopitem(self, ctx, item: str):
        sql_cursor.execute("DELETE FROM shop_items WHERE guild_id = %s AND item = %s", (ctx.guild.id, item))
        sql_db.commit()
        await ctx.send(f"❌ Removed item `{item}` from the shop.")

    @commands.command()
    @is_admin()
    async def clearhistory(self, ctx, member: discord.Member, index: int):
        sql_cursor.execute("SELECT id FROM purchases WHERE user_id = %s AND guild_id = %s ORDER BY timestamp DESC", (member.id, ctx.guild.id))
        history = sql_cursor.fetchall()
        if 1 <= index <= len(history):
            sql_cursor.execute("DELETE FROM purchases WHERE id = %s", (history[index - 1]['id'],))
            sql_db.commit()
            await ctx.send(f"🗑️ Removed purchase entry #{index} for {member.mention}")
        else:
            await ctx.send("❌ Invalid history index.")

    # --- Public Commands ---
    @commands.command()
    async def shop(self, ctx):
        sql_cursor.execute("SELECT points FROM user_points WHERE user_id = %s AND guild_id = %s", (ctx.author.id, ctx.guild.id))
        result = sql_cursor.fetchone()
        user_points = result['points'] if result else 0

        embed = discord.Embed(title="🛒 Server Shop", color=discord.Color.blurple())
        sql_cursor.execute("SELECT item, cost FROM shop_items WHERE guild_id = %s", (ctx.guild.id,))
        items = sql_cursor.fetchall()

        if items:
            for i, item in enumerate(items, 1):
                embed.add_field(name=f"{i}. {item['item']}", value=f"{item['cost']} points", inline=False)
        else:
            embed.description = "*No items in the shop yet.*"

        embed.set_footer(text=f"Your Balance: {user_points} points • Use !buy <item number>, !shophistory, !top")
        await ctx.send(embed=embed)

    @commands.command()
    async def buy(self, ctx, item_id: str):
        sql_cursor.execute("SELECT item, cost FROM shop_items WHERE guild_id = %s", (ctx.guild.id,))
        items = sql_cursor.fetchall()
        if not items:
            return await ctx.send("❌ No items in the shop to buy.")

        try:
            index = int(item_id) - 1
            item = items[index]
        except (ValueError, IndexError):
            item = next((i for i in items if i['item'].lower() == item_id.lower()), None)

        if not item:
            return await ctx.send(f"❌ Item `{item_id}` not found.")

        sql_cursor.execute("SELECT points FROM user_points WHERE user_id = %s AND guild_id = %s", (ctx.author.id, ctx.guild.id))
        result = sql_cursor.fetchone()
        user_points = result['points'] if result else 0

        if user_points < item['cost']:
            return await ctx.send(f"⚠️ You need `{item['cost']}` points but only have `{user_points}`.")

        sql_cursor.execute("""
            UPDATE user_points SET points = points - %s
            WHERE user_id = %s AND guild_id = %s
        """, (item['cost'], ctx.author.id, ctx.guild.id))

        sql_cursor.execute("""
            INSERT INTO purchases (user_id, guild_id, item, cost, timestamp)
            VALUES (%s, %s, %s, %s, %s)
        """, (ctx.author.id, ctx.guild.id, item['item'], item['cost'], datetime.utcnow()))

        sql_cursor.execute("DELETE FROM shop_items WHERE guild_id = %s AND item = %s", (ctx.guild.id, item['item']))

        sql_db.commit()
        await ctx.send(f"✅ You purchased `{item['item']}` for `{item['cost']}` points!")

    @commands.command()
    async def bal(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        sql_cursor.execute("SELECT points FROM user_points WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        result = sql_cursor.fetchone()
        user_points = result['points'] if result else 0
        await ctx.send(f"💰 {member.mention}, current balance is `{user_points}` points.")

    @commands.command()
    async def top(self, ctx, page: int = 1):
      per_page = 10
      offset = (page - 1) * per_page

      sql_cursor.execute("""
        SELECT user_id, points FROM user_points
        WHERE guild_id = %s
        ORDER BY points DESC
        LIMIT %s OFFSET %s
    """, (ctx.guild.id, per_page, offset))
      top_users = sql_cursor.fetchall()

      if not top_users:
        return await ctx.send("📉 No point data available for this page.")

      embed = discord.Embed(
        title=f"🏆 Point Leaderboard (Page {page})",
        color=discord.Color.gold()
    )

      for i, entry in enumerate(top_users, start=offset + 1):
        member = ctx.guild.get_member(entry['user_id'])
        name = member.display_name if member else f"User ID {entry['user_id']}"
        embed.add_field(name=f"{i}. {name}", value=f"{entry['points']} points", inline=False)

      embed.set_footer(text=f"Use !top {page + 1} to view the next page.")

      await ctx.send(embed=embed)

    @commands.command(aliases=["history", "purchasehistory"])
    async def shophistory(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        sql_cursor.execute("""
            SELECT item, cost, timestamp FROM purchases
            WHERE user_id = %s AND guild_id = %s
            ORDER BY timestamp DESC LIMIT 10
        """, (member.id, ctx.guild.id))
        history = sql_cursor.fetchall()

        embed = discord.Embed(
            title=f"📟 Purchase History for {member.display_name}",
            description="🎫 *Create a ticket to receive your purchased items.*",
            color=discord.Color.blue()
        )

        if not history:
            embed.add_field(name="No Purchases", value="This user hasn't bought anything yet.", inline=False)
        else:
            for idx, entry in enumerate(history, 1):
                timestamp = entry["timestamp"].strftime("%Y-%m-%d %H:%M")
                embed.add_field(
                    name=f"{idx}. {entry['item']}",
                    value=f"Cost: {entry['cost']} points\nDate: {timestamp}",
                    inline=False
                )

        await ctx.send(embed=embed)

async def setup(bot):
    initialize_points_db()
    ensure_emoji_support()
    await bot.add_cog(PointSystem(bot))
