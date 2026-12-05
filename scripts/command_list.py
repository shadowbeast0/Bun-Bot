"""Print the command reference used in README.md: python scripts/command_list.py"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SYNC_COMMANDS"] = "0"

from discord import app_commands
from discord.ext import commands

from cogs.utility import CATEGORY_EMOJI, command_usage, group_by_category
from main import BunBot, prepare_database
from utils.db import Database


def row(prefix, command):
    if isinstance(command, app_commands.Command):
        params = " ".join(f"<{p.name}>" if p.required else f"[{p.name}]" for p in command.parameters)
        return f"| `/{command.qualified_name}{' ' + params if params else ''}` | slash only | {command.description} |"
    usage = command_usage(prefix, command)
    slash = "✅" if isinstance(command, (commands.HybridCommand, commands.HybridGroup)) else ""
    aliases = f" (aliases: {', '.join(command.aliases)})" if command.aliases else ""
    return f"| `{usage}` | {slash} | {command.short_doc}{aliases} |"


async def build():
    db = Database(sqlite_path=":memory:")
    prepare_database(db)
    bot = BunBot(db)
    async with bot:
        await bot.setup_hook()
        lines = []
        groups = group_by_category(bot)
        total = 0
        for name, cmds in groups.items():
            lines.append(f"### {CATEGORY_EMOJI.get(name, '')} {name}\n")
            lines.append("| Command | Slash | Description |")
            lines.append("|---|:---:|---|")
            for command in sorted(cmds, key=lambda c: c.qualified_name):
                lines.append(row("!", command))
                total += 1
            lines.append("")
        print(f"<!-- {total} commands -->\n")
        print("\n".join(lines))
        for cog in bot.cogs.values():
            for value in vars(cog).values():
                if hasattr(value, "cancel") and hasattr(value, "is_running"):
                    value.cancel()


if __name__ == "__main__":
    asyncio.run(build())
