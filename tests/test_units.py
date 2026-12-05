import random
from datetime import datetime, timedelta, timezone

import discord
import pytest

from cogs.giveaways import entry_count, parse_extra_entries, pick_winners
from cogs.leveling import level_from_xp, progress_bar, xp_for_level
from cogs.music import MusicQueue, Track, format_time, find_ffmpeg
from cogs.polls import results_text
from cogs.utility import build_invite_url
from utils.db import Database, to_sqlite
from utils.helpers import format_duration, parse_duration, truncate


@pytest.mark.parametrize("text,seconds", [
    ("10s", 10), ("5m", 300), ("2h", 7200), ("1d", 86400), ("1w", 604800),
    ("1h30m", 5400), ("1d 2h", 93600), ("90", 90), ("2H", 7200),
    ("", 0), ("abc", 0), ("10x", 0), ("5m abc", 0),
])
def test_parse_duration(text, seconds):
    assert parse_duration(text) == seconds


def test_format_duration():
    assert format_duration(0) == "0s"
    assert format_duration(59) == "59s"
    assert format_duration(3661) == "1h 1m 1s"
    assert format_duration(90061) == "1d 1h 1m 1s"


def test_truncate():
    assert truncate("abc", 10) == "abc"
    assert truncate("a" * 20, 10) == "a" * 7 + "..."
    assert truncate(None) == ""


def test_to_sqlite_translations():
    sql = to_sqlite("INSERT INTO t (a, b) VALUES (%s, %s) ON DUPLICATE KEY UPDATE b = VALUES(b), c = c + 1")
    assert sql == "INSERT INTO t (a, b) VALUES (?, ?) ON CONFLICT DO UPDATE SET b = excluded.b, c = c + 1"
    assert "INTEGER PRIMARY KEY AUTOINCREMENT" in to_sqlite("id INT AUTO_INCREMENT PRIMARY KEY")
    assert "TEXT" in to_sqlite("tier ENUM('a', 'b')")
    assert "IIF(" in to_sqlite("SET slot1 = IF(slot1 = %s, NULL, slot1)")
    cleaned = to_sqlite("CREATE TABLE x (m TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci) "
                        "DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;")
    assert "utf8mb4" not in cleaned and not cleaned.endswith(";")


def test_sqlite_database_roundtrip():
    db = Database(sqlite_path=":memory:")
    cur = db.cursor(dictionary=True)
    cur.execute("CREATE TABLE p (id INT AUTO_INCREMENT PRIMARY KEY, uid BIGINT, points INT, ts DATETIME)")
    cur.execute("CREATE TABLE u (uid BIGINT PRIMARY KEY, n INT DEFAULT 0)")
    now = datetime.now(timezone.utc)
    cur.execute("INSERT INTO p (uid, points, ts) VALUES (%s, %s, %s)", (1, 5, now))
    cur.execute("SELECT * FROM p")
    row = cur.fetchone()
    assert row["points"] == 5 and isinstance(row["ts"], datetime)
    assert abs((row["ts"].replace(tzinfo=timezone.utc) - now).total_seconds()) < 1
    for _ in range(3):
        cur.execute("INSERT INTO u (uid, n) VALUES (%s, 1) ON DUPLICATE KEY UPDATE n = n + 1", (7,))
    cur.execute("SELECT n FROM u WHERE uid = %s", (7,))
    assert cur.fetchone()["n"] == 3
    cur.execute("SELECT * FROM p WHERE ts <= %s", (now + timedelta(seconds=1),))
    assert len(cur.fetchall()) == 1
    assert db.column_exists("u", "n") and not db.column_exists("u", "zzz")
    db.add_column("u", "extra", "TEXT")
    assert db.column_exists("u", "extra")


def test_extra_entries_and_counts():
    extra = parse_extra_entries("<@&111>=2, 222=3 junk")
    assert extra == {111: 2, 222: 3}
    assert entry_count({111}, extra) == 3
    assert entry_count({111, 222}, extra) == 6
    assert entry_count(set(), extra) == 1


def test_pick_winners_unique_and_bounded():
    rng = random.Random(42)
    entries = {1: 1, 2: 5, 3: 1}
    winners = pick_winners(entries, 2, rng)
    assert len(winners) == 2 and len(set(winners)) == 2
    assert pick_winners(entries, 10, rng).__len__() == 3
    assert pick_winners({}, 3, rng) == []


def test_pick_winners_weighting():
    rng = random.Random(1)
    wins = {1: 0, 2: 0}
    for _ in range(2000):
        wins[pick_winners({1: 1, 2: 9}, 1, rng)[0]] += 1
    assert wins[2] > wins[1] * 4


def test_xp_curve():
    assert xp_for_level(0) == 0
    assert all(xp_for_level(n + 1) > xp_for_level(n) for n in range(50))
    assert level_from_xp(0) == 0
    assert level_from_xp(xp_for_level(5)) == 5
    assert level_from_xp(xp_for_level(5) - 1) == 4
    assert progress_bar(5, 10, 10) == "█████░░░░░"


def _track(name):
    return Track(title=name, url=f"https://example.com/{name}", duration=60)


def test_music_queue_modes():
    q = MusicQueue()
    for n in "abc":
        q.add(_track(n))
    assert q.next().title == "a"
    q.loop = "track"
    assert q.next().title == "a"
    assert q.next(skipped=True).title == "b"
    q.loop = "queue"
    assert q.next().title == "c"
    assert [t.title for t in q.tracks] == ["b"]
    assert q.next().title == "b"
    assert [t.title for t in q.tracks] == ["c"]
    q.loop = "off"
    assert q.next().title == "c"
    assert q.next() is None


def test_music_queue_edit_ops():
    q = MusicQueue()
    for n in "abcd":
        q.add(_track(n))
    assert q.remove(2).title == "b"
    assert q.remove(10) is None
    assert q.move(3, 1).title == "d"
    assert [t.title for t in q.tracks] == ["d", "a", "c"]
    q.shuffle(random.Random(3))
    assert sorted(t.title for t in q.tracks) == ["a", "c", "d"]
    assert q.total_duration == 180
    q.clear()
    assert q.tracks == []


def test_format_time():
    assert format_time(None) == "live"
    assert format_time(65) == "1:05"
    assert format_time(3725) == "1:02:05"


def test_find_ffmpeg_respects_env(monkeypatch, tmp_path):
    fake = tmp_path / "ffmpeg.exe"
    fake.write_text("")
    monkeypatch.setenv("FFMPEG_PATH", str(fake))
    assert find_ffmpeg() == str(fake)


def test_poll_results():
    text, total = results_text(["A", "B"], {"A": {1, 2, 3}, "B": {4}})
    assert total == 4
    assert "75%" in text and "25%" in text


def test_invite_url_scopes_and_permissions():
    url = build_invite_url(1234567890)
    assert "client_id=1234567890" in url
    assert "scope=bot+applications.commands" in url
    perms = int(url.split("permissions=")[1].split("&")[0])
    p = discord.Permissions(perms)
    assert p.ban_members and p.kick_members and p.moderate_members and p.connect and p.speak
    assert not p.administrator
