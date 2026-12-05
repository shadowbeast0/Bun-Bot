import discord
from discord.ext import commands

from utils.helpers import truncate


class Logging(commands.Cog):
    category = "Welcome & Logs"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS log_config (
                guild_id BIGINT PRIMARY KEY,
                channel_id BIGINT NOT NULL
            )
        """)
        self.db.commit()

    def get_log_channel(self, guild):
        if guild is None:
            return None
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT channel_id FROM log_config WHERE guild_id = %s", (guild.id,))
        row = cur.fetchone()
        return guild.get_channel(row["channel_id"]) if row else None

    async def _send(self, guild, embed):
        channel = self.get_log_channel(guild)
        if channel is None:
            return
        embed.timestamp = discord.utils.utcnow()
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    @commands.hybrid_command(aliases=["logchannel", "setlogs"])
    @commands.has_permissions(manage_guild=True)
    async def logs(self, ctx, channel: discord.TextChannel = None):
        """Set the server event log channel (no channel turns logging off)."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM log_config WHERE guild_id = %s", (ctx.guild.id,))
        if channel:
            cur.execute("INSERT INTO log_config (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, channel.id))
        self.db.commit()
        await ctx.send(f"✅ Logs will now be sent to {channel.mention}" if channel else "✅ Logging turned off.")

    @commands.Cog.listener()
    async def on_member_join(self, member):
        embed = discord.Embed(title="✅ Member Joined", description=f"{member.mention} (`{member}`)",
                              color=discord.Color.green())
        embed.add_field(name="Account created", value=discord.utils.format_dt(member.created_at, "R"))
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"User ID: {member.id}")
        await self._send(member.guild, embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        embed = discord.Embed(title="❌ Member Left or Removed", description=f"{member.mention} (`{member}`)",
                              color=discord.Color.red())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"User ID: {member.id}")
        await self._send(member.guild, embed)

    @commands.Cog.listener()
    async def on_member_ban(self, guild, user):
        embed = discord.Embed(title="🔨 Member Banned", description=f"{user.mention} (`{user}`)",
                              color=discord.Color.dark_red())
        embed.set_footer(text=f"User ID: {user.id}")
        await self._send(guild, embed)

    @commands.Cog.listener()
    async def on_member_unban(self, guild, user):
        embed = discord.Embed(title="🔓 Member Unbanned", description=f"`{user}`", color=discord.Color.green())
        embed.set_footer(text=f"User ID: {user.id}")
        await self._send(guild, embed)

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        if message.author.bot or not message.guild:
            return
        embed = discord.Embed(title="🗑️ Message Deleted",
                              description=f"**Author:** {message.author.mention}\n**Channel:** {message.channel.mention}",
                              color=discord.Color.dark_red())
        embed.add_field(name="Content", value=truncate(message.content) or "*Empty*", inline=False)
        if message.attachments:
            embed.add_field(name="Attachments", value=truncate("\n".join(a.filename for a in message.attachments)),
                            inline=False)
        embed.set_footer(text=f"User ID: {message.author.id}")
        await self._send(message.guild, embed)

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        guild = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
        if guild is None:
            return
        embed = discord.Embed(title="🧹 Bulk Delete",
                              description=f"{len(payload.message_ids)} messages deleted in <#{payload.channel_id}>",
                              color=discord.Color.dark_red())
        await self._send(guild, embed)

    @commands.Cog.listener()
    async def on_message_edit(self, before, after):
        if before.author.bot or not before.guild or before.content == after.content:
            return
        embed = discord.Embed(title="✏️ Message Edited",
                              description=(f"**Author:** {before.author.mention}\n**Channel:** {before.channel.mention}\n"
                                           f"[Jump to message]({after.jump_url})"),
                              color=discord.Color.orange())
        embed.add_field(name="Before", value=truncate(before.content) or "*Empty*", inline=False)
        embed.add_field(name="After", value=truncate(after.content) or "*Empty*", inline=False)
        embed.set_footer(text=f"User ID: {before.author.id}")
        await self._send(before.guild, embed)

    @commands.Cog.listener()
    async def on_user_update(self, before, after):
        for guild in self.bot.guilds:
            if guild.get_member(after.id) is None:
                continue
            if before.avatar != after.avatar:
                embed = discord.Embed(title="🖼️ Profile Picture Changed", color=discord.Color.blue())
                embed.set_author(name=str(after), icon_url=after.display_avatar.url)
                embed.set_thumbnail(url=after.display_avatar.url)
                await self._send(guild, embed)
            if before.name != after.name:
                embed = discord.Embed(title="📝 Username Changed",
                                      description=f"**Before:** `{before.name}`\n**After:** `{after.name}`",
                                      color=discord.Color.teal())
                await self._send(guild, embed)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if self.get_log_channel(after.guild) is None:
            return
        if before.nick != after.nick:
            embed = discord.Embed(title="🔄 Nickname Changed", description=f"**Member:** {after.mention}",
                                  color=discord.Color.purple())
            embed.add_field(name="Before", value=before.nick or "*None*", inline=True)
            embed.add_field(name="After", value=after.nick or "*None*", inline=True)
            await self._send(after.guild, embed)
        added = [r for r in after.roles if r not in before.roles]
        removed = [r for r in before.roles if r not in after.roles]
        if added or removed:
            embed = discord.Embed(title="🎭 Roles Updated", description=f"**Member:** {after.mention}",
                                  color=discord.Color.dark_gold())
            if added:
                embed.add_field(name="✅ Added", value=truncate(", ".join(r.mention for r in added)), inline=False)
            if removed:
                embed.add_field(name="❌ Removed", value=truncate(", ".join(r.mention for r in removed)), inline=False)
            await self._send(after.guild, embed)


async def setup(bot):
    await bot.add_cog(Logging(bot))
