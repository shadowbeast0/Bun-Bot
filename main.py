import logging
import os
import sys
import time
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

from utils.db import Database
from utils.helpers import format_duration

load_dotenv()

log = logging.getLogger("bunbot")

LOOT_ITEMS = [
    ("Voidblade", "legendary", 120, 80, "Forged from the shadows of a dying star."),
    ("Phoenix Wings", "legendary", 90, 110, "Grants rebirth in battle."),
    ("Time Reaver", "legendary", 100, 100, "Siphons moments from enemies."),
    ("Crystal Glaive", "mythic", 85, 70, "A sharp weapon made of pure mana."),
    ("Shadow Cloak", "mythic", 60, 95, "Enshrouds the user in darkness."),
    ("Arcane Core", "mythic", 75, 80, "Pulses with raw magic energy."),
    ("Stormbreaker", "rare", 65, 45, "Crackling with thunderous power."),
    ("Ember Orb", "rare", 55, 50, "Burns slowly but surely."),
    ("Icebound Gauntlets", "rare", 50, 60, "Freezes on contact."),
    ("Iron Saber", "uncommon", 40, 30, "Reliable and sturdy."),
    ("Healing Talisman", "uncommon", 20, 45, "A charm of light healing."),
    ("Frost Charm", "uncommon", 35, 35, "Cold and effective."),
    ("Rusted Dagger", "common", 15, 5, "Old, but still sharp."),
    ("Wooden Shield", "common", 5, 20, "Better than nothing."),
    ("Minor Mana Stone", "common", 10, 10, "Faint magical essence."),
]

CORE_TABLES = [
    """CREATE TABLE IF NOT EXISTS mutes (
        user_id BIGINT NOT NULL,
        guild_id BIGINT NOT NULL,
        end_time DATETIME NOT NULL,
        previous_roles TEXT,
        PRIMARY KEY (user_id, guild_id)
    )""",
    """CREATE TABLE IF NOT EXISTS mod_roles (
        guild_id BIGINT PRIMARY KEY,
        roles TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS trusted_kb_roles (
        guild_id BIGINT PRIMARY KEY,
        roles TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS mod_logs (
        guild_id BIGINT PRIMARY KEY,
        channel_id BIGINT
    )""",
    """CREATE TABLE IF NOT EXISTS punishments (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id BIGINT NOT NULL,
        guild_id BIGINT NOT NULL,
        type VARCHAR(20),
        reason TEXT,
        timestamp DATETIME
    )""",
    """CREATE TABLE IF NOT EXISTS loot_items (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(255) UNIQUE,
        tier ENUM('common', 'uncommon', 'rare', 'mythic', 'legendary'),
        attack INT,
        defense INT,
        description TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS user_inventory (
        user_id BIGINT,
        item_id INT,
        count INT DEFAULT 1,
        PRIMARY KEY (user_id, item_id),
        FOREIGN KEY (item_id) REFERENCES loot_items(id) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS lootbox_channel (
        guild_id BIGINT PRIMARY KEY,
        channel_id BIGINT
    )""",
    """CREATE TABLE IF NOT EXISTS user_data (
        user_id BIGINT PRIMARY KEY,
        gems INT DEFAULT 0,
        kills INT DEFAULT 0,
        deaths INT DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS user_deck (
        user_id BIGINT PRIMARY KEY,
        slot1 INT,
        slot2 INT,
        slot3 INT,
        FOREIGN KEY (slot1) REFERENCES loot_items(id) ON DELETE SET NULL,
        FOREIGN KEY (slot2) REFERENCES loot_items(id) ON DELETE SET NULL,
        FOREIGN KEY (slot3) REFERENCES loot_items(id) ON DELETE SET NULL
    )""",
]


def prepare_database(db):
    cur = db.cursor(dictionary=True)
    for statement in CORE_TABLES:
        cur.execute(statement)
    for name, tier, attack, defense, description in LOOT_ITEMS:
        cur.execute("SELECT id FROM loot_items WHERE name = %s", (name,))
        if cur.fetchone() is None:
            cur.execute(
                "INSERT INTO loot_items (name, tier, attack, defense, description) VALUES (%s, %s, %s, %s, %s)",
                (name, tier, attack, defense, description),
            )
    db.commit()


def get_prefix(bot, message):
    return commands.when_mentioned_or(bot.prefix)(bot, message)


class BunBot(commands.Bot):
    def __init__(self, db, prefix="!", guild_id=None, **kwargs):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.presences = False
        super().__init__(
            command_prefix=get_prefix,
            intents=intents,
            help_command=None,
            case_insensitive=True,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True, replied_user=False),
            **kwargs,
        )
        self.db = db
        self.cursor = db.cursor(dictionary=True)
        self.prefix = prefix
        self.GUILD_ID = guild_id
        self.started_at = time.time()
        self.failed_extensions = {}

    @property
    def uptime(self):
        return format_duration(time.time() - self.started_at)

    async def setup_hook(self):
        cog_dir = Path(__file__).parent / "cogs"
        for path in sorted(cog_dir.glob("*.py")):
            if path.stem.startswith("_"):
                continue
            ext = f"cogs.{path.stem}"
            try:
                await self.load_extension(ext)
            except Exception as exc:
                self.failed_extensions[ext] = exc
                log.exception("Failed to load %s", ext)

        if os.getenv("SYNC_COMMANDS", "1") != "0":
            try:
                if self.GUILD_ID:
                    guild = discord.Object(id=self.GUILD_ID)
                    self.tree.copy_global_to(guild=guild)
                    synced = await self.tree.sync(guild=guild)
                else:
                    synced = await self.tree.sync()
                log.info("Synced %d application commands", len(synced))
            except discord.HTTPException:
                log.exception("Slash command sync failed")

    async def on_ready(self):
        log.info("Logged in as %s (%s) in %d servers", self.user, self.user.id, len(self.guilds))
        await self.change_presence(activity=discord.Activity(
            type=discord.ActivityType.listening, name=f"{self.prefix}help"))


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    token = os.getenv("DISCORD_TOKEN")
    if not token:
        sys.exit("DISCORD_TOKEN is not set. Put it in a .env file or your host's secret settings.")

    guild_id = os.getenv("GUILD_ID", "").strip()
    db = Database.from_env()
    prepare_database(db)
    log.info("Using %s database", db.dialect)

    from utils.keepalive import start_keepalive
    start_keepalive()

    bot = BunBot(db, prefix=os.getenv("PREFIX", "!"), guild_id=int(guild_id) if guild_id.isdigit() else None)
    bot.run(token, log_handler=None)


if __name__ == "__main__":
    main()
