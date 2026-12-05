import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from utils.helpers import (dm_user, format_duration, hierarchy_error, is_mod, parse_duration, send_modlog,
                           truncate)

MAX_TIMEOUT = 28 * 86400


def _load_list(raw):
    if not raw:
        return []
    try:
        return json.loads(raw)
    except ValueError:
        return [r for r in raw.split(",") if r]


def can_kick_ban(permission):
    """Admins, members with the Discord permission, or members with a trusted kick/ban role."""

    async def predicate(ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        perms = ctx.author.guild_permissions
        if perms.administrator or getattr(perms, permission):
            return True
        cur = ctx.bot.db.cursor(dictionary=True)
        cur.execute("SELECT roles FROM trusted_kb_roles WHERE guild_id = %s", (ctx.guild.id,))
        row = cur.fetchone()
        trusted = _load_list(row["roles"]) if row else []
        if any(role.id in trusted for role in ctx.author.roles):
            return True
        raise commands.CheckFailure(
            f"You need the {permission.replace('_', ' ').title()} permission or a trusted kick/ban role.")

    return commands.check(predicate)


class WarningPages(discord.ui.View):
    def __init__(self, pages, author_id):
        super().__init__(timeout=90)
        self.pages = pages
        self.index = 0
        self.author_id = author_id
        self.message = None
        self._sync()

    def _sync(self):
        self.prev.disabled = self.index == 0
        self.next.disabled = self.index >= len(self.pages) - 1

    async def interaction_check(self, interaction):
        return interaction.user.id == self.author_id

    @discord.ui.button(emoji="⬅️", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction, button):
        self.index -= 1
        self._sync()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    @discord.ui.button(emoji="➡️", style=discord.ButtonStyle.secondary)
    async def next(self, interaction, button):
        self.index += 1
        self._sync()
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass


class Moderation(commands.Cog):
    category = "Moderation"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.check_mutes.start()

    def cog_unload(self):
        self.check_mutes.cancel()

    def _cursor(self):
        return self.db.cursor(dictionary=True)

    def _record(self, guild_id, user_id, kind, reason):
        cur = self._cursor()
        cur.execute(
            "INSERT INTO punishments (user_id, guild_id, type, reason, timestamp) VALUES (%s, %s, %s, %s, %s)",
            (user_id, guild_id, kind, reason, datetime.now(timezone.utc)),
        )
        self.db.commit()

    def _role_list(self, table, guild_id):
        cur = self._cursor()
        cur.execute(f"SELECT roles FROM {table} WHERE guild_id = %s", (guild_id,))
        row = cur.fetchone()
        return _load_list(row["roles"]) if row else []

    def _save_role_list(self, table, guild_id, roles):
        cur = self._cursor()
        cur.execute(f"DELETE FROM {table} WHERE guild_id = %s", (guild_id,))
        cur.execute(f"INSERT INTO {table} (guild_id, roles) VALUES (%s, %s)", (guild_id, json.dumps(roles)))
        self.db.commit()

    # Staff role configuration

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def whitelistmodrole(self, ctx, *, role: discord.Role):
        """Let a role use moderator commands."""
        roles = self._role_list("mod_roles", ctx.guild.id)
        if role.name in roles:
            return await ctx.send(f"❌ `{role.name}` is already a mod role.")
        roles.append(role.name)
        self._save_role_list("mod_roles", ctx.guild.id, roles)
        await ctx.send(f"✅ `{role.name}` can now use mod commands.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def removewhitelistmodrole(self, ctx, *, role: discord.Role):
        """Remove a role from the moderator whitelist."""
        roles = self._role_list("mod_roles", ctx.guild.id)
        if role.name not in roles:
            return await ctx.send(f"❌ `{role.name}` is not in the whitelist.")
        roles.remove(role.name)
        self._save_role_list("mod_roles", ctx.guild.id, roles)
        await ctx.send(f"✅ `{role.name}` removed from the mod whitelist.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def listwhitelistmodroles(self, ctx):
        """List roles allowed to use moderator commands."""
        roles = self._role_list("mod_roles", ctx.guild.id)
        if not roles:
            return await ctx.send("No extra mod roles. Admins and the `Moderator` role can always moderate.")
        await ctx.send("🛡️ Whitelisted mod roles:\n" + "\n".join(f"• {r}" for r in roles))

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def trustkb(self, ctx, *, role: discord.Role):
        """Let a role use kick and ban without the Discord permission."""
        roles = self._role_list("trusted_kb_roles", ctx.guild.id)
        if role.id in roles:
            return await ctx.send(f"❌ `{role.name}` is already trusted.")
        roles.append(role.id)
        self._save_role_list("trusted_kb_roles", ctx.guild.id, roles)
        await ctx.send(f"✅ `{role.name}` is now trusted for kick/ban.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def untrustkb(self, ctx, *, role: discord.Role):
        """Remove a role from the trusted kick/ban list."""
        roles = self._role_list("trusted_kb_roles", ctx.guild.id)
        if role.id not in roles:
            return await ctx.send(f"❌ `{role.name}` is not in the trusted kick/ban list.")
        roles.remove(role.id)
        self._save_role_list("trusted_kb_roles", ctx.guild.id, roles)
        await ctx.send(f"✅ `{role.name}` removed from trusted kick/ban roles.")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def listtrustedkb(self, ctx):
        """List roles trusted with kick and ban."""
        mentions = [f"<@&{rid}>" for rid in self._role_list("trusted_kb_roles", ctx.guild.id)
                    if ctx.guild.get_role(rid)]
        if not mentions:
            return await ctx.send("❌ No trusted roles found.")
        await ctx.send("🔐 Trusted kick/ban roles:\n" + "\n".join(mentions))

    @commands.hybrid_command()
    @is_mod()
    async def modlog(self, ctx, channel: discord.TextChannel):
        """Set the channel where moderation actions are logged."""
        cur = self._cursor()
        cur.execute("DELETE FROM mod_logs WHERE guild_id = %s", (ctx.guild.id,))
        cur.execute("INSERT INTO mod_logs (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, channel.id))
        self.db.commit()
        await ctx.send(embed=discord.Embed(description=f"✅ Mod log channel set to {channel.mention}",
                                           color=discord.Color.green()))

    # Warnings

    @commands.hybrid_command()
    @is_mod()
    async def warn(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        """Warn a member and log it."""
        error = hierarchy_error(ctx, member, "warn", check_bot=False)
        if error:
            return await ctx.send(f"❌ {error}", ephemeral=True)
        self._record(ctx.guild.id, member.id, "Warn", reason)
        cur = self._cursor()
        cur.execute("SELECT COUNT(*) AS n FROM punishments WHERE user_id = %s AND guild_id = %s AND type = 'Warn'",
                    (member.id, ctx.guild.id))
        count = cur.fetchone()["n"]
        dmed = await dm_user(member, f"⚠️ You have been warned in {ctx.guild.name}", reason, ctx.guild.name)
        await send_modlog(self.bot, ctx.guild, "Warn", member, ctx.author, reason, {"Total warnings": count})
        note = "" if dmed else " (couldn't DM them)"
        await ctx.send(embed=discord.Embed(
            description=f"⚠️ Warned {member.mention}. They now have **{count}** warning(s).{note}\nReason: {truncate(reason, 500)}",
            color=discord.Color.orange()))

    @commands.hybrid_command(aliases=["warns", "infractions"])
    @is_mod()
    async def warnings(self, ctx, member: discord.Member):
        """Show a member's punishment history."""
        cur = self._cursor()
        cur.execute("SELECT * FROM punishments WHERE user_id = %s AND guild_id = %s ORDER BY timestamp DESC",
                    (member.id, ctx.guild.id))
        records = cur.fetchall()
        if not records:
            return await ctx.send(f"✅ {member.display_name} has a clean record.")
        pages = []
        for i in range(0, len(records), 5):
            embed = discord.Embed(title=f"📄 History for {member.display_name} ({len(records)} total)",
                                  color=discord.Color.blurple())
            for j, r in enumerate(records[i:i + 5], start=i + 1):
                ts = r["timestamp"]
                when = ts.strftime("%Y-%m-%d %H:%M") if hasattr(ts, "strftime") else str(ts)
                embed.add_field(name=f"{j}. {r['type']}", value=f"Reason: {truncate(r['reason'], 900)}\nDate: {when} UTC",
                                inline=False)
            embed.set_footer(text=f"Page {len(pages) + 1}/{(len(records) + 4) // 5}")
            pages.append(embed)
        if len(pages) == 1:
            return await ctx.send(embed=pages[0])
        view = WarningPages(pages, ctx.author.id)
        view.message = await ctx.send(embed=pages[0], view=view)

    @commands.hybrid_command(aliases=["delwarn", "unwarn"])
    @is_mod()
    async def clearwarning(self, ctx, member: discord.Member, index: int):
        """Remove one entry from a member's history by its number."""
        cur = self._cursor()
        cur.execute("SELECT id FROM punishments WHERE user_id = %s AND guild_id = %s ORDER BY timestamp DESC",
                    (member.id, ctx.guild.id))
        records = cur.fetchall()
        if not 0 < index <= len(records):
            return await ctx.send(f"❌ Pick a number between 1 and {len(records)}." if records else "❌ No history to clear.")
        cur.execute("DELETE FROM punishments WHERE id = %s", (records[index - 1]["id"],))
        self.db.commit()
        await ctx.send(embed=discord.Embed(description=f"✅ Removed entry #{index} for {member.mention}",
                                           color=discord.Color.green()))

    @commands.hybrid_command()
    @commands.has_permissions(administrator=True)
    async def clearwarnings(self, ctx, member: discord.Member):
        """Wipe a member's entire punishment history."""
        cur = self._cursor()
        cur.execute("DELETE FROM punishments WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        self.db.commit()
        await ctx.send(f"🧹 Cleared all history for {member.mention}.")

    # Kick / ban

    @commands.hybrid_command()
    @can_kick_ban("kick_members")
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        """Kick a member from the server."""
        error = hierarchy_error(ctx, member, "kick")
        if error:
            return await ctx.send(f"❌ {error}", ephemeral=True)
        await dm_user(member, f"👢 You have been kicked from {ctx.guild.name}", reason, ctx.guild.name)
        await member.kick(reason=f"{ctx.author}: {reason}")
        self._record(ctx.guild.id, member.id, "Kick", reason)
        await send_modlog(self.bot, ctx.guild, "Kick", member, ctx.author, reason)
        await ctx.send(embed=discord.Embed(description=f"👢 Kicked **{member}**.\nReason: {truncate(reason, 500)}",
                                           color=discord.Color.orange()))

    @commands.hybrid_command()
    @can_kick_ban("ban_members")
    @commands.bot_has_permissions(ban_members=True)
    @app_commands.describe(user="Member or user ID", delete_days="Delete their messages from the last 0-7 days")
    async def ban(self, ctx, user: discord.User, delete_days: Optional[int] = 0, *,
                  reason: str = "No reason provided"):
        """Ban a member (or a user ID who isn't in the server)."""
        member = ctx.guild.get_member(user.id)
        error = hierarchy_error(ctx, member, "ban") if member else None
        if error:
            return await ctx.send(f"❌ {error}", ephemeral=True)
        delete_days = max(0, min(7, delete_days or 0))
        if member:
            await dm_user(member, f"🔨 You have been banned from {ctx.guild.name}", reason, ctx.guild.name)
        await ctx.guild.ban(user, reason=f"{ctx.author}: {reason}", delete_message_seconds=delete_days * 86400)
        self._record(ctx.guild.id, user.id, "Ban", reason)
        await send_modlog(self.bot, ctx.guild, "Ban", user, ctx.author, reason)
        await ctx.send(embed=discord.Embed(description=f"🔨 Banned **{user}**.\nReason: {truncate(reason, 500)}",
                                           color=discord.Color.red()))

    @commands.hybrid_command()
    @can_kick_ban("ban_members")
    @commands.bot_has_permissions(ban_members=True)
    async def unban(self, ctx, user: str, *, reason: str = "No reason provided"):
        """Unban a user by ID or username."""
        target = None
        if user.strip("<@!>").isdigit():
            uid = int(user.strip("<@!>"))
            try:
                target = (await ctx.guild.fetch_ban(discord.Object(id=uid))).user
            except discord.NotFound:
                pass
        else:
            name = user.lower()
            async for entry in ctx.guild.bans(limit=None):
                if entry.user.name.lower() == name or str(entry.user).lower() == name:
                    target = entry.user
                    break
        if target is None:
            return await ctx.send("❌ That user isn't banned here.")
        await ctx.guild.unban(target, reason=f"{ctx.author}: {reason}")
        await send_modlog(self.bot, ctx.guild, "Unban", target, ctx.author, reason)
        await ctx.send(embed=discord.Embed(description=f"🔓 Unbanned **{target}**.", color=discord.Color.green()))

    @commands.command()
    @is_mod()
    @commands.bot_has_permissions(manage_nicknames=True)
    async def nick(self, ctx, member: discord.Member, *, new_nick: Optional[str] = None):
        """Change or reset a member's nickname."""
        error = hierarchy_error(ctx, member, "rename") if member != ctx.author else None
        if error:
            return await ctx.send(f"❌ {error}")
        old = member.display_name
        await member.edit(nick=new_nick[:32] if new_nick else None, reason=f"Changed by {ctx.author}")
        await ctx.send(f"✏️ Changed nickname of `{old}` to `{new_nick or member.name}`.")

    # Timeouts (Discord native)

    @commands.hybrid_command(aliases=["mutefor", "to"])
    @is_mod()
    @commands.bot_has_permissions(moderate_members=True)
    @app_commands.describe(duration="Like 10m, 2h, 1d (max 28d)")
    async def timeout(self, ctx, member: discord.Member, duration: str, *, reason: str = "No reason provided"):
        """Time out a member using Discord's built-in timeout."""
        error = hierarchy_error(ctx, member, "time out")
        if error:
            return await ctx.send(f"❌ {error}", ephemeral=True)
        seconds = parse_duration(duration)
        if not 0 < seconds <= MAX_TIMEOUT:
            return await ctx.send("❌ Give a duration like `10m`, `2h` or `1d` (max 28 days).", ephemeral=True)
        await member.timeout(timedelta(seconds=seconds), reason=f"{ctx.author}: {reason}")
        self._record(ctx.guild.id, member.id, "Timeout", f"{reason} ({format_duration(seconds)})")
        await dm_user(member, f"⏱️ You have been timed out in {ctx.guild.name}",
                      f"{reason}\nDuration: {format_duration(seconds)}", ctx.guild.name)
        await send_modlog(self.bot, ctx.guild, "Timeout", member, ctx.author, reason,
                          {"Duration": format_duration(seconds)})
        await ctx.send(embed=discord.Embed(description=f"⏱️ Timed out {member.mention} for {format_duration(seconds)}.",
                                           color=discord.Color.greyple()))

    @commands.hybrid_command()
    @is_mod()
    @commands.bot_has_permissions(moderate_members=True)
    async def untimeout(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        """Remove a member's timeout."""
        if not member.is_timed_out():
            return await ctx.send("❌ That user is not timed out.", ephemeral=True)
        await member.timeout(None, reason=f"{ctx.author}: {reason}")
        await dm_user(member, "🔊 Your timeout has been removed", reason, ctx.guild.name)
        await send_modlog(self.bot, ctx.guild, "Untimeout", member, ctx.author, reason)
        await ctx.send(embed=discord.Embed(description=f"🔊 Removed timeout for {member.mention}.",
                                           color=discord.Color.green()))

    # Role-based mutes

    async def _muted_role(self, guild):
        role = discord.utils.get(guild.roles, name="Muted")
        if role:
            return role
        role = await guild.create_role(name="Muted", reason="Mute role for the bot")
        for channel in guild.channels:
            try:
                await channel.set_permissions(role, send_messages=False, speak=False, add_reactions=False,
                                              send_messages_in_threads=False, create_public_threads=False)
            except discord.HTTPException:
                continue
        return role

    @commands.command()
    @is_mod()
    @commands.bot_has_permissions(manage_roles=True)
    async def mute(self, ctx, member: discord.Member, duration: str, *, reason: str = "No reason provided"):
        """Mute a member with the Muted role, storing their roles until it ends."""
        error = hierarchy_error(ctx, member, "mute")
        if error:
            return await ctx.send(f"❌ {error}")
        seconds = parse_duration(duration)
        if seconds <= 0:
            return await ctx.send("❌ Give a duration like `10m`, `2h` or `1d`.")
        role = await self._muted_role(ctx.guild)
        if role >= ctx.guild.me.top_role:
            return await ctx.send("❌ The Muted role is above my top role. Move my role higher.")
        keep = [r for r in member.roles if r.managed or r.is_default()]
        removable = [r for r in member.roles if r not in keep and r < ctx.guild.me.top_role]
        stuck = [r for r in member.roles if r not in keep and r not in removable]
        await member.edit(roles=[r for r in keep if not r.is_default()] + stuck + [role],
                          reason=f"Muted by {ctx.author}: {reason}")
        cur = self._cursor()
        cur.execute("DELETE FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        cur.execute("INSERT INTO mutes (user_id, guild_id, end_time, previous_roles) VALUES (%s, %s, %s, %s)",
                    (member.id, ctx.guild.id, datetime.now(timezone.utc) + timedelta(seconds=seconds),
                     json.dumps([r.id for r in removable])))
        self.db.commit()
        self._record(ctx.guild.id, member.id, "Mute", f"{reason} ({format_duration(seconds)})")
        await dm_user(member, "🔇 You have been muted", f"{reason}\nDuration: {format_duration(seconds)}", ctx.guild.name)
        await send_modlog(self.bot, ctx.guild, "Mute", member, ctx.author, reason, {"Duration": format_duration(seconds)})
        await ctx.send(embed=discord.Embed(description=f"🔇 Muted {member.mention} for {format_duration(seconds)}.",
                                           color=discord.Color.greyple()))

    async def _restore(self, guild, member, row):
        role = discord.utils.get(guild.roles, name="Muted")
        previous = [guild.get_role(rid) for rid in _load_list(row["previous_roles"])]
        previous = [r for r in previous if r and r < guild.me.top_role]
        current = [r for r in member.roles if not r.is_default() and r != role]
        await member.edit(roles=list({r.id: r for r in current + previous}.values()), reason="Mute ended")

    @commands.command()
    @is_mod()
    @commands.bot_has_permissions(manage_roles=True)
    async def unmute(self, ctx, member: discord.Member):
        """Unmute a member and give back their roles."""
        cur = self._cursor()
        cur.execute("SELECT * FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        row = cur.fetchone()
        if not row:
            return await ctx.send("❌ This user is not muted.")
        await self._restore(ctx.guild, member, row)
        cur.execute("DELETE FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        self.db.commit()
        await dm_user(member, "🔊 You have been unmuted", "A moderator lifted your mute.", ctx.guild.name)
        await send_modlog(self.bot, ctx.guild, "Unmute", member, ctx.author, "Manual unmute")
        await ctx.send(embed=discord.Embed(description=f"🔊 Unmuted {member.mention}.", color=discord.Color.green()))

    @commands.Cog.listener()
    async def on_member_join(self, member):
        cur = self._cursor()
        cur.execute("SELECT 1 FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, member.guild.id))
        if cur.fetchone():
            role = discord.utils.get(member.guild.roles, name="Muted")
            if role:
                try:
                    await member.add_roles(role, reason="Rejoined while muted")
                except discord.HTTPException:
                    pass

    @tasks.loop(seconds=30)
    async def check_mutes(self):
        cur = self._cursor()
        cur.execute("SELECT * FROM mutes WHERE end_time <= %s", (datetime.now(timezone.utc),))
        for row in cur.fetchall():
            guild = self.bot.get_guild(row["guild_id"])
            member = guild.get_member(row["user_id"]) if guild else None
            if member:
                try:
                    await self._restore(guild, member, row)
                    await dm_user(member, "🔊 You have been unmuted", "Your mute has expired.", guild.name)
                except discord.HTTPException:
                    pass
            cur.execute("DELETE FROM mutes WHERE user_id = %s AND guild_id = %s", (row["user_id"], row["guild_id"]))
        self.db.commit()

    @check_mutes.before_loop
    async def before_check_mutes(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Moderation(bot))
