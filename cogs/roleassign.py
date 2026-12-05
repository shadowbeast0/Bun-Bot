import re
from datetime import datetime, timedelta, timezone

import discord
from discord.ext import commands, tasks

from utils.helpers import format_duration, parse_duration

HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")


def role_problem(ctx, role):
    if role.is_default() or role.managed:
        return "That role is managed by Discord or an integration."
    if role >= ctx.guild.me.top_role:
        return "I can't manage that role because it is above my highest role."
    if ctx.author != ctx.guild.owner and role >= ctx.author.top_role:
        return "You can't manage a role equal to or above your own highest role."
    return None


class RoleAssign(commands.Cog):
    category = "Roles"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS temproles (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT,
                guild_id BIGINT,
                role_id BIGINT,
                expires_at DATETIME
            )
        """)
        self.db.commit()
        self.check_temproles.start()

    def cog_unload(self):
        self.check_temproles.cancel()

    @tasks.loop(seconds=60)
    async def check_temproles(self):
        now = datetime.now(timezone.utc)
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM temproles WHERE expires_at <= %s", (now,))
        for entry in cur.fetchall():
            guild = self.bot.get_guild(entry["guild_id"])
            member = guild.get_member(entry["user_id"]) if guild else None
            role = guild.get_role(entry["role_id"]) if guild else None
            if member and role and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Temporary role expired")
                    await member.send(f"⏱️ Your temporary role `{role.name}` in **{guild.name}** has expired.")
                except discord.HTTPException:
                    pass
            cur.execute("DELETE FROM temproles WHERE id = %s", (entry["id"],))
        self.db.commit()

    @check_temproles.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def temprole(self, ctx, member: discord.Member, role: discord.Role, duration: str):
        """Give a role for a limited time, e.g. temprole @user VIP 7d."""
        problem = role_problem(ctx, role)
        if problem:
            return await ctx.send(f"❌ {problem}")
        seconds = parse_duration(duration)
        if seconds <= 0:
            return await ctx.send("❌ Invalid duration. Use something like `7d8h5m`.")
        await member.add_roles(role, reason=f"Temp role by {ctx.author} for {format_duration(seconds)}")
        cur = self.db.cursor()
        cur.execute("INSERT INTO temproles (user_id, guild_id, role_id, expires_at) VALUES (%s, %s, %s, %s)",
                    (member.id, ctx.guild.id, role.id, datetime.now(timezone.utc) + timedelta(seconds=seconds)))
        self.db.commit()
        await ctx.send(f"⏳ Gave **{role.name}** to {member.mention} for {format_duration(seconds)}.")

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def role(self, ctx, member: discord.Member, *, role: discord.Role):
        """Add a role to a member, or remove it if they already have it."""
        problem = role_problem(ctx, role)
        if problem:
            return await ctx.send(f"❌ {problem}")
        if role in member.roles:
            await member.remove_roles(role, reason=f"Toggled by {ctx.author}")
            await ctx.send(f"🗑️ Removed **{role.name}** from {member.mention}.")
        else:
            await member.add_roles(role, reason=f"Toggled by {ctx.author}")
            await ctx.send(f"✅ Gave **{role.name}** to {member.mention}.")

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def createrole(self, ctx, name: str, color: str = "#000000"):
        """Create a cosmetic role with no permissions."""
        if not HEX.match(color):
            return await ctx.send("❌ Invalid hex color. Use something like `#ff0000`.")
        role = await ctx.guild.create_role(name=name, colour=discord.Color(int(color.lstrip("#"), 16)),
                                           permissions=discord.Permissions.none(), reason=f"Created by {ctx.author}")
        await ctx.send(f"🎨 Created role {role.mention}.", allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(RoleAssign(bot))
