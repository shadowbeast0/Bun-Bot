import discord
from discord.ext import commands
import mysql.connector
import os
import io
from PIL import Image, ImageDraw
import aiohttp
import asyncio

class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.cursor = bot.cursor
        self.init_tables()

    def init_tables(self):
        # Create table with emoji-safe encoding
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS welcome_config (
            guild_id BIGINT PRIMARY KEY,
            channel_id BIGINT,
            message TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        ) DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """)

        # Check and alter encoding if needed
        self.cursor.execute("""
            SELECT CHARACTER_SET_NAME, COLLATION_NAME
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = 'welcome_config' AND column_name = 'message'
        """, (os.getenv("MYSQL_DB"),))
        col_info = self.cursor.fetchone()

        if col_info:
            charset = col_info.get('CHARACTER_SET_NAME')
            collation = col_info.get('COLLATION_NAME')
            if charset != 'utf8mb4' or collation != 'utf8mb4_unicode_ci':
                self.cursor.execute("""
                    ALTER TABLE welcome_config 
                    MODIFY message TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """)
        self.db.commit()
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS welcome_ping_channels (
            guild_id BIGINT,
            channel_id BIGINT,
            PRIMARY KEY (guild_id, channel_id)
        )
        """)
        self.db.commit()
        self.cursor.execute("""
CREATE TABLE IF NOT EXISTS verify_config (
    guild_id BIGINT PRIMARY KEY,
    role_id BIGINT
)
""")
        self.cursor.execute("""
CREATE TABLE IF NOT EXISTS verify_ping_channels (
    guild_id BIGINT,
    channel_id BIGINT,
    PRIMARY KEY (guild_id, channel_id)
)
""")
        self.db.commit()


    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setjoinmsg(self, ctx, *, message: str):
        self.cursor.execute("""
            INSERT INTO welcome_config (guild_id, message) VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE message = VALUES(message)
        """, (ctx.guild.id, message))
        self.db.commit()
        await ctx.send(f"✅ Welcome message set! Preview:\n{message.replace('{user}', ctx.author.mention)}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def welcomeping(self, ctx, *channels: discord.TextChannel):
        if not channels:
            return await ctx.send("❌ Please mention at least one channel.")

        # Clear existing entries
        self.cursor.execute("DELETE FROM welcome_ping_channels WHERE guild_id = %s", (ctx.guild.id,))

        # Insert new ones
        for ch in channels:
            self.cursor.execute("INSERT INTO welcome_ping_channels (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, ch.id))

        self.db.commit()
        await ctx.send(f"✅ Set welcome ping channels to: {', '.join(ch.mention for ch in channels)}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def verifyrole(self, ctx, role: discord.Role):
      self.cursor.execute("""
        INSERT INTO verify_config (guild_id, role_id)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE role_id = VALUES(role_id)
    """, (ctx.guild.id, role.id))
      self.db.commit()
      await ctx.send(f"✅ Verification role set to {role.name}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def verifyping(self, ctx, *channels: discord.TextChannel):
      if not channels:
        return await ctx.send("❌ Please mention at least one channel.")

      self.cursor.execute("DELETE FROM verify_ping_channels WHERE guild_id = %s", (ctx.guild.id,))
      for ch in channels:
        self.cursor.execute("INSERT INTO verify_ping_channels (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, ch.id))
      self.db.commit()
      await ctx.send(f"✅ Set verification ping channels to: {', '.join(ch.mention for ch in channels)}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setjoinchannel(self, ctx, channel: discord.TextChannel):
        self.cursor.execute("""
            INSERT INTO welcome_config (guild_id, channel_id) VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE channel_id = VALUES(channel_id)
        """, (ctx.guild.id, channel.id))
        self.db.commit()
        await ctx.send(f"✅ Welcome channel set to {channel.mention}")

    async def generate_circle_avatar(self, url):
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.read()

        avatar = Image.open(io.BytesIO(data)).convert("RGBA").resize((128, 128))

        # Circular mask
        mask = Image.new("L", avatar.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0, 128, 128), fill=255)

        output = Image.new("RGBA", avatar.size, (0, 0, 0, 0))
        output.paste(avatar, (0, 0), mask)

        buffer = io.BytesIO()
        output.save(buffer, format="PNG")
        buffer.seek(0)
        return buffer

    @commands.Cog.listener()
    async def on_member_join(self, member):
        self.cursor.execute("SELECT channel_id, message FROM welcome_config WHERE guild_id = %s", (member.guild.id,))
        result = self.cursor.fetchone()

        if not result:
            return

        channel_id = result['channel_id']
        message_template = result['message']

        if not channel_id:
            return

        channel = member.guild.get_channel(channel_id)
        if not channel:
            return

        welcome_text = (message_template or "Welcome {user}!").replace("{user}", member.mention)
        avatar_buffer = await self.generate_circle_avatar(str(member.display_avatar.url))

        file = discord.File(avatar_buffer, filename="avatar.png") if avatar_buffer else None

        embed = discord.Embed(description=welcome_text, color=discord.Color.green())
        embed.set_author(name=member.name, icon_url=member.display_avatar.url)
        if file:
            embed.set_thumbnail(url="attachment://avatar.png")

        await channel.send(embed=embed, file=file if file else None)

        # Also ping in other configured channels
        self.cursor.execute("SELECT channel_id FROM welcome_ping_channels WHERE guild_id = %s", (member.guild.id,))
        rows = self.cursor.fetchall()
        for row in rows:
            ping_channel = member.guild.get_channel(row['channel_id'])
            if ping_channel:
                try:
                  msg = await ping_channel.send(f"{member.mention}")
                  await asyncio.sleep(2)
                  await msg.delete()

                except Exception:
                    pass

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
      if before.roles == after.roles:
        return  # No role changes

      self.cursor.execute("SELECT role_id FROM verify_config WHERE guild_id = %s", (after.guild.id,))
      result = self.cursor.fetchone()
      if not result:
        return

      verify_role_id = result['role_id']
      if verify_role_id not in [r.id for r in after.roles] or verify_role_id in [r.id for r in before.roles]:
        return  # Role not newly added

      self.cursor.execute("SELECT channel_id FROM verify_ping_channels WHERE guild_id = %s", (after.guild.id,))
      rows = self.cursor.fetchall()
      for row in rows:
        channel = after.guild.get_channel(row['channel_id'])
        if channel:
            try:
                await asyncio.sleep(1)
                msg = await channel.send(f"{after.mention}")
                await asyncio.sleep(2)
                await msg.delete()
            except Exception:
                pass


async def setup(bot):
    await bot.add_cog(Welcome(bot))
