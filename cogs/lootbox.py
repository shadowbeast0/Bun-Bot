import discord
from discord.ext import commands, tasks
import random
import datetime

class LootBoxCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.loot_drop_loop.start()
        self.pending_drops = {}  # {guild_id: item}
        self.last_drop = {}  # {guild_id: datetime}
        self.drop_interval = datetime.timedelta(minutes=15)

    def cog_unload(self):
        self.loot_drop_loop.cancel()

    @commands.command(name="setlootchannel")
    @commands.has_permissions(manage_guild=True)
    async def set_loot_channel(self, ctx, channel: discord.TextChannel):
        """Sets the lootbox drop channel."""
        db = self.bot.db
        cursor = db.cursor()
        cursor.execute(
            "REPLACE INTO lootbox_channel (guild_id, channel_id) VALUES (%s, %s)",
            (ctx.guild.id, channel.id)
        )
        db.commit()
        await ctx.send(f"✅ Lootbox drop channel set to {channel.mention}.")

    @commands.command(name="forcedrop")
    @commands.has_permissions(manage_guild=True)
    async def force_drop(self, ctx):
        """Force a lootbox drop."""
        await self.drop_lootbox(ctx.guild)
        await ctx.send("📦 A lootbox has been dropped!")

    @commands.command(name="nextdrop")
    async def next_drop(self, ctx):
        """Shows time remaining until next lootbox drop."""
        now = datetime.datetime.utcnow()
        last = self.last_drop.get(ctx.guild.id)
        if not last:
            await ctx.send("📦 A drop hasn't occurred yet.")
            return

        next_time = last + self.drop_interval
        remaining = next_time - now
        if remaining.total_seconds() <= 0:
            await ctx.send("⏱️ A drop is due any moment now!")
        else:
            minutes, seconds = divmod(int(remaining.total_seconds()), 60)
            await ctx.send(f"⏱️ Next drop in **{minutes}m {seconds}s**.")

    @tasks.loop(minutes=15)
    async def loot_drop_loop(self):
        for guild in self.bot.guilds:
            await self.drop_lootbox(guild)

    @loot_drop_loop.before_loop
    async def before_loot_drop_loop(self):
        await self.bot.wait_until_ready()

    async def drop_lootbox(self, guild):
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        cursor.execute("SELECT channel_id FROM lootbox_channel WHERE guild_id = %s", (guild.id,))
        result = cursor.fetchone()
        if not result:
            return  # No channel set

        channel = guild.get_channel(result["channel_id"])
        if not channel:
            return

        # Tier weights for random item selection
        tier_weights = {
            'common': 60,
            'uncommon': 20,
            'rare': 10,
            'mythic': 7,
            'legendary': 3
        }

        cursor.execute("SELECT * FROM loot_items")
        all_items = cursor.fetchall()
        if not all_items:
            return

        weighted_items = []
        for item in all_items:
            weight = tier_weights.get(item["tier"], 1)
            weighted_items.extend([item] * weight)

        item = random.choice(weighted_items)
        self.pending_drops[guild.id] = item  # Set pending drop
        self.last_drop[guild.id] = datetime.datetime.utcnow()

        embed = discord.Embed(
            title="🎁 Lootbox Dropped!",
            description=f"A mysterious **{item['tier'].title()}** item has appeared! Use `!pickup` to claim it.",
            color=discord.Color.gold()
        )
        embed.add_field(name=item['name'], value=item['description'], inline=False)
        embed.set_footer(text="First come, first served!")

        await channel.send(embed=embed)

    @commands.command(name="pickup")
    async def pickup(self, ctx):
        """Pick up the currently available lootbox item."""
        item = self.pending_drops.get(ctx.guild.id)
        if not item:
            await ctx.send("❌ There's no lootbox to pick up right now.")
            return

        db = self.bot.db
        cursor = db.cursor()

        cursor.execute("SELECT count FROM user_inventory WHERE user_id = %s AND item_id = %s", (ctx.author.id, item['id']))
        result = cursor.fetchone()

        if result:
            cursor.execute("UPDATE user_inventory SET count = count + 1 WHERE user_id = %s AND item_id = %s", (ctx.author.id, item['id']))
        else:
            cursor.execute("INSERT INTO user_inventory (user_id, item_id, count) VALUES (%s, %s, 1)", (ctx.author.id, item['id']))

        db.commit()
        del self.pending_drops[ctx.guild.id]

        await ctx.send(f"🎉 {ctx.author.mention} picked up **{item['name']}**!")

    @commands.command(name="inventory")
    async def inventory(self, ctx, page: int = 1, member: discord.Member = None):
        """Shows the inventory of the user, 5 items per page. Use !inventory 2 for page 2."""
        member = member or ctx.author
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT li.name, li.tier, li.attack, li.defense, li.description, ui.count
            FROM user_inventory ui
            JOIN loot_items li ON ui.item_id = li.id
            WHERE ui.user_id = %s
        """, (member.id,))
        items = cursor.fetchall()

        if not items:
            await ctx.send(f"📦 {member.display_name} has no items in their inventory.")
            return

        # Sort by tier, then name
        tier_order = {'legendary': 5, 'mythic': 4, 'rare': 3, 'uncommon': 2, 'common': 1}
        items.sort(key=lambda i: (-tier_order.get(i['tier'], 0), i['name']))

        items_per_page = 5
        total_pages = (len(items) + items_per_page - 1) // items_per_page

        if page < 1 or page > total_pages:
            await ctx.send(f"❌ Invalid page number. There are {total_pages} page(s).")
            return

        start = (page - 1) * items_per_page
        end = start + items_per_page
        items_page = items[start:end]

        embed = discord.Embed(
            title=f"{member.display_name}'s Inventory (Page {page}/{total_pages})",
            color=discord.Color.green()
        )
        for item in items_page:
            embed.add_field(
                name=f"{item['name']} × {item['count']} ({item['tier'].title()})",
                value=f"🗡️ {item['attack']} | 🛡️ {item['defense']}\n{item['description']}",
                inline=False
            )
        embed.set_thumbnail(url=member.avatar.url if member.avatar else discord.Embed.Empty)

        await ctx.send(embed=embed)

# Setup function for cog
async def setup(bot):
    await bot.add_cog(LootBoxCog(bot))
