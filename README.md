# 🍞 Bun Bot — The All in One Discord Bot

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![discord.py](https://img.shields.io/badge/discord.py-2.x-5865F2?logo=discord&logoColor=white)
![Style](https://img.shields.io/badge/Style-✨%20Flashy%20&%20Clean-ff69b4)
![Status](https://img.shields.io/badge/Bun%20Bot-Ready-success)

**Bun Bot** is a modular **moderation + community + utility** bot for Discord.  
This README is a short, punchy user manual for everything exposed in `cmds.py`: grouped by category, with quick descriptions, examples, and tiny permission hints.

> **Tip:** In Discord, use `!cmds <page>` to open the built-in paginated help.

---

## ⚡ Quick Start

```bash
# 1) Install dependencies
python -m pip install -r requirements.txt

# 2) Configure environment (.env)
# DISCORD_TOKEN=your_token
# (optional DB creds if you use DB features)

# 3) Run
python main.py
```

---

## 🧭 Legend

- **Prefix:** `!` (text commands) • `/` (slash commands)  
- **Args:** `<required>` • `[optional]`  
- **Roles:** 🛡️ Admin • 🧰 Mod • 👥 Everyone

---

## 🔧 Staff Moderation (🧰/🛡️)

- `!whitelistmodrole @Role` — Add a role that can use moderator commands. 🛡️  
- `!removewhitelistmodrole @Role` — Remove a whitelisted mod role. 🛡️  
- `!listwhitelistmodroles` — List all roles allowed to use mod commands. 🛡️  
- `!trustkb @Role` — Allow this role to kick/ban. 🛡️  
- `!untrustkb @Role` — Revoke kick/ban trust from a role. 🛡️  
- `!listtrustedkb` — List all kick/ban-trusted roles. 🛡️  
- `!modlog #channel` — Set the moderation log channel. 🛡️  
- `!nick @User|UserID <new-nick>` — Change a member’s nickname. 🧰

### Punishments

- `!warn @User [reason]` — Add a warning (logged). 🧰  
- `!warns @User` — View a user’s warning history. 🧰  
- `!clearwarning @User <index>` — Delete a specific warning. 🧰  
- `!mute @User <duration> [reason]` — Timed mute; auto-restore roles. 🧰  
- `!unmute @User` — Remove mute & restore roles. 🧰  
- `!timeout @User <duration> [reason]` — Native Discord timeout. 🧰  
- `!untimeout @User [reason]` — Remove timeout early. 🧰  
- `!kick @User [reason]` — Kick with DM/logs. 🧰  
- `!ban @User [reason]` — Ban with DM/logs. 🧰  
- `!unban <UserID> [reason]` — Unban by ID. 🧰

**Examples**
```text
!mute @User 2h spamming links
!warn @User Off-topic in support
```

---

## 🛠 Channel Control (🧰)

- `!slowmode <seconds>` — Set slowmode for the current channel.  
- `!lock` / `!unlock` — Lock/unlock channel for `@everyone`.  
- `!hide` / `!unhide` — Hide/unhide channel from `@everyone`.  
- `!rename <new-name>` — Rename the current channel.  
- `!purge <number>` — Bulk-delete the last N messages.  
- `!snowflake <id1> <id2>` — Show timestamp difference for two IDs.  
- `!defaultrole @Role` — Default target role for lock/hide actions.

---

## 🔍 Logging (🛠 set by 🛡️)

- `!logs #channel` — Where system & mod logs are posted (joins, leaves, deletions, edits, pfp/name changes, role changes, …).

---

## 🎯 Points & Shop

### Admin ops (🛡️)
- `!addpoints @User <amount>` — Grant points.  
- `!removepoints @User <amount>` — Deduct points.  
- `!resetpoints @User` — Reset a user’s points.  
- `!resetallpoints` — Reset everyone’s points.  
- `!setshopitem "<item>" <cost>` — Create/price a shop item.  
- `!removeshopitem "<item>"` — Remove a shop item.  
- `!clearhistory @User <index>` — Remove a purchase-history entry.

### Public (👥)
- `!shop` — List buyable items.  
- `!buy <item #|name>` — Purchase an item.  
- `!bal [@User]` — Wallet balance (yours or theirs).  
- `!top` — Richest leaderboard.  
- `!shophistory [@User]` — Purchase history.

**Examples**
```text
!setshopitem "VIP Badge" 2500
!buy 2
```

---

## 📊 Polls (👥)

- `!poll "<question>" <opt1> <opt2> ... [--duration 30m]` — Create a timed poll. Users can change votes while open; poll auto-closes.

**Example**
```text
!poll "Pick tonight's map" Desert Forest City --duration 10m
```

---

## 🎭 Reaction Roles & Embeds (🧰)

- `!createembed #hex <text>` — Post a clean embed with color.  
- `!reactionpanel #channel <title>` — Create a role panel in a channel.  
- `!addreactionrole <msg_id> <emoji> <role>` — Toggle role via reaction.  
- `!editreactionembed <msg_id> <desc>` — Update panel description.

---

## 🧩 Role Assign & Create (🧰)

- `!role @User <role>` — Toggle a role for the user.  
- `!temprole @User <role> <duration>` — Time-limited role (e.g. `7d8h5m`).  
- `!createrole <name> [#hex]` — Create a cosmetic role with color.

---

## 🎲 Roll Game & Match (👥)

- `!roll <max>` — Random in `[1..max]`.  
- `!rollmatch <max>` — First to hit the secret number wins.

---

## 🎟️ Support Tickets (🧰)

- `!setticketpanel <id> <category>` — Link a panel to a category.  
- `!whitelistpanelrole <id> @Role` — Allow role to manage tickets.  
- `!resetwhitelist <id>` — Clear the panel’s whitelist.  
- `!createticketpanels` — Post the ticket open/close buttons.  
- `!adduser @User` / `!removeuser @User` — Manage who can see a ticket.

---

## 📬 Suggestions

- `/suggest` — Open a suggestion form (slash, 👥).  
- `!setsuggestchannel #channel` — Where suggestions are posted (🧰).

---

## 📊 Message Tracker & Levels

- `!trackchannel #channel` — Start tracking message counts in a channel. 🧰  
- `!setlevel <level> <messages> @Role` — Award a role at a message threshold. 🧰  
- `!leaderboard` — Top 10 by messages sent. 👥  
- `!resetallmessages` — Reset counters for all members. 🛡️  
- `!messages [@User]` — Show stats & current level. 👥  
- `!removemessages @User <amount>` — Decrease count & drop threshold roles if needed. 🧰

---

## 🎁 Giveaways (Slash)

- `/giveaway start <item> <winners> <duration> [extra_entries] [blacklist_role]` — Start a giveaway.  
- `/giveaway cancel <message_id>` — Cancel an active giveaway.  
- `/giveaway end <message_id>` — Force-end and pick winners.  
- `/giveaway reroll <message_id>` — Reroll new winners.

Join via the 🎉 **Enter Giveaway** button; view participants with the button.

---

## 🎮 Fun Pack (👥)

- `!rps <rock|paper|scissors>` — RPS vs bot.  
- `!flip` — Coin toss.  
- `!8ball <question>` — Magic 8-Ball.  
- `!triviaship @User1 @User2` — Compatibility “ship”.  
- `!mock <text>` — sPoNgEbOb mOcKiNg.  
- `!rate <thing>` — Rate from 0–10.  
- `!bun @User` — Bun-themed interaction.  
- `!tictactoe @User` — 1v1 grid game.  
- `!typingrace <sentence>` — Type race.  
- `!slots` — Slot machine mini-game.

---

## 🛠 Utilities (👥 unless noted)

- `!pfp [@User]` — Get avatar (yours or someone else’s).  
- `!id <@User | role name>` — Resolve user/role IDs quickly.  
- `!triggcreate !<trigger> #<hex> <content>` — Create a colored trigger embed.  
- `!get_usernames` — Export all usernames as `.txt` (🧰).

---

## 👋 Welcome System (🧰)

- `!setjoinchannel #channel` — Where welcome messages go.  
- `!setjoinmsg <message>` — Supports `{user}` placeholder.  
- `!welcomeping #ch1 #ch2 ...` — Ping new users in multiple channels (auto-delete).  
- `!verifyrole <role name>` — Role that marks verification.  
- `!verifyping #ch1 #ch2 ...` — Channels to ping once user gets verify role.

**Example**
```text
!setjoinmsg Welcome to the server, {user}! 🎉
```

---

## 📈 Server Stats (🧰)

- `!stats` — Create locked voice counters for **Total Members** and **Server Boosters**.  
- `!statsip <text>` — Create a locked voice counter with custom label (e.g., server IP).

---

## 🔒 Command Filtering (🛡️)

- `!allowcmds <#channel> [#channel2 ...]` — Only allow commands in listed channels.  
- `!bypasscmds <@Role> [@Role2 ...]` — Roles that can run commands anywhere.  
  - *(Admins always bypass; DMs are allowed.)*

---

## ✅ Good to Know

- Use durations like `10s`, `5m`, `2h`, `7d8h5m`.  
- The bot’s top role must be **above** roles it manages (nicknames, reaction roles, etc.).  
- If a command doesn’t run, check **permissions** and **allowed command channels**.  
- Keep `!modlog` and `!logs` configured to audit actions.

---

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

