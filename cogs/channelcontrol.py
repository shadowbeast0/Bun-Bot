import discord
from discord.ext import commands
from discord.utils import get
import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

# SQL connection using .env credentials
MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_HOST = os.getenv("MYSQL_HOST")
MYSQL_DB = os.getenv("MYSQL_DB")

db = mysql.connector.connect(
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    database=MYSQL_DB
)
cursor = db.cursor()

# Create tables
cursor.execute("""
CREATE TABLE IF NOT EXISTS mod_roles (
    guild_id BIGINT PRIMARY KEY,
    roles TEXT
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS default_roles (
    guild_id BIGINT PRIMARY KEY,
    role_ids TEXT
)
""")

# Migrate old column name if needed
try:
    cursor.execute("SELECT role_ids FROM default_roles LIMIT 1")
    cursor.fetchone()  # Prevent unread result error
except mysql.connector.errors.ProgrammingError:
    cursor.execute("ALTER TABLE default_roles CHANGE COLUMN role_id role_ids TEXT")

db.commit()

# Check decorator for mod/admin
def is_mod():
    async def predicate(ctx):
        mod_role_names = ["Moderator"]
        cursor.execute("SELECT roles FROM mod_roles WHERE guild_id = %s", (ctx.guild.id,))
        result = cursor.fetchone()
        if result and result[0]:
            mod_role_names += result[0].split(",")

        user_role_names = [r.name for r in ctx.author.roles]
        return ctx.author.guild_permissions.administrator or any(name in user_role_names for name in mod_role_names)
    return commands.check(predicate)

class ChannelControl(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def get_default_roles(self, guild):
        cursor.execute("SELECT role_ids FROM default_roles WHERE guild_id = %s", (guild.id,))
        result = cursor.fetchone()
        if result and result[0]:
            role_ids = [int(rid) for rid in result[0].split(",")]
            return [get(guild.roles, id=rid) for rid in role_ids if get(guild.roles, id=rid)]
        return []

    @commands.command()
    @is_mod()
    async def slowmode(self, ctx, seconds: int):
        await ctx.channel.edit(slowmode_delay=seconds)
        await ctx.send(f"🐌 Set slowmode to {seconds} seconds.")

    @commands.command()
    @is_mod()
    async def lock(self, ctx):
        default_roles = self.get_default_roles(ctx.guild)
        if not default_roles:
            return await ctx.send("❌ No default roles set. Use `!defaultrole @role1 @role2 ...` to set them.")
        for role in default_roles:
            overwrite = ctx.channel.overwrites_for(role)
            overwrite.send_messages = False
            if overwrite.view_channel is None:
                overwrite.view_channel = True  # Keep channel visible
            await ctx.channel.set_permissions(role, overwrite=overwrite)
        await ctx.send("🔒 Channel locked. Selected roles cannot send messages.")

    @commands.command()
    @is_mod()
    async def unlock(self, ctx):
        default_roles = self.get_default_roles(ctx.guild)
        if not default_roles:
            return await ctx.send("❌ No default roles set. Use `!defaultrole @role1 @role2 ...` to set them.")
        for role in default_roles:
            overwrite = ctx.channel.overwrites_for(role)
            overwrite.send_messages = True
            if overwrite.view_channel is None:
                overwrite.view_channel = True  # Ensure visibility remains
            await ctx.channel.set_permissions(role, overwrite=overwrite)
        await ctx.send("🔓 Channel unlocked. Selected roles can send messages.")

    @commands.command()
    @is_mod()
    async def hide(self, ctx):
        default_roles = self.get_default_roles(ctx.guild)
        if not default_roles:
            return await ctx.send("❌ No default roles set. Use `!defaultrole @role1 @role2 ...` to set them.")
        for role in default_roles:
            overwrite = ctx.channel.overwrites_for(role)
            overwrite.view_channel = False
            await ctx.channel.set_permissions(role, overwrite=overwrite)
        await ctx.send("🙈 Channel hidden from default roles.")

    @commands.command()
    @is_mod()
    async def unhide(self, ctx):
        default_roles = self.get_default_roles(ctx.guild)
        if not default_roles:
            return await ctx.send("❌ No default roles set. Use `!defaultrole @role1 @role2 ...` to set them.")
        for role in default_roles:
            overwrite = ctx.channel.overwrites_for(role)
            overwrite.view_channel = True
            await ctx.channel.set_permissions(role, overwrite=overwrite)
        await ctx.send("👀 Channel visible to default roles.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def defaultrole(self, ctx, *roles: discord.Role):
        if not roles:
            return await ctx.send("❌ Please mention at least one role.")
        role_ids_str = ",".join(str(role.id) for role in roles)
        cursor.execute("""
            INSERT INTO default_roles (guild_id, role_ids)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE role_ids = VALUES(role_ids)
        """, (ctx.guild.id, role_ids_str))
        db.commit()
        mentions = ", ".join(role.mention for role in roles)
        await ctx.send(f"✅ Default roles set to: {mentions}")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def rename(self, ctx, *, new_name: str):
        """Renames the current channel."""
        try:
          old_name = ctx.channel.name
          await ctx.channel.edit(name=new_name)
          await ctx.send(f"✏️ Renamed channel from `{old_name}` to `{new_name}`.")
        except discord.Forbidden:
          await ctx.send("❌ I don’t have permission to rename this channel.")
        except discord.HTTPException as e:
          await ctx.send(f"❌ Failed to rename channel: {e}")

async def setup(bot):
    await bot.add_cog(ChannelControl(bot))
