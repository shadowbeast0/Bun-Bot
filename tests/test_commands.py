"""End-to-end prefix command tests against a simulated Discord backend (dpytest)."""
import pytest

dpytest = pytest.importorskip("discord.ext.test")

import discord  # noqa: E402
from discord.ext import commands  # noqa: E402

from main import BunBot, prepare_database  # noqa: E402
from utils.db import Database  # noqa: E402


@pytest.fixture
async def bot(monkeypatch):
    monkeypatch.setenv("SYNC_COMMANDS", "0")
    db = Database(sqlite_path=":memory:")
    prepare_database(db)
    instance = BunBot(db)
    await instance._async_setup_hook()
    await instance.setup_hook()
    dpytest.configure(instance, members=3)
    guild = instance.guilds[0]
    admin = dpytest.backend.make_role("Admin", guild, permissions=8)
    owner = guild.members[0]
    await dpytest.add_role(owner, admin)
    await dpytest.add_role(guild.me, admin)
    yield instance
    await dpytest.empty_queue()
    for cog in list(instance.cogs.values()):
        for attr in vars(cog).values():
            if hasattr(attr, "cancel") and hasattr(attr, "is_running"):
                attr.cancel()


def last_text():
    message = dpytest.get_message()
    while not dpytest.sent_queue.empty():
        message = dpytest.get_message()
    if message.embeds:
        embed = message.embeds[0]
        parts = [embed.title or "", embed.description or ""] + [f"{f.name} {f.value}" for f in embed.fields]
        return (message.content or "") + " " + " ".join(parts)
    return message.content


async def test_ping(bot):
    await dpytest.message("!ping")
    message = dpytest.get_message()
    assert "Pinging" in message.content or "Pong" in message.content


async def test_help_overview_and_detail(bot):
    await dpytest.message("!help")
    text = last_text()
    assert "Moderation" in text and "Music" in text
    await dpytest.message("!help warn")
    assert "Usage" in last_text()
    await dpytest.message("!help nosuchthing")
    assert "No command" in last_text()


async def test_invite(bot):
    await dpytest.message("!invite")
    text = last_text()
    assert "applications.commands" in text or "Invite" in text


async def test_info_commands(bot):
    for cmd in ("!serverinfo", "!userinfo", "!avatar", "!botinfo", "!uptime"):
        await dpytest.message(cmd)
        assert last_text()
    await dpytest.message("!roleinfo Admin")
    assert "Admin" in last_text()


async def test_warn_flow(bot):
    target = bot.guilds[0].members[1]
    await dpytest.message(f"!warn {target.mention} spamming")
    assert "Warned" in last_text()
    await dpytest.message(f"!warn {target.mention} again")
    assert "2" in last_text()
    await dpytest.message(f"!warnings {target.mention}")
    text = last_text()
    assert "spamming" in text and "again" in text
    await dpytest.message(f"!clearwarning {target.mention} 1")
    assert "Removed" in last_text()
    await dpytest.message(f"!warnings {target.mention}")
    assert "2 total" not in last_text()


async def test_mod_command_denied_for_regular_member(bot):
    guild = bot.guilds[0]
    member, target = guild.members[1], guild.members[2]
    with pytest.raises(commands.CheckFailure, match="moderator"):
        await dpytest.message(f"!warn {target.mention} nope", member=member)


async def test_missing_argument_message(bot):
    with pytest.raises(commands.MissingRequiredArgument):
        await dpytest.message("!warn")


async def test_reminders(bot):
    await dpytest.message("!remind 10m drink water")
    assert "remind you" in last_text()
    await dpytest.message("!reminders")
    assert "drink water" in last_text()
    await dpytest.message("!forget 1")
    assert "Deleted" in last_text()
    await dpytest.message("!remind banana stuff")
    assert "Use a time" in last_text()


async def test_afk(bot):
    guild = bot.guilds[0]
    afk_user, other = guild.members[1], guild.members[2]
    await dpytest.message("!afk lunch", member=afk_user)
    assert "AFK" in last_text()
    await dpytest.message(f"hey {afk_user.mention}", member=other)
    assert "lunch" in last_text()
    await dpytest.message("back now", member=afk_user)
    assert "Welcome back" in last_text()


async def test_rank_and_levelboard(bot):
    await dpytest.message("hello there")
    await dpytest.empty_queue()
    await dpytest.message("!rank")
    assert "Level" in last_text()
    await dpytest.message("!levelboard")
    assert "XP" in last_text()


async def test_slowmode_validation(bot):
    await dpytest.message("!slowmode banana")
    assert "duration" in last_text()
    await dpytest.message("!slowmode 9h")
    assert "6 hours" in last_text()


async def test_giveaway_start_and_list(bot):
    await dpytest.message('!giveaway start 1h 1 "Cool Prize"')
    text = last_text()
    assert "Cool Prize" in text
    await dpytest.empty_queue()
    await dpytest.message("!giveaway list")
    assert "Cool Prize" in last_text()


async def test_poll(bot):
    await dpytest.message('!poll "Best fruit?" Apple Mango --duration 5m')
    assert "Best fruit" in last_text()


async def test_welcome_config(bot):
    channel = bot.guilds[0].text_channels[0]
    await dpytest.message(f"!setjoinchannel {channel.mention}")
    assert "Welcome channel" in last_text()
    await dpytest.message("!setjoinmsg Hi {user}, welcome to {server}!")
    assert "Preview" in last_text()
    await dpytest.message(f"!setleavechannel {channel.mention}")
    assert "Goodbye channel" in last_text()


async def test_autorole(bot):
    guild = bot.guilds[0]
    dpytest.backend.make_role("Newbie", guild, permissions=0)
    await dpytest.message("!autorole add Newbie")
    assert "New members will get" in last_text()
    await dpytest.message("!autorole")
    assert "Auto roles" in last_text()


async def test_points_shop(bot):
    member = bot.guilds[0].members[1]
    await dpytest.message(f"!addpoints {member.mention} 50")
    assert "Added" in last_text()
    await dpytest.message('!setshopitem "VIP Pass" 30')
    assert "VIP Pass" in last_text()
    await dpytest.message("!buy 1", member=member)
    assert "bought" in last_text()
    await dpytest.message(f"!bal {member.mention}")
    assert "20" in last_text()


async def test_triggers(bot):
    await dpytest.message("!triggercreate !rules #00ffcc Be nice")
    assert "saved" in last_text()
    with pytest.raises(commands.CommandNotFound):
        await dpytest.message("!rules")
    assert "Be nice" in last_text()
    await dpytest.message("just chatting")
    assert dpytest.verify().message().nothing()


async def test_bunwars_profile_and_shop(bot):
    await dpytest.message("!profile")
    assert "Gems" in last_text()
    await dpytest.message("!bunshop")
    assert "Bun Shop" in last_text()
    await dpytest.message("!inventory")
    assert "no items" in last_text()


async def test_music_needs_voice(bot):
    with pytest.raises(commands.CheckFailure, match="voice channel"):
        await dpytest.message("!skip")
    await dpytest.message("!queue")
    assert "empty" in last_text()
    await dpytest.message("!volume")
    assert "Volume" in last_text()


async def test_fun_commands(bot):
    for cmd in ("!flip", "!8ball will it work?", "!rps rock", "!slots", "!roll 6", "!mock hello", "!rate pizza"):
        await dpytest.message(cmd)
        assert last_text()


async def test_play_without_ffmpeg_is_graceful(bot, monkeypatch):
    import sys
    monkeypatch.setattr(sys.modules["cogs.music"], "find_ffmpeg", lambda: None)
    await dpytest.message("!play anything")
    assert "FFmpeg" in last_text()
