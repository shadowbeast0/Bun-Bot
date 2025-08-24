import discord
from discord.ext import commands
from discord import app_commands
from discord.ui import Modal, TextInput, View, Button
import mysql.connector
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone

load_dotenv()

# MySQL connection
sql_db = mysql.connector.connect(
    user=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    host=os.getenv("MYSQL_HOST"),
    database=os.getenv("MYSQL_DB")
)
sql_cursor = sql_db.cursor(dictionary=True)

# Create necessary tables
sql_cursor.execute("""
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
sql_cursor.execute("""
    CREATE TABLE IF NOT EXISTS suggestion_channels (
        guild_id BIGINT PRIMARY KEY,
        channel_id BIGINT
    )
""")
sql_cursor.execute("""
    CREATE TABLE IF NOT EXISTS suggestion_votes (
        message_id BIGINT,
        user_id BIGINT,
        vote ENUM('up', 'down', 'neutral'),
        PRIMARY KEY (message_id, user_id)
    )
""")
sql_db.commit()
# Ensure 'message_id' column exists in 'suggestions' table
try:
    sql_cursor.execute("ALTER TABLE suggestions ADD COLUMN message_id BIGINT")
    sql_db.commit()
    print("[Database] 'message_id' column added to 'suggestions' table.")
except mysql.connector.errors.ProgrammingError as e:
    if "Duplicate column name" in str(e):
        print("[Database] 'message_id' column already exists.")
    else:
        raise

# Force collation fix on startup
collation_fix_queries = [
    "ALTER TABLE suggestions CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci",
    "ALTER TABLE suggestion_channels CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci",
    "ALTER TABLE suggestion_votes CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci"
]

for query in collation_fix_queries:
    try:
        sql_cursor.execute(query)
    except mysql.connector.errors.DatabaseError as e:
        if "collation" in str(e).lower() or "convert to character set" in str(e).lower():
            print(f"[Collation Fix] {query} failed or already applied.")
        else:
            raise  # re-raise if it's a different kind of error

sql_db.commit()

class SuggestionVoteView(View):
    def __init__(self, message_id):
        super().__init__(timeout=None)
        self.message_id = message_id

    async def update_vote_embed(self, interaction: discord.Interaction):
        message = await interaction.channel.fetch_message(self.message_id)
        embed = message.embeds[0]

        # Count votes
        sql_cursor.execute("""
            SELECT vote, COUNT(*) as count FROM suggestion_votes
            WHERE message_id = %s GROUP BY vote
        """, (self.message_id,))
        results = {row['vote']: row['count'] for row in sql_cursor.fetchall()}
        up = results.get("up", 0)
        down = results.get("down", 0)
        neutral = results.get("neutral", 0)

        # Add or update field
        field_name = "Community Votes"
        value = f"✅ {up} | ❌ {down} | 😐 {neutral}"
        for i, field in enumerate(embed.fields):
            if field.name == field_name:
                embed.set_field_at(i, name=field_name, value=value, inline=False)
                break
        else:
            embed.add_field(name=field_name, value=value, inline=False)

        await message.edit(embed=embed, view=self)

    async def handle_vote(self, interaction: discord.Interaction, vote: str):
        # Insert or update user's vote
        sql_cursor.execute("""
            INSERT INTO suggestion_votes (message_id, user_id, vote)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE vote = VALUES(vote)
        """, (self.message_id, interaction.user.id, vote))
        sql_db.commit()

        await self.update_vote_embed(interaction)
        await interaction.response.defer()

    @discord.ui.button(label="✅", style=discord.ButtonStyle.success, custom_id="suggestion_upvote")
    async def upvote(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "up")

    @discord.ui.button(label="✖", style=discord.ButtonStyle.danger, custom_id="suggestion_downvote")  # changed to gray ✖
    async def downvote(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "down")

    @discord.ui.button(label="😐", style=discord.ButtonStyle.secondary, custom_id="suggestion_neutral")
    async def neutral(self, interaction: discord.Interaction, button: Button):
        await self.handle_vote(interaction, "neutral")

class SuggestionModal(Modal, title="Submit a Suggestion"):
    def __init__(self, bot):
        super().__init__()
        self.bot = bot

        self.ign = TextInput(label="Your In-Game Name", placeholder="e.g. ByteHero", required=True)
        self.platform = TextInput(label="Platform (e.g. Discord, Bedwars)", required=True)
        self.suggestion = TextInput(label="Your Suggestion", style=discord.TextStyle.paragraph, required=True, max_length=1000)

        self.add_item(self.ign)
        self.add_item(self.platform)
        self.add_item(self.suggestion)

    async def on_submit(self, interaction: discord.Interaction):
        ign = self.ign.value
        platform = self.platform.value
        content = self.suggestion.value

        # Cooldown check
        sql_cursor.execute("""
            SELECT timestamp FROM suggestions
            WHERE user_id = %s AND guild_id = %s
            ORDER BY timestamp DESC LIMIT 1
        """, (interaction.user.id, interaction.guild.id))
        last = sql_cursor.fetchone()
        if last:
            last_time = last["timestamp"].replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            cooldown = timedelta(hours=24)
            if (last_time + cooldown) > now:
                remaining = (last_time + cooldown) - now
                hours, rem = divmod(int(remaining.total_seconds()), 3600)
                minutes, _ = divmod(rem, 60)
                return await interaction.response.send_message(
                    f"⏳ You can submit your next suggestion in `{hours}h {minutes}m`.",
                    ephemeral=True
                )

        # Channel check
        sql_cursor.execute("SELECT channel_id FROM suggestion_channels WHERE guild_id = %s", (interaction.guild.id,))
        channel_data = sql_cursor.fetchone()
        if not channel_data:
            return await interaction.response.send_message("❌ Suggestions channel not set. Please ask an admin.", ephemeral=True)

        channel = interaction.guild.get_channel(channel_data["channel_id"])
        if not channel:
            return await interaction.response.send_message("❌ Suggestions channel not found.", ephemeral=True)

        # Send embed
        embed = discord.Embed(title="💡 New Suggestion", color=discord.Color.blue())
        embed.add_field(name="IGN", value=ign, inline=True)
        embed.add_field(name="Platform", value=platform, inline=True)
        embed.add_field(name="Suggestion", value=content, inline=False)
        embed.set_footer(text=f"User ID: {interaction.user.id} • {interaction.user}")

        message = await channel.send(embed=embed)
        view = SuggestionVoteView(message.id)
        await message.edit(view=view)

        # Insert into DB
        sql_cursor.execute("""
            INSERT INTO suggestions (user_id, guild_id, ign, platform, content, message_id)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (interaction.user.id, interaction.guild.id, ign, platform, content, message.id))
        sql_db.commit()

        await interaction.response.send_message("✅ Your suggestion has been submitted!", ephemeral=True)


class Suggestions(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="suggest", description="Submit a suggestion")
    async def suggest(self, interaction: discord.Interaction):
        await interaction.response.send_modal(SuggestionModal(self.bot))

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setsuggestchannel(self, ctx, channel: discord.TextChannel):
        sql_cursor.execute("""
            REPLACE INTO suggestion_channels (guild_id, channel_id)
            VALUES (%s, %s)
        """, (ctx.guild.id, channel.id))
        sql_db.commit()
        await ctx.send(f"✅ Suggestions will now be sent to {channel.mention}.")

    @commands.Cog.listener()
    async def on_ready(self):
        # Register persistent views for existing suggestions (e.g., up to 2 weeks old)
        sql_cursor.execute("SELECT message_id FROM suggestions WHERE timestamp >= NOW() - INTERVAL 14 DAY")
        for row in sql_cursor.fetchall():
            view = SuggestionVoteView(row["message_id"])
            self.bot.add_view(view, message_id=row["message_id"])




async def setup(bot):
    await bot.add_cog(Suggestions(bot))
