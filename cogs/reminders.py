from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils.helpers import format_duration, parse_duration, truncate

MAX_REMINDER = 365 * 86400
MAX_PER_USER = 25


class Reminders(commands.Cog):
    category = "Community"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT,
                guild_id BIGINT,
                channel_id BIGINT,
                remind_at DATETIME,
                content TEXT,
                created_at DATETIME
            )
        """)
        self.db.commit()
        self.deliver.start()

    def cog_unload(self):
        self.deliver.cancel()

    @commands.hybrid_command(aliases=["remindme", "reminder"])
    @app_commands.describe(when="Like 10m, 2h30m, 3d", text="What to remind you about")
    async def remind(self, ctx, when: str, *, text: str = "something"):
        """Set a reminder, e.g. remind 2h take a break."""
        seconds = parse_duration(when)
        if not 0 < seconds <= MAX_REMINDER:
            return await ctx.send("❌ Use a time like `10m`, `2h30m` or `3d` (max 1 year).", ephemeral=True)
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT COUNT(*) AS n FROM reminders WHERE user_id = %s", (ctx.author.id,))
        if cur.fetchone()["n"] >= MAX_PER_USER:
            return await ctx.send(f"❌ You already have {MAX_PER_USER} reminders. Delete some first.", ephemeral=True)
        now = datetime.now(timezone.utc)
        due = now + timedelta(seconds=seconds)
        cur.execute("INSERT INTO reminders (user_id, guild_id, channel_id, remind_at, content, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (ctx.author.id, ctx.guild.id if ctx.guild else None, ctx.channel.id, due, text[:1500], now))
        self.db.commit()
        await ctx.send(f"⏰ Okay {ctx.author.mention}, I'll remind you {discord.utils.format_dt(due, 'R')}: "
                       f"{truncate(text, 200)}", allowed_mentions=discord.AllowedMentions.none())

    @commands.hybrid_command(aliases=["myreminders"])
    async def reminders(self, ctx):
        """List your upcoming reminders."""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM reminders WHERE user_id = %s ORDER BY remind_at", (ctx.author.id,))
        rows = cur.fetchall()
        if not rows:
            return await ctx.send("You have no reminders.", ephemeral=True)
        lines = []
        for row in rows:
            due = row["remind_at"].replace(tzinfo=timezone.utc)
            lines.append(f"`#{row['id']}` {discord.utils.format_dt(due, 'R')} — {truncate(row['content'], 80)}")
        await ctx.send(embed=discord.Embed(title="⏰ Your reminders", description="\n".join(lines),
                                           color=discord.Color.blurple()), ephemeral=True)

    @commands.hybrid_command(aliases=["delreminder", "cancelreminder"])
    async def forget(self, ctx, reminder_id: int):
        """Delete one of your reminders by its number."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM reminders WHERE id = %s AND user_id = %s", (reminder_id, ctx.author.id))
        self.db.commit()
        if cur.rowcount:
            await ctx.send(f"🗑️ Deleted reminder #{reminder_id}.", ephemeral=True)
        else:
            await ctx.send("❌ You don't have a reminder with that number.", ephemeral=True)

    async def _send(self, row):
        due_text = format_duration((row["remind_at"] - row["created_at"]).total_seconds())
        text = f"⏰ <@{row['user_id']}>, reminder from {due_text} ago: {row['content']}"
        channel = self.bot.get_channel(row["channel_id"]) if row["channel_id"] else None
        if channel is not None:
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True))
                return
            except discord.HTTPException:
                pass
        user = self.bot.get_user(row["user_id"])
        if user:
            try:
                await user.send(text)
            except discord.HTTPException:
                pass

    @tasks.loop(seconds=15)
    async def deliver(self):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM reminders WHERE remind_at <= %s", (datetime.now(timezone.utc),))
        for row in cur.fetchall():
            await self._send(row)
            cur.execute("DELETE FROM reminders WHERE id = %s", (row["id"],))
        self.db.commit()

    @deliver.before_loop
    async def before_deliver(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Reminders(bot))
