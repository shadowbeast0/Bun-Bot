import discord
from discord.ext import commands, tasks
from discord.utils import get
from datetime import datetime, timedelta, timezone
import asyncio
import mysql.connector
import os

from dotenv import load_dotenv
load_dotenv()

sql_db = mysql.connector.connect(
    host=os.getenv("MYSQL_HOST"),
    user=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    database=os.getenv("MYSQL_DB")
)
sql_cursor = sql_db.cursor(dictionary=True)

class MessageTracker(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.message_counts = {}
        self.load_config()
        self.update_weekly_monthly.start()

    def load_config(self):
        sql_cursor.execute("""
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

        sql_cursor.execute("""
            CREATE TABLE IF NOT EXISTS tracked_channels (
                guild_id BIGINT,
                channel_id BIGINT,
                PRIMARY KEY (guild_id, channel_id)
            )
        """)

        sql_cursor.execute("""
            CREATE TABLE IF NOT EXISTS level_roles (
                guild_id BIGINT,
                level INT,
                message_count INT,
                role_id BIGINT,
                PRIMARY KEY (guild_id, level)
            )
        """)
        sql_db.commit()

    def cog_unload(self):
        self.update_weekly_monthly.cancel()

    async def update_user_messages(self, message):
        user_id = message.author.id
        guild_id = message.guild.id

        sql_cursor.execute("""
            INSERT INTO message_stats (user_id, guild_id, all_time, daily, weekly, monthly)
            VALUES (%s, %s, 1, 1, 1, 1)
            ON DUPLICATE KEY UPDATE
                all_time = all_time + 1,
                daily = daily + 1,
                weekly = weekly + 1,
                monthly = monthly + 1
        """, (user_id, guild_id))
        sql_db.commit()

        sql_cursor.execute("SELECT all_time FROM message_stats WHERE user_id = %s AND guild_id = %s", (user_id, guild_id))
        count = sql_cursor.fetchone()["all_time"]

        sql_cursor.execute("SELECT * FROM level_roles WHERE guild_id = %s", (guild_id,))
        levels = sorted(sql_cursor.fetchall(), key=lambda x: x["level"])

        for lvl in levels:
            if count == lvl["message_count"]:
                role = message.guild.get_role(lvl["role_id"])
                if role:
                    await message.author.add_roles(role)
                    embed = discord.Embed(
                        title=f"🏆 Level {lvl['level']} Reached!",
                        description=f"{message.author.mention} just hit {lvl['message_count']} messages and unlocked **{role.name}**!",
                        color=discord.Color.gold()
                    )
                    await message.channel.send(embed=embed)
                break

    @commands.Cog.listener()
    async def on_ready(self):
        print("Message Tracker Cog Ready!")

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        sql_cursor.execute("SELECT * FROM tracked_channels WHERE guild_id = %s AND channel_id = %s",
                           (message.guild.id, message.channel.id))
        if sql_cursor.fetchone():
            await self.update_user_messages(message)

    @tasks.loop(minutes=1)
    async def update_weekly_monthly(self):
        now = datetime.now(timezone.utc)
        if now.hour == 0 and now.minute == 0:
            sql_cursor.execute("UPDATE message_stats SET daily = 0")

            if now.weekday() == 0:
                sql_cursor.execute("UPDATE message_stats SET weekly = 0")
            if now.day == 1:
                sql_cursor.execute("UPDATE message_stats SET monthly = 0")

            sql_db.commit()

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def trackchannel(self, ctx, channel: discord.TextChannel):
        sql_cursor.execute("REPLACE INTO tracked_channels (guild_id, channel_id) VALUES (%s, %s)",
                           (ctx.guild.id, channel.id))
        sql_db.commit()
        await ctx.send(f"✅ Tracking messages in {channel.mention}.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setlevel(self, ctx, level: int, messages: int, role: discord.Role):
        sql_cursor.execute("REPLACE INTO level_roles (guild_id, level, message_count, role_id) VALUES (%s, %s, %s, %s)",
                           (ctx.guild.id, level, messages, role.id))
        sql_db.commit()
        await ctx.send(f"🎯 Set level {level} at {messages} messages with role {role.mention}.")

    @commands.command()
    async def leaderboard(self, ctx, page: int = 1):
      per_page = 10
      offset = (page - 1) * per_page

      sql_cursor.execute("""
        SELECT user_id, all_time
        FROM message_stats
        WHERE guild_id = %s
        ORDER BY all_time DESC
        LIMIT %s OFFSET %s
    """, (ctx.guild.id, per_page, offset))
      rows = sql_cursor.fetchall()

      embed = discord.Embed(
        title=f"🏆 Message Leaderboard (Page {page})",
        color=discord.Color.blurple()
    )

      if not rows:
        embed.description = "No data found for this page."
      else:
        for i, row in enumerate(rows, start=1 + offset):
            user = ctx.guild.get_member(row["user_id"])
            name = user.display_name if user else f"User {row['user_id']}"
            embed.add_field(name=f"#{i} - {name}", value=f"{row['all_time']} messages", inline=False)

        # 📝 Add a footer for next page tip
        embed.set_footer(text=f"Use !leaderboard {page + 1} to view the next page.")

      await ctx.send(embed=embed)


    @commands.command()
    @commands.has_permissions(administrator=True)
    async def resetallmessages(self, ctx):
        sql_cursor.execute("DELETE FROM message_stats WHERE guild_id = %s", (ctx.guild.id,))
        sql_db.commit()
        await ctx.send("🔁 All message counts have been reset.")

    @commands.command()
    async def messages(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = member.id
        guild_id = ctx.guild.id

        sql_cursor.execute("SELECT * FROM message_stats WHERE user_id = %s AND guild_id = %s", (user_id, guild_id))
        stats = sql_cursor.fetchone()

        sql_cursor.execute("SELECT * FROM level_roles WHERE guild_id = %s ORDER BY level DESC", (guild_id,))
        levels = sql_cursor.fetchall()

        highest_level = "None"
        for lvl in levels:
            if stats and stats["all_time"] >= lvl["message_count"]:
                role = ctx.guild.get_role(lvl["role_id"])
                if role:
                    highest_level = f"Level {lvl['level']} ({role.name})"
                    break

        embed = discord.Embed(
            title=f"📊 Message Stats for {member.display_name}",
            color=discord.Color.green()
        )
        embed.add_field(name="All Time", value=stats["all_time"] if stats else 0, inline=True)
        embed.add_field(name="Monthly", value=stats["monthly"] if stats else 0, inline=True)
        embed.add_field(name="Weekly", value=stats["weekly"] if stats else 0, inline=True)
        embed.add_field(name="Daily", value=stats["daily"] if stats else 0, inline=True)
        embed.add_field(name="Highest Level", value=highest_level, inline=False)
        await ctx.send(embed=embed)


    @commands.command()
    @commands.has_permissions(administrator=True)
    async def removemessages(self, ctx, member: discord.Member, amount: int):
        sql_cursor.execute("SELECT * FROM message_stats WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        stats = sql_cursor.fetchone()

        if not stats:
            return await ctx.send("❌ This user has no tracked messages.")

        new_all_time = max(0, stats["all_time"] - amount)
        new_daily = max(0, stats["daily"] - amount)
        new_weekly = max(0, stats["weekly"] - amount)
        new_monthly = max(0, stats["monthly"] - amount)

        sql_cursor.execute("""
            UPDATE message_stats
            SET all_time = %s, daily = %s, weekly = %s, monthly = %s
            WHERE user_id = %s AND guild_id = %s
        """, (new_all_time, new_daily, new_weekly, new_monthly, member.id, ctx.guild.id))
        sql_db.commit()

        sql_cursor.execute("SELECT * FROM level_roles WHERE guild_id = %s ORDER BY level DESC", (ctx.guild.id,))
        levels = sql_cursor.fetchall()

        for lvl in levels:
            if new_all_time < lvl["message_count"]:
                role = ctx.guild.get_role(lvl["role_id"])
                if role in member.roles:
                    await member.remove_roles(role, reason="Message count fell below level threshold")
                    await ctx.send(f"⬇️ Removed {role.name} from {member.mention} due to lower message count.")
        await ctx.send(f"✅ Updated message counts for {member.mention}.")

async def setup(bot):
    await bot.add_cog(MessageTracker(bot))
