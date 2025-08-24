import discord
from discord.ext import commands, tasks
from discord.utils import get
import re
import asyncio
from datetime import datetime, timedelta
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

class RoleAssign(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.initialize_db()

    def initialize_db(self):
        sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS temproles (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT,
            guild_id BIGINT,
            role_id BIGINT,
            expires_at DATETIME
        )
        """)
        sql_db.commit()

    @tasks.loop(seconds=60)
    async def check_temproles(self):
        now = datetime.utcnow()
        sql_cursor.execute("SELECT * FROM temproles WHERE expires_at <= %s", (now,))
        expired_roles = sql_cursor.fetchall()

        for entry in expired_roles:
            guild = self.bot.get_guild(entry["guild_id"])
            if not guild:
                continue

            member = guild.get_member(entry["user_id"])
            role = guild.get_role(entry["role_id"])
            if member and role and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Temporary role expired")
                    try:
                        await member.send(f"⏱️ Your temporary role `{role.name}` in **{guild.name}** has expired.")
                    except:
                        pass
                except:
                    pass

        sql_cursor.execute("DELETE FROM temproles WHERE expires_at <= %s", (now,))
        sql_db.commit()

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.check_temproles.is_running():
            self.check_temproles.start()

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    async def temprole(self, ctx, member: discord.Member, role_name: str, duration: str):
        role = get(ctx.guild.roles, name=role_name)
        if not role:
            role = discord.utils.find(lambda r: r.name.lower() == role_name.lower(), ctx.guild.roles)
            if not role:
                return await ctx.send(f"❌ Role '{role_name}' not found.")

        if role >= ctx.guild.me.top_role:
            return await ctx.send("❌ I can't modify that role due to role hierarchy.")

        match = re.match(r'(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$', duration)
        if not match:
            return await ctx.send("❌ Invalid duration format. Use like `7d8h5m2s`.")

        days, hours, minutes, seconds = map(lambda x: int(x) if x else 0, match.groups())
        total_seconds = days * 86400 + hours * 3600 + minutes * 60 + seconds

        if total_seconds <= 0:
            return await ctx.send("❌ Duration must be greater than zero.")

        expires_at = datetime.utcnow() + timedelta(seconds=total_seconds)

        try:
            await member.add_roles(role)
            sql_cursor.execute("""
                INSERT INTO temproles (user_id, guild_id, role_id, expires_at)
                VALUES (%s, %s, %s, %s)
            """, (member.id, ctx.guild.id, role.id, expires_at))
            sql_db.commit()
            await ctx.send(f"⏳ Temporarily assigned role '{role.name}' to {member.mention} for {duration}.")
        except discord.Forbidden:
            await ctx.send("❌ I don't have permission to manage that role.")
        except Exception as e:
            await ctx.send(f"❌ An error occurred: {e}")

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    async def role(self, ctx, member: discord.Member, *, role_name: str):
        role = get(ctx.guild.roles, name=role_name)
        if not role:
            role = discord.utils.find(lambda r: r.name.lower() == role_name.lower(), ctx.guild.roles)
            if not role:
                return await ctx.send(f"❌ Role '{role_name}' not found.")

        if role >= ctx.guild.me.top_role:
            return await ctx.send("❌ I can't modify that role due to role hierarchy.")

        try:
            if role in member.roles:
                await member.remove_roles(role)
                await ctx.send(f"🗑️ Removed role '{role.name}' from {member.mention}.")
            else:
                await member.add_roles(role)
                await ctx.send(f"✅ Assigned role '{role.name}' to {member.mention}.")
        except discord.Forbidden:
            await ctx.send("❌ I don't have permission to manage that role.")
        except Exception as e:
            await ctx.send(f"❌ An error occurred: {e}")

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    async def createrole(self, ctx, name: str, color: str = "#000000"):
        if not color.startswith("#") or len(color) != 7:
            return await ctx.send("❌ Invalid hex color format. Use like `#ff0000`.")

        try:
            hex_color = discord.Color(int(color[1:], 16))
        except ValueError:
            return await ctx.send("❌ Invalid hex color code.")

        try:
            role = await ctx.guild.create_role(name=name, colour=hex_color, permissions=discord.Permissions.none())
            await ctx.send(f"🎨 Created cosmetic role: `{role.name}` with color `{color}`.")
        except discord.Forbidden:
            await ctx.send("❌ I don't have permission to create roles.")
        except Exception as e:
            await ctx.send(f"❌ An error occurred: {e}")

async def setup(bot):
    await bot.add_cog(RoleAssign(bot))
