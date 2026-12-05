import os
import platform
import re
import time
from typing import Optional, Union

import discord
from discord import app_commands
from discord.ext import commands

from utils.helpers import truncate

CATEGORY_ORDER = [
    "Info", "Moderation", "Channels", "Roles", "Welcome & Logs", "Community", "Leveling",
    "Music", "Fun", "Economy", "BunWars", "Tickets", "Server Setup",
]

CATEGORY_EMOJI = {
    "Info": "ℹ️", "Moderation": "🛡️", "Channels": "🛠️", "Roles": "🎭", "Welcome & Logs": "👋",
    "Community": "🎉", "Leveling": "📈", "Music": "🎵", "Fun": "🎮", "Economy": "💰",
    "BunWars": "⚔️", "Tickets": "🎟️", "Server Setup": "⚙️",
}

INVITE_PERMISSIONS = discord.Permissions(
    view_channel=True, send_messages=True, send_messages_in_threads=True, embed_links=True,
    attach_files=True, read_message_history=True, add_reactions=True, use_external_emojis=True,
    manage_messages=True, manage_channels=True, manage_roles=True, manage_nicknames=True,
    kick_members=True, ban_members=True, moderate_members=True, manage_guild=True,
    view_audit_log=True, connect=True, speak=True, use_voice_activation=True,
)


def build_invite_url(client_id, permissions=INVITE_PERMISSIONS, guild_id=None):
    return discord.utils.oauth_url(
        client_id,
        permissions=permissions,
        scopes=("bot", "applications.commands"),
        guild=discord.Object(id=guild_id) if guild_id else discord.utils.MISSING,
    )


def command_category(command):
    cog = command.cog
    return getattr(cog, "category", None) or "Server Setup"


def command_usage(prefix, command):
    signature = re.sub(r"=[^\]]*\]", "]", command.signature)
    return f"{prefix}{command.qualified_name}" + (f" {signature}" if signature else "")


def visible_commands(bot):
    return [c for c in bot.walk_commands() if not c.hidden]


def group_by_category(bot):
    groups = {}
    for command in visible_commands(bot):
        groups.setdefault(command_category(command), []).append(command)
    for app_cmd in bot.tree.get_commands():
        if isinstance(bot.get_command(app_cmd.name), (commands.HybridCommand, commands.HybridGroup)):
            continue
        cog = getattr(app_cmd, "binding", None)
        category = getattr(cog, "category", "Community")
        if isinstance(app_cmd, app_commands.Group):
            groups.setdefault(category, []).extend(app_cmd.commands)
        else:
            groups.setdefault(category, []).append(app_cmd)
    ordered = {name: groups[name] for name in CATEGORY_ORDER if name in groups}
    ordered.update({k: v for k, v in groups.items() if k not in ordered})
    return ordered


def _describe(prefix, command):
    if isinstance(command, (app_commands.Command, app_commands.Group)):
        params = " ".join(f"<{p.name}>" if p.required else f"[{p.name}]" for p in command.parameters)
        return f"/{command.qualified_name}" + (f" {params}" if params else ""), command.description
    return command_usage(prefix, command), command.short_doc or "No description."


def category_embed(bot, prefix, name, commands_in_cat):
    embed = discord.Embed(title=f"{CATEGORY_EMOJI.get(name, '📁')} {name} Commands", color=discord.Color.blurple())
    lines = []
    for command in sorted(commands_in_cat, key=lambda c: c.qualified_name):
        usage, doc = _describe(prefix, command)
        lines.append(f"`{usage}`\n{doc}")
    text = "\n".join(lines)
    while len(text) > 4000:
        lines.pop()
        text = "\n".join(lines) + "\n…"
    embed.description = text
    embed.set_footer(text=f"{prefix}help <command> for details • <required> [optional]")
    return embed


class HelpSelect(discord.ui.Select):
    def __init__(self, bot, prefix, groups):
        self.bot = bot
        self.prefix = prefix
        self.groups = groups
        options = [
            discord.SelectOption(label=name, emoji=CATEGORY_EMOJI.get(name), description=f"{len(cmds)} commands")
            for name, cmds in list(groups.items())[:25]
        ]
        super().__init__(placeholder="Pick a category…", options=options)

    async def callback(self, interaction):
        name = self.values[0]
        await interaction.response.edit_message(
            embed=category_embed(self.bot, self.prefix, name, self.groups[name]), view=self.view)


class HelpView(discord.ui.View):
    def __init__(self, bot, prefix, groups, author_id):
        super().__init__(timeout=180)
        self.author_id = author_id
        self.message = None
        self.add_item(HelpSelect(bot, prefix, groups))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Run the help command yourself to browse.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class Utility(commands.Cog):
    category = "Info"

    def __init__(self, bot):
        self.bot = bot

    def _client_id(self):
        return os.getenv("CLIENT_ID") or self.bot.application_id or (self.bot.user and self.bot.user.id)

    @commands.hybrid_command(name="help", aliases=["cmds", "commands"])
    @app_commands.describe(query="A command or category name")
    async def help_command(self, ctx, *, query: Optional[str] = None):
        """Show every command, or details for one command or category."""
        prefix = ctx.clean_prefix if ctx.prefix and not ctx.interaction else self.bot.prefix
        groups = group_by_category(self.bot)
        if query:
            q = query.strip().lstrip(prefix).lstrip("/").lower()
            for name, cmds in groups.items():
                if name.lower() == q:
                    return await ctx.send(embed=category_embed(self.bot, prefix, name, cmds))
            command = self.bot.get_command(q)
            if command is None or command.hidden:
                return await ctx.send(f"❌ No command or category called `{query}`.", ephemeral=True)
            embed = discord.Embed(title=f"{prefix}{command.qualified_name}", color=discord.Color.blurple(),
                                  description=command.help or command.short_doc or "No description.")
            embed.add_field(name="Usage", value=f"`{command_usage(prefix, command)}`", inline=False)
            if command.aliases:
                embed.add_field(name="Aliases", value=", ".join(f"`{a}`" for a in command.aliases), inline=False)
            embed.add_field(name="Category", value=command_category(command), inline=True)
            if isinstance(command, commands.HybridCommand):
                embed.add_field(name="Slash", value=f"`/{command.qualified_name}`", inline=True)
            return await ctx.send(embed=embed)

        total = sum(len(v) for v in groups.values())
        embed = discord.Embed(
            title=f"{self.bot.user.name if self.bot.user else 'Bun Bot'} Help",
            description=(f"Prefix: `{prefix}` • {total} commands • many also work as `/slash` commands.\n"
                         f"Pick a category below or use `{prefix}help <command>`."),
            color=discord.Color.blurple(),
        )
        for name, cmds in groups.items():
            names = " ".join(f"`{c.name}`" for c in sorted(cmds, key=lambda c: c.name))
            embed.add_field(name=f"{CATEGORY_EMOJI.get(name, '📁')} {name}", value=truncate(names, 1024), inline=False)
        view = HelpView(self.bot, prefix, groups, ctx.author.id)
        view.message = await ctx.send(embed=embed, view=view)

    @commands.hybrid_command()
    async def ping(self, ctx):
        """Check the bot's latency."""
        start = time.perf_counter()
        message = await ctx.send("🏓 Pinging…")
        round_trip = (time.perf_counter() - start) * 1000
        ws = self.bot.latency * 1000
        await message.edit(content=f"🏓 Pong! Gateway: **{ws:.0f} ms** • Round trip: **{round_trip:.0f} ms**")

    @commands.hybrid_command(aliases=["invitebot", "inv"])
    async def invite(self, ctx):
        """Get a link to add the bot to another server."""
        client_id = self._client_id()
        if not client_id:
            return await ctx.send("❌ I don't know my application ID yet. Try again in a moment.")
        url = build_invite_url(client_id)
        admin_url = build_invite_url(client_id, discord.Permissions(administrator=True))
        embed = discord.Embed(
            title="➕ Invite me",
            description=(f"[**Recommended permissions**]({url})\n[Administrator]({admin_url})\n\n"
                         "Both links include the `bot` and `applications.commands` scopes, so slash commands work."),
            color=discord.Color.green(),
        )
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Invite", url=url, emoji="➕"))
        await ctx.send(embed=embed, view=view)

    @commands.hybrid_command(aliases=["about", "info"])
    async def botinfo(self, ctx):
        """Show bot stats: servers, users, uptime and versions."""
        embed = discord.Embed(title="🤖 Bot Info", color=discord.Color.blurple())
        if self.bot.user:
            embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.add_field(name="Servers", value=len(self.bot.guilds))
        embed.add_field(name="Users", value=sum(g.member_count or 0 for g in self.bot.guilds))
        embed.add_field(name="Commands", value=len(visible_commands(self.bot)))
        embed.add_field(name="Uptime", value=self.bot.uptime)
        embed.add_field(name="Latency", value=f"{self.bot.latency * 1000:.0f} ms")
        embed.add_field(name="Database", value=self.bot.db.dialect)
        embed.set_footer(text=f"discord.py {discord.__version__} • Python {platform.python_version()}")
        await ctx.send(embed=embed)

    @commands.hybrid_command()
    async def uptime(self, ctx):
        """Show how long the bot has been online."""
        await ctx.send(f"⏱️ Online for **{self.bot.uptime}**.")

    @commands.hybrid_command(aliases=["si", "guildinfo"])
    @commands.guild_only()
    async def serverinfo(self, ctx):
        """Show information about this server."""
        g = ctx.guild
        embed = discord.Embed(title=g.name, description=g.description or None, color=discord.Color.blurple())
        if g.icon:
            embed.set_thumbnail(url=g.icon.url)
        if g.banner:
            embed.set_image(url=g.banner.url)
        humans = sum(1 for m in g.members if not m.bot)
        embed.add_field(name="Owner", value=g.owner.mention if g.owner else "Unknown")
        embed.add_field(name="Created", value=discord.utils.format_dt(g.created_at, "R"))
        embed.add_field(name="Members", value=f"{g.member_count} ({humans} humans)")
        embed.add_field(name="Channels",
                        value=f"💬 {len(g.text_channels)} • 🔊 {len(g.voice_channels)} • 📁 {len(g.categories)}")
        embed.add_field(name="Roles", value=len(g.roles) - 1)
        embed.add_field(name="Emojis", value=f"{len(g.emojis)}/{g.emoji_limit}")
        embed.add_field(name="Boosts", value=f"Level {g.premium_tier} • {g.premium_subscription_count} boosts")
        embed.add_field(name="Verification", value=str(g.verification_level).title())
        embed.set_footer(text=f"ID: {g.id}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(aliases=["ui", "whois", "memberinfo"])
    @commands.guild_only()
    async def userinfo(self, ctx, member: Optional[discord.Member] = None):
        """Show information about a member."""
        member = member or ctx.author
        embed = discord.Embed(title=str(member), color=member.color if member.color.value else discord.Color.blurple())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Display name", value=member.display_name)
        embed.add_field(name="ID", value=member.id)
        embed.add_field(name="Bot", value="Yes" if member.bot else "No")
        embed.add_field(name="Account created", value=discord.utils.format_dt(member.created_at, "R"))
        if member.joined_at:
            embed.add_field(name="Joined server", value=discord.utils.format_dt(member.joined_at, "R"))
        if member.premium_since:
            embed.add_field(name="Boosting since", value=discord.utils.format_dt(member.premium_since, "R"))
        if member.is_timed_out():
            embed.add_field(name="Timed out until", value=discord.utils.format_dt(member.timed_out_until, "R"))
        roles = [r.mention for r in reversed(member.roles) if r != ctx.guild.default_role]
        embed.add_field(name=f"Roles ({len(roles)})", value=truncate(" ".join(roles) or "None", 1024), inline=False)
        key = [name.replace("_", " ").title() for name, value in member.guild_permissions
               if value and name in ("administrator", "manage_guild", "manage_roles", "manage_channels",
                                     "manage_messages", "ban_members", "kick_members", "moderate_members")]
        if key:
            embed.add_field(name="Key permissions", value=", ".join(key), inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(aliases=["pfp", "av"])
    async def avatar(self, ctx, user: Optional[Union[discord.Member, discord.User]] = None):
        """Show someone's avatar in full size."""
        user = user or ctx.author
        asset = user.display_avatar
        embed = discord.Embed(title=f"{user.display_name}'s avatar", color=discord.Color.blurple())
        embed.set_image(url=asset.with_size(1024).url)
        formats = ["png", "jpg", "webp"] + (["gif"] if asset.is_animated() else [])
        embed.description = " • ".join(f"[{f.upper()}]({asset.with_format(f).with_size(1024).url})" for f in formats)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(aliases=["ri"])
    @commands.guild_only()
    async def roleinfo(self, ctx, *, role: discord.Role):
        """Show information about a role."""
        embed = discord.Embed(title=f"Role: {role.name}", color=role.color)
        embed.add_field(name="ID", value=role.id)
        embed.add_field(name="Members", value=len(role.members))
        embed.add_field(name="Color", value=str(role.color))
        embed.add_field(name="Position", value=role.position)
        embed.add_field(name="Mentionable", value="Yes" if role.mentionable else "No")
        embed.add_field(name="Shown separately", value="Yes" if role.hoist else "No")
        embed.add_field(name="Managed", value="Yes" if role.managed else "No")
        embed.add_field(name="Created", value=discord.utils.format_dt(role.created_at, "R"))
        perms = [name.replace("_", " ").title() for name, value in role.permissions if value]
        embed.add_field(name="Permissions", value=truncate(", ".join(perms) or "None", 1024), inline=False)
        if role.display_icon and hasattr(role.display_icon, "url"):
            embed.set_thumbnail(url=role.display_icon.url)
        await ctx.send(embed=embed)

    @commands.command(name="id")
    @commands.guild_only()
    async def get_id(self, ctx, *, target: Optional[str] = None):
        """Get the ID of a mentioned user, channel or a role by name."""
        if not target:
            return await ctx.send("❌ Mention a user or channel, or type a role name.")
        if ctx.message.mentions:
            user = ctx.message.mentions[0]
            return await ctx.send(embed=discord.Embed(title="👤 User ID", description=f"**{user}** → `{user.id}`",
                                                      color=discord.Color.green()))
        if ctx.message.channel_mentions:
            ch = ctx.message.channel_mentions[0]
            return await ctx.send(embed=discord.Embed(title="💬 Channel ID", description=f"{ch.mention} → `{ch.id}`",
                                                      color=discord.Color.green()))
        if ctx.message.role_mentions:
            role = ctx.message.role_mentions[0]
        else:
            role = discord.utils.find(lambda r: r.name.lower() == target.lower(), ctx.guild.roles)
        if role:
            return await ctx.send(embed=discord.Embed(title="🎭 Role ID", description=f"**{role.name}** → `{role.id}`",
                                                      color=discord.Color.orange()))
        await ctx.send("❌ Could not find a user, channel or role matching that.")


async def setup(bot):
    await bot.add_cog(Utility(bot))
