import discord
from discord.ext import commands

class Cmds(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.pages = self.create_pages()

    def create_pages(self):
        return [
            {
    "title": "🔧 Staff Moderation Commands",
    "color": 0x7289da,
    "content": """
🟢 `!whitelistmodrole @Role`  
Add a role to use mod commands.

🔴 `!removewhitelistmodrole @Role`  
Remove a role from the mod whitelist.

📜 `!listwhitelistmodroles`  
List all roles whitelisted for mod commands.

🔐 `!trustkb @Role`  
Allow a role to use kick/ban commands.

🔓 `!untrustkb @Role`  
Remove a role's kick/ban permissions.

📜 `!listtrustedkb`  
List all roles trusted with kick/ban access.

🔧 `!modlog #channel`  
Set the mod log channel for punishment logs.

✏️ `!nick @User/User-ID <new-nick>`  
Changes the nick of the target user.

⚠️ `!warn @User [reason]`  
Warns a user and logs it.

📋 `!warns @User`  
Shows all punishments for a user.

❌ `!clearwarning @User <index>`  
Removes a warning by its index.

👢 `!kick @User [reason]`  
Kicks a user from the server.

🔨 `!ban @User [reason]`  
Bans a user from the server.

🔓 `!unban <UserID> [reason]`  
Unbans a user by ID.

🔇 `!mute @User <duration> [reason]`  
Temporarily mutes a user.

🔊 `!unmute @User`  
Unmutes a user and restores roles.

⏱️ `!timeout @User <duration> [reason]`  
Temporarily timeouts a user.

✅ `!untimeout @User [reason]`  
Removes timeout from a user.
"""
            }
,
            {
                "title": "🛠 Channel Control",
                "color": 0xf5a623,
                "content": """
🐌 `!slowmode <seconds>`  
Set a slowmode delay.

🔒 `!lock` / 🔓 `!unlock`  
Lock/unlock the current channel.

🙈 `!hide` / 👀 `!unhide`  
Hide/unhide current channel from default role.

✏️ `!rename <new-name>`  
Rename the current channel to a new name.

🧹 !purge <number>
Delete the last <number> messages from the current channel. (Requires Manage Messages permission)

🧊 !snowflake <id1> <id2>
Show timestamp difference between two message IDs.

🎯 `!defaultrole @Role`  
Set default role for locking/hiding.
"""
            },
            {
                "title": "🔍 Logging System",
                "color": 0x33a1fd,
                "content": """
🛠️ `!logs <#channel>`  
Set the destination for log events.

📥 **Logs include:**
✅ Member Join  
❌ Member Leave/Kick  
🗑️ Message Deleted  
✏️ Message Edited  
🖼️ Profile Pic Change  
📝 Username/Nickname Change  
🎭 Role Changes
"""
            },
            {
    "title": "🎯 Points System & Shop",
    "color": 0xf3b343,
    "content": """
🛠️ **Admin Only:**
• `!addpoints @user <amount>` – Add points to a user  
• `!removepoints @user <amount>` – Remove points from a user  
• `!resetpoints @user` – Reset a user's points to 0  
• `!resetallpoints` – Reset points for all users in the server  
• `!setshopitem "<item>" <cost>` – Add or update a shop item  
• `!removeshopitem "<item>"` – Remove an item from the shop  
• `!clearhistory @user <index>` – Remove a specific purchase entry

🛒 **Public:**
• `!shop` – View available items and your balance  
• `!buy <item number or name>` – Purchase an item  
• `!bal [@user]` – Check your or someone else's balance  
• `!top` – Show top 10 users by points  
• `!shophistory [@user]` – View recent purchases
"""
}
,
            {
                "title": "📊 Polls & Voting",
                "color": 0x5865F2,
                "content": """
🗳️ `!poll "<question>" <option1> <option2> ... [--duration 2h]`

🧠 Examples:
• `!poll "Favorite mode?" Bedwars Lifesteal BR`  
• `!poll "Event time?" 5PM 6PM 7PM --duration 2h`

⏳ Duration: s / m / h / d  
Default: 1 minute  
✅ Users can change votes  
❌ Closes automatically
"""
            },
            {
                "title": "🎭 Reaction Roles & Embeds",
                "color": 0x9370DB,
                "content": """
🖌️ `!createembed #hex <text>`  
📋 `!reactionpanel #channel <title>`  
➕ `!addreactionrole <msg_id> <emoji> <role>`  
📝 `!editreactionembed <msg_id> <desc>`

🔁 Reacting toggles roles.  
Bot needs role & read perms.
"""
            },
            {
    "title": "🧩 Role Assign & Create",
    "color": 0x5865F2,
    "content": """
👤 `!role @user <role>`  
Toggle role for a member.

⏳ `!temprole @user <role> <duration>`  
Assign a role temporarily (e.g., `7d8h5m2s`).

🎨 `!createrole <name> [#hex]`  
Create new cosmetic role.

⚠️ Bot’s top role must be above.
"""
}
,
            {
                "title": "🎲 Roll Game & Match",
                "color": 0xf5a623,
                "content": """
🎲 `!roll <max>`  
→ Rolls a number from 1 to max.

🔐 `!rollmatch <max>`  
→ First to roll secret number wins!

🏆 Good luck!
"""
            },
            {
                "title": "🎟️ Support Tickets",
                "color": 0x5865F2,
                "content": """
!setticketpanel <id> <category>  
→ Link panel to a ticket category.

!whitelistpanelrole <id> @role  
→ Allow role to manage tickets.

!resetwhitelist <id>  
→ Resets whitelist to manage tickets.

!createticketpanels  
→ Sends buttons to open tickets.

!adduser / !removeuser @user  
→ Manage members in a ticket.
"""
            },
          {
    "title": "📬 Suggestions",
    "color": 0x3498db,
    "content": """
💡 `/suggest`  
→ Opens a form to submit a suggestion.

📨 Suggestions are sent to the configured channel.  
Admins must set it with:

🛠️ `!setsuggestchannel #channel`  
→ Sets the destination for suggestions.
"""
},{
  "title": "📊 Message Tracker Commands",
  "color": 0x3498db,
  "content": """
🛠️ `!trackchannel #channel`  
→ Starts tracking messages in the specified channel (Admin only).

🎯 `!setlevel <level> <messages> @role`  
→ Sets a level role that is awarded at the given message count (Admin only).

🏆 `!leaderboard`  
→ Shows the top 10 users with the highest all-time message counts.

♻️ `!resetallmessages`  
→ Resets all tracked message stats for the server (Admin only).
📬 `!messages / !messages @user`  
→ Displays your personal / pinged user's daily, weekly, monthly, all-time message stats and your current level.

🧹 `!removemessages @user <amount>`  
→ Decreases the message count of a user and removes roles if they fall below thresholds (Admin only).
"""
},{
  "title": "🎁 Giveaway Commands",
  "color": 0x5865F2,
  "content": """
📦 `/giveaway start <item> <winners> <duration> [extra_entries] [blacklist_role]`  
→ Starts a new giveaway with the specified prize, number of winners, and duration. Optional: bonus entries & blacklist role. (Manage Roles required)

❌ `/giveaway cancel <message_id>`  
→ Cancels an active giveaway. (Manage Roles required)

🏁 `/giveaway end <message_id>`  
→ Ends a giveaway early and selects winners. (Manage Roles required)

🔁 `/giveaway reroll <message_id>`  
→ Rerolls the giveaway and picks new winners. (Manage Roles required)

🎉 **Join Button:**  
→ Users can join a giveaway by clicking the `🎉 Enter Giveaway` button on the giveaway message.

📋 **View Participants Button:**  
→ Opens a paginated list of current participants and their entry counts.
"""
},{
  "title": "🎮 Fun & Game Commands",
  "color": 0x00FFAB,
  "content": """
✊ `!rps <rock|paper|scissors>`  
→ Play Rock-Paper-Scissors against the bot.

🪙 `!flip`  
→ Flip a coin. Heads or Tails?

🎱 `!8ball <question>`  
→ Ask the magic 8-ball a question.

💘 `!triviaship @user1 @user2`  
→ See the compatibility score between two users.

🔤 `!mock <text>`  
→ Turns your message into sPoNgE tExT.

📊 `!rate <thing>`  
→ Bot rates the mentioned thing out of 10.

🍔 `!bun @user`  
→ Bun another user—now they have 5 seconds to bun someone else!

⭕ `!tictactoe @user`  
→ Challenge someone to a game of Tic-Tac-Toe.

⌨️ `!typingrace <sentence>`  
→ Start a typing race in the channel with the provided sentence.

🎰 `!slots`  
→ Try your luck in the slot machine!

"""
},{
  "title": "🛠️ Utility Commands",
  "color": 0xFFD700,
  "content": """
🖼️ `!pfp [@user]`  
→ Shows the profile picture of the mentioned user, or yourself if no user is mentioned.

🆔 `!id <@user | role name>`  
→ Returns the ID of the mentioned user or a role by its name (spaces & emojis supported).

🧱 `!triggcreate !<trigger-name> #<hex> <content>`  
→ Sends a colored embed trigger with the specified tigger-name, hex color code and message content.  
Example: `!triggercreate !hello #00ffcc Hello world!`

🔗 ` !get_usernames `
→ Sends a .txt file containing the usernames of all server members.
"""
},{
  "title": "👋 Welcome System Commands",
  "color": 0x00FF99,
  "content": """
🏠 `!setjoinchannel #channel`  
→ Sets the channel where welcome messages will be sent when a user joins.

💬 `!setjoinmsg <message>`  
→ Sets the custom welcome message to display.  
Use `{user}` in the message to mention the new member.  
Example: `!setjoinmsg Welcome to the server, {user}! 🎉`

📣 `!welcomeping #channel1 #channel2 ...`  
→ Sets additional channels where the new user will be pinged upon joining.  
The ping message will be automatically deleted.

🛡️ `!verifyrole <role name>`  
→ Sets the role to watch for verification pings.

🔔 `!verifyping #channel1 #channel2 ...`  
→ Sets the channels to ping a user once they receive the verification role.  
The ping message will be deleted shortly after sending.
"""
}
,{
  "title": "📊 Server Stats Commands",
  "color": 0x00AEEF,
  "content": """
🔢 `!stats`  
→ Creates two locked voice channels showing:
- Total Members
- Server Boosters

🛠️ `!statsip <text>`  
→ Creates a locked voice channel with a custom name.  
Useful for displaying dynamic info like an IP address.  
Example: `!statsip play.server.net`
"""
},{
    "title": "🔒 Command Filtering Commands",
    "color": 0xFFA500,
    "content": """
✅ `!allowcmds <#channel> [#channel2 ...]`  
Restricts command usage to the specified channels only.  
Admins can still use commands anywhere.  
Example: `!allowcmds #bot-commands #staff`

🛡️ `!bypasscmds <@role> [@role2 ...]`  
Grants roles permission to bypass command channel restrictions.  
Useful for trusted members or mods.  
Example: `!bypasscmds @Moderator @Helper`
"""
}

            # (All the rest of your pages go here...)
            # I've truncated them for brevity. Add all other page dicts here.
        ]

    @commands.command()
    async def cmds(self, ctx, page: int = 1):
        total = len(self.pages)
        index = page - 1

        if index < 0 or index >= total:
            return await ctx.send(f"❌ Invalid page number. Use a number between 1 and {total}.")

        page_data = self.pages[index]

        embed = discord.Embed(
            title=page_data["title"],
            description=page_data["content"],
            color=page_data["color"]
        )
        embed.set_footer(text=f"Page {page}/{total} — use !cmds <number> to view another page")

        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Cmds(bot))
