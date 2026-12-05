import json
import re

import discord
from discord.ext import commands

MOD_ROLE_NAME = "Moderator"

_UNITS = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
_DURATION = re.compile(r"(\d+)\s*(w|d|h|m|s)", re.IGNORECASE)


def parse_duration(text):
    """Turn strings like '1h30m', '2d', '45s' into seconds. Returns 0 when nothing matches."""
    if not text:
        return 0
    text = text.strip().lower()
    if text.isdigit():
        return int(text)
    cleaned = _DURATION.sub("", text).strip()
    if cleaned:
        return 0
    return sum(int(value) * _UNITS[unit.lower()] for value, unit in _DURATION.findall(text))


def format_duration(seconds):
    seconds = int(seconds)
    if seconds <= 0:
        return "0s"
    parts = []
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        value, seconds = divmod(seconds, size)
        if value:
            parts.append(f"{value}{unit}")
    return " ".join(parts)


def truncate(text, limit=1024):
    text = text or ""
    return text if len(text) <= limit else text[: limit - 3] + "..."


def mod_role_names(bot, guild_id):
    names = [MOD_ROLE_NAME]
    cur = bot.db.cursor(dictionary=True)
    cur.execute("SELECT roles FROM mod_roles WHERE guild_id = %s", (guild_id,))
    row = cur.fetchone()
    if row and row["roles"]:
        try:
            names += json.loads(row["roles"])
        except ValueError:
            names += [r for r in row["roles"].split(",") if r]
    return names


def member_is_mod(bot, member):
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    allowed = mod_role_names(bot, member.guild.id)
    return any(role.name in allowed for role in member.roles)


def is_mod():
    async def predicate(ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        if member_is_mod(ctx.bot, ctx.author):
            return True
        raise commands.CheckFailure("You need a moderator role to use this command.")

    return commands.check(predicate)


def hierarchy_error(ctx, target, action="moderate", check_bot=True):
    """Return a reason string if the author or bot cannot act on target, else None."""
    if not isinstance(target, discord.Member):
        return None
    if target == ctx.author:
        return f"You can't {action} yourself."
    if target == ctx.guild.me:
        return f"I can't {action} myself."
    if target == ctx.guild.owner:
        return f"You can't {action} the server owner."
    if ctx.author != ctx.guild.owner and target.top_role >= ctx.author.top_role:
        return f"You can't {action} someone with an equal or higher role."
    if check_bot and target.top_role >= ctx.guild.me.top_role:
        return f"My role is not high enough to {action} that member."
    return None


def get_mod_log_channel(bot, guild):
    cur = bot.db.cursor(dictionary=True)
    cur.execute("SELECT channel_id FROM mod_logs WHERE guild_id = %s", (guild.id,))
    row = cur.fetchone()
    if row:
        return guild.get_channel(row["channel_id"])
    return None


async def send_modlog(bot, guild, action, target, moderator, reason, extra=None):
    channel = get_mod_log_channel(bot, guild)
    if channel is None:
        return
    embed = discord.Embed(title=f"🛡️ Moderation Action: {action}", color=discord.Color.red(),
                          timestamp=discord.utils.utcnow())
    embed.add_field(name="User", value=f"{target.mention} ({target.id})", inline=True)
    embed.add_field(name="Moderator", value=moderator.mention, inline=True)
    if extra:
        for name, value in extra.items():
            embed.add_field(name=name, value=value, inline=True)
    embed.add_field(name="Reason", value=truncate(reason), inline=False)
    try:
        await channel.send(embed=embed)
    except discord.HTTPException:
        pass


async def dm_user(user, title, reason, guild_name):
    embed = discord.Embed(title=title, description=f"Reason: {truncate(reason, 3900)}",
                          color=discord.Color.orange(), timestamp=discord.utils.utcnow())
    embed.set_footer(text=f"Server: {guild_name}")
    try:
        await user.send(embed=embed)
        return True
    except (discord.Forbidden, discord.HTTPException):
        return False
