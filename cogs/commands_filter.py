import json

import discord
from discord.ext import commands


class CommandFilter(commands.Cog):
    category = "Server Setup"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS command_restrictions (
                guild_id BIGINT PRIMARY KEY,
                allowed_channels TEXT,
                bypass_roles TEXT
            )
        """)
        self.db.commit()

    def _config(self, guild_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM command_restrictions WHERE guild_id = %s", (guild_id,))
        row = cur.fetchone()
        if not row:
            return [], []
        return json.loads(row["allowed_channels"] or "[]"), json.loads(row["bypass_roles"] or "[]")

    def _save(self, guild_id, allowed, bypass):
        cur = self.db.cursor()
        cur.execute("DELETE FROM command_restrictions WHERE guild_id = %s", (guild_id,))
        cur.execute("INSERT INTO command_restrictions (guild_id, allowed_channels, bypass_roles) VALUES (%s, %s, %s)",
                    (guild_id, json.dumps(allowed), json.dumps(bypass)))
        self.db.commit()

    async def bot_check(self, ctx):
        if ctx.guild is None or ctx.author.bot:
            return True
        if ctx.author.guild_permissions.administrator:
            return True
        allowed, bypass = self._config(ctx.guild.id)
        if not allowed or ctx.channel.id in allowed:
            return True
        if any(role.id in bypass for role in ctx.author.roles):
            return True
        where = ", ".join(f"<#{ch}>" for ch in allowed)
        if ctx.interaction:
            await ctx.send(f"🚫 Commands are only allowed in: {where}", ephemeral=True)
            return False
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass
        try:
            await ctx.author.send(f"🚫 You can't use commands in **#{ctx.channel.name}**.\n✅ Use them in: {where}")
        except discord.HTTPException:
            pass
        return False

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def allowcmds(self, ctx, *channels: discord.TextChannel):
        """Only allow commands in these channels (no channels = allow everywhere)."""
        _, bypass = self._config(ctx.guild.id)
        self._save(ctx.guild.id, [ch.id for ch in channels], bypass)
        if channels:
            await ctx.send(f"✅ Commands allowed only in: {', '.join(ch.mention for ch in channels)}")
        else:
            await ctx.send("✅ Commands are allowed in every channel again.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def bypasscmds(self, ctx, *roles: discord.Role):
        """Let these roles use commands anywhere."""
        allowed, _ = self._config(ctx.guild.id)
        self._save(ctx.guild.id, allowed, [r.id for r in roles])
        await ctx.send(f"✅ Bypass roles set to: {', '.join(r.mention for r in roles) or 'none'}")


async def setup(bot):
    await bot.add_cog(CommandFilter(bot))
