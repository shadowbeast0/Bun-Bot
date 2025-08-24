import discord
from discord.ext import commands, tasks
from discord.utils import get
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
import asyncio
import os
import re
import mysql.connector
import json

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_DB = os.getenv("MYSQL_DB")
MYSQL_HOST = os.getenv("MYSQL_HOST")
MOD_ROLE_NAME = "Moderator"
GUILD_ID = int(os.getenv("GUILD_ID"))
# Establish MySQL connection
db = mysql.connector.connect(
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    database=MYSQL_DB
)
cursor = db.cursor(dictionary=True)

def initialize_db():
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mutes (
            user_id BIGINT NOT NULL,
            guild_id BIGINT NOT NULL,
            end_time DATETIME NOT NULL,
            previous_roles TEXT,
            PRIMARY KEY (user_id, guild_id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mod_roles (
            guild_id BIGINT PRIMARY KEY,
            roles TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trusted_kb_roles (
            guild_id BIGINT PRIMARY KEY,
            roles TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mod_logs (
            guild_id BIGINT PRIMARY KEY,
            channel_id BIGINT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS punishments (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL,
            guild_id BIGINT NOT NULL,
            type VARCHAR(20),
            reason TEXT,
            timestamp DATETIME
        )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS timeouts (
        user_id BIGINT NOT NULL,
        guild_id BIGINT NOT NULL,
        end_time DATETIME NOT NULL,
        PRIMARY KEY (user_id, guild_id)
      )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS loot_items (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) UNIQUE,
            tier ENUM('common', 'uncommon', 'rare', 'mythic', 'legendary'),
            attack INT,
            defense INT,
            description TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_inventory (
            user_id BIGINT,
            item_id INT,
            count INT DEFAULT 1,
            PRIMARY KEY (user_id, item_id),
            FOREIGN KEY (item_id) REFERENCES loot_items(id) ON DELETE CASCADE
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lootbox_channel (
            guild_id BIGINT PRIMARY KEY,
            channel_id BIGINT
        )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_data (
        user_id BIGINT PRIMARY KEY,
        gems INT DEFAULT 0,
        kills INT DEFAULT 0,
        deaths INT DEFAULT 0
    )
""")
    # Drop and recreate user_deck to ensure correct structure
    cursor.execute("DROP TABLE IF EXISTS user_deck")
    cursor.execute("""
        CREATE TABLE user_deck (
        user_id BIGINT PRIMARY KEY,
        slot1 INT,
        slot2 INT,
        slot3 INT,
        FOREIGN KEY (slot1) REFERENCES loot_items(id) ON DELETE SET NULL,
        FOREIGN KEY (slot2) REFERENCES loot_items(id) ON DELETE SET NULL,
        FOREIGN KEY (slot3) REFERENCES loot_items(id) ON DELETE SET NULL
    )
""")




    db.commit()
  
def populate_loot_items():
    items = [
        # Legendary
        {"name": "Voidblade", "tier": "legendary", "attack": 120, "defense": 80, "description": "Forged from the shadows of a dying star."},
        {"name": "Phoenix Wings", "tier": "legendary", "attack": 90, "defense": 110, "description": "Grants rebirth in battle."},
        {"name": "Time Reaver", "tier": "legendary", "attack": 100, "defense": 100, "description": "Siphons moments from enemies."},

        # Mythic
        {"name": "Crystal Glaive", "tier": "mythic", "attack": 85, "defense": 70, "description": "A sharp weapon made of pure mana."},
        {"name": "Shadow Cloak", "tier": "mythic", "attack": 60, "defense": 95, "description": "Enshrouds the user in darkness."},
        {"name": "Arcane Core", "tier": "mythic", "attack": 75, "defense": 80, "description": "Pulses with raw magic energy."},

        # Rare
        {"name": "Stormbreaker", "tier": "rare", "attack": 65, "defense": 45, "description": "Crackling with thunderous power."},
        {"name": "Ember Orb", "tier": "rare", "attack": 55, "defense": 50, "description": "Burns slowly but surely."},
        {"name": "Icebound Gauntlets", "tier": "rare", "attack": 50, "defense": 60, "description": "Freezes on contact."},

        # Uncommon
        {"name": "Iron Saber", "tier": "uncommon", "attack": 40, "defense": 30, "description": "Reliable and sturdy."},
        {"name": "Healing Talisman", "tier": "uncommon", "attack": 20, "defense": 45, "description": "A charm of light healing."},
        {"name": "Frost Charm", "tier": "uncommon", "attack": 35, "defense": 35, "description": "Cold and effective."},

        # Common
        {"name": "Rusted Dagger", "tier": "common", "attack": 15, "defense": 5, "description": "Old, but still sharp."},
        {"name": "Wooden Shield", "tier": "common", "attack": 5, "defense": 20, "description": "Better than nothing."},
        {"name": "Minor Mana Stone", "tier": "common", "attack": 10, "defense": 10, "description": "Faint magical essence."},
    ]

    for item in items:
        cursor.execute("SELECT * FROM loot_items WHERE name = %s", (item["name"],))
        exists = cursor.fetchone()
        if not exists:
            cursor.execute(
                "INSERT INTO loot_items (name, tier, attack, defense, description) VALUES (%s, %s, %s, %s, %s)",
                (item["name"], item["tier"], item["attack"], item["defense"], item["description"])
            )
    db.commit()
    print("✅ Loot items populated (or already exist).")

initialize_db()

populate_loot_items()

intents = discord.Intents.all()
class MyBot(commands.Bot):
    def __init__(self, command_prefix, intents, **kwargs):
        super().__init__(command_prefix=command_prefix, intents=intents, **kwargs)
        self.db = db
        self.cursor = cursor
        self.GUILD_ID = GUILD_ID

    async def setup_hook(self):
        for ext in ["cogs.bunwars","cogs.kdlb","cogs.duel","cogs.bunshop","cogs.decks","cogs.profiles","cogs.lootbox","cogs.announce","cogs.usernames","cogs.commands_filter","cogs.stats","cogs.welcome","cogs.fun","cogs.others","cogs.giveaways", "cogs.level_roles", "cogs.suggestions", "cogs.tickets", "cogs.logs", "cogs.points", "cogs.rolls",
                     "cogs.channelcontrol", "cogs.roleassign", "cogs.reaction_roles",
                     "cogs.polls", "cogs.triggers", "cogs.cmds", "cogs.purge", "cogs.snowflake" ]:
            await self.load_extension(ext)

        guild_obj = discord.Object(id=self.GUILD_ID)
        # await self.tree.sync(guild=guild_obj)



bot = MyBot(command_prefix="!", intents=intents)

def is_mod():
    async def predicate(ctx):
        mod_role_names = [MOD_ROLE_NAME]
        cursor.execute("SELECT roles FROM mod_roles WHERE guild_id = %s", (ctx.guild.id,))
        result = cursor.fetchone()
        if result and result["roles"]:
            mod_role_names += json.loads(result["roles"])
        user_role_names = [r.name for r in ctx.author.roles]
        return ctx.author.guild_permissions.administrator or any(name in user_role_names for name in mod_role_names)
    return commands.check(predicate)

def has_kb_permission():
    async def predicate(ctx):
        cursor.execute("SELECT roles FROM trusted_kb_roles WHERE guild_id = %s", (ctx.guild.id,))
        result = cursor.fetchone()
        if not result or not result["roles"]:
            return False
        trusted_roles = json.loads(result["roles"])
        return any(role.id in trusted_roles for role in ctx.author.roles)
    return commands.check(predicate)

def get_mod_log_channel(guild):
    cursor.execute("SELECT channel_id FROM mod_logs WHERE guild_id = %s", (guild.id,))
    result = cursor.fetchone()
    return guild.get_channel(result["channel_id"]) if result else None

async def send_modlog_embed(guild, action, target, moderator, reason):
    channel = get_mod_log_channel(guild)
    if not channel:
        return
    embed = discord.Embed(
        title=f"🛡️ Moderation Action: {action}",
        color=discord.Color.red(),
        timestamp=datetime.now(timezone.utc)
    )
    embed.add_field(name="User", value=f"{target.mention} ({target.id})", inline=True)
    embed.add_field(name="Moderator", value=f"{moderator.mention}", inline=True)
    embed.add_field(name="Reason", value=reason, inline=False)
    await channel.send(embed=embed)

async def send_dm_embed(member, title, reason, guild_name):
    embed = discord.Embed(
        title=title,
        description=f"Reason: {reason}",
        color=discord.Color.orange(),
        timestamp=datetime.now(timezone.utc)
    )
    embed.set_footer(text=f"Guild: {guild_name}")
    try:
        await member.send(embed=embed)
    except:
        pass

def parse_duration(duration_str):
    matches = re.findall(r"(\d+)([hms])", duration_str)
    seconds = 0
    for value, unit in matches:
        value = int(value)
        if unit == "h": seconds += value * 3600
        elif unit == "m": seconds += value * 60
        elif unit == "s": seconds += value
    return seconds

@bot.command()
@commands.has_permissions(administrator=True)
async def whitelistmodrole(ctx, role: discord.Role):
    cursor.execute("SELECT roles FROM mod_roles WHERE guild_id = %s", (ctx.guild.id,))
    result = cursor.fetchone()
    if result:
        roles = json.loads(result["roles"])
        if role.name in roles:
            return await ctx.send(f"❌ `{role.name}` is already a mod role.")
        roles.append(role.name)
        cursor.execute("UPDATE mod_roles SET roles = %s WHERE guild_id = %s", (json.dumps(roles), ctx.guild.id))
    else:
        cursor.execute("INSERT INTO mod_roles (guild_id, roles) VALUES (%s, %s)", (ctx.guild.id, json.dumps([role.name])))
    db.commit()
    await ctx.send(f"✅ `{role.name}` has been added to the whitelist of mod roles.")

@bot.command()
@commands.has_permissions(administrator=True)
async def trustkb(ctx, role: discord.Role):
    cursor.execute("SELECT roles FROM trusted_kb_roles WHERE guild_id = %s", (ctx.guild.id,))
    result = cursor.fetchone()
    if result:
        roles = json.loads(result["roles"])
        if role.id in roles:
            return await ctx.send(f"❌ `{role.name}` is already trusted.")
        roles.append(role.id)
        cursor.execute("UPDATE trusted_kb_roles SET roles = %s WHERE guild_id = %s", (json.dumps(roles), ctx.guild.id))
    else:
        cursor.execute("INSERT INTO trusted_kb_roles (guild_id, roles) VALUES (%s, %s)", (ctx.guild.id, json.dumps([role.id])))
    db.commit()
    await ctx.send(f"✅ `{role.name}` has been trusted for kick/ban.")

@bot.command()
@is_mod()
async def modlog(ctx, channel: discord.TextChannel):
    cursor.execute("REPLACE INTO mod_logs (guild_id, channel_id) VALUES (%s, %s)", (ctx.guild.id, channel.id))
    db.commit()
    await ctx.send(embed=discord.Embed(description=f"✅ Mod log channel set to {channel.mention}", color=discord.Color.green()))

@bot.command()
@is_mod()
async def warn(ctx, member: discord.Member, *, reason="No reason provided"):
    cursor.execute("INSERT INTO punishments (user_id, guild_id, type, reason, timestamp) VALUES (%s, %s, 'Warn', %s, %s)", 
                   (member.id, ctx.guild.id, reason, datetime.now(timezone.utc)))
    db.commit()
    await send_dm_embed(member, "⚠️ You have been warned", reason, ctx.guild.name)
    await send_modlog_embed(ctx.guild, "Warn", member, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"⚠️ Warned {member.mention}.", color=discord.Color.orange()))

@bot.command()
@is_mod()
async def warns(ctx, member: discord.Member):
    cursor.execute("SELECT * FROM punishments WHERE user_id = %s AND guild_id = %s ORDER BY timestamp DESC", (member.id, ctx.guild.id))
    records = cursor.fetchall()
    if not records:
        return await ctx.send("✅ No warnings found.")
    pages = []
    for i in range(0, len(records), 5):
        embed = discord.Embed(title=f"📄 Warning History for {member.display_name}", color=discord.Color.blurple())
        for j, r in enumerate(records[i:i+5], start=i+1):
            embed.add_field(name=f"{j}. {r['type']}", value=f"Reason: {r['reason']}\nDate: {r['timestamp'].strftime('%Y-%m-%d %H:%M')}\n", inline=False)
        pages.append(embed)
    message = await ctx.send(embed=pages[0])
    if len(pages) <= 1:
        return
    await message.add_reaction("⬅️")
    await message.add_reaction("➡️")
    def check(reaction, user): return user == ctx.author and reaction.message.id == message.id and str(reaction.emoji) in ["⬅️", "➡️"]
    index = 0
    while True:
        try:
            reaction, user = await bot.wait_for("reaction_add", timeout=30, check=check)
            if str(reaction.emoji) == "➡️" and index + 1 < len(pages): index += 1
            elif str(reaction.emoji) == "⬅️" and index > 0: index -= 1
            await message.edit(embed=pages[index])
            await message.remove_reaction(reaction, user)
        except asyncio.TimeoutError:
            break

@bot.command()
@is_mod()
async def clearwarning(ctx, member: discord.Member, index: int):
    cursor.execute("SELECT id FROM punishments WHERE user_id = %s AND guild_id = %s ORDER BY timestamp DESC", (member.id, ctx.guild.id))
    records = cursor.fetchall()
    if 0 < index <= len(records):
        cursor.execute("DELETE FROM punishments WHERE id = %s", (records[index-1]["id"],))
        db.commit()
        await ctx.send(embed=discord.Embed(description=f"✅ Removed warning #{index} for {member.mention}", color=discord.Color.green()))
        await send_dm_embed(member, "✅ A warning has been removed", f"Warning #{index} was cleared by a moderator.", ctx.guild.name)
    else:
        await ctx.send("❌ Invalid warning index.")

@bot.command()
@has_kb_permission()
async def kick(ctx, member: discord.Member, *, reason="No reason provided"):
    await send_dm_embed(member, "👢 You have been kicked", reason, ctx.guild.name)
    await member.kick(reason=reason)
    await send_modlog_embed(ctx.guild, "Kick", member, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"👢 Kicked {member.mention}.", color=discord.Color.orange()))

@bot.command()
@has_kb_permission()
async def ban(ctx, member: discord.Member, *, reason="No reason provided"):
    await send_dm_embed(member, "🔨 You have been banned", reason, ctx.guild.name)
    await member.ban(reason=reason)
    await send_modlog_embed(ctx.guild, "Ban", member, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"🔨 Banned {member.mention}.", color=discord.Color.red()))

@bot.command()
@is_mod()
async def unban(ctx, user_id: int, *, reason="No reason provided"):
    user = await bot.fetch_user(user_id)
    await ctx.guild.unban(user, reason=reason)
    await send_modlog_embed(ctx.guild, "Unban", user, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"🔓 Unbanned {user.mention}.", color=discord.Color.green()))

@bot.command()
@is_mod()
async def nick(ctx, user: discord.User, *, new_nick: str):
    """Change a user's nickname."""
    member = ctx.guild.get_member(user.id)
    if not member:
        return await ctx.send("❌ Could not find that user in this server.")

    try:
        old_nick = member.nick or member.name
        await member.edit(nick=new_nick, reason=f"Changed by {ctx.author}")
        await ctx.send(f"✏️ `!nick {user.id} {new_nick}`\nChanged nickname of `{old_nick}` to `{new_nick}`.")
    except discord.Forbidden:
        await ctx.send("❌ I don’t have permission to change that user’s nickname.")
    except discord.HTTPException:
        await ctx.send("⚠️ Failed to update nickname due to an unexpected error.")

@bot.command()
@commands.has_permissions(administrator=True)
async def untrustkb(ctx, role: discord.Role):
    cursor.execute("SELECT roles FROM trusted_kb_roles WHERE guild_id = %s", (ctx.guild.id,))
    result = cursor.fetchone()
    if result and result["roles"]:
        roles = json.loads(result["roles"])
        if role.id in roles:
            roles.remove(role.id)
            cursor.execute("UPDATE trusted_kb_roles SET roles = %s WHERE guild_id = %s", (json.dumps(roles), ctx.guild.id))
            db.commit()
            return await ctx.send(f"✅ `{role.name}` removed from trusted kick/ban roles.")
    await ctx.send(f"❌ `{role.name}` is not in the trusted kick/ban list.")

@bot.command()
@commands.has_permissions(administrator=True)
async def listtrustedkb(ctx):
    cursor.execute("SELECT roles FROM trusted_kb_roles WHERE guild_id = %s", (ctx.guild.id,))
    result = cursor.fetchone()
    if not result or not result["roles"]:
        return await ctx.send("❌ No trusted roles found.")
    role_ids = json.loads(result["roles"])
    role_mentions = [f"<@&{rid}>" for rid in role_ids if ctx.guild.get_role(rid)]
    await ctx.send("🔐 Trusted Kick/Ban Roles:\n" + "\n".join(role_mentions))

@bot.command()
@commands.has_permissions(administrator=True)
async def removewhitelistmodrole(ctx, role: discord.Role):
    cursor.execute("SELECT roles FROM mod_roles WHERE guild_id = %s", (ctx.guild.id,))
    result = cursor.fetchone()
    if result and result["roles"]:
        roles = json.loads(result["roles"])
        if role.name in roles:
            roles.remove(role.name)
            cursor.execute("UPDATE mod_roles SET roles = %s WHERE guild_id = %s", (json.dumps(roles), ctx.guild.id))
            db.commit()
            return await ctx.send(f"✅ `{role.name}` removed from mod whitelist.")
    await ctx.send(f"❌ `{role.name}` is not in the whitelist.")

@bot.command()
@commands.has_permissions(administrator=True)
async def listwhitelistmodroles(ctx):
    cursor.execute("SELECT roles FROM mod_roles WHERE guild_id = %s", (ctx.guild.id,))
    result = cursor.fetchone()
    if not result or not result["roles"]:
        return await ctx.send("❌ No mod roles in whitelist.")
    role_names = json.loads(result["roles"])
    await ctx.send("🛡️ Whitelisted Mod Roles:\n" + "\n".join(role_names))

@bot.command()
@is_mod()
async def mute(ctx, member: discord.Member, duration: str, *, reason="No reason provided"):
    role = get(ctx.guild.roles, name="Muted")
    if not role:
        role = await ctx.guild.create_role(name="Muted")
        for channel in ctx.guild.channels:
            await channel.set_permissions(role, send_messages=False, speak=False)

    # Preserve roles: ignore @everyone and booster role
    previous_roles = [
        r.id for r in member.roles 
        if r != ctx.guild.default_role and not r.is_premium_subscriber()
    ]

    seconds = parse_duration(duration)
    if seconds == 0:
        return await ctx.send("❌ Invalid duration.")

    await send_dm_embed(member, "🔇 You have been muted", reason + f" Duration: {duration}", ctx.guild.name)

    # Keep Muted + Booster roles
    preserved_roles = [role] + [r for r in member.roles if r.is_premium_subscriber()]
    await member.edit(roles=preserved_roles)

    cursor.execute(
        "REPLACE INTO mutes (user_id, guild_id, end_time, previous_roles) VALUES (%s, %s, %s, %s)",
        (member.id, ctx.guild.id, datetime.now(timezone.utc) + timedelta(seconds=seconds), json.dumps(previous_roles))
    )
    db.commit()

    await send_modlog_embed(ctx.guild, "Mute", member, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"🔇 Muted {member.mention} for {duration}.", color=discord.Color.greyple()))

@bot.command()
@is_mod()
async def timeout(ctx, member: discord.Member, duration: str, *, reason="No reason provided"):
    seconds = parse_duration(duration)
    if seconds == 0:
        return await ctx.send("❌ Invalid duration.")

    until = datetime.now(timezone.utc) + timedelta(seconds=seconds)

    try:
        await member.timeout(until, reason=reason)
    except discord.Forbidden:
        return await ctx.send("❌ I don’t have permission to timeout this user.")
    except discord.HTTPException:
        return await ctx.send("⚠️ Failed to timeout the user.")

    cursor.execute(
        "REPLACE INTO timeouts (user_id, guild_id, end_time) VALUES (%s, %s, %s)",
        (member.id, ctx.guild.id, until)
    )
    db.commit()

    await send_dm_embed(member, "⏱️ You have been timed out", reason + f"\nDuration: {duration}", ctx.guild.name)
    await send_modlog_embed(ctx.guild, "Timeout", member, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"⏱️ Timed out {member.mention} for {duration}.", color=discord.Color.greyple()))
@bot.command()
@is_mod()
async def untimeout(ctx, member: discord.Member, *, reason="No reason provided"):
    # Check if the user is actually timed out
    if not member.timed_out_until:
        return await ctx.send("❌ That user is not currently timed out.")

    try:
        await member.timeout(None, reason=reason)
    except discord.Forbidden:
        return await ctx.send("❌ I don’t have permission to remove timeout for this user.")
    except discord.HTTPException:
        return await ctx.send("⚠️ Failed to remove timeout due to an error.")

    # Delete from DB
    cursor.execute("DELETE FROM timeouts WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
    db.commit()

    await send_dm_embed(member, "🔊 Your timeout has been removed", reason, ctx.guild.name)
    await send_modlog_embed(ctx.guild, "Untimeout", member, ctx.author, reason)
    await ctx.send(embed=discord.Embed(description=f"🔊 Removed timeout for {member.mention}.", color=discord.Color.green()))

@bot.command()
@is_mod()
async def unmute(ctx, member: discord.Member):
    cursor.execute("SELECT * FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
    mute_data = cursor.fetchone()

    if mute_data:
        previous_roles = [get(ctx.guild.roles, id=r) for r in json.loads(mute_data["previous_roles"])]
        booster_roles = [r for r in member.roles if r.is_premium_subscriber()]
        roles_to_restore = [r for r in previous_roles if r is not None] + booster_roles

        await member.edit(roles=roles_to_restore)
        await send_dm_embed(member, "🔊 You have been unmuted", "Your mute has expired or been lifted.", ctx.guild.name)

        cursor.execute("DELETE FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, ctx.guild.id))
        db.commit()

        await ctx.send(embed=discord.Embed(description=f"🔊 Unmuted {member.mention}.", color=discord.Color.green()))
    else:
        await ctx.send("❌ This user is not muted.")


@bot.event
async def on_member_join(member):
    cursor.execute("SELECT * FROM mutes WHERE user_id = %s AND guild_id = %s", (member.id, member.guild.id))
    mute_data = cursor.fetchone()
    if mute_data:
        role = get(member.guild.roles, name="Muted")
        if role:
            await member.add_roles(role)

@tasks.loop(seconds=60)
async def check_mutes():
    now = datetime.now(timezone.utc)
    cursor.execute("SELECT * FROM mutes WHERE end_time <= %s", (now,))
    expired_mutes = cursor.fetchall()
    for mute in expired_mutes:
        guild = bot.get_guild(mute["guild_id"])
        if guild:
            member = guild.get_member(mute["user_id"])
            if member:
                roles = [get(guild.roles, id=r) for r in json.loads(mute["previous_roles"]) if get(guild.roles, id=r)]
                await member.edit(roles=roles)
                await send_dm_embed(member, "🔊 You have been unmuted", "Your mute has expired.", guild.name)
        cursor.execute("DELETE FROM mutes WHERE user_id = %s AND guild_id = %s", (mute["user_id"], mute["guild_id"]))
    db.commit()
@tasks.loop(seconds=60)
async def check_timeouts():
    now = datetime.now(timezone.utc)
    cursor.execute("SELECT * FROM timeouts WHERE end_time <= %s", (now,))
    expired = cursor.fetchall()
    for t in expired:
        guild = bot.get_guild(t["guild_id"])
        if guild:
            member = guild.get_member(t["user_id"])
            if member:
                try:
                    await member.timeout(None, reason="Timeout expired")
                    await send_dm_embed(member, "🔊 Your timeout has ended", "You can now speak again.", guild.name)
                except:
                    pass
        cursor.execute("DELETE FROM timeouts WHERE user_id = %s AND guild_id = %s", (t["user_id"], t["guild_id"]))
    db.commit()

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")

    # if not hasattr(bot, "synced"):
    #     try:
    #         guild_obj = discord.Object(id=GUILD_ID)
    #         synced = await bot.tree.sync(guild=guild_obj)
    #         print(f"✅ Synced {len(synced)} slash commands to guild {GUILD_ID}.")
    #         bot.synced = True
    #     except Exception as e:
    #         print(f"❌ Failed to sync slash commands: {e}")

    if not check_mutes.is_running():
        check_mutes.start()
      
    if not check_timeouts.is_running():
        check_timeouts.start()


@bot.check
async def command_channel_restriction(ctx):
    if not ctx.guild or ctx.author.bot:
        return True  # Allow in DMs or from other bots (optional)

    # Admins always bypass
    if ctx.author.guild_permissions.administrator:
        return True

    # Load command restrictions
    bot.cursor.execute("SELECT * FROM command_restrictions WHERE guild_id = %s", (ctx.guild.id,))
    config = bot.cursor.fetchone()

    if not config:
        return True  # No restrictions configured

    allowed_channels = json.loads(config.get("allowed_channels") or "[]")
    bypass_roles = json.loads(config.get("bypass_roles") or "[]")

    # Bypass role check
    if any(role.id in bypass_roles for role in ctx.author.roles):
        return True

    # If not in an allowed channel, block the command
    if ctx.channel.id not in allowed_channels:
        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

        try:
            await ctx.author.send(
                f"🚫 You can't use commands in **#{ctx.channel.name}**.\n"
                f"✅ Use them in: {', '.join(f'<#{ch}>' for ch in allowed_channels)}"
            )
        except:
            pass

        return False  # Block the command

    return True  # ✅ Passed all checks


bot.run(TOKEN)
