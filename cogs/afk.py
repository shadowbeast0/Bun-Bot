from datetime import datetime, timezone

import discord
from discord.ext import commands

from utils.helpers import format_duration, truncate


class AFK(commands.Cog):
    category = "Community"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS afk (
                guild_id BIGINT,
                user_id BIGINT,
                reason TEXT,
                since DATETIME,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        self.db.commit()
        self._cache = {}
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM afk")
        for row in cur.fetchall():
            self._cache[(row["guild_id"], row["user_id"])] = row

    @commands.hybrid_command()
    @commands.guild_only()
    async def afk(self, ctx, *, reason: str = "AFK"):
        """Set yourself as AFK. I'll tell people who mention you."""
        now = datetime.now(timezone.utc)
        row = {"guild_id": ctx.guild.id, "user_id": ctx.author.id, "reason": reason[:300], "since": now}
        cur = self.db.cursor()
        cur.execute("DELETE FROM afk WHERE guild_id = %s AND user_id = %s", (ctx.guild.id, ctx.author.id))
        cur.execute("INSERT INTO afk (guild_id, user_id, reason, since) VALUES (%s, %s, %s, %s)",
                    (ctx.guild.id, ctx.author.id, row["reason"], now))
        self.db.commit()
        self._cache[(ctx.guild.id, ctx.author.id)] = row
        if ctx.guild.me.guild_permissions.manage_nicknames and ctx.author.top_role < ctx.guild.me.top_role \
                and ctx.author != ctx.guild.owner and not ctx.author.display_name.startswith("[AFK]"):
            try:
                await ctx.author.edit(nick=f"[AFK] {ctx.author.display_name}"[:32])
            except discord.HTTPException:
                pass
        await ctx.send(f"💤 {ctx.author.mention} is now AFK: {truncate(reason, 200)}",
                       allowed_mentions=discord.AllowedMentions.none())

    async def _clear(self, member):
        self._cache.pop((member.guild.id, member.id), None)
        cur = self.db.cursor()
        cur.execute("DELETE FROM afk WHERE guild_id = %s AND user_id = %s", (member.guild.id, member.id))
        self.db.commit()
        if member.nick and member.nick.startswith("[AFK] "):
            try:
                await member.edit(nick=member.nick[6:] or None)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        key = (message.guild.id, message.author.id)
        if key in self._cache:
            ctx = await self.bot.get_context(message)
            if ctx.command is None or ctx.command.name != "afk":
                since = self._cache[key]["since"]
                if since.tzinfo is None:
                    since = since.replace(tzinfo=timezone.utc)
                await self._clear(message.author)
                away = format_duration((datetime.now(timezone.utc) - since).total_seconds())
                try:
                    await message.channel.send(f"👋 Welcome back {message.author.mention}! You were AFK for {away}.",
                                               delete_after=10, allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    pass
        notes = []
        for user in message.mentions[:5]:
            row = self._cache.get((message.guild.id, user.id))
            if row and user.id != message.author.id:
                since = row["since"].replace(tzinfo=timezone.utc) if row["since"].tzinfo is None else row["since"]
                notes.append(f"💤 **{user.display_name}** is AFK: {truncate(row['reason'], 200)} "
                             f"({discord.utils.format_dt(since, 'R')})")
        if notes:
            try:
                await message.reply("\n".join(notes), mention_author=False,
                                    allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(AFK(bot))
