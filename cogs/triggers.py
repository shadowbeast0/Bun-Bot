import re

import discord
from discord.ext import commands

HEX_REGEX = re.compile(r"^#(?:[0-9a-fA-F]{3}){1,2}$")


class Triggers(commands.Cog):
    category = "Server Setup"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS triggers (
                guild_id BIGINT,
                trigger_name VARCHAR(100),
                color INT,
                content TEXT,
                PRIMARY KEY (guild_id, trigger_name)
            )
        """)
        self.db.commit()

    @commands.command(name="triggercreate", aliases=["triggcreate", "addtrigger"])
    @commands.has_permissions(administrator=True)
    async def triggercreate(self, ctx, trigger: str, hex_color: str, *, content: str):
        """Create a custom !command that replies with an embed."""
        if not trigger.startswith("!") or len(trigger) < 2:
            return await ctx.send("❌ Trigger must start with `!`, like `!rules`.")
        if self.bot.get_command(trigger[1:]):
            return await ctx.send("❌ A bot command with that name already exists.")
        if not HEX_REGEX.match(hex_color):
            return await ctx.send("❌ Invalid hex color. Example: `#ff0000`")
        hex_value = hex_color[1:]
        if len(hex_value) == 3:
            hex_value = "".join(c * 2 for c in hex_value)
        cur = self.db.cursor()
        cur.execute("DELETE FROM triggers WHERE guild_id = %s AND trigger_name = %s", (ctx.guild.id, trigger.lower()))
        cur.execute("INSERT INTO triggers (guild_id, trigger_name, color, content) VALUES (%s, %s, %s, %s)",
                    (ctx.guild.id, trigger.lower()[:100], int(hex_value, 16), content))
        self.db.commit()
        await ctx.send(f"✅ Trigger `{trigger}` saved.")

    @commands.command(name="triggerdelete", aliases=["deltrigger"])
    @commands.has_permissions(administrator=True)
    async def triggerdelete(self, ctx, trigger: str):
        """Delete a custom trigger."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM triggers WHERE guild_id = %s AND LOWER(trigger_name) = %s", (ctx.guild.id, trigger.lower()))
        self.db.commit()
        await ctx.send(f"🗑️ Deleted `{trigger}`." if cur.rowcount else f"❌ No trigger called `{trigger}`.")

    @commands.command(name="triggers", aliases=["triggerlist"])
    @commands.guild_only()
    async def triggerlist(self, ctx):
        """List this server's custom triggers."""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT trigger_name FROM triggers WHERE guild_id = %s ORDER BY trigger_name", (ctx.guild.id,))
        names = [f"`{r['trigger_name']}`" for r in cur.fetchall()]
        await ctx.send("📌 Triggers: " + (", ".join(names) if names else "none yet."))

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild or not message.content.startswith("!"):
            return
        key = message.content.split(maxsplit=1)[0].lower()
        if len(key) < 2 or self.bot.get_command(key[1:]):
            return
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM triggers WHERE guild_id = %s AND LOWER(trigger_name) = %s", (message.guild.id, key))
        row = cur.fetchone()
        if row:
            await message.channel.send(embed=discord.Embed(description=row["content"], color=discord.Color(row["color"])))


async def setup(bot):
    await bot.add_cog(Triggers(bot))
