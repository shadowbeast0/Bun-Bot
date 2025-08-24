import discord
from discord.ext import commands
import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

# Load DB credentials
MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_HOST = os.getenv("MYSQL_HOST")
MYSQL_DB = os.getenv("MYSQL_DB")

# SQL connection
db = mysql.connector.connect(
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    database=MYSQL_DB
)
cursor = db.cursor()

# Ensure table exists
cursor.execute("""
CREATE TABLE IF NOT EXISTS log_config (
    guild_id BIGINT PRIMARY KEY,
    channel_id BIGINT NOT NULL
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS nickname_cache (
    user_id BIGINT PRIMARY KEY,
    nickname TEXT
)
""")
db.commit()

class Logging(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def get_log_channel(self, guild: discord.Guild):
        cursor.execute("SELECT channel_id FROM log_config WHERE guild_id = %s", (guild.id,))
        result = cursor.fetchone()
        if result:
            return guild.get_channel(result[0])
        return None

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def logs(self, ctx, channel: discord.TextChannel):
        cursor.execute("""
        INSERT INTO log_config (guild_id, channel_id) VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE channel_id = VALUES(channel_id)
        """, (ctx.guild.id, channel.id))
        db.commit()
        await ctx.send(f"✅ Logs will now be sent to {channel.mention}")

    @commands.Cog.listener()
    async def on_member_join(self, member):
        channel = self.get_log_channel(member.guild)
        if channel:
            embed = discord.Embed(
                title="✅ Member Joined",
                description=f"{member.mention} (`{member}`)",
                color=discord.Color.green()
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            await channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        channel = self.get_log_channel(member.guild)
        if channel:
            embed = discord.Embed(
                title="❌ Member Left or Removed",
                description=f"{member.mention} (`{member}`)",
                color=discord.Color.red()
            )
            embed.set_thumbnail(url=member.display_avatar.url)
            await channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        if message.author.bot or not message.guild:
            return
        channel = self.get_log_channel(message.guild)
        if channel:
            embed = discord.Embed(
                title="🗑️ Message Deleted",
                description=f"**Author:** {message.author.mention}\n**Channel:** {message.channel.mention}",
                color=discord.Color.dark_red()
            )
            embed.add_field(name="Content", value=message.content or "*Empty*", inline=False)
            embed.set_footer(text=f"User ID: {message.author.id}")
            await channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_message_edit(self, before, after):
        if before.author.bot or not before.guild or before.content == after.content:
            return
        channel = self.get_log_channel(before.guild)
        if channel:
            embed = discord.Embed(
                title="✏️ Message Edited",
                description=f"**Author:** {before.author.mention}\n**Channel:** {before.channel.mention}",
                color=discord.Color.orange()
            )
            embed.add_field(name="Before", value=before.content or "*Empty*", inline=False)
            embed.add_field(name="After", value=after.content or "*Empty*", inline=False)
            embed.set_footer(text=f"User ID: {before.author.id}")
            await channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_user_update(self, before, after):
        for guild in self.bot.guilds:
            member = guild.get_member(after.id)
            if not member:
                continue
            channel = self.get_log_channel(guild)
            if not channel:
                continue

            if before.avatar != after.avatar:
                embed = discord.Embed(
                    title="🖼️ Profile Picture Changed",
                    color=discord.Color.blue()
                )
                embed.set_author(name=str(after), icon_url=after.display_avatar.url)
                embed.set_image(url=after.display_avatar.url)
                await channel.send(embed=embed)

            if before.name != after.name:
                embed = discord.Embed(
                    title="📝 Username Changed",
                    description=f"**Before:** `{before.name}`\n**After:** `{after.name}`",
                    color=discord.Color.teal()
                )
                await channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        channel = self.get_log_channel(after.guild)
        if not channel:
            return

        if before.nick != after.nick:
        # Fetch cached old nickname
          cursor.execute("SELECT nickname FROM nickname_cache WHERE user_id = %s", (after.id,))
          result = cursor.fetchone()
          old_nick = result[0] if result else (before.nick or before.name)

          embed = discord.Embed(
              title="🔄 Nickname Changed",
              description=f"**Member:** {after.mention}",
              color=discord.Color.purple()
          )
          embed.add_field(name="Before", value=old_nick or "*None*", inline=True)
          embed.add_field(name="After", value=after.nick or "*None*", inline=True)
          await channel.send(embed=embed)

        # Update nickname in cache
          cursor.execute("""
            INSERT INTO nickname_cache (user_id, nickname)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE nickname = VALUES(nickname)
        """, (after.id, after.nick))
          db.commit()


        before_roles = set(before.roles)
        after_roles = set(after.roles)
        added_roles = list(after_roles - before_roles)
        removed_roles = list(before_roles - after_roles)

        if added_roles or removed_roles:
            embed = discord.Embed(
                title="🎭 Roles Updated",
                description=f"**Member:** {after.mention}",
                color=discord.Color.dark_gold()
            )
            if added_roles:
                embed.add_field(
                    name="✅ Roles Added",
                    value=", ".join(role.mention for role in added_roles),
                    inline=False
                )
            if removed_roles:
                embed.add_field(
                    name="❌ Roles Removed",
                    value=", ".join(role.mention for role in removed_roles),
                    inline=False
                )
            await channel.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Logging(bot))
