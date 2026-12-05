import json
import random
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils.helpers import format_duration, parse_duration

MAX_DURATION = 60 * 86400


def parse_extra_entries(text):
    """'@Role=2, 123456=3' -> {123456: 3, ...}"""
    result = {}
    if not text:
        return result
    for part in re.split(r"[,\s]+", text.strip()):
        if "=" not in part:
            continue
        key, _, value = part.partition("=")
        key = key.strip("<@&>")
        if key.isdigit() and value.isdigit():
            result[int(key)] = int(value)
    return result


def entry_count(member_role_ids, extra):
    return 1 + sum(bonus for role_id, bonus in extra.items() if role_id in member_role_ids)


def pick_winners(entries, count, rng=random):
    """Weighted pick without repeats. entries maps user_id -> number of tickets."""
    pool = {uid: weight for uid, weight in entries.items() if weight > 0}
    winners = []
    while pool and len(winners) < count:
        total = sum(pool.values())
        roll = rng.uniform(0, total)
        upto = 0
        for uid, weight in pool.items():
            upto += weight
            if roll <= upto:
                winners.append(uid)
                del pool[uid]
                break
        else:
            uid = next(iter(pool))
            winners.append(uid)
            del pool[uid]
    return winners


def giveaway_embed(row, entrants=0, ended=False, winners=None):
    end = row["end_time"]
    if isinstance(end, str):
        end = datetime.fromisoformat(end)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if ended:
        text = ", ".join(f"<@{w}>" for w in winners) if winners else "No valid entries 😢"
        embed = discord.Embed(title=f"🎉 {row['prize']}", color=discord.Color.dark_grey(),
                              description=f"**Ended** {discord.utils.format_dt(end, 'R')}\n**Winners:** {text}\n"
                                          f"**Hosted by:** <@{row['host_id']}>")
    else:
        embed = discord.Embed(title=f"🎉 {row['prize']}", color=discord.Color.blurple(),
                              description=f"Click **Enter** to join!\n**Ends:** {discord.utils.format_dt(end, 'R')} "
                                          f"({discord.utils.format_dt(end, 'f')})\n"
                                          f"**Winners:** {row['winners']}\n**Hosted by:** <@{row['host_id']}>")
        if row.get("blacklist_role"):
            embed.add_field(name="Not eligible", value=f"<@&{row['blacklist_role']}>")
        extra = parse_extra_entries(row.get("extra_entries"))
        if extra:
            embed.add_field(name="Bonus entries", value="\n".join(f"<@&{r}> +{b}" for r, b in extra.items()))
    embed.set_footer(text=f"{entrants} entrant(s)")
    embed.timestamp = end
    return embed


class EnterButton(discord.ui.DynamicItem[discord.ui.Button], template=r"giveaway:enter:(?P<id>\d+)"):
    def __init__(self, message_id):
        super().__init__(discord.ui.Button(label="Enter", emoji="🎉", style=discord.ButtonStyle.primary,
                                           custom_id=f"giveaway:enter:{message_id}"))
        self.message_id = message_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["id"]))

    async def callback(self, interaction):
        cog = interaction.client.get_cog("Giveaways")
        await cog.toggle_entry(interaction, self.message_id)


class ParticipantsButton(discord.ui.DynamicItem[discord.ui.Button], template=r"giveaway:list:(?P<id>\d+)"):
    def __init__(self, message_id):
        super().__init__(discord.ui.Button(label="Participants", emoji="📋", style=discord.ButtonStyle.secondary,
                                           custom_id=f"giveaway:list:{message_id}"))
        self.message_id = message_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["id"]))

    async def callback(self, interaction):
        cog = interaction.client.get_cog("Giveaways")
        entries = cog.entries(self.message_id)
        lines = [f"<@{uid}> — {n} entr{'y' if n == 1 else 'ies'}" for uid, n in entries.items()]
        text = "\n".join(lines[:40]) + (f"\n…and {len(lines) - 40} more" if len(lines) > 40 else "")
        embed = discord.Embed(title=f"📋 Participants ({len(lines)})", description=text or "No one yet.",
                              color=discord.Color.green())
        await interaction.response.send_message(embed=embed, ephemeral=True)


def giveaway_view(message_id, ended=False):
    view = discord.ui.View(timeout=None)
    enter = EnterButton(message_id)
    enter.item.disabled = ended
    view.add_item(enter)
    view.add_item(ParticipantsButton(message_id))
    return view


def manager_check():
    async def predicate(ctx):
        perms = ctx.author.guild_permissions
        if perms.manage_guild or perms.manage_roles or perms.administrator:
            return True
        raise commands.CheckFailure("You need Manage Server or Manage Roles to manage giveaways.")
    return commands.check(predicate)


class Giveaways(commands.Cog):
    category = "Community"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self._last_edit = {}
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS giveaways (
                message_id BIGINT PRIMARY KEY,
                guild_id BIGINT,
                channel_id BIGINT,
                host_id BIGINT,
                prize TEXT,
                winners INT,
                end_time DATETIME,
                ended BOOLEAN DEFAULT FALSE,
                blacklist_role BIGINT,
                extra_entries TEXT,
                winner_ids TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS giveaway_entries (
                message_id BIGINT,
                user_id BIGINT,
                entries INT DEFAULT 1,
                PRIMARY KEY (message_id, user_id)
            )
        """)
        self.db.commit()

    async def cog_load(self):
        self.bot.add_dynamic_items(EnterButton, ParticipantsButton)
        self.end_due.start()

    async def cog_unload(self):
        self.end_due.cancel()
        self.bot.remove_dynamic_items(EnterButton, ParticipantsButton)

    def get(self, message_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM giveaways WHERE message_id = %s", (message_id,))
        return cur.fetchone()

    def entries(self, message_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT user_id, entries FROM giveaway_entries WHERE message_id = %s", (message_id,))
        return {row["user_id"]: row["entries"] for row in cur.fetchall()}

    async def toggle_entry(self, interaction, message_id):
        row = self.get(message_id)
        if not row or row["ended"]:
            return await interaction.response.send_message("❌ This giveaway has ended.", ephemeral=True)
        member = interaction.user
        if row["blacklist_role"] and any(r.id == row["blacklist_role"] for r in member.roles):
            return await interaction.response.send_message("🚫 You can't enter this giveaway.", ephemeral=True)
        cur = self.db.cursor()
        cur.execute("SELECT entries FROM giveaway_entries WHERE message_id = %s AND user_id = %s",
                    (message_id, member.id))
        if cur.fetchone():
            cur.execute("DELETE FROM giveaway_entries WHERE message_id = %s AND user_id = %s", (message_id, member.id))
            text = "❌ You left the giveaway."
        else:
            count = entry_count({r.id for r in member.roles}, parse_extra_entries(row["extra_entries"]))
            cur.execute("INSERT INTO giveaway_entries (message_id, user_id, entries) VALUES (%s, %s, %s)",
                        (message_id, member.id, count))
            text = f"✅ You're in with **{count}** entr{'y' if count == 1 else 'ies'}! Click again to leave."
        self.db.commit()
        await interaction.response.send_message(text, ephemeral=True)
        now = time.monotonic()
        if now - self._last_edit.get(message_id, 0) > 5:
            self._last_edit[message_id] = now
            try:
                await interaction.message.edit(embed=giveaway_embed(row, len(self.entries(message_id))))
            except discord.HTTPException:
                pass

    async def finish(self, row, reroll=False):
        entries = self.entries(row["message_id"])
        guild = self.bot.get_guild(row["guild_id"])
        if guild:
            entries = {uid: n for uid, n in entries.items() if guild.get_member(uid)}
        winners = pick_winners(entries, row["winners"])
        cur = self.db.cursor()
        cur.execute("UPDATE giveaways SET ended = %s, winner_ids = %s WHERE message_id = %s",
                    (True, json.dumps(winners), row["message_id"]))
        self.db.commit()
        channel = self.bot.get_channel(row["channel_id"])
        if channel is None:
            return winners
        try:
            message = await channel.fetch_message(row["message_id"])
            await message.edit(embed=giveaway_embed(row, len(entries), ended=True, winners=winners),
                               view=giveaway_view(row["message_id"], ended=True))
        except discord.HTTPException:
            message = None
        mentions = ", ".join(f"<@{w}>" for w in winners)
        if winners:
            verb = "New winner(s)" if reroll else "Congratulations"
            text = f"🎉 {verb} {mentions}! You won **{row['prize']}**!"
        else:
            text = f"😢 Nobody entered the giveaway for **{row['prize']}**."
        try:
            if message:
                await message.reply(text, allowed_mentions=discord.AllowedMentions(users=True))
            else:
                await channel.send(text)
        except discord.HTTPException:
            pass
        for uid in winners:
            user = self.bot.get_user(uid)
            if user:
                try:
                    await user.send(f"🎁 You won **{row['prize']}** in **{channel.guild.name}**! {channel.mention}")
                except discord.HTTPException:
                    pass
        return winners

    @tasks.loop(seconds=15)
    async def end_due(self):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM giveaways WHERE ended = %s AND end_time <= %s", (False, datetime.now(timezone.utc)))
        for row in cur.fetchall():
            await self.finish(row)

    @end_due.before_loop
    async def before_end_due(self):
        await self.bot.wait_until_ready()

    def _find(self, guild_id, message_id):
        if not str(message_id).isdigit():
            return None
        row = self.get(int(message_id))
        return row if row and row["guild_id"] == guild_id else None

    @commands.hybrid_group(name="giveaway", aliases=["g", "gw"], invoke_without_command=True)
    @commands.guild_only()
    async def giveaway(self, ctx):
        """Run giveaways with buttons, bonus entries and rerolls."""
        await ctx.send(
            f"Use `{ctx.clean_prefix}giveaway start <duration> <winners> <prize>`, `end`, `reroll`, `cancel` or `list`.")

    @giveaway.command(name="start")
    @manager_check()
    @commands.bot_has_permissions(send_messages=True, embed_links=True)
    @app_commands.describe(duration="Like 30m, 2h, 1d", winners="Number of winners", prize="What you're giving away",
                           blacklist_role="Members with this role can't enter",
                           extra_entries="Bonus entries per role, like @Booster=2 @VIP=3")
    async def giveaway_start(self, ctx, duration: str, winners: int, prize: str,
                             blacklist_role: Optional[discord.Role] = None, *, extra_entries: Optional[str] = None):
        """Start a giveaway in this channel."""
        seconds = parse_duration(duration)
        if not 10 <= seconds <= MAX_DURATION:
            return await ctx.send("❌ Duration must be between 10s and 60d, like `30m` or `2d`.", ephemeral=True)
        if not 1 <= winners <= 50:
            return await ctx.send("❌ Winners must be between 1 and 50.", ephemeral=True)
        end = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        row = {"prize": prize[:200], "winners": winners, "end_time": end, "host_id": ctx.author.id,
               "blacklist_role": blacklist_role.id if blacklist_role else None, "extra_entries": extra_entries}
        message = await ctx.channel.send(embed=giveaway_embed(row))
        await message.edit(view=giveaway_view(message.id))
        cur = self.db.cursor()
        cur.execute("""INSERT INTO giveaways (message_id, guild_id, channel_id, host_id, prize, winners, end_time,
                       ended, blacklist_role, extra_entries) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (message.id, ctx.guild.id, ctx.channel.id, ctx.author.id, row["prize"], winners, end, False,
                     row["blacklist_role"], extra_entries))
        self.db.commit()
        if ctx.interaction:
            await ctx.send(f"✅ Giveaway started! Ends in {format_duration(seconds)}.", ephemeral=True)
        else:
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

    @giveaway.command(name="end")
    @manager_check()
    async def giveaway_end(self, ctx, message_id: str):
        """End a giveaway now and pick winners."""
        row = self._find(ctx.guild.id, message_id)
        if not row or row["ended"]:
            return await ctx.send("❌ No running giveaway with that message ID.", ephemeral=True)
        await ctx.defer(ephemeral=True)
        await self.finish(row)
        await ctx.send("✅ Giveaway ended.", ephemeral=True)

    @giveaway.command(name="reroll")
    @manager_check()
    async def giveaway_reroll(self, ctx, message_id: str, winners: Optional[int] = None):
        """Pick new winners for a finished giveaway."""
        row = self._find(ctx.guild.id, message_id)
        if not row or not row["ended"]:
            return await ctx.send("❌ No finished giveaway with that message ID.", ephemeral=True)
        await ctx.defer(ephemeral=True)
        if winners:
            row = dict(row, winners=max(1, min(50, winners)))
        await self.finish(row, reroll=True)
        await ctx.send("🔁 Rerolled.", ephemeral=True)

    @giveaway.command(name="cancel")
    @manager_check()
    async def giveaway_cancel(self, ctx, message_id: str):
        """Cancel a giveaway without picking winners."""
        row = self._find(ctx.guild.id, message_id)
        if not row:
            return await ctx.send("❌ No giveaway with that message ID.", ephemeral=True)
        cur = self.db.cursor()
        cur.execute("DELETE FROM giveaways WHERE message_id = %s", (row["message_id"],))
        cur.execute("DELETE FROM giveaway_entries WHERE message_id = %s", (row["message_id"],))
        self.db.commit()
        channel = self.bot.get_channel(row["channel_id"])
        if channel:
            try:
                message = await channel.fetch_message(row["message_id"])
                await message.edit(content="❌ This giveaway was cancelled.", view=None)
            except discord.HTTPException:
                pass
        await ctx.send("❌ Giveaway cancelled.", ephemeral=True)

    @giveaway.command(name="list")
    async def giveaway_list(self, ctx):
        """List running giveaways in this server."""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM giveaways WHERE guild_id = %s AND ended = %s ORDER BY end_time", (ctx.guild.id, False))
        rows = cur.fetchall()
        if not rows:
            return await ctx.send("No giveaways running right now.")
        lines = []
        for row in rows[:15]:
            end = row["end_time"]
            end = end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end
            lines.append(f"**{row['prize']}** in <#{row['channel_id']}> — ends {discord.utils.format_dt(end, 'R')} "
                         f"(`{row['message_id']}`)")
        await ctx.send(embed=discord.Embed(title="🎉 Running giveaways", description="\n".join(lines),
                                           color=discord.Color.blurple()))


async def setup(bot):
    await bot.add_cog(Giveaways(bot))
