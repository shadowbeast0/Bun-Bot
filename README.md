# 🍞 Bun Bot — The All in One Discord Bot

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![discord.py](https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white)
![Status](https://img.shields.io/badge/Bun%20Bot-Ready-success)

**Bun Bot** is a modular **moderation + community + music + minigames** bot for Discord, built on discord.py 2.7.
Most everyday commands work both as `!prefix` commands and as `/slash` commands.

**[Add Bun to your server](https://discord.com/oauth2/authorize?client_id=1371457587882491994&scope=bot+applications.commands&permissions=1374829276406)**

> **Tip:** type `!help` (or `/help`) in Discord for an interactive command browser, or `!help <command>` for details.

---

## ✨ Features

- **Moderation** — warn / warnings, timeout, mute with role restore, kick, ban (by ID too), unban, purge, slowmode, lock/hide, mod log, role hierarchy checks
- **Server setup** — welcome & goodbye messages, auto roles, reaction roles, temp roles, logging channel, command channel filter, custom triggers, stat channels
- **Community** — button giveaways with bonus entries and rerolls (survive restarts), polls, suggestions with voting & approve/deny, reminders, AFK
- **Leveling** — XP with level-up rewards, plus the message-count level roles
- **Music** — YouTube/SoundCloud search, links and playlists via yt-dlp + FFmpeg, queue, loop, shuffle, volume, auto-leave when idle
- **Games** — BunWars lootboxes, decks, duels and shop, plus fun commands, tic-tac-toe, typing races and a points shop
- **Info** — help, ping, server/user/role info, avatar, bot info and an invite link generator

---

## ⚡ Quick Start

```bash
python -m pip install -r requirements.txt
cp .env.example .env      # then put your bot token in .env
python main.py
```

Music also needs **FFmpeg** on your PATH (or set `FFMPEG_PATH`). Without it the bot still runs and music commands explain what's missing.

### Discord developer portal

1. Create an application at <https://discord.com/developers/applications> and add a bot.
2. Under **Bot → Privileged Gateway Intents**, enable **Server Members Intent** and **Message Content Intent**.
3. Start the bot and run `!invite` to get an invite link with the right scopes (`bot`, `applications.commands`) and permissions.

### Configuration (`.env` or your host's secret settings)

| Variable | Required | What it does |
|---|:---:|---|
| `DISCORD_TOKEN` | ✅ | Bot token. Never commit it. |
| `GUILD_ID` | | Test server ID, makes slash commands appear instantly there |
| `PREFIX` | | Text command prefix (default `!`) |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB` | | Use MySQL. Leave `MYSQL_HOST` empty to use SQLite |
| `DATABASE_PATH` | | SQLite file path (default `data/bunbot.db`) |
| `FFMPEG_PATH` | | Path to FFmpeg if it isn't on PATH |
| `YTDLP_COOKIES` / `YTDLP_COOKIES_B64` | | cookies.txt path (or base64 content) if YouTube blocks your host's IP |
| `PORT` | | If set, serves a tiny `/` health check for hosts that expect a web port |
| `SYNC_COMMANDS` | | Set to `0` to skip slash command sync on startup |

### Docker

```bash
docker build -t bun-bot .
docker run -d --env-file .env -v bunbot-data:/app/data --name bun-bot bun-bot
```

The image includes FFmpeg and Opus, so music works out of the box.

### Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

The tests load every cog, check that every slash command is valid, unit-test the logic (durations, giveaways, XP curve, music queue, database layer) and run real commands against a simulated Discord server.

---

## 🧭 Legend

- **Prefix:** `!` (text commands) • `/` (slash commands, ✅ in the Slash column)
- **Args:** `<required>` • `[optional]`
- **Durations:** `10s`, `5m`, `2h`, `1d`, `1w`, or combined like `1h30m`
- The bot's highest role must be **above** any role it gives, removes or moderates.

---

## 📜 Commands

### ℹ️ Info

| Command | Slash | Description |
|---|:---:|---|
| `!avatar [user]` | ✅ | Show someone's avatar in full size. (aliases: pfp, av) |
| `!botinfo` | ✅ | Show bot stats: servers, users, uptime and versions. (aliases: about, info) |
| `!help [query]` | ✅ | Show every command, or details for one command or category. (aliases: cmds, commands) |
| `!id [target]` |  | Get the ID of a mentioned user, channel or a role by name. |
| `!invite` | ✅ | Get a link to add the bot to another server. (aliases: invitebot, inv) |
| `!ping` | ✅ | Check the bot's latency. |
| `!roleinfo <role>` | ✅ | Show information about a role. (aliases: ri) |
| `!serverinfo` | ✅ | Show information about this server. (aliases: si, guildinfo) |
| `!snowflake <id1> <id2>` |  | Show the time between two Discord IDs (messages, users, etc.). |
| `!uptime` | ✅ | Show how long the bot has been online. |
| `!userinfo [member]` | ✅ | Show information about a member. (aliases: ui, whois, memberinfo) |

### 🛡️ Moderation

| Command | Slash | Description |
|---|:---:|---|
| `!ban <user> [delete_days] [reason]` | ✅ | Ban a member (or a user ID who isn't in the server). |
| `!clearwarning <member> <index>` | ✅ | Remove one entry from a member's history by its number. (aliases: delwarn, unwarn) |
| `!clearwarnings <member>` | ✅ | Wipe a member's entire punishment history. |
| `!kick <member> [reason]` | ✅ | Kick a member from the server. |
| `!listtrustedkb` |  | List roles trusted with kick and ban. |
| `!listwhitelistmodroles` |  | List roles allowed to use moderator commands. |
| `!modlog <channel>` | ✅ | Set the channel where moderation actions are logged. |
| `!mute <member> <duration> [reason]` |  | Mute a member with the Muted role, storing their roles until it ends. |
| `!nick <member> [new_nick]` |  | Change or reset a member's nickname. |
| `!purge <amount> [member]` | ✅ | Bulk delete recent messages, optionally only from one member. (aliases: clear, prune) |
| `!removewhitelistmodrole <role>` |  | Remove a role from the moderator whitelist. |
| `!timeout <member> <duration> [reason]` | ✅ | Time out a member using Discord's built-in timeout. (aliases: mutefor, to) |
| `!trustkb <role>` |  | Let a role use kick and ban without the Discord permission. |
| `!unban <user> [reason]` | ✅ | Unban a user by ID or username. |
| `!unmute <member>` |  | Unmute a member and give back their roles. |
| `!untimeout <member> [reason]` | ✅ | Remove a member's timeout. |
| `!untrustkb <role>` |  | Remove a role from the trusted kick/ban list. |
| `!warn <member> [reason]` | ✅ | Warn a member and log it. |
| `!warnings <member>` | ✅ | Show a member's punishment history. (aliases: warns, infractions) |
| `!whitelistmodrole <role>` |  | Let a role use moderator commands. |

### 🛠️ Channels

| Command | Slash | Description |
|---|:---:|---|
| `!defaultrole [roles...]` |  | Choose which roles lock/hide affect (defaults to @everyone). |
| `!hide [channel]` |  | Hide a channel from the default roles. |
| `!lock [channel]` | ✅ | Stop the default roles from sending messages in a channel. |
| `!rename <new_name>` |  | Rename the current channel. |
| `!slowmode [delay] [channel]` | ✅ | Set the slowmode delay for a channel (0 or off disables it). |
| `!unhide [channel]` |  | Make a hidden channel visible to the default roles again. |
| `!unlock [channel]` | ✅ | Let the default roles send messages again. |

### 🎭 Roles

| Command | Slash | Description |
|---|:---:|---|
| `!addreactionrole <message_id> <emoji> <role>` |  | Link an emoji on a panel to a role. |
| `!autorole` | ✅ | Show the roles given automatically to new members. |
| `!autorole add <role> [bots]` | ✅ | Give a role to every new member (set bots to true for bot accounts). |
| `!autorole remove <role>` | ✅ | Stop giving a role to new members. |
| `!createembed <hexcolor> <content>` |  | Post a simple colored embed, e.g. createembed #ffcc00 Hello. |
| `!createrole <name> [color]` |  | Create a cosmetic role with no permissions. |
| `!editreactionembed <message_id> <new_desc>` |  | Change the description of a panel embed. |
| `!reactionpanel <channel> <title>` |  | Create a reaction-role panel in a channel. |
| `!removereactionrole <message_id> <emoji>` |  | Unlink an emoji from a panel. |
| `!role <member> <role>` |  | Add a role to a member, or remove it if they already have it. |
| `!temprole <member> <role> <duration>` |  | Give a role for a limited time, e.g. temprole @user VIP 7d. |

### 👋 Welcome & Logs

| Command | Slash | Description |
|---|:---:|---|
| `!logs [channel]` | ✅ | Set the server event log channel (no channel turns logging off). (aliases: logchannel, setlogs) |
| `!setjoinchannel [channel]` |  | Set the welcome channel (no channel turns welcomes off). |
| `!setjoinmsg <message>` |  | Set the welcome text. Placeholders: {user} {name} {server} {count}. (aliases: setwelcomemsg) |
| `!setleavechannel [channel]` |  | Set the goodbye channel (no channel turns goodbyes off). (aliases: setgoodbyechannel) |
| `!setleavemsg <message>` |  | Set the goodbye text. Placeholders: {name} {username} {server} {count}. (aliases: setgoodbyemsg) |
| `!testwelcome` |  | Preview the welcome and goodbye messages using yourself. |
| `!verifyping [channels...]` |  | Ghost-ping members in these channels when they get the verify role. |
| `!verifyrole <role>` |  | Set the role that triggers verification pings. |
| `!welcomeping [channels...]` |  | Ghost-ping new members in these channels (no channels clears the list). |

### 🎉 Community

| Command | Slash | Description |
|---|:---:|---|
| `!afk [reason]` | ✅ | Set yourself as AFK. I'll tell people who mention you. |
| `!approve <message_id> [reason]` |  | Mark a suggestion as approved. |
| `!consider <message_id> [reason]` |  | Mark a suggestion as under consideration. |
| `!deny <message_id> [reason]` |  | Mark a suggestion as denied. |
| `!forget <reminder_id>` | ✅ | Delete one of your reminders by its number. (aliases: delreminder, cancelreminder) |
| `!giveaway` | ✅ | Run giveaways with buttons, bonus entries and rerolls. (aliases: g, gw) |
| `!giveaway cancel <message_id>` | ✅ | Cancel a giveaway without picking winners. |
| `!giveaway end <message_id>` | ✅ | End a giveaway now and pick winners. |
| `!giveaway list` | ✅ | List running giveaways in this server. |
| `!giveaway reroll <message_id> [winners]` | ✅ | Pick new winners for a finished giveaway. |
| `!giveaway start <duration> <winners> <prize> [blacklist_role] [extra_entries]` | ✅ | Start a giveaway in this channel. |
| `!poll <question> [options...]` |  | Button poll: poll "Question?" opt1 opt2 ... [--duration 2h]. |
| `!quickpoll <question>` | ✅ | Yes/no poll using reactions. (aliases: yesno, qpoll) |
| `!remind <when> [text]` | ✅ | Set a reminder, e.g. remind 2h take a break. (aliases: remindme, reminder) |
| `!reminders` | ✅ | List your upcoming reminders. (aliases: myreminders) |
| `!setsuggestchannel <channel>` |  | Set the channel where suggestions are posted. |
| `!suggest <suggestion>` |  | Send a suggestion to the suggestions channel (or use /suggest for a form). |
| `/suggest` | slash only | Submit a suggestion |

### 📈 Leveling

| Command | Slash | Description |
|---|:---:|---|
| `!leaderboard [page]` |  | Top members by tracked message count. |
| `!levelboard [page]` | ✅ | Top members by XP. (aliases: xplb, levels, toplevels) |
| `!messages [member]` |  | Show daily, weekly, monthly and all-time message counts. |
| `!rank [member]` | ✅ | Show a member's level, XP and server rank. (aliases: level, xp, lvl) |
| `!removemessages <member> <amount>` |  | Lower a member's message count and remove roles they no longer qualify for. |
| `!resetallmessages` |  | Reset all tracked message counts in this server. |
| `!setlevel <level> <messages> <role>` |  | Award a role when a member reaches a message count. |
| `!trackchannel <channel>` |  | Start counting messages in a channel for message-level roles. |
| `!untrackchannel <channel>` |  | Stop counting messages in a channel. |
| `!xpconfig` |  | Show XP settings and level rewards. |
| `!xpconfig channel [channel]` |  | Send level-up messages to one channel (no channel = where they chatted). |
| `!xpconfig reset <member>` |  | Reset a member's XP to zero. |
| `!xpconfig reward <level> <role>` |  | Give a role when members reach a level. |
| `!xpconfig toggle` |  | Turn XP gain on or off. |
| `!xpconfig unreward <level>` |  | Remove the role reward for a level. |

### 🎵 Music

| Command | Slash | Description |
|---|:---:|---|
| `!clearqueue` | ✅ | Remove every upcoming song but keep the current one playing. (aliases: cq) |
| `!join` | ✅ | Make the bot join your voice channel. (aliases: connect, summon) |
| `!leave` | ✅ | Disconnect from voice and clear the queue. (aliases: disconnect, dc, bye) |
| `!loop [mode]` | ✅ | Loop the current track, the whole queue, or turn looping off. (aliases: repeat) |
| `!move <position> <new_position>` | ✅ | Move a queued song to a new position. (aliases: mv) |
| `!nowplaying` | ✅ | Show the song that's playing. (aliases: np, current) |
| `!pause` | ✅ | Pause the music. |
| `!play <query>` | ✅ | Play a song from a search or URL, or add it to the queue. (aliases: p) |
| `!queue [page]` | ✅ | Show the music queue. (aliases: q) |
| `!remove <position>` | ✅ | Remove a song from the queue by its position. (aliases: rm) |
| `!resume` | ✅ | Resume paused music. (aliases: unpause) |
| `!shuffle` | ✅ | Shuffle the upcoming songs. |
| `!skip` | ✅ | Skip the current song. (aliases: s, next) |
| `!stop` | ✅ | Stop the music and clear the queue. |
| `!volume [level]` | ✅ | Show or change the volume (0-150). (aliases: vol, v) |

### 🎮 Fun

| Command | Slash | Description |
|---|:---:|---|
| `!8ball <question>` |  | Ask the magic 8-ball a question. |
| `!bun <user>` |  | Bun another user. They have 5 seconds to bun someone else! |
| `!flip` |  | Flip a coin. |
| `!mock <text>` |  | Turn text into sPoNgE tExT. |
| `!rate <thing>` |  | Get the bot's rating of anything out of 10. |
| `!roll <max_number>` |  | Roll a number from 1 to max. |
| `!rollmatch <max_number>` |  | Start a game where the first to roll a secret number wins. |
| `!rps <choice>` |  | Play rock-paper-scissors against the bot. |
| `!slots` |  | Spin the slot machine. |
| `!tictactoe <opponent>` |  | Play Tic-Tac-Toe against someone by typing 1-9. (aliases: ttt) |
| `!triviaship <user1> <user2>` |  | See how compatible two users are. |
| `!typingrace <sentence>` |  | Start a typing race with a sentence. |

### 💰 Economy

| Command | Slash | Description |
|---|:---:|---|
| `!addpoints <member> <amount>` |  | Give points to a member. |
| `!bal [member]` |  | Check your or someone else's points. (aliases: balance, points) |
| `!buy <item_id>` |  | Buy a shop item by its number or name. |
| `!clearhistory <member> <index>` |  | Delete one entry from a member's purchase history. |
| `!removepoints <member> <amount>` |  | Take points from a member. |
| `!removeshopitem <item>` |  | Remove an item from the shop. |
| `!resetallpoints` |  | Set everyone's points in this server to 0. |
| `!resetpoints <member>` |  | Set a member's points to 0. |
| `!setshopitem <item> <cost>` |  | Add or update a shop item: setshopitem "Item name" 100. |
| `!shop` |  | Show the server shop and your balance. |
| `!shophistory [member]` |  | Show recent purchases. (aliases: history, purchasehistory) |
| `!top [page]` |  | Top members by points. |

### ⚔️ BunWars

| Command | Slash | Description |
|---|:---:|---|
| `!accept` |  | Accept a pending duel challenge. |
| `!bunbuy <item_name>` |  | Buy an item from today's shop with gems. |
| `!bunsell <item_name>` |  | Sell an item for half its price in gems. |
| `!bunshop` |  | Show today's BunWars item shop. |
| `!bunwars [page]` |  | Guide to the BunWars lootbox and duel game. |
| `!duel <opponent>` |  | Challenge someone to a duel with your deck. |
| `!forcedrop` |  | Drop a lootbox right now. |
| `!inventory [page] [member]` |  | Show your (or someone's) BunWars inventory, 5 items per page. |
| `!lbdeaths` |  | Top 10 duelists by deaths. |
| `!lbkills` |  | Top 10 duelists by kills. |
| `!nextdrop` |  | Show the time until the next lootbox drop. |
| `!pickup` |  | Claim the current lootbox drop. |
| `!profile [member]` |  | Show gems, kills, deaths and duel deck. |
| `!setdeck <idx1> <idx2> <idx3>` |  | Pick 3 items from your inventory by number for duels, e.g. setdeck 1 2 3. |
| `!setlootchannel <channel>` |  | Set the channel where lootboxes drop. |

### 🎟️ Tickets

| Command | Slash | Description |
|---|:---:|---|
| `!adduser <member>` |  | Add a member to the current ticket. |
| `!createticketpanels` |  | Post the buttons members click to open tickets. |
| `!removeticketpanel <panel_id>` |  | Delete a ticket panel's configuration. |
| `!removeuser <member>` |  | Remove a member from the current ticket. |
| `!resetwhitelist <panel_id>` |  | Clear the staff roles for a panel. |
| `!setticketpanel <panel_id> <category>` |  | Create or update a ticket panel that opens tickets in a category. |
| `!whitelistpanelrole <panel_id> <role>` |  | Let a role see and manage tickets from a panel. |

### ⚙️ Server Setup

| Command | Slash | Description |
|---|:---:|---|
| `!allowcmds [channels...]` |  | Only allow commands in these channels (no channels = allow everywhere). |
| `!announce <channel> <content>` |  | Post an embed announcement in a channel. Add `ping: @user` at the end to ping someone. |
| `!bypasscmds [roles...]` |  | Let these roles use commands anywhere. |
| `!get_usernames` |  | Download a text file with every member's username. (aliases: usernames) |
| `!stats` |  | Create locked voice channels that show member and booster counts. |
| `!statsip <text>` |  | Create a locked voice channel showing custom text, like a server IP. |
| `!triggercreate <trigger> <hex_color> <content>` |  | Create a custom !command that replies with an embed. (aliases: triggcreate, addtrigger) |
| `!triggerdelete <trigger>` |  | Delete a custom trigger. (aliases: deltrigger) |
| `!triggers` |  | List this server's custom triggers. (aliases: triggerlist) |

---

## ☁️ Hosting (free options)

The bot needs a process that stays online all the time, plus FFmpeg for music. Never put the token in the repo: set `DISCORD_TOKEN` in the host's environment variables / secrets panel.

| Host | Card needed | Stays online | Music | Notes |
|------|-------------|--------------|-------|-------|
| **Oracle Cloud Always Free** (VM) | Yes (verification only) | ✅ 24/7 | ✅ | Best option. Full Linux VM; run with Docker. Arm capacity is sometimes "out of capacity" in busy regions, and free limits were reduced in 2026, but a small VM is plenty. Idle free VMs can be reclaimed, so keep the bot running. |
| **Google Cloud e2-micro** (VM) | Yes | ✅ 24/7 | ✅ | Always-free in some US regions only. 1 GB RAM is enough. Watch for egress charges. |
| **Panel hosts** (bot-hosting.net, Quaxly, FadeHost and similar) | No | ✅ but most need a manual renew every few days | ⚠️ | 256–512 MB RAM. Upload the repo, start `main.py`. No system FFmpeg, so the bundled `imageio-ffmpeg` package is used automatically. Music on 256 MB is tight. |
| **Render / Koyeb / Hugging Face** (web services) | Varies | ❌ free web services sleep when no HTTP traffic | ⚠️ | Not recommended: a sleeping bot goes offline. If used, set `PORT` and ping the health URL. |
| **Railway** | No | Trial credit only | ✅ | Runs fine until the free credit runs out. |

### Running on a VM (Oracle / Google Cloud)

```bash
sudo apt update && sudo apt install -y docker.io git
git clone https://github.com/shadowbeast0/Bun-Bot.git && cd Bun-Bot
cp .env.example .env && nano .env   # paste DISCORD_TOKEN here, on the server only
sudo docker build -t bun-bot .
sudo docker run -d --restart unless-stopped --env-file .env -v bunbot-data:/app/data --name bun-bot bun-bot
sudo docker logs -f bun-bot
```

Update later with `git pull`, then rebuild and re-run the container.

### Running on a panel host

1. Create a Python server (3.11+), upload the repo (or connect the Git repo).
2. Set the startup file to `main.py` and add `DISCORD_TOKEN` in the panel's variables (or a `.env` file on the server, never in Git).
3. Start it. Dependencies install from `requirements.txt`.

---

## ✅ Good to Know

- Admins and members with **Manage Server** always count as moderators. Add more with `!whitelistmodrole`.
- Kick/ban work for members with the matching Discord permission, or any role added with `!trustkb`.
- `!modlog` records moderation actions; `!logs` records joins, leaves, edits, deletes, nickname and role changes.
- If a command doesn't run, check the bot's permissions and `!allowcmds` restrictions.
- YouTube sometimes blocks cloud server IPs. If `!play` says so, use SoundCloud links or provide a cookies file.

---

## 🔒 License

![License](https://img.shields.io/badge/License-Proprietary-red)

Copyright (c) 2025 Arjeesh Palai. **All rights reserved.**

This project is released under a **Proprietary “No Use, No Distribution” License**.  
You may **not** use, copy, modify, publish, distribute, host, sublicense, or sell any part of the Software without prior written permission from the copyright holder.  
See [`LICENSE`](./LICENSE) for the full text.

### Quick policy
- ✅ Viewing this repo to evaluate the project
- ❌ Downloading, forking, re-uploading, redistributing, or creating derivatives
- ❌ Commercial or non-commercial use without written permission

## 📦 Third-Party Licenses

This project depends on third-party libraries (e.g., `discord.py`) covered by their own licenses.  
Your rights to those libraries come from their respective licenses; this README and our license only cover **our code**.

## 📫 Permissions / Contact

For licensing inquiries or permission requests please send an email.

