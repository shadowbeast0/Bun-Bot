import discord
from discord import app_commands
from discord.ext import commands
from discord.ui import View, Button, button
from datetime import datetime, timedelta
import random
import asyncio
import uuid
import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

sql_db = mysql.connector.connect(
    host=os.getenv("MYSQL_HOST"),
    user=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    database=os.getenv("MYSQL_DB")
)
sql_cursor = sql_db.cursor(dictionary=True)

class ParticipantPaginationView(View):
    def __init__(self, cog, interaction, giveaway_id, entries, page=0):
        super().__init__(timeout=60)
        self.cog = cog
        self.interaction = interaction
        self.giveaway_id = giveaway_id
        self.entries = list(entries.items())
        self.page = page
        self.total_pages = max(1, (len(self.entries) + 9) // 10)

        if page == 0:
            self.previous_page.disabled = True
        if page == self.total_pages - 1:
            self.next_page.disabled = True

    def get_page_content(self):
        start = self.page * 10
        end = start + 10
        page_entries = self.entries[start:end]
        return "\n".join(f"<@{uid}> - {count} entries" for uid, count in page_entries) or "No participants."

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.guild_permissions.manage_messages or interaction.user == self.interaction.user

    @button(label="◀ Previous", style=discord.ButtonStyle.secondary)
    async def previous_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page -= 1
        await self.update(interaction)

    @button(label="▶ Next", style=discord.ButtonStyle.secondary)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page += 1
        await self.update(interaction)

    async def update(self, interaction):
        embed = discord.Embed(title="📋 Participants", description=self.get_page_content(), color=discord.Color.green())
        await interaction.response.edit_message(embed=embed, view=self)


class GiveawayView(View):
    def __init__(self, cog, giveaway_id):
        super().__init__(timeout=None)
        self.cog = cog
        self.giveaway_id = giveaway_id

    @discord.ui.button(label="🎉 Enter Giveaway", style=discord.ButtonStyle.primary, custom_id="enter_button")
    async def enter(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_entry(interaction, self.giveaway_id)

    @discord.ui.button(label="📋 View Participants", style=discord.ButtonStyle.secondary, custom_id="view_participants")
    async def view_participants(self, interaction: discord.Interaction, button: discord.ui.Button):
        g = self.cog.giveaways.get(self.giveaway_id)
        if not g:
            return await interaction.response.send_message("❌ Giveaway not found.", ephemeral=True)
        view = ParticipantPaginationView(self.cog, interaction, self.giveaway_id, g["entries"])
        embed = discord.Embed(title="📋 Participants", description=view.get_page_content(), color=discord.Color.green())
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class Giveaway(commands.GroupCog, name="giveaway"):
    def __init__(self, bot):
        self.bot = bot
        self.giveaways = {}          # Active giveaways
        self.past_giveaways = {}# No file storage
        self.bot.loop.create_task(self.resume_giveaways())

    async def resume_giveaways(self):
        await self.bot.wait_until_ready()
        for gid, data in self.giveaways.items():
            channel = self.bot.get_channel(int(data["channel_id"]))
            if not channel:
                continue
            try:
                message = await channel.fetch_message(int(data["message_id"]))
                view = GiveawayView(self, gid)
                await message.edit(view=view)
                end_time = datetime.fromisoformat(data["end_time"])
                delay = (end_time - datetime.utcnow()).total_seconds()
                if delay > 0:
                    self.bot.loop.create_task(self.delayed_end(gid, delay))
                else:
                    await self.end_giveaway_logic(gid)
            except Exception as e:
                print(f"Failed to resume giveaway {gid}: {e}")

    @app_commands.command(name="start", description="Start a giveaway")
    async def start(self, interaction: discord.Interaction,
                    item: str,
                    winners: int,
                    duration: int,
                    extra_entries: str = None,
                    blacklist_role: discord.Role = None):

        if not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message("❌ You need Manage Roles permission to use this command.", ephemeral=True)

        giveaway_id = str(uuid.uuid4())
        end_time = datetime.utcnow() + timedelta(minutes=duration)

        data = {
            "item": item,
            "winners": winners,
            "channel_id": str(interaction.channel.id),
            "message_id": None,
            "end_time": end_time.isoformat(),
            "host": str(interaction.user.id),
            "entries": {},
            "extra_entries": extra_entries,
            "blacklist_role": str(blacklist_role.id) if blacklist_role else None,
        }

        embed = discord.Embed(
            title="🎉 Giveaway Started!",
            description=f"**Prize:** {item}\n**Winners:** {winners}\n**Ends in:** {duration} minutes",
            color=discord.Color.blurple(),
            timestamp=end_time
        )

        view = GiveawayView(self, giveaway_id)
        msg = await interaction.channel.send(embed=embed, view=view)

        data["message_id"] = str(msg.id)
        self.giveaways[giveaway_id] = data

        await interaction.response.send_message("✅ Giveaway created!", ephemeral=True)
        self.bot.loop.create_task(self.delayed_end(giveaway_id, duration * 60))

    async def handle_entry(self, interaction: discord.Interaction, gid: str):
        g = self.giveaways.get(gid)
        if not g:
            return await interaction.response.send_message("❌ Giveaway not found.", ephemeral=True)

        uid = str(interaction.user.id)
        guild_id = interaction.guild.id
        member = interaction.user

        if g["blacklist_role"] and discord.utils.get(member.roles, id=int(g["blacklist_role"])):
            return await interaction.response.send_message("🚫 You are blacklisted from this giveaway.", ephemeral=True)

        sql_cursor.execute("SELECT * FROM message_stats WHERE user_id = %s AND guild_id = %s", (uid, guild_id))
        sql_cursor.fetchone()  # Not used now but still queried.

        if uid in g["entries"]:
            del g["entries"][uid]
            msg = "❌ You were removed from the giveaway."
        else:
            entries = 1
            if g["extra_entries"]:
                try:
                    mapping = {k: int(v) for k, v in (x.split('=') for x in g["extra_entries"].split(","))}
                    for rid, bonus in mapping.items():
                        if discord.utils.get(member.roles, id=int(rid)):
                            entries += bonus
                except:
                    pass
            g["entries"][uid] = entries
            msg = "✅ You joined the giveaway!"

        await interaction.response.send_message(msg, ephemeral=True)

    async def delayed_end(self, gid: str, delay: float):
        await asyncio.sleep(delay)
        await self.end_giveaway_logic(gid)

    async def end_giveaway_logic(self, gid: str):
        g = self.giveaways.get(gid)
        if not g:
            return

        channel = self.bot.get_channel(int(g["channel_id"]))
        if not channel:
            return

        entries = [uid for uid, count in g["entries"].items() for _ in range(count)]
        if not entries:
            await channel.send("❌ Giveaway ended with no valid entries.")
            del self.giveaways[gid]
            return

        winners = random.sample(entries, min(g["winners"], len(set(entries))))
        mention_str = ", ".join(f"<@{uid}>" for uid in set(winners))

        embed = discord.Embed(
            title="🎉 Giveaway Ended!",
            description=f"**Prize:** {g['item']}\n**Winners:** {mention_str}",
            color=discord.Color.gold()
        )
        await channel.send(embed=embed)

        for uid in set(winners):
            try:
                user = await self.bot.fetch_user(int(uid))
                dm = discord.Embed(
                    title="🎁 You won a giveaway!",
                    description=f"**Prize:** {g['item']}\n**Channel:** {channel.mention}",
                    color=discord.Color.green()
                )
                await user.send(embed=dm)
            except:
                continue
        self.past_giveaways[gid] = g
        del self.giveaways[gid]

    @app_commands.command(name="end")
    async def end(self, interaction: discord.Interaction, message_id: str):
        gid = next((gid for gid, g in self.giveaways.items() if g["message_id"] == message_id), None)
        if not gid:
            return await interaction.response.send_message("Giveaway not found.", ephemeral=True)
        await self.end_giveaway_logic(gid)
        await interaction.response.send_message("✅ Giveaway ended early.", ephemeral=True)

    @app_commands.command(name="cancel")
    async def cancel(self, interaction: discord.Interaction, message_id: str):
        gid = next((gid for gid, g in self.giveaways.items() if g["message_id"] == message_id), None)
        if not gid:
            return await interaction.response.send_message("Giveaway not found.", ephemeral=True)
        del self.giveaways[gid]
        await interaction.response.send_message("❌ Giveaway cancelled.", ephemeral=True)

    @app_commands.command(name="reroll")
    async def reroll(self, interaction: discord.Interaction, message_id: str):
      gid = next(
        (gid for gid, g in {**self.giveaways, **self.past_giveaways}.items() if g["message_id"] == message_id),
        None
    )

      if not gid:
        return await interaction.response.send_message("❌ Giveaway not found.", ephemeral=True)

      g = self.giveaways.get(gid) or self.past_giveaways.get(gid)

      entries = [uid for uid, count in g["entries"].items() for _ in range(count)]
      if not entries:
        return await interaction.response.send_message("❌ No valid entries to reroll.", ephemeral=True)

      winners = random.sample(entries, min(g["winners"], len(set(entries))))
      mention_str = ", ".join(f"<@{uid}>" for uid in set(winners))

      embed = discord.Embed(
        title="🔁 Giveaway Rerolled!",
        description=f"**Prize:** {g['item']}\n**New Winners:** {mention_str}",
        color=discord.Color.purple()
    )

      channel = self.bot.get_channel(int(g["channel_id"]))
      if channel:
        await channel.send(embed=embed)

      await interaction.response.send_message("🔁 Giveaway rerolled!", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Giveaway(bot))
