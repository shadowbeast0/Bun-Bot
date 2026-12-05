import logging

import discord
from discord import app_commands
from discord.ext import commands

from utils.helpers import format_duration

log = logging.getLogger("bunbot.errors")


def _perm_list(perms):
    return ", ".join(p.replace("_", " ").replace("guild", "server").title() for p in perms)


def describe_error(ctx, error):
    """Map a command error to a user-facing message, or None to stay silent."""
    if isinstance(error, commands.CommandNotFound):
        return None
    if isinstance(error, commands.MissingRequiredArgument):
        usage = f"`{ctx.clean_prefix}{ctx.command.qualified_name} {ctx.command.signature}`".strip()
        return f"❌ Missing `{error.param.name}`. Usage: {usage}"
    if isinstance(error, commands.TooManyArguments):
        return f"❌ Too many arguments. Usage: `{ctx.clean_prefix}{ctx.command.qualified_name} {ctx.command.signature}`"
    if isinstance(error, (commands.MemberNotFound, commands.UserNotFound)):
        return f"❌ I couldn't find the user `{error.argument}`."
    if isinstance(error, commands.RoleNotFound):
        return f"❌ I couldn't find the role `{error.argument}`."
    if isinstance(error, commands.ChannelNotFound):
        return f"❌ I couldn't find the channel `{error.argument}`."
    if isinstance(error, commands.BadArgument):
        return f"❌ {error}"
    if isinstance(error, commands.MissingPermissions):
        return f"🚫 You need the **{_perm_list(error.missing_permissions)}** permission(s) for this."
    if isinstance(error, commands.BotMissingPermissions):
        return f"⚠️ I need the **{_perm_list(error.missing_permissions)}** permission(s) to do that."
    if isinstance(error, commands.NotOwner):
        return "🚫 Only the bot owner can use this command."
    if isinstance(error, commands.NoPrivateMessage):
        return "❌ This command only works inside a server."
    if isinstance(error, commands.CommandOnCooldown):
        return f"⏳ Slow down! Try again in {format_duration(error.retry_after + 0.99)}."
    if isinstance(error, commands.MaxConcurrencyReached):
        return "⏳ That command is already running here. Wait for it to finish."
    if isinstance(error, commands.CheckFailure):
        text = str(error)
        if not text or text.startswith("The check functions"):
            return None
        return f"🚫 {text}"
    if isinstance(error, commands.UserInputError):
        return f"❌ {error}"
    original = getattr(error, "original", error)
    if isinstance(original, discord.Forbidden):
        return "⚠️ I don't have permission to do that. Check my role position and channel permissions."
    if isinstance(original, discord.NotFound):
        return "❌ That message, channel or user no longer exists."
    return "⚠️ Something went wrong while running that command. The error has been logged."


class ErrorHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.tree.on_error = self.on_app_command_error

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        if ctx.command and ctx.command.has_error_handler():
            return
        if ctx.cog and ctx.cog.has_error_handler():
            return
        message = describe_error(ctx, error)
        original = getattr(error, "original", error)
        if not isinstance(error, (commands.UserInputError, commands.CheckFailure, commands.CommandNotFound,
                                  commands.CommandOnCooldown, commands.MaxConcurrencyReached)) \
                and not isinstance(original, (discord.Forbidden, discord.NotFound)):
            log.error("Error in command %s", ctx.command, exc_info=original)
        if message is None:
            return
        try:
            await ctx.send(message, ephemeral=True)
        except discord.HTTPException:
            pass

    async def on_app_command_error(self, interaction, error):
        if isinstance(error, app_commands.MissingPermissions):
            message = f"🚫 You need the **{_perm_list(error.missing_permissions)}** permission(s) for this."
        elif isinstance(error, app_commands.BotMissingPermissions):
            message = f"⚠️ I need the **{_perm_list(error.missing_permissions)}** permission(s) to do that."
        elif isinstance(error, app_commands.CommandOnCooldown):
            message = f"⏳ Try again in {format_duration(error.retry_after + 0.99)}."
        elif isinstance(error, app_commands.CheckFailure):
            message = f"🚫 {error}" if str(error) else "🚫 You can't use this command."
        else:
            log.error("Error in slash command %s", interaction.command, exc_info=getattr(error, "original", error))
            message = "⚠️ Something went wrong while running that command."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            pass


async def setup(bot):
    await bot.add_cog(ErrorHandler(bot))
