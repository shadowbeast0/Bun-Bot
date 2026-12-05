import json

import discord
from discord.ext import commands


class AutoRole(commands.Cog):
    category = "Roles"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS auto_roles (
                guild_id BIGINT PRIMARY KEY,
                human_roles TEXT,
                bot_roles TEXT
            )
        """)
        self.db.commit()

    def _get(self, guild_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM auto_roles WHERE guild_id = %s", (guild_id,))
        row = cur.fetchone()
        if not row:
            return [], []
        return json.loads(row["human_roles"] or "[]"), json.loads(row["bot_roles"] or "[]")

    def _save(self, guild_id, humans, bots):
        cur = self.db.cursor()
        cur.execute("DELETE FROM auto_roles WHERE guild_id = %s", (guild_id,))
        cur.execute("INSERT INTO auto_roles (guild_id, human_roles, bot_roles) VALUES (%s, %s, %s)",
                    (guild_id, json.dumps(humans), json.dumps(bots)))
        self.db.commit()

    def _check_role(self, ctx, role):
        if role.managed or role.is_default():
            return "That role is managed by Discord or an integration and can't be given out."
        if role >= ctx.guild.me.top_role:
            return "That role is above my highest role. Move my role higher first."
        if role.permissions.administrator:
            return "I won't auto-assign a role with Administrator."
        return None

    @commands.hybrid_group(name="autorole", invoke_without_command=True, fallback="list")
    @commands.has_permissions(manage_roles=True)
    async def autorole(self, ctx):
        """Show the roles given automatically to new members."""
        humans, bots = self._get(ctx.guild.id)
        fmt = lambda ids: ", ".join(f"<@&{i}>" for i in ids if ctx.guild.get_role(i)) or "none"
        embed = discord.Embed(title="🤖 Auto roles", color=discord.Color.blurple())
        embed.add_field(name="New members", value=fmt(humans), inline=False)
        embed.add_field(name="New bots", value=fmt(bots), inline=False)
        await ctx.send(embed=embed)

    @autorole.command(name="add")
    @commands.has_permissions(manage_roles=True)
    async def autorole_add(self, ctx, role: discord.Role, bots: bool = False):
        """Give a role to every new member (set bots to true for bot accounts)."""
        problem = self._check_role(ctx, role)
        if problem:
            return await ctx.send(f"❌ {problem}", ephemeral=True)
        humans, bot_roles = self._get(ctx.guild.id)
        target = bot_roles if bots else humans
        if role.id in target:
            return await ctx.send("❌ That role is already an auto role.", ephemeral=True)
        target.append(role.id)
        self._save(ctx.guild.id, humans, bot_roles)
        await ctx.send(f"✅ New {'bots' if bots else 'members'} will get {role.mention}.")

    @autorole.command(name="remove")
    @commands.has_permissions(manage_roles=True)
    async def autorole_remove(self, ctx, role: discord.Role):
        """Stop giving a role to new members."""
        humans, bots = self._get(ctx.guild.id)
        if role.id not in humans and role.id not in bots:
            return await ctx.send("❌ That role isn't an auto role.", ephemeral=True)
        humans = [r for r in humans if r != role.id]
        bots = [r for r in bots if r != role.id]
        self._save(ctx.guild.id, humans, bots)
        await ctx.send(f"✅ {role.mention} removed from auto roles.")

    @commands.Cog.listener()
    async def on_member_join(self, member):
        humans, bots = self._get(member.guild.id)
        ids = bots if member.bot else humans
        roles = [r for r in (member.guild.get_role(i) for i in ids) if r and r < member.guild.me.top_role]
        if roles:
            try:
                await member.add_roles(*roles, reason="Auto role")
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(AutoRole(bot))
