import asyncio
import io
from typing import Optional

import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw

DEFAULT_WELCOME = "Welcome to **{server}**, {user}! You are member #{count}."
DEFAULT_GOODBYE = "**{name}** has left **{server}**. We now have {count} members."


def render_template(template, member):
    guild = member.guild
    return (template
            .replace("{user}", member.mention)
            .replace("{mention}", member.mention)
            .replace("{name}", member.display_name)
            .replace("{username}", member.name)
            .replace("{server}", guild.name)
            .replace("{count}", str(guild.member_count or len(guild.members))))


def circle_avatar(data, size=128):
    avatar = Image.open(io.BytesIO(data)).convert("RGBA").resize((size, size))
    mask = Image.new("L", avatar.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    output = Image.new("RGBA", avatar.size, (0, 0, 0, 0))
    output.paste(avatar, (0, 0), mask)
    buffer = io.BytesIO()
    output.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


class Welcome(commands.Cog):
    category = "Welcome & Logs"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.init_tables()

    def init_tables(self):
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS welcome_config (
                guild_id BIGINT PRIMARY KEY,
                channel_id BIGINT,
                message TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
            ) DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS welcome_ping_channels (
                guild_id BIGINT,
                channel_id BIGINT,
                PRIMARY KEY (guild_id, channel_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS verify_config (
                guild_id BIGINT PRIMARY KEY,
                role_id BIGINT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS verify_ping_channels (
                guild_id BIGINT,
                channel_id BIGINT,
                PRIMARY KEY (guild_id, channel_id)
            )
        """)
        self.db.commit()
        self.db.add_column("welcome_config", "leave_channel_id", "BIGINT")
        self.db.add_column("welcome_config", "leave_message", "TEXT")

    def _config(self, guild_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM welcome_config WHERE guild_id = %s", (guild_id,))
        return cur.fetchone()

    def _set(self, guild_id, column, value):
        cur = self.db.cursor()
        if self._config(guild_id) is None:
            cur.execute("INSERT INTO welcome_config (guild_id) VALUES (%s)", (guild_id,))
        cur.execute(f"UPDATE welcome_config SET {column} = %s WHERE guild_id = %s", (value, guild_id))
        self.db.commit()

    @commands.command()
    @commands.has_permissions(manage_guild=True)
    async def setjoinchannel(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Set the welcome channel (no channel turns welcomes off)."""
        self._set(ctx.guild.id, "channel_id", channel.id if channel else None)
        await ctx.send(f"✅ Welcome channel set to {channel.mention}" if channel else "✅ Welcome messages turned off.")

    @commands.command(aliases=["setwelcomemsg"])
    @commands.has_permissions(manage_guild=True)
    async def setjoinmsg(self, ctx, *, message: str):
        """Set the welcome text. Placeholders: {user} {name} {server} {count}."""
        self._set(ctx.guild.id, "message", message)
        preview = render_template(message, ctx.author)
        await ctx.send(f"✅ Welcome message set! Preview:\n{preview}",
                       allowed_mentions=discord.AllowedMentions.none())

    @commands.command(aliases=["setgoodbyechannel"])
    @commands.has_permissions(manage_guild=True)
    async def setleavechannel(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Set the goodbye channel (no channel turns goodbyes off)."""
        self._set(ctx.guild.id, "leave_channel_id", channel.id if channel else None)
        await ctx.send(f"✅ Goodbye channel set to {channel.mention}" if channel else "✅ Goodbye messages turned off.")

    @commands.command(aliases=["setgoodbyemsg"])
    @commands.has_permissions(manage_guild=True)
    async def setleavemsg(self, ctx, *, message: str):
        """Set the goodbye text. Placeholders: {name} {username} {server} {count}."""
        self._set(ctx.guild.id, "leave_message", message)
        await ctx.send(f"✅ Goodbye message set! Preview:\n{render_template(message, ctx.author)}",
                       allowed_mentions=discord.AllowedMentions.none())

    @commands.command()
    @commands.has_permissions(manage_guild=True)
    async def testwelcome(self, ctx):
        """Preview the welcome and goodbye messages using yourself."""
        sent = await self.send_welcome(ctx.author)
        sent_bye = await self.send_goodbye(ctx.author)
        if not sent and not sent_bye:
            await ctx.send("❌ Set a channel first with `setjoinchannel` or `setleavechannel`.")
        else:
            await ctx.message.add_reaction("✅")

    @commands.command()
    @commands.has_permissions(manage_guild=True)
    async def welcomeping(self, ctx, *channels: discord.TextChannel):
        """Ghost-ping new members in these channels (no channels clears the list)."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM welcome_ping_channels WHERE guild_id = %s", (ctx.guild.id,))
        for ch in channels:
            cur.execute("INSERT INTO welcome_ping_channels (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, ch.id))
        self.db.commit()
        await ctx.send(f"✅ Welcome ping channels: {', '.join(ch.mention for ch in channels) or 'none'}")

    @commands.command()
    @commands.has_permissions(manage_guild=True)
    async def verifyrole(self, ctx, *, role: discord.Role):
        """Set the role that triggers verification pings."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM verify_config WHERE guild_id = %s", (ctx.guild.id,))
        cur.execute("INSERT INTO verify_config (guild_id, role_id) VALUES (%s, %s)", (ctx.guild.id, role.id))
        self.db.commit()
        await ctx.send(f"✅ Verification role set to {role.name}")

    @commands.command()
    @commands.has_permissions(manage_guild=True)
    async def verifyping(self, ctx, *channels: discord.TextChannel):
        """Ghost-ping members in these channels when they get the verify role."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM verify_ping_channels WHERE guild_id = %s", (ctx.guild.id,))
        for ch in channels:
            cur.execute("INSERT INTO verify_ping_channels (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, ch.id))
        self.db.commit()
        await ctx.send(f"✅ Verification ping channels: {', '.join(ch.mention for ch in channels) or 'none'}")

    async def _avatar_file(self, member):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.get(str(member.display_avatar.with_format("png").with_size(256).url)) as resp:
                    if resp.status != 200:
                        return None
                    data = await resp.read()
            buffer = await asyncio.to_thread(circle_avatar, data)
            return discord.File(buffer, filename="avatar.png")
        except Exception:
            return None

    async def send_welcome(self, member):
        config = self._config(member.guild.id)
        if not config or not config.get("channel_id"):
            return False
        channel = member.guild.get_channel(config["channel_id"])
        if channel is None:
            return False
        embed = discord.Embed(description=render_template(config.get("message") or DEFAULT_WELCOME, member),
                              color=discord.Color.green())
        embed.set_author(name=member.name, icon_url=member.display_avatar.url)
        file = await self._avatar_file(member)
        kwargs = {}
        if file:
            embed.set_thumbnail(url="attachment://avatar.png")
            kwargs["file"] = file
        try:
            await channel.send(embed=embed, **kwargs)
            return True
        except discord.HTTPException:
            return False

    async def send_goodbye(self, member):
        config = self._config(member.guild.id)
        if not config or not config.get("leave_channel_id"):
            return False
        channel = member.guild.get_channel(config["leave_channel_id"])
        if channel is None:
            return False
        embed = discord.Embed(description=render_template(config.get("leave_message") or DEFAULT_GOODBYE, member),
                              color=discord.Color.dark_grey())
        embed.set_author(name=member.name, icon_url=member.display_avatar.url)
        try:
            await channel.send(embed=embed)
            return True
        except discord.HTTPException:
            return False

    async def _ghost_ping(self, member, table):
        cur = self.db.cursor(dictionary=True)
        cur.execute(f"SELECT channel_id FROM {table} WHERE guild_id = %s", (member.guild.id,))
        for row in cur.fetchall():
            channel = member.guild.get_channel(row["channel_id"])
            if channel is None:
                continue
            try:
                await channel.send(member.mention, delete_after=2)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_member_join(self, member):
        await self.send_welcome(member)
        await self._ghost_ping(member, "welcome_ping_channels")

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        await self.send_goodbye(member)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if before.roles == after.roles:
            return
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT role_id FROM verify_config WHERE guild_id = %s", (after.guild.id,))
        row = cur.fetchone()
        if not row:
            return
        role_id = row["role_id"]
        if role_id in [r.id for r in after.roles] and role_id not in [r.id for r in before.roles]:
            await asyncio.sleep(1)
            await self._ghost_ping(after, "verify_ping_channels")


async def setup(bot):
    await bot.add_cog(Welcome(bot))
