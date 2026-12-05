import pytest
from discord import app_commands

from main import BunBot, prepare_database
from utils.db import Database


@pytest.fixture
async def bot(monkeypatch):
    monkeypatch.setenv("SYNC_COMMANDS", "0")
    db = Database(sqlite_path=":memory:")
    prepare_database(db)
    instance = BunBot(db)
    async with instance:
        await instance.setup_hook()
        yield instance


async def test_all_extensions_load(bot):
    assert bot.failed_extensions == {}
    assert len(bot.extensions) >= 30


async def test_every_command_has_description(bot):
    missing = [c.qualified_name for c in bot.walk_commands() if not c.short_doc]
    assert missing == []


async def test_slash_commands_build(bot):
    payloads = [cmd.to_dict(bot.tree) for cmd in bot.tree.get_commands()]
    names = [p["name"] for p in payloads]
    assert len(names) == len(set(names))
    assert len(names) <= 100
    for cmd in bot.tree.walk_commands():
        if isinstance(cmd, app_commands.Command):
            assert 1 <= len(cmd.description) <= 100, cmd.qualified_name


async def test_expected_commands_exist(bot):
    expected = [
        "help", "ping", "invite", "serverinfo", "userinfo", "avatar", "roleinfo", "botinfo",
        "warn", "warnings", "kick", "ban", "unban", "timeout", "untimeout", "mute", "unmute", "purge", "slowmode",
        "modlog", "logs", "setjoinchannel", "setleavechannel", "autorole", "reactionpanel", "giveaway",
        "quickpoll", "poll", "remind", "reminders", "afk", "rank", "levelboard", "suggest",
        "play", "queue", "skip", "pause", "resume", "stop", "nowplaying", "volume", "loop", "shuffle", "leave",
    ]
    missing = [name for name in expected if bot.get_command(name) is None]
    assert missing == []
