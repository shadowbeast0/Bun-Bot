import discord
from discord.ext import commands, tasks
from discord.utils import get

class AdminStats(commands.Cog):
    category = "Server Setup"

    def __init__(self, bot):
        self.bot = bot
        self.initialize_stats_table()
        self.stats_updater.start()

    def cog_unload(self):
        self.stats_updater.cancel()

    def initialize_stats_table(self):
        self.bot.cursor.execute("""
            CREATE TABLE IF NOT EXISTS stats_channels (
                guild_id BIGINT PRIMARY KEY,
                members_channel_id BIGINT,
                boosters_channel_id BIGINT
            )
        """)
        self.bot.db.commit()

    def is_admin():
        async def predicate(ctx):
            return ctx.author.guild_permissions.administrator
        return commands.check(predicate)

    @commands.command()
    @is_admin()
    async def stats(self, ctx):
        """Create locked voice channels that show member and booster counts."""
        guild = ctx.guild
        total_members = guild.member_count
        boosters = len(guild.premium_subscribers)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False)
        }

        vc_members = await guild.create_voice_channel(f"Total Members: {total_members}", overwrites=overwrites, position=0)
        vc_boosters = await guild.create_voice_channel(f"Server Boosters: {boosters}", overwrites=overwrites, position=1)

        self.bot.cursor.execute("REPLACE INTO stats_channels (guild_id, members_channel_id, boosters_channel_id) VALUES (%s, %s, %s)",
                               (guild.id, vc_members.id, vc_boosters.id))
        self.bot.db.commit()

        await ctx.send("✅ Created locked stats voice channels.")

    @tasks.loop(minutes=5)
    async def stats_updater(self):
        self.bot.cursor.execute("SELECT * FROM stats_channels")
        entries = self.bot.cursor.fetchall()

        for row in entries:
            guild = self.bot.get_guild(row['guild_id'])
            if not guild:
                continue

            total_members = guild.member_count
            boosters = len(guild.premium_subscribers)

            try:
                members_channel = guild.get_channel(row['members_channel_id'])
                if members_channel and members_channel.name != f"Total Members: {total_members}":
                    await members_channel.edit(name=f"Total Members: {total_members}")

                boosters_channel = guild.get_channel(row['boosters_channel_id'])
                if boosters_channel and boosters_channel.name != f"Server Boosters: {boosters}":
                    await boosters_channel.edit(name=f"Server Boosters: {boosters}")

            except discord.HTTPException:
                continue

    @stats_updater.before_loop
    async def before_stats_updater(self):
        await self.bot.wait_until_ready()

    @commands.command()
    @is_admin()
    async def statsip(self, ctx, *, text: str):
        """Create a locked voice channel showing custom text, like a server IP."""
        guild = ctx.guild
        vc_name = text.strip()

        if len(vc_name) > 100:
            return await ctx.send("❌ Text too long. Must be under 100 characters.")

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False)
        }

        existing = discord.utils.get(guild.voice_channels, name=vc_name)
        if existing:
            await existing.delete()

        await guild.create_voice_channel(vc_name, overwrites=overwrites, position=0)
        await ctx.send(f"✅ Created locked VC: `{vc_name}`")

async def setup(bot):
    await bot.add_cog(AdminStats(bot))