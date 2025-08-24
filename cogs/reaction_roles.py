import discord
from discord.ext import commands
from discord.utils import get
import os
import json
import mysql.connector
from dotenv import load_dotenv

from discord.abc import GuildChannel
from discord import TextChannel, ForumChannel, Thread

load_dotenv()
MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_DB = os.getenv("MYSQL_DB")
MYSQL_HOST = os.getenv("MYSQL_HOST")

sql_db = mysql.connector.connect(
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    database=MYSQL_DB
)
sql_cursor = sql_db.cursor(dictionary=True)

def initialize_reaction_roles_db():
    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS reaction_roles (
            guild_id BIGINT,
            message_id BIGINT,
            channel_id BIGINT,
            roles_json TEXT,
            PRIMARY KEY (guild_id, message_id)
        )
    """)
    sql_db.commit()

class ReactionRoles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        initialize_reaction_roles_db()

    @commands.command()
    @commands.has_permissions(manage_messages=True)
    async def createembed(self, ctx, hexcolor: str, *, content: str):
        try:
            if not hexcolor.startswith("#") or len(hexcolor) != 7:
                return await ctx.send("❌ Invalid hex format. Use like `#ffcc00`.")
            color = discord.Color(int(hexcolor[1:], 16))
            embed = discord.Embed(description=content, color=color)
            await ctx.send(embed=embed)
        except Exception as e:
            await ctx.send(f"❌ Error: {e}")


    @commands.command()
    @commands.has_permissions(manage_roles=True)
    async def reactionpanel(self, ctx, channel_input: str, *, title: str):
        import re

    # Extract channel ID from mention or raw ID
        match = re.match(r'<#(\d+)>', channel_input)
        channel_id = int(match.group(1)) if match else int(channel_input)

    # Try to get the channel from cache
        channel = ctx.guild.get_channel(channel_id)
        if channel is None:
            return await ctx.send("❌ Channel not found or I can't access it.")

    # ForumChannel can't be used directly to send messages
        from discord import TextChannel, ForumChannel

        if isinstance(channel, ForumChannel):
            return await ctx.send("❌ You can't send a reaction panel in a forum channel. Use a text channel instead.")

        if not isinstance(channel, TextChannel):
            return await ctx.send("❌ Channel must be a text channel.")

        embed = discord.Embed(title=title, description="React to get roles!", color=discord.Color.blurple())
        message = await channel.send(embed=embed)

        sql_cursor.execute("""
        REPLACE INTO reaction_roles (guild_id, message_id, channel_id, roles_json)
        VALUES (%s, %s, %s, %s)
    """, (ctx.guild.id, message.id, channel.id, json.dumps({})))
        sql_db.commit()

        await ctx.send(f"✅ Reaction role panel created in {channel.mention} (Message ID: `{message.id}`)")
    @commands.command()
    @commands.has_permissions(manage_roles=True)
    async def addreactionrole(self, ctx, message_id: int, emoji: str, *, role_name: str):
        role = discord.utils.find(lambda r: r.name.lower() == role_name.lower(), ctx.guild.roles)
        if not role:
            return await ctx.send(f"❌ Role '{role_name}' not found.")

        sql_cursor.execute("SELECT * FROM reaction_roles WHERE guild_id = %s AND message_id = %s", (ctx.guild.id, message_id))
        data = sql_cursor.fetchone()
        if not data:
            return await ctx.send("❌ Reaction role panel not found.")

        roles = json.loads(data["roles_json"])
        roles[emoji] = role.id

        sql_cursor.execute("""
            UPDATE reaction_roles SET roles_json = %s
            WHERE guild_id = %s AND message_id = %s
        """, (json.dumps(roles), ctx.guild.id, message_id))
        sql_db.commit()

        channel = ctx.guild.get_channel(data["channel_id"])
        try:
            message = await channel.fetch_message(message_id)
            await message.add_reaction(emoji)
        except Exception as e:
            return await ctx.send(f"❌ Failed to add reaction: {e}")

        await ctx.send(f"✅ Linked {emoji} to role `{role.name}`.")

    @commands.command()
    @commands.has_permissions(manage_messages=True)
    async def editreactionembed(self, ctx, message_id: int, *, new_desc: str):
        sql_cursor.execute("SELECT * FROM reaction_roles WHERE guild_id = %s AND message_id = %s", (ctx.guild.id, message_id))
        data = sql_cursor.fetchone()
        if not data:
            return await ctx.send("❌ Reaction role panel not found.")

        channel = ctx.guild.get_channel(data["channel_id"])
        message = await channel.fetch_message(message_id)
        if not message.embeds:
            return await ctx.send("❌ No embed found on that message.")

        embed = message.embeds[0]
        embed.description = new_desc
        await message.edit(embed=embed)
        await ctx.send("✅ Embed updated.")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        if payload.member.bot:
            return

        sql_cursor.execute("SELECT * FROM reaction_roles WHERE guild_id = %s AND message_id = %s", (payload.guild_id, payload.message_id))
        data = sql_cursor.fetchone()
        if not data:
            return

        emoji = str(payload.emoji)
        roles = json.loads(data["roles_json"])
        role_id = roles.get(emoji)
        if not role_id:
            return

        guild = self.bot.get_guild(payload.guild_id)
        member = guild.get_member(payload.user_id)
        role = guild.get_role(role_id)
        if role:
            await member.add_roles(role)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload):
        sql_cursor.execute("SELECT * FROM reaction_roles WHERE guild_id = %s AND message_id = %s", (payload.guild_id, payload.message_id))
        data = sql_cursor.fetchone()
        if not data:
            return

        emoji = str(payload.emoji)
        roles = json.loads(data["roles_json"])
        role_id = roles.get(emoji)
        if not role_id:
            return

        guild = self.bot.get_guild(payload.guild_id)
        member = guild.get_member(payload.user_id)
        role = guild.get_role(role_id)
        if role and member:
            await member.remove_roles(role)

async def setup(bot):
    await bot.add_cog(ReactionRoles(bot))