import random
import time
from typing import Optional

import discord
from discord.ext import commands

XP_COOLDOWN = 60
XP_RANGE = (15, 25)


def xp_for_level(level):
    """Total XP needed to reach a level."""
    return 5 * level ** 3 // 3 + 50 * level ** 2 // 2 + 100 * level if level > 0 else 0


def level_from_xp(xp):
    level = 0
    while xp >= xp_for_level(level + 1):
        level += 1
    return level


def progress_bar(current, needed, width=14):
    filled = int(width * current / needed) if needed else width
    return "█" * filled + "░" * (width - filled)


class Leveling(commands.Cog):
    category = "Leveling"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self._cooldowns = {}
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS xp_levels (
                guild_id BIGINT,
                user_id BIGINT,
                xp INT DEFAULT 0,
                level INT DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS xp_settings (
                guild_id BIGINT PRIMARY KEY,
                enabled BOOLEAN DEFAULT TRUE,
                announce_channel BIGINT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS xp_rewards (
                guild_id BIGINT,
                level INT,
                role_id BIGINT,
                PRIMARY KEY (guild_id, level)
            )
        """)
        self.db.commit()

    def _settings(self, guild_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM xp_settings WHERE guild_id = %s", (guild_id,))
        return cur.fetchone() or {"enabled": True, "announce_channel": None}

    def _save_settings(self, guild_id, enabled, channel_id):
        cur = self.db.cursor()
        cur.execute("DELETE FROM xp_settings WHERE guild_id = %s", (guild_id,))
        cur.execute("INSERT INTO xp_settings (guild_id, enabled, announce_channel) VALUES (%s, %s, %s)",
                    (guild_id, enabled, channel_id))
        self.db.commit()

    def get(self, guild_id, user_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT xp, level FROM xp_levels WHERE guild_id = %s AND user_id = %s", (guild_id, user_id))
        return cur.fetchone() or {"xp": 0, "level": 0}

    def add_xp(self, guild_id, user_id, amount):
        cur = self.db.cursor(dictionary=True)
        cur.execute("""
            INSERT INTO xp_levels (guild_id, user_id, xp, level) VALUES (%s, %s, %s, 0)
            ON DUPLICATE KEY UPDATE xp = xp + %s
        """, (guild_id, user_id, amount, amount))
        cur.execute("SELECT xp, level FROM xp_levels WHERE guild_id = %s AND user_id = %s", (guild_id, user_id))
        row = cur.fetchone()
        new_level = level_from_xp(row["xp"])
        leveled = new_level > row["level"]
        if new_level != row["level"]:
            cur.execute("UPDATE xp_levels SET level = %s WHERE guild_id = %s AND user_id = %s",
                        (new_level, guild_id, user_id))
        self.db.commit()
        return new_level if leveled else None

    def rank_of(self, guild_id, user_id):
        data = self.get(guild_id, user_id)
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT COUNT(*) AS n FROM xp_levels WHERE guild_id = %s AND xp > %s", (guild_id, data["xp"]))
        return cur.fetchone()["n"] + 1

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        key = (message.guild.id, message.author.id)
        now = time.monotonic()
        if now - self._cooldowns.get(key, 0) < XP_COOLDOWN:
            return
        settings = self._settings(message.guild.id)
        if not settings["enabled"]:
            return
        ctx = await self.bot.get_context(message)
        if ctx.valid:
            return
        self._cooldowns[key] = now
        new_level = self.add_xp(message.guild.id, message.author.id, random.randint(*XP_RANGE))
        if new_level is None:
            return
        reward_text = ""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT role_id FROM xp_rewards WHERE guild_id = %s AND level <= %s", (message.guild.id, new_level))
        roles = [message.guild.get_role(r["role_id"]) for r in cur.fetchall()]
        roles = [r for r in roles if r and r not in message.author.roles and r < message.guild.me.top_role]
        if roles:
            try:
                await message.author.add_roles(*roles, reason=f"Reached level {new_level}")
                reward_text = " and earned " + ", ".join(f"**{r.name}**" for r in roles)
            except discord.HTTPException:
                pass
        channel = message.guild.get_channel(settings["announce_channel"] or 0) or message.channel
        try:
            await channel.send(f"🎉 {message.author.mention} reached **level {new_level}**{reward_text}!")
        except discord.HTTPException:
            pass

    @commands.hybrid_command(aliases=["level", "xp", "lvl"])
    @commands.guild_only()
    async def rank(self, ctx, member: Optional[discord.Member] = None):
        """Show a member's level, XP and server rank."""
        member = member or ctx.author
        data = self.get(ctx.guild.id, member.id)
        level = level_from_xp(data["xp"])
        floor, ceiling = xp_for_level(level), xp_for_level(level + 1)
        into, needed = data["xp"] - floor, ceiling - floor
        embed = discord.Embed(title=f"📈 {member.display_name}", color=member.color if member.color.value else discord.Color.blurple())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Level", value=level)
        embed.add_field(name="Rank", value=f"#{self.rank_of(ctx.guild.id, member.id)}")
        embed.add_field(name="Total XP", value=data["xp"])
        embed.add_field(name="Progress", value=f"`{progress_bar(into, needed)}` {into}/{needed} XP", inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(aliases=["xplb", "levels", "toplevels"])
    @commands.guild_only()
    async def levelboard(self, ctx, page: int = 1):
        """Top members by XP."""
        page = max(1, page)
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT user_id, xp FROM xp_levels WHERE guild_id = %s ORDER BY xp DESC LIMIT %s OFFSET %s",
                    (ctx.guild.id, 10, (page - 1) * 10))
        rows = cur.fetchall()
        if not rows:
            return await ctx.send("No one has earned XP yet on this page.")
        lines = []
        for i, row in enumerate(rows, start=(page - 1) * 10 + 1):
            member = ctx.guild.get_member(row["user_id"])
            name = member.display_name if member else f"User {row['user_id']}"
            lines.append(f"**#{i}** {name} — level {level_from_xp(row['xp'])} ({row['xp']} XP)")
        embed = discord.Embed(title=f"🏆 XP Leaderboard (page {page})", description="\n".join(lines),
                              color=discord.Color.gold())
        await ctx.send(embed=embed)

    @commands.group(name="xpconfig", invoke_without_command=True)
    @commands.has_permissions(manage_guild=True)
    async def xpconfig(self, ctx):
        """Show XP settings and level rewards."""
        settings = self._settings(ctx.guild.id)
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM xp_rewards WHERE guild_id = %s ORDER BY level", (ctx.guild.id,))
        rewards = "\n".join(f"Level {r['level']} → <@&{r['role_id']}>" for r in cur.fetchall()) or "none"
        embed = discord.Embed(title="⚙️ XP settings", color=discord.Color.blurple())
        embed.add_field(name="Enabled", value="Yes" if settings["enabled"] else "No")
        embed.add_field(name="Level-up channel",
                        value=f"<#{settings['announce_channel']}>" if settings["announce_channel"] else "Same channel")
        embed.add_field(name="Rewards", value=rewards, inline=False)
        embed.set_footer(text=f"{ctx.clean_prefix}xpconfig toggle | channel [#ch] | reward <level> <role> | "
                              f"unreward <level> | reset <member>")
        await ctx.send(embed=embed)

    @xpconfig.command(name="toggle")
    @commands.has_permissions(manage_guild=True)
    async def xp_toggle(self, ctx):
        """Turn XP gain on or off."""
        settings = self._settings(ctx.guild.id)
        enabled = not settings["enabled"]
        self._save_settings(ctx.guild.id, enabled, settings["announce_channel"])
        await ctx.send(f"✅ XP is now **{'on' if enabled else 'off'}**.")

    @xpconfig.command(name="channel")
    @commands.has_permissions(manage_guild=True)
    async def xp_channel(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Send level-up messages to one channel (no channel = where they chatted)."""
        settings = self._settings(ctx.guild.id)
        self._save_settings(ctx.guild.id, settings["enabled"], channel.id if channel else None)
        await ctx.send(f"✅ Level-ups go to {channel.mention}." if channel else "✅ Level-ups post where members chat.")

    @xpconfig.command(name="reward")
    @commands.has_permissions(manage_roles=True)
    async def xp_reward(self, ctx, level: int, *, role: discord.Role):
        """Give a role when members reach a level."""
        if role >= ctx.guild.me.top_role or role.managed:
            return await ctx.send("❌ I can't give that role.")
        cur = self.db.cursor()
        cur.execute("DELETE FROM xp_rewards WHERE guild_id = %s AND level = %s", (ctx.guild.id, level))
        cur.execute("INSERT INTO xp_rewards (guild_id, level, role_id) VALUES (%s, %s, %s)", (ctx.guild.id, level, role.id))
        self.db.commit()
        await ctx.send(f"✅ Level {level} now gives {role.mention}.", allowed_mentions=discord.AllowedMentions.none())

    @xpconfig.command(name="unreward")
    @commands.has_permissions(manage_roles=True)
    async def xp_unreward(self, ctx, level: int):
        """Remove the role reward for a level."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM xp_rewards WHERE guild_id = %s AND level = %s", (ctx.guild.id, level))
        self.db.commit()
        await ctx.send(f"✅ Removed the reward for level {level}.")

    @xpconfig.command(name="reset")
    @commands.has_permissions(manage_guild=True)
    async def xp_reset(self, ctx, member: discord.Member):
        """Reset a member's XP to zero."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM xp_levels WHERE guild_id = %s AND user_id = %s", (ctx.guild.id, member.id))
        self.db.commit()
        await ctx.send(f"✅ Reset XP for {member.mention}.")


async def setup(bot):
    await bot.add_cog(Leveling(bot))
