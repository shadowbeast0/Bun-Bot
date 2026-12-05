import asyncio
import base64
import logging
import os
import random
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.helpers import truncate

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

log = logging.getLogger("bunbot.music")

URL_RE = re.compile(r"^https?://", re.IGNORECASE)
IDLE_TIMEOUT = 180
MAX_QUEUE = 500
MAX_PLAYLIST = 50
FFMPEG_BEFORE = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -nostdin"
FFMPEG_OPTIONS = "-vn"


def find_ffmpeg():
    configured = os.getenv("FFMPEG_PATH")
    if configured and (os.path.isfile(configured) or shutil.which(configured)):
        return configured
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def cookie_file():
    path = os.getenv("YTDLP_COOKIES")
    if path and os.path.isfile(path):
        return path
    encoded = os.getenv("YTDLP_COOKIES_B64")
    if encoded:
        target = os.path.join(tempfile.gettempdir(), "bunbot_cookies.txt")
        if not os.path.isfile(target):
            with open(target, "wb") as fh:
                fh.write(base64.b64decode(encoded))
        return target
    return None


def format_time(seconds):
    if seconds is None:
        return "live"
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


@dataclass
class Track:
    title: str
    url: str
    duration: Optional[int] = None
    thumbnail: Optional[str] = None
    uploader: Optional[str] = None
    requester_id: int = 0
    stream_url: Optional[str] = None
    resolved_at: float = 0.0

    @property
    def length(self):
        return format_time(self.duration)


@dataclass
class MusicQueue:
    tracks: list = field(default_factory=list)
    current: Optional[Track] = None
    loop: str = "off"
    history: list = field(default_factory=list)

    def add(self, track):
        if len(self.tracks) >= MAX_QUEUE:
            return False
        self.tracks.append(track)
        return True

    def next(self, skipped=False):
        """Advance the queue and return the track to play, honouring the loop mode."""
        finished = self.current
        if finished is not None:
            if self.loop == "track" and not skipped:
                return finished
            self.history.append(finished)
            self.history = self.history[-20:]
            if self.loop == "queue":
                self.tracks.append(finished)
        self.current = self.tracks.pop(0) if self.tracks else None
        return self.current

    def shuffle(self, rng=random):
        rng.shuffle(self.tracks)

    def remove(self, index):
        if 1 <= index <= len(self.tracks):
            return self.tracks.pop(index - 1)
        return None

    def move(self, src, dest):
        if not (1 <= src <= len(self.tracks) and 1 <= dest <= len(self.tracks)):
            return None
        track = self.tracks.pop(src - 1)
        self.tracks.insert(dest - 1, track)
        return track

    def clear(self):
        self.tracks.clear()

    @property
    def total_duration(self):
        return sum(t.duration or 0 for t in self.tracks)


YTDL_BASE = {
    "format": "bestaudio[acodec=opus]/bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
    "extract_flat": False,
    "skip_download": True,
}


def _ytdl_options(**extra):
    opts = dict(YTDL_BASE, **extra)
    cookies = cookie_file()
    if cookies:
        opts["cookiefile"] = cookies
    return opts


def _entry_to_track(entry, requester_id):
    url = entry.get("webpage_url") or entry.get("url") or ""
    if url and not URL_RE.match(url) and entry.get("id"):
        url = f"https://www.youtube.com/watch?v={entry['id']}"
    return Track(
        title=entry.get("title") or "Unknown title",
        url=url,
        duration=int(entry["duration"]) if entry.get("duration") else None,
        thumbnail=entry.get("thumbnail") or (entry.get("thumbnails") or [{}])[-1].get("url"),
        uploader=entry.get("uploader") or entry.get("channel"),
        requester_id=requester_id,
    )


def search_tracks(query, requester_id):
    """Blocking: resolve a URL, playlist or search into tracks. Falls back to SoundCloud for searches."""
    if yt_dlp is None:
        raise RuntimeError("yt-dlp is not installed.")
    is_url = bool(URL_RE.match(query))
    is_playlist = is_url and ("list=" in query or "/playlist" in query or "/sets/" in query)
    if is_playlist:
        with yt_dlp.YoutubeDL(_ytdl_options(noplaylist=False, extract_flat="in_playlist",
                                            playlistend=MAX_PLAYLIST)) as ydl:
            info = ydl.extract_info(query, download=False)
        entries = [e for e in (info.get("entries") or []) if e]
        return [_entry_to_track(e, requester_id) for e in entries], info.get("title")
    targets = [query] if is_url else [f"ytsearch1:{query}", f"scsearch1:{query}"]
    last_error = None
    for target in targets:
        try:
            with yt_dlp.YoutubeDL(_ytdl_options()) as ydl:
                info = ydl.extract_info(target, download=False)
        except Exception as exc:
            last_error = exc
            log.warning("yt-dlp failed for %s: %s", target, exc)
            continue
        if "entries" in info:
            entries = [e for e in info["entries"] if e]
            if not entries:
                continue
            info = entries[0]
        track = _entry_to_track(info, requester_id)
        track.stream_url = info.get("url")
        track.resolved_at = time.time()
        return [track], None
    if last_error:
        raise last_error
    return [], None


def resolve_stream(track):
    """Blocking: fetch a fresh stream URL (they expire after a few hours)."""
    with yt_dlp.YoutubeDL(_ytdl_options()) as ydl:
        info = ydl.extract_info(track.url, download=False)
    if "entries" in info:
        info = next(e for e in info["entries"] if e)
    track.stream_url = info.get("url")
    track.resolved_at = time.time()
    if not track.duration and info.get("duration"):
        track.duration = int(info["duration"])
    if not track.thumbnail:
        track.thumbnail = info.get("thumbnail")
    return track


class GuildPlayer:
    def __init__(self, cog, guild):
        self.cog = cog
        self.bot = cog.bot
        self.guild = guild
        self.queue = MusicQueue()
        self.volume = 0.5
        self.text_channel = None
        self.skip_requested = False
        self._idle_task = None
        self._lock = asyncio.Lock()

    @property
    def voice(self):
        return self.guild.voice_client

    def _cancel_idle(self):
        if self._idle_task and not self._idle_task.done():
            self._idle_task.cancel()
        self._idle_task = None

    def _start_idle(self):
        self._cancel_idle()
        self._idle_task = self.bot.loop.create_task(self._idle_disconnect())

    async def _idle_disconnect(self):
        try:
            await asyncio.sleep(IDLE_TIMEOUT)
        except asyncio.CancelledError:
            return
        if self.voice and not self.voice.is_playing() and not self.voice.is_paused():
            await self.announce("👋 Left the voice channel after being idle.")
            await self.cog.destroy(self.guild)

    async def announce(self, content=None, embed=None):
        if self.text_channel is None:
            return
        try:
            await self.text_channel.send(content=content, embed=embed)
        except discord.HTTPException:
            pass

    def now_playing_embed(self, title="🎶 Now playing"):
        track = self.queue.current
        embed = discord.Embed(title=title, description=f"[{truncate(track.title, 200)}]({track.url})",
                              color=discord.Color.blurple())
        embed.add_field(name="Length", value=track.length)
        embed.add_field(name="Requested by", value=f"<@{track.requester_id}>")
        embed.add_field(name="Volume", value=f"{int(self.volume * 100)}%")
        if self.queue.loop != "off":
            embed.add_field(name="Loop", value=self.queue.loop)
        if self.queue.tracks:
            embed.add_field(name="Up next", value=truncate(self.queue.tracks[0].title, 100), inline=False)
        if track.thumbnail:
            embed.set_thumbnail(url=track.thumbnail)
        return embed

    async def play_next(self, skipped=False):
        async with self._lock:
            track = self.queue.next(skipped=skipped)
            if track is None:
                self._start_idle()
                return
            self._cancel_idle()
            if self.voice is None:
                return
            ffmpeg = find_ffmpeg()
            if not ffmpeg:
                await self.announce("❌ FFmpeg isn't installed on the host, so I can't play audio.")
                return
            try:
                if not track.stream_url or time.time() - track.resolved_at > 300:
                    await asyncio.to_thread(resolve_stream, track)
                source = discord.FFmpegPCMAudio(track.stream_url, executable=ffmpeg,
                                                before_options=FFMPEG_BEFORE, options=FFMPEG_OPTIONS)
            except Exception as exc:
                log.warning("Could not play %s: %s", track.url, exc)
                await self.announce(f"⚠️ Couldn't play **{truncate(track.title, 100)}**, skipping.")
                self.queue.current = None
                self.bot.loop.create_task(self.play_next())
                return
            audio = discord.PCMVolumeTransformer(source, volume=self.volume)

            def after(error):
                if error:
                    log.warning("Player error: %s", error)
                skipped_now = self.skip_requested
                self.skip_requested = False
                asyncio.run_coroutine_threadsafe(self.play_next(skipped=skipped_now), self.bot.loop)

            self.voice.play(audio, after=after)
            await self.announce(embed=self.now_playing_embed())

    def set_volume(self, value):
        self.volume = value
        if self.voice and isinstance(self.voice.source, discord.PCMVolumeTransformer):
            self.voice.source.volume = value


class Music(commands.Cog):
    category = "Music"

    def __init__(self, bot):
        self.bot = bot
        self.players = {}

    def get_player(self, guild):
        player = self.players.get(guild.id)
        if player is None:
            player = self.players[guild.id] = GuildPlayer(self, guild)
        return player

    async def destroy(self, guild):
        player = self.players.pop(guild.id, None)
        if player:
            player._cancel_idle()
            player.queue.clear()
        if guild.voice_client:
            try:
                await guild.voice_client.disconnect(force=True)
            except Exception:
                pass

    async def cog_unload(self):
        for guild_id in list(self.players):
            guild = self.bot.get_guild(guild_id)
            if guild:
                await self.destroy(guild)

    async def cog_check(self, ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    def _in_same_channel(self, ctx):
        vc = ctx.guild.voice_client
        if not ctx.author.voice or not ctx.author.voice.channel:
            raise commands.CheckFailure("Join a voice channel first.")
        if vc and vc.channel != ctx.author.voice.channel:
            raise commands.CheckFailure(f"You need to be in {vc.channel.mention} to control the music.")

    def _need_playing(self, ctx):
        self._in_same_channel(ctx)
        vc = ctx.guild.voice_client
        if not vc or not (vc.is_playing() or vc.is_paused()):
            raise commands.CheckFailure("Nothing is playing right now.")
        return self.get_player(ctx.guild)

    async def _connect(self, ctx):
        self._in_same_channel(ctx)
        channel = ctx.author.voice.channel
        perms = channel.permissions_for(ctx.guild.me)
        if not perms.connect or not perms.speak:
            raise commands.CheckFailure(f"I need Connect and Speak permissions in {channel.mention}.")
        vc = ctx.guild.voice_client
        if vc is None:
            vc = await channel.connect(self_deaf=True, timeout=20)
        player = self.get_player(ctx.guild)
        player.text_channel = ctx.channel
        return player

    @commands.hybrid_command(aliases=["connect", "summon"])
    async def join(self, ctx):
        """Make the bot join your voice channel."""
        await self._connect(ctx)
        await ctx.send(f"✅ Joined {ctx.author.voice.channel.mention}.")

    @commands.hybrid_command(aliases=["p"])
    @app_commands.describe(query="A song name, YouTube/SoundCloud link or playlist link")
    async def play(self, ctx, *, query: str):
        """Play a song from a search or URL, or add it to the queue."""
        if yt_dlp is None:
            return await ctx.send("❌ Music needs the `yt-dlp` package installed on the host.")
        if not find_ffmpeg():
            return await ctx.send("❌ FFmpeg isn't installed on the host, so music is disabled. "
                                  "Install FFmpeg or set `FFMPEG_PATH`.")
        player = await self._connect(ctx)
        await ctx.defer()
        try:
            tracks, playlist = await asyncio.to_thread(search_tracks, query.strip("<>"), ctx.author.id)
        except Exception as exc:
            text = str(exc)
            if "confirm you" in text.lower() or "not a bot" in text.lower():
                return await ctx.send("❌ YouTube blocked this server's IP. Try a SoundCloud link, or set "
                                      "`YTDLP_COOKIES` on the host.")
            return await ctx.send(f"❌ Couldn't load that: {truncate(text.splitlines()[0] if text else 'unknown error', 300)}")
        if not tracks:
            return await ctx.send("❌ No results found.")
        added = [t for t in tracks if player.queue.add(t)]
        vc = ctx.guild.voice_client
        idle = vc and not vc.is_playing() and not vc.is_paused() and player.queue.current is None
        if playlist:
            await ctx.send(f"📃 Added **{len(added)}** tracks from **{truncate(playlist, 100)}**.")
        elif not idle:
            track = added[0] if added else tracks[0]
            embed = discord.Embed(title="➕ Added to queue", color=discord.Color.green(),
                                  description=f"[{truncate(track.title, 200)}]({track.url})")
            embed.add_field(name="Length", value=track.length)
            embed.add_field(name="Position", value=len(player.queue.tracks))
            if track.thumbnail:
                embed.set_thumbnail(url=track.thumbnail)
            await ctx.send(embed=embed)
        else:
            await ctx.send(f"🔎 Found **{truncate(tracks[0].title, 150)}**.")
        if idle:
            await player.play_next()

    @commands.hybrid_command(aliases=["q"])
    async def queue(self, ctx, page: int = 1):
        """Show the music queue."""
        player = self.players.get(ctx.guild.id)
        if not player or (not player.queue.current and not player.queue.tracks):
            return await ctx.send("The queue is empty.")
        q = player.queue
        per_page = 10
        pages = max(1, (len(q.tracks) + per_page - 1) // per_page)
        page = max(1, min(page, pages))
        start = (page - 1) * per_page
        lines = [f"`{i}.` [{truncate(t.title, 60)}]({t.url}) `{t.length}` • <@{t.requester_id}>"
                 for i, t in enumerate(q.tracks[start:start + per_page], start=start + 1)]
        embed = discord.Embed(title="🎵 Queue", color=discord.Color.blurple())
        if q.current:
            embed.add_field(name="Now playing", value=f"[{truncate(q.current.title, 100)}]({q.current.url}) "
                                                      f"`{q.current.length}`", inline=False)
        embed.add_field(name=f"Up next ({len(q.tracks)})", value="\n".join(lines) or "Nothing queued.", inline=False)
        embed.set_footer(text=f"Page {page}/{pages} • Total {format_time(q.total_duration)} • Loop: {q.loop}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(aliases=["np", "current"])
    async def nowplaying(self, ctx):
        """Show the song that's playing."""
        player = self.players.get(ctx.guild.id)
        if not player or not player.queue.current:
            return await ctx.send("Nothing is playing right now.")
        await ctx.send(embed=player.now_playing_embed())

    @commands.hybrid_command(aliases=["s", "next"])
    async def skip(self, ctx):
        """Skip the current song."""
        player = self._need_playing(ctx)
        player.skip_requested = True
        ctx.guild.voice_client.stop()
        await ctx.send("⏭️ Skipped.")

    @commands.hybrid_command()
    async def pause(self, ctx):
        """Pause the music."""
        self._need_playing(ctx)
        vc = ctx.guild.voice_client
        if vc.is_paused():
            return await ctx.send("Already paused.")
        vc.pause()
        await ctx.send("⏸️ Paused.")

    @commands.hybrid_command(aliases=["unpause"])
    async def resume(self, ctx):
        """Resume paused music."""
        self._need_playing(ctx)
        vc = ctx.guild.voice_client
        if not vc.is_paused():
            return await ctx.send("The music isn't paused.")
        vc.resume()
        await ctx.send("▶️ Resumed.")

    @commands.hybrid_command()
    async def stop(self, ctx):
        """Stop the music and clear the queue."""
        self._in_same_channel(ctx)
        player = self.players.get(ctx.guild.id)
        if player:
            player.queue.clear()
            player.queue.loop = "off"
            player.queue.current = None
            player.skip_requested = True
        if ctx.guild.voice_client:
            ctx.guild.voice_client.stop()
        await ctx.send("⏹️ Stopped and cleared the queue.")

    @commands.hybrid_command(aliases=["vol", "v"])
    @app_commands.describe(level="0 to 150")
    async def volume(self, ctx, level: Optional[int] = None):
        """Show or change the volume (0-150)."""
        player = self.get_player(ctx.guild)
        if level is None:
            return await ctx.send(f"🔊 Volume is **{int(player.volume * 100)}%**.")
        self._in_same_channel(ctx)
        if not 0 <= level <= 150:
            return await ctx.send("❌ Volume must be between 0 and 150.")
        player.set_volume(level / 100)
        await ctx.send(f"🔊 Volume set to **{level}%**.")

    @commands.hybrid_command(aliases=["repeat"])
    @app_commands.choices(mode=[app_commands.Choice(name=m, value=m) for m in ("off", "track", "queue")])
    async def loop(self, ctx, mode: Optional[str] = None):
        """Loop the current track, the whole queue, or turn looping off."""
        self._in_same_channel(ctx)
        player = self.get_player(ctx.guild)
        order = ["off", "track", "queue"]
        if mode is None:
            mode = order[(order.index(player.queue.loop) + 1) % 3]
        mode = {"song": "track", "single": "track", "all": "queue", "none": "off"}.get(mode.lower(), mode.lower())
        if mode not in order:
            return await ctx.send("❌ Choose `off`, `track` or `queue`.")
        player.queue.loop = mode
        await ctx.send({"off": "➡️ Looping off.", "track": "🔂 Looping this track.", "queue": "🔁 Looping the queue."}[mode])

    @commands.hybrid_command()
    async def shuffle(self, ctx):
        """Shuffle the upcoming songs."""
        self._in_same_channel(ctx)
        player = self.players.get(ctx.guild.id)
        if not player or len(player.queue.tracks) < 2:
            return await ctx.send("Need at least two songs in the queue to shuffle.")
        player.queue.shuffle()
        await ctx.send(f"🔀 Shuffled {len(player.queue.tracks)} songs.")

    @commands.hybrid_command(aliases=["rm"])
    async def remove(self, ctx, position: int):
        """Remove a song from the queue by its position."""
        self._in_same_channel(ctx)
        player = self.players.get(ctx.guild.id)
        track = player.queue.remove(position) if player else None
        if not track:
            return await ctx.send("❌ No song at that position.")
        await ctx.send(f"🗑️ Removed **{truncate(track.title, 100)}**.")

    @commands.hybrid_command(aliases=["mv"])
    async def move(self, ctx, position: int, new_position: int):
        """Move a queued song to a new position."""
        self._in_same_channel(ctx)
        player = self.players.get(ctx.guild.id)
        track = player.queue.move(position, new_position) if player else None
        if not track:
            return await ctx.send("❌ Invalid positions.")
        await ctx.send(f"↕️ Moved **{truncate(track.title, 100)}** to position {new_position}.")

    @commands.hybrid_command(name="clearqueue", aliases=["cq"])
    async def clear_queue(self, ctx):
        """Remove every upcoming song but keep the current one playing."""
        self._in_same_channel(ctx)
        player = self.players.get(ctx.guild.id)
        if player:
            player.queue.clear()
        await ctx.send("🧹 Cleared the queue.")

    @commands.hybrid_command(aliases=["disconnect", "dc", "bye"])
    async def leave(self, ctx):
        """Disconnect from voice and clear the queue."""
        if not ctx.guild.voice_client:
            return await ctx.send("I'm not in a voice channel.")
        self._in_same_channel(ctx)
        await self.destroy(ctx.guild)
        await ctx.send("👋 Disconnected.")

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        guild = member.guild
        vc = guild.voice_client
        if member.id == self.bot.user.id:
            if before.channel and after.channel is None:
                player = self.players.pop(guild.id, None)
                if player:
                    player._cancel_idle()
            return
        if vc is None or before.channel != vc.channel:
            return
        humans = [m for m in vc.channel.members if not m.bot]
        if not humans:
            await asyncio.sleep(30)
            vc = guild.voice_client
            if vc and not [m for m in vc.channel.members if not m.bot]:
                player = self.players.get(guild.id)
                if player:
                    await player.announce("👋 Everyone left, so I left too.")
                await self.destroy(guild)


async def setup(bot):
    await bot.add_cog(Music(bot))
