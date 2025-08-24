import discord
from discord.ext import commands
import os
import re
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

# Load MySQL credentials from .env
MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_DB = os.getenv("MYSQL_DB")
MYSQL_HOST = os.getenv("MYSQL_HOST")

# Connect to MySQL
sql_db = mysql.connector.connect(
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    database=MYSQL_DB
)
sql_cursor = sql_db.cursor(dictionary=True)

# Initialize table (rename `trigger` column to `trigger_name`)
def initialize_trigger_table():
    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS triggers (
            guild_id BIGINT,
            trigger_name VARCHAR(100),
            color INT,
            content TEXT,
            PRIMARY KEY (guild_id, trigger_name)
        )
    """)
    sql_db.commit()

HEX_REGEX = r"^#(?:[0-9a-fA-F]{3}){1,2}$"

class Triggers(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="triggercreate")
    @commands.has_permissions(administrator=True)
    async def triggercreate(self, ctx, trigger: str, hex_color: str, *, content: str):
        if not trigger.startswith("!"):
            return await ctx.send("❌ Trigger must start with `!`.")

        if self.bot.get_command(trigger[1:]):
            return await ctx.send("❌ A command with that name already exists.")

        if not re.match(HEX_REGEX, hex_color):
            return await ctx.send("❌ Invalid hex color. Example: `#ff0000`")

        color = int(hex_color[1:], 16)

        # Upsert trigger using trigger_name instead of reserved word `trigger`
        sql_cursor.execute("""
            REPLACE INTO triggers (guild_id, trigger_name, color, content)
            VALUES (%s, %s, %s, %s)
        """, (ctx.guild.id, trigger, color, content))
        sql_db.commit()

        await ctx.send(f"✅ Trigger `{trigger}` created with color `{hex_color}` and message:\n`{content}`")

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        # Ignore real commands
        if message.content.startswith(self.bot.command_prefix):
            command = message.content[len(self.bot.command_prefix):].split()[0]
            if self.bot.get_command(command):
                return

        trigger_key = message.content.strip().split()[0]

        sql_cursor.execute("""
            SELECT * FROM triggers
            WHERE guild_id = %s AND trigger_name = %s
        """, (message.guild.id, trigger_key))
        trigger_data = sql_cursor.fetchone()

        if trigger_data:
            embed = discord.Embed(
                description=trigger_data["content"],
                color=discord.Color(trigger_data["color"])
            )
            await message.channel.send(embed=embed)

async def setup(bot):
    initialize_trigger_table()
    await bot.add_cog(Triggers(bot))
