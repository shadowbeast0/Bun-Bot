from datetime import datetime, timezone

import discord
from discord.ext import commands


class PointSystem(commands.Cog):
    category = "Economy"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_points (
                user_id BIGINT,
                guild_id BIGINT,
                points INT DEFAULT 0,
                PRIMARY KEY (user_id, guild_id)
            ) CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS shop_items (
                guild_id BIGINT,
                item VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
                cost INT,
                PRIMARY KEY (guild_id, item)
            ) CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS purchases (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT,
                guild_id BIGINT,
                item VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
                cost INT,
                timestamp DATETIME
            ) CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci
        """)
        self.db.commit()

    def balance(self, guild_id, user_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT points FROM user_points WHERE user_id = %s AND guild_id = %s", (user_id, guild_id))
        row = cur.fetchone()
        return row["points"] if row else 0

    def set_balance(self, guild_id, user_id, points):
        cur = self.db.cursor()
        cur.execute("""
            INSERT INTO user_points (user_id, guild_id, points) VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE points = %s
        """, (user_id, guild_id, points, points))
        self.db.commit()

    def items(self, guild_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT item, cost FROM shop_items WHERE guild_id = %s ORDER BY cost, item", (guild_id,))
        return cur.fetchall()

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def addpoints(self, ctx, member: discord.Member, amount: int):
        """Give points to a member."""
        if amount <= 0:
            return await ctx.send("❌ Amount must be positive.")
        self.set_balance(ctx.guild.id, member.id, self.balance(ctx.guild.id, member.id) + amount)
        await ctx.send(f"✅ Added `{amount}` points to {member.mention}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def removepoints(self, ctx, member: discord.Member, amount: int):
        """Take points from a member."""
        if amount <= 0:
            return await ctx.send("❌ Amount must be positive.")
        new_balance = max(0, self.balance(ctx.guild.id, member.id) - amount)
        self.set_balance(ctx.guild.id, member.id, new_balance)
        await ctx.send(f"✅ Removed `{amount}` points from {member.mention} (new balance: {new_balance})")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def resetpoints(self, ctx, member: discord.Member):
        """Set a member's points to 0."""
        self.set_balance(ctx.guild.id, member.id, 0)
        await ctx.send(f"🔁 Reset points for {member.mention} to 0")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def resetallpoints(self, ctx):
        """Set everyone's points in this server to 0."""
        cur = self.db.cursor()
        cur.execute("UPDATE user_points SET points = 0 WHERE guild_id = %s", (ctx.guild.id,))
        self.db.commit()
        await ctx.send("🧹 Reset all user points in this server to 0.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setshopitem(self, ctx, item: str, cost: int):
        """Add or update a shop item: setshopitem "Item name" 100."""
        if cost < 0:
            return await ctx.send("❌ Item cost must be non-negative.")
        cur = self.db.cursor()
        cur.execute("DELETE FROM shop_items WHERE guild_id = %s AND item = %s", (ctx.guild.id, item))
        cur.execute("INSERT INTO shop_items (guild_id, item, cost) VALUES (%s, %s, %s)", (ctx.guild.id, item[:255], cost))
        self.db.commit()
        await ctx.send(f"🛍️ `{item}` now costs `{cost}` points.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def removeshopitem(self, ctx, *, item: str):
        """Remove an item from the shop."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM shop_items WHERE guild_id = %s AND item = %s", (ctx.guild.id, item.strip('"')))
        self.db.commit()
        if cur.rowcount:
            await ctx.send(f"🗑️ Removed `{item}` from the shop.")
        else:
            await ctx.send(f"❌ No shop item called `{item}`.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def clearhistory(self, ctx, member: discord.Member, index: int):
        """Delete one entry from a member's purchase history."""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT id FROM purchases WHERE user_id = %s AND guild_id = %s ORDER BY timestamp DESC",
                    (member.id, ctx.guild.id))
        history = cur.fetchall()
        if not 1 <= index <= len(history):
            return await ctx.send("❌ Invalid history index.")
        cur.execute("DELETE FROM purchases WHERE id = %s", (history[index - 1]["id"],))
        self.db.commit()
        await ctx.send(f"🗑️ Removed purchase entry #{index} for {member.mention}")

    @commands.command()
    @commands.guild_only()
    async def shop(self, ctx):
        """Show the server shop and your balance."""
        embed = discord.Embed(title="🛒 Server Shop", color=discord.Color.blurple())
        items = self.items(ctx.guild.id)
        for i, item in enumerate(items[:25], 1):
            embed.add_field(name=f"{i}. {item['item']}", value=f"{item['cost']} points", inline=False)
        if not items:
            embed.description = "*No items in the shop yet.*"
        embed.set_footer(text=f"Your balance: {self.balance(ctx.guild.id, ctx.author.id)} points • "
                              f"{ctx.clean_prefix}buy <number or name>")
        await ctx.send(embed=embed)

    @commands.command()
    @commands.guild_only()
    async def buy(self, ctx, *, item_id: str):
        """Buy a shop item by its number or name."""
        items = self.items(ctx.guild.id)
        if not items:
            return await ctx.send("❌ No items in the shop to buy.")
        item = None
        if item_id.isdigit() and 1 <= int(item_id) <= len(items):
            item = items[int(item_id) - 1]
        else:
            item = next((i for i in items if i["item"].lower() == item_id.strip('"').lower()), None)
        if not item:
            return await ctx.send(f"❌ Item `{item_id}` not found.")
        points = self.balance(ctx.guild.id, ctx.author.id)
        if points < item["cost"]:
            return await ctx.send(f"⚠️ You need `{item['cost']}` points but only have `{points}`.")
        cur = self.db.cursor()
        cur.execute("UPDATE user_points SET points = points - %s WHERE user_id = %s AND guild_id = %s",
                    (item["cost"], ctx.author.id, ctx.guild.id))
        cur.execute("INSERT INTO purchases (user_id, guild_id, item, cost, timestamp) VALUES (%s, %s, %s, %s, %s)",
                    (ctx.author.id, ctx.guild.id, item["item"], item["cost"], datetime.now(timezone.utc)))
        cur.execute("DELETE FROM shop_items WHERE guild_id = %s AND item = %s", (ctx.guild.id, item["item"]))
        self.db.commit()
        await ctx.send(f"✅ You bought `{item['item']}` for `{item['cost']}` points! Open a ticket to claim it.")

    @commands.command(aliases=["balance", "points"])
    @commands.guild_only()
    async def bal(self, ctx, member: discord.Member = None):
        """Check your or someone else's points."""
        member = member or ctx.author
        await ctx.send(f"💰 {member.display_name} has `{self.balance(ctx.guild.id, member.id)}` points.")

    @commands.command()
    @commands.guild_only()
    async def top(self, ctx, page: int = 1):
        """Top members by points."""
        page = max(1, page)
        offset = (page - 1) * 10
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT user_id, points FROM user_points WHERE guild_id = %s ORDER BY points DESC LIMIT %s OFFSET %s",
                    (ctx.guild.id, 10, offset))
        rows = cur.fetchall()
        if not rows:
            return await ctx.send("📉 No point data for this page.")
        embed = discord.Embed(title=f"🏆 Point Leaderboard (Page {page})", color=discord.Color.gold())
        for i, row in enumerate(rows, start=offset + 1):
            member = ctx.guild.get_member(row["user_id"])
            embed.add_field(name=f"{i}. {member.display_name if member else row['user_id']}",
                            value=f"{row['points']} points", inline=False)
        embed.set_footer(text=f"Use {ctx.clean_prefix}top {page + 1} for the next page.")
        await ctx.send(embed=embed)

    @commands.command(aliases=["history", "purchasehistory"])
    @commands.guild_only()
    async def shophistory(self, ctx, member: discord.Member = None):
        """Show recent purchases."""
        member = member or ctx.author
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT item, cost, timestamp FROM purchases WHERE user_id = %s AND guild_id = %s "
                    "ORDER BY timestamp DESC LIMIT 10", (member.id, ctx.guild.id))
        history = cur.fetchall()
        embed = discord.Embed(title=f"📟 Purchase History for {member.display_name}", color=discord.Color.blue(),
                              description="🎫 *Create a ticket to receive your purchased items.*")
        if not history:
            embed.add_field(name="No Purchases", value="Nothing bought yet.", inline=False)
        for idx, entry in enumerate(history, 1):
            ts = entry["timestamp"]
            when = ts.strftime("%Y-%m-%d %H:%M") if hasattr(ts, "strftime") else str(ts)
            embed.add_field(name=f"{idx}. {entry['item']}", value=f"Cost: {entry['cost']} points\nDate: {when}",
                            inline=False)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(PointSystem(bot))
