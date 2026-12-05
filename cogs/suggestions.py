from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.helpers import format_duration, is_mod, truncate

COOLDOWN = timedelta(hours=24)
STATUS = {
    "approved": ("✅ Approved", discord.Color.green()),
    "denied": ("❌ Denied", discord.Color.red()),
    "considered": ("🤔 Under consideration", discord.Color.gold()),
}


class SuggestionVoteView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    async def _vote(self, interaction, vote):
        db = self.cog.db
        message_id = interaction.message.id
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT vote FROM suggestion_votes WHERE message_id = %s AND user_id = %s",
                    (message_id, interaction.user.id))
        row = cur.fetchone()
        cur.execute("DELETE FROM suggestion_votes WHERE message_id = %s AND user_id = %s",
                    (message_id, interaction.user.id))
        if not row or row["vote"] != vote:
            cur.execute("INSERT INTO suggestion_votes (message_id, user_id, vote) VALUES (%s, %s, %s)",
                        (message_id, interaction.user.id, vote))
        db.commit()
        embed = interaction.message.embeds[0]
        value = self.cog.vote_summary(message_id)
        for i, field in enumerate(embed.fields):
            if field.name == "Community Votes":
                embed.set_field_at(i, name="Community Votes", value=value, inline=False)
                break
        else:
            embed.add_field(name="Community Votes", value=value, inline=False)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="✅", style=discord.ButtonStyle.success, custom_id="suggestion_upvote")
    async def upvote(self, interaction, button):
        await self._vote(interaction, "up")

    @discord.ui.button(label="✖", style=discord.ButtonStyle.danger, custom_id="suggestion_downvote")
    async def downvote(self, interaction, button):
        await self._vote(interaction, "down")

    @discord.ui.button(label="😐", style=discord.ButtonStyle.secondary, custom_id="suggestion_neutral")
    async def neutral(self, interaction, button):
        await self._vote(interaction, "neutral")


class SuggestionModal(discord.ui.Modal, title="Submit a Suggestion"):
    ign = discord.ui.TextInput(label="Your In-Game Name", placeholder="e.g. ByteHero", required=False, max_length=100)
    platform = discord.ui.TextInput(label="Platform (e.g. Discord, Bedwars)", required=False, max_length=100)
    suggestion = discord.ui.TextInput(label="Your Suggestion", style=discord.TextStyle.paragraph, max_length=1000)

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction):
        result = await self.cog.submit(interaction.guild, interaction.user, self.suggestion.value,
                                       self.ign.value or None, self.platform.value or None)
        await interaction.response.send_message(result, ephemeral=True)


class Suggestions(commands.Cog):
    category = "Community"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS suggestions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT,
                guild_id BIGINT,
                ign VARCHAR(100),
                platform VARCHAR(100),
                content TEXT,
                message_id BIGINT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS suggestion_channels (
                guild_id BIGINT PRIMARY KEY,
                channel_id BIGINT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS suggestion_votes (
                message_id BIGINT,
                user_id BIGINT,
                vote ENUM('up', 'down', 'neutral'),
                PRIMARY KEY (message_id, user_id)
            )
        """)
        self.db.commit()
        self.db.add_column("suggestions", "message_id", "BIGINT")
        self.db.add_column("suggestions", "status", "VARCHAR(20)")
        self.vote_view = SuggestionVoteView(self)

    async def cog_load(self):
        self.bot.add_view(self.vote_view)

    def vote_summary(self, message_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT vote, COUNT(*) AS n FROM suggestion_votes WHERE message_id = %s GROUP BY vote",
                    (message_id,))
        counts = {row["vote"]: row["n"] for row in cur.fetchall()}
        return f"✅ {counts.get('up', 0)} | ❌ {counts.get('down', 0)} | 😐 {counts.get('neutral', 0)}"

    async def submit(self, guild, user, content, ign=None, platform=None):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT timestamp FROM suggestions WHERE user_id = %s AND guild_id = %s "
                    "ORDER BY timestamp DESC LIMIT 1", (user.id, guild.id))
        last = cur.fetchone()
        if last and last["timestamp"] and not user.guild_permissions.manage_guild:
            last_time = last["timestamp"]
            if isinstance(last_time, str):
                last_time = datetime.fromisoformat(last_time)
            last_time = last_time.replace(tzinfo=timezone.utc)
            remaining = last_time + COOLDOWN - datetime.now(timezone.utc)
            if remaining.total_seconds() > 0:
                return f"⏳ You can send your next suggestion in {format_duration(remaining.total_seconds())}."
        cur.execute("SELECT channel_id FROM suggestion_channels WHERE guild_id = %s", (guild.id,))
        row = cur.fetchone()
        channel = guild.get_channel(row["channel_id"]) if row else None
        if channel is None:
            return "❌ The suggestions channel isn't set up yet. Ask an admin to run `setsuggestchannel`."
        cur.execute("SELECT COUNT(*) AS n FROM suggestions WHERE guild_id = %s", (guild.id,))
        number = cur.fetchone()["n"] + 1
        embed = discord.Embed(title=f"💡 Suggestion #{number}", description=truncate(content, 4000),
                              color=discord.Color.blue(), timestamp=discord.utils.utcnow())
        embed.set_author(name=str(user), icon_url=user.display_avatar.url)
        if ign:
            embed.add_field(name="IGN", value=ign, inline=True)
        if platform:
            embed.add_field(name="Platform", value=platform, inline=True)
        embed.add_field(name="Community Votes", value="✅ 0 | ❌ 0 | 😐 0", inline=False)
        embed.set_footer(text=f"User ID: {user.id}")
        try:
            message = await channel.send(embed=embed, view=self.vote_view)
        except discord.HTTPException:
            return "❌ I can't post in the suggestions channel. Check my permissions there."
        cur.execute("INSERT INTO suggestions (user_id, guild_id, ign, platform, content, message_id, timestamp) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (user.id, guild.id, ign, platform, content, message.id, datetime.now(timezone.utc)))
        self.db.commit()
        try:
            thread = await message.create_thread(name=f"Suggestion #{number} discussion")
            await thread.send(f"Discuss suggestion #{number} here.")
        except discord.HTTPException:
            pass
        return f"✅ Your suggestion was posted in {channel.mention}!"

    @app_commands.command(name="suggest", description="Submit a suggestion")
    @app_commands.guild_only()
    async def suggest_slash(self, interaction):
        await interaction.response.send_modal(SuggestionModal(self))

    @commands.command(name="suggest")
    @commands.guild_only()
    async def suggest_prefix(self, ctx, *, suggestion: str):
        """Send a suggestion to the suggestions channel (or use /suggest for a form)."""
        result = await self.submit(ctx.guild, ctx.author, suggestion)
        await ctx.send(result)
        if result.startswith("✅"):
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

    @commands.command()
    @commands.has_permissions(manage_guild=True)
    async def setsuggestchannel(self, ctx, channel: discord.TextChannel):
        """Set the channel where suggestions are posted."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM suggestion_channels WHERE guild_id = %s", (ctx.guild.id,))
        cur.execute("INSERT INTO suggestion_channels (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, channel.id))
        self.db.commit()
        await ctx.send(f"✅ Suggestions will now be sent to {channel.mention}.")

    async def _set_status(self, ctx, message_id, status, reason):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM suggestions WHERE guild_id = %s AND message_id = %s", (ctx.guild.id, message_id))
        row = cur.fetchone()
        if not row:
            return await ctx.send("❌ No suggestion with that message ID.")
        cur.execute("SELECT channel_id FROM suggestion_channels WHERE guild_id = %s", (ctx.guild.id,))
        conf = cur.fetchone()
        channel = ctx.guild.get_channel(conf["channel_id"]) if conf else None
        try:
            message = await channel.fetch_message(message_id)
        except (AttributeError, discord.HTTPException):
            return await ctx.send("❌ I couldn't find that suggestion message anymore.")
        label, color = STATUS[status]
        embed = message.embeds[0]
        embed.color = color
        for i, field in enumerate(embed.fields):
            if field.name == "Status":
                embed.remove_field(i)
                break
        embed.add_field(name="Status", value=f"{label} by {ctx.author.mention}\n{truncate(reason or 'No reason given', 900)}",
                        inline=False)
        await message.edit(embed=embed, view=None if status != "considered" else self.vote_view)
        cur.execute("UPDATE suggestions SET status = %s WHERE id = %s", (status, row["id"]))
        self.db.commit()
        author = ctx.guild.get_member(row["user_id"])
        if author:
            try:
                await author.send(f"Your suggestion in **{ctx.guild.name}** was marked **{label}**.\n{message.jump_url}")
            except discord.HTTPException:
                pass
        await ctx.send(f"{label}: suggestion updated.")

    @commands.command()
    @is_mod()
    async def approve(self, ctx, message_id: int, *, reason: Optional[str] = None):
        """Mark a suggestion as approved."""
        await self._set_status(ctx, message_id, "approved", reason)

    @commands.command()
    @is_mod()
    async def deny(self, ctx, message_id: int, *, reason: Optional[str] = None):
        """Mark a suggestion as denied."""
        await self._set_status(ctx, message_id, "denied", reason)

    @commands.command()
    @is_mod()
    async def consider(self, ctx, message_id: int, *, reason: Optional[str] = None):
        """Mark a suggestion as under consideration."""
        await self._set_status(ctx, message_id, "considered", reason)


async def setup(bot):
    await bot.add_cog(Suggestions(bot))
