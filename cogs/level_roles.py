from datetime import datetime, time, timezone

import discord
from discord.ext import commands, tasks


class MessageTracker(commands.Cog):
    category = "Leveling"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS message_stats (
                user_id BIGINT,
                guild_id BIGINT,
                all_time INT DEFAULT 0,
                daily INT DEFAULT 0,
                weekly INT DEFAULT 0,
                monthly INT DEFAULT 0,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tracked_channels (
                guild_id BIGINT,
                channel_id BIGINT,
                PRIMARY KEY (guild_id, channel_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS level_roles (
                guild_id BIGINT,
                level INT,
                message_count INT,
                role_id BIGINT,
                PRIMARY KEY (guild_id, level)
            )
        """)
        self.db.commit()
        self.reset_counters.start()

    def cog_unload(self):
        self.reset_counters.cancel()

    def _levels(self, guild_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM level_roles WHERE guild_id = %s ORDER BY message_count", (guild_id,))
        return cur.fetchall()

    async def update_user_messages(self, message):
        cur = self.db.cursor(dictionary=True)
        cur.execute("""
            INSERT INTO message_stats (user_id, guild_id, all_time, daily, weekly, monthly)
            VALUES (%s, %s, 1, 1, 1, 1)
            ON DUPLICATE KEY UPDATE all_time = all_time + 1, daily = daily + 1,
                weekly = weekly + 1, monthly = monthly + 1
        """, (message.author.id, message.guild.id))
        self.db.commit()
        cur.execute("SELECT all_time FROM message_stats WHERE user_id = %s AND guild_id = %s",
                    (message.author.id, message.guild.id))
        count = cur.fetchone()["all_time"]
        for lvl in self._levels(message.guild.id):
            if count != lvl["message_count"]:
                continue
            role = message.guild.get_role(lvl["role_id"])
            if role and role not in message.author.roles and role < message.guild.me.top_role:
                try:
                    await message.author.add_roles(role, reason=f"Reached {count} messages")
                except discord.HTTPException:
                    continue
                embed = discord.Embed(title=f"🏆 Level {lvl['level']} Reached!", color=discord.Color.gold(),
                                      description=f"{message.author.mention} just hit {count} messages and unlocked "
                                                  f"**{role.name}**!")
                await message.channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        cur = self.db.cursor()
        cur.execute("SELECT 1 FROM tracked_channels WHERE guild_id = %s AND channel_id = %s",
                    (message.guild.id, message.channel.id))
        if cur.fetchone():
            await self.update_user_messages(message)

    @tasks.loop(time=time(hour=0, minute=0, tzinfo=timezone.utc))
    async def reset_counters(self):
        now = datetime.now(timezone.utc)
        cur = self.db.cursor()
        cur.execute("UPDATE message_stats SET daily = 0")
        if now.weekday() == 0:
            cur.execute("UPDATE message_stats SET weekly = 0")
        if now.day == 1:
            cur.execute("UPDATE message_stats SET monthly = 0")
        self.db.commit()

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def trackchannel(self, ctx, channel: discord.TextChannel):
        """Start counting messages in a channel for message-level roles."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM tracked_channels WHERE guild_id = %s AND channel_id = %s", (ctx.guild.id, channel.id))
        cur.execute("INSERT INTO tracked_channels (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, channel.id))
        self.db.commit()
        await ctx.send(f"✅ Tracking messages in {channel.mention}.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def untrackchannel(self, ctx, channel: discord.TextChannel):
        """Stop counting messages in a channel."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM tracked_channels WHERE guild_id = %s AND channel_id = %s", (ctx.guild.id, channel.id))
        self.db.commit()
        await ctx.send(f"✅ No longer tracking {channel.mention}.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setlevel(self, ctx, level: int, messages: int, *, role: discord.Role):
        """Award a role when a member reaches a message count."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM level_roles WHERE guild_id = %s AND level = %s", (ctx.guild.id, level))
        cur.execute("INSERT INTO level_roles (guild_id, level, message_count, role_id) VALUES (%s, %s, %s, %s)",
                    (ctx.guild.id, level, messages, role.id))
        self.db.commit()
        await ctx.send(f"🎯 Level {level} unlocks {role.mention} at {messages} messages.",
                       allowed_mentions=discord.AllowedMentions.none())

    @commands.command()
    @commands.guild_only()
    async def leaderboard(self, ctx, page: int = 1):
        """Top members by tracked message count."""
        page = max(1, page)
        offset = (page - 1) * 10
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT user_id, all_time FROM message_stats WHERE guild_id = %s ORDER BY all_time DESC "
                    "LIMIT %s OFFSET %s", (ctx.guild.id, 10, offset))
        rows = cur.fetchall()
        embed = discord.Embed(title=f"🏆 Message Leaderboard (Page {page})", color=discord.Color.blurple())
        if not rows:
            embed.description = "No data for this page."
        for i, row in enumerate(rows, start=1 + offset):
            member = ctx.guild.get_member(row["user_id"])
            embed.add_field(name=f"#{i} - {member.display_name if member else row['user_id']}",
                            value=f"{row['all_time']} messages", inline=False)
        if rows:
            embed.set_footer(text=f"Use {ctx.clean_prefix}leaderboard {page + 1} for the next page.")
        await ctx.send(embed=embed)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def resetallmessages(self, ctx):
        """Reset all tracked message counts in this server."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM message_stats WHERE guild_id = %s", (ctx.guild.id,))
        self.db.commit()
        await ctx.send("🔁 All message counts have been reset.")

    @commands.command()
    @commands.guild_only()
    async def messages(self, ctx, member: discord.Member = None):
        """Show daily, weekly, monthly and all-time message counts."""
        member = member or ctx.author
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM message_stats WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        stats = cur.fetchone() or {"all_time": 0, "monthly": 0, "weekly": 0, "daily": 0}
        highest = "None"
        for lvl in reversed(self._levels(ctx.guild.id)):
            if stats["all_time"] >= lvl["message_count"]:
                role = ctx.guild.get_role(lvl["role_id"])
                highest = f"Level {lvl['level']} ({role.name if role else 'deleted role'})"
                break
        embed = discord.Embed(title=f"📊 Message Stats for {member.display_name}", color=discord.Color.green())
        for key in ("all_time", "monthly", "weekly", "daily"):
            embed.add_field(name=key.replace("_", " ").title(), value=stats[key], inline=True)
        embed.add_field(name="Highest Level", value=highest, inline=False)
        await ctx.send(embed=embed)

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def removemessages(self, ctx, member: discord.Member, amount: int):
        """Lower a member's message count and remove roles they no longer qualify for."""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM message_stats WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        stats = cur.fetchone()
        if not stats:
            return await ctx.send("❌ This user has no tracked messages.")
        new = {k: max(0, stats[k] - amount) for k in ("all_time", "daily", "weekly", "monthly")}
        cur.execute("UPDATE message_stats SET all_time = %s, daily = %s, weekly = %s, monthly = %s "
                    "WHERE user_id = %s AND guild_id = %s",
                    (new["all_time"], new["daily"], new["weekly"], new["monthly"], member.id, ctx.guild.id))
        self.db.commit()
        for lvl in self._levels(ctx.guild.id):
            if new["all_time"] < lvl["message_count"]:
                role = ctx.guild.get_role(lvl["role_id"])
                if role and role in member.roles:
                    try:
                        await member.remove_roles(role, reason="Message count fell below level threshold")
                        await ctx.send(f"⬇️ Removed {role.name} from {member.mention}.")
                    except discord.HTTPException:
                        pass
        await ctx.send(f"✅ Updated message counts for {member.mention}.")


async def setup(bot):
    await bot.add_cog(MessageTracker(bot))
