from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.helpers import format_duration, is_mod, parse_duration

MAX_SLOWMODE = 21600


class ChannelControl(commands.Cog):
    category = "Channels"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS default_roles (
                guild_id BIGINT PRIMARY KEY,
                role_ids TEXT
            )
        """)
        self.db.commit()

    def get_default_roles(self, guild):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT role_ids FROM default_roles WHERE guild_id = %s", (guild.id,))
        row = cur.fetchone()
        roles = []
        if row and row["role_ids"]:
            for rid in row["role_ids"].split(","):
                role = guild.get_role(int(rid)) if rid.strip().isdigit() else None
                if role:
                    roles.append(role)
        return roles or [guild.default_role]

    async def _apply(self, ctx, channel, **changes):
        for role in self.get_default_roles(ctx.guild):
            overwrite = channel.overwrites_for(role)
            for key, value in changes.items():
                setattr(overwrite, key, value)
            await channel.set_permissions(role, overwrite=overwrite, reason=f"{ctx.author}")

    @commands.hybrid_command()
    @is_mod()
    @commands.bot_has_permissions(manage_channels=True)
    @app_commands.describe(delay="Seconds or a duration like 30s, 5m, 1h. Use 0 or off to disable.")
    async def slowmode(self, ctx, delay: str = "0", channel: Optional[discord.TextChannel] = None):
        """Set the slowmode delay for a channel (0 or off disables it)."""
        channel = channel or ctx.channel
        seconds = 0 if delay.lower() in ("off", "0", "none") else parse_duration(delay)
        if seconds == 0 and delay.lower() not in ("off", "0", "none"):
            return await ctx.send("❌ Use seconds or a duration like `10s`, `5m`, `1h`.", ephemeral=True)
        if seconds > MAX_SLOWMODE:
            return await ctx.send("❌ Slowmode can't be longer than 6 hours.", ephemeral=True)
        await channel.edit(slowmode_delay=seconds)
        if seconds:
            await ctx.send(f"🐌 Slowmode in {channel.mention} set to **{format_duration(seconds)}**.")
        else:
            await ctx.send(f"🐇 Slowmode disabled in {channel.mention}.")

    @commands.hybrid_command()
    @is_mod()
    @commands.bot_has_permissions(manage_roles=True)
    async def lock(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Stop the default roles from sending messages in a channel."""
        channel = channel or ctx.channel
        await self._apply(ctx, channel, send_messages=False, send_messages_in_threads=False)
        await ctx.send(f"🔒 {channel.mention} locked.")

    @commands.hybrid_command()
    @is_mod()
    @commands.bot_has_permissions(manage_roles=True)
    async def unlock(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Let the default roles send messages again."""
        channel = channel or ctx.channel
        await self._apply(ctx, channel, send_messages=None, send_messages_in_threads=None)
        await ctx.send(f"🔓 {channel.mention} unlocked.")

    @commands.command()
    @is_mod()
    @commands.bot_has_permissions(manage_roles=True)
    async def hide(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Hide a channel from the default roles."""
        channel = channel or ctx.channel
        await self._apply(ctx, channel, view_channel=False)
        await ctx.send(f"🙈 {channel.mention} hidden.")

    @commands.command()
    @is_mod()
    @commands.bot_has_permissions(manage_roles=True)
    async def unhide(self, ctx, channel: Optional[discord.TextChannel] = None):
        """Make a hidden channel visible to the default roles again."""
        channel = channel or ctx.channel
        await self._apply(ctx, channel, view_channel=None)
        await ctx.send(f"👀 {channel.mention} visible again.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def defaultrole(self, ctx, *roles: discord.Role):
        """Choose which roles lock/hide affect (defaults to @everyone)."""
        if not roles:
            return await ctx.send("❌ Mention at least one role.")
        cur = self.db.cursor()
        cur.execute("DELETE FROM default_roles WHERE guild_id = %s", (ctx.guild.id,))
        cur.execute("INSERT INTO default_roles (guild_id, role_ids) VALUES (%s, %s)",
                    (ctx.guild.id, ",".join(str(r.id) for r in roles)))
        self.db.commit()
        await ctx.send(f"✅ Lock/hide will now affect: {', '.join(r.mention for r in roles)}")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    @commands.bot_has_permissions(manage_channels=True)
    async def rename(self, ctx, *, new_name: str):
        """Rename the current channel."""
        old_name = ctx.channel.name
        await ctx.channel.edit(name=new_name[:100])
        await ctx.send(f"✏️ Renamed channel from `{old_name}` to `{ctx.channel.name}`.")


async def setup(bot):
    await bot.add_cog(ChannelControl(bot))
