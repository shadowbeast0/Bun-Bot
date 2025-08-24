import discord
from discord.ext import commands
import json

class CommandFilter(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cursor = bot.cursor
        self.db = bot.db
        self._initialize_db()

    def _initialize_db(self):
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS command_restrictions (
                guild_id BIGINT PRIMARY KEY,
                allowed_channels TEXT,
                bypass_roles TEXT
            )
        """)
        self.db.commit()

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def allowcmds(self, ctx, *channels: discord.TextChannel):
        ids = [ch.id for ch in channels]
        self.cursor.execute("SELECT * FROM command_restrictions WHERE guild_id = %s", (ctx.guild.id,))
        if self.cursor.fetchone():
            self.cursor.execute("UPDATE command_restrictions SET allowed_channels = %s WHERE guild_id = %s",
                                (json.dumps(ids), ctx.guild.id))
        else:
            self.cursor.execute("INSERT INTO command_restrictions (guild_id, allowed_channels, bypass_roles) VALUES (%s, %s, %s)",
                                (ctx.guild.id, json.dumps(ids), json.dumps([])))
        self.db.commit()
        await ctx.send(f"✅ Commands allowed only in: {', '.join(ch.mention for ch in channels)}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def bypasscmds(self, ctx, *roles: discord.Role):
        ids = [r.id for r in roles]
        self.cursor.execute("SELECT * FROM command_restrictions WHERE guild_id = %s", (ctx.guild.id,))
        if self.cursor.fetchone():
            self.cursor.execute("UPDATE command_restrictions SET bypass_roles = %s WHERE guild_id = %s",
                                (json.dumps(ids), ctx.guild.id))
        else:
            self.cursor.execute("INSERT INTO command_restrictions (guild_id, allowed_channels, bypass_roles) VALUES (%s, %s, %s)",
                                (ctx.guild.id, json.dumps([]), json.dumps(ids)))
        self.db.commit()
        await ctx.send(f"✅ Bypass roles set to: {', '.join(r.mention for r in roles)}")

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        if not message.content.startswith("!"):
            return  # not a command, ignore

        # Admins always allowed
        if message.author.guild_permissions.administrator:
            return

        self.cursor.execute("SELECT * FROM command_restrictions WHERE guild_id = %s", (message.guild.id,))
        config = self.cursor.fetchone()
        if not config:
            return  # no restrictions

        allowed_channels = json.loads(config.get("allowed_channels") or "[]")
        bypass_roles = json.loads(config.get("bypass_roles") or "[]")

        # Has bypass role?
        if any(role.id in bypass_roles for role in message.author.roles):
            return

        # Not in allowed channels? Block
        if message.channel.id not in allowed_channels:
            try:
                await message.delete()
            except discord.Forbidden:
                pass

            # Delete bot reply (if it responded)
            async def delete_response():
                def check(msg):
                    return msg.author == self.bot.user and msg.channel == message.channel
                try:
                    response = await self.bot.wait_for('message', check=check, timeout=2)
                    await response.delete()
                except:
                    pass

            await delete_response()

            # DM warning
            try:
                await message.author.send(
                    f"🚫 You can't use commands in **#{message.channel.name}**.\n"
                    f"✅ Use them in: {', '.join(f'<#{ch}>' for ch in allowed_channels)}"
                )
            except:
                pass

            return  # ❌ Stop here — don't allow the command to run

        # ✅ Message passed all checks — let discord.py handle the command naturally (do NOT call process_commands here!)


# Required by discord.py 2.0+
async def setup(bot):
    await bot.add_cog(CommandFilter(bot))
