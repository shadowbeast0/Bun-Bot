import discord
from discord.ext import commands
from discord.ui import View, Button, Modal, TextInput
from datetime import datetime
import asyncio
import os
import mysql.connector
import json

# Load env vars
from dotenv import load_dotenv
load_dotenv()

MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_DB = os.getenv("MYSQL_DB")
MYSQL_HOST = os.getenv("MYSQL_HOST")

# Establish MySQL connection
sql_db = mysql.connector.connect(
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    host=MYSQL_HOST,
    database=MYSQL_DB
)
sql_cursor = sql_db.cursor(dictionary=True)


def initialize_ticket_db():
    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS ticket_config (
            panel_id VARCHAR(100),
            guild_id BIGINT,
            category_id BIGINT,
            category_name TEXT,
            whitelist_roles TEXT,
            PRIMARY KEY (panel_id, guild_id)
        )
    """)

    sql_cursor.execute("""
        CREATE TABLE IF NOT EXISTS tickets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT,
            channel_id BIGINT,
            guild_id BIGINT,
            category_id BIGINT,
            claimed BOOLEAN,
            created_at DATETIME
        )
    """)
    sql_db.commit()

class TicketModal(Modal):
    def __init__(self, panel_id, bot):
        super().__init__(title="Submit Ticket")
        self.panel_id = panel_id
        self.bot = bot
        self.add_item(TextInput(label="In-game Name", custom_id="ign", required=True))
        self.add_item(TextInput(label="Date", custom_id="date", placeholder="YYYY-MM-DD", required=True))
        self.add_item(TextInput(label="Gamemode", custom_id="mode", required=True))
        self.add_item(TextInput(label="Reason", custom_id="reason", style=discord.TextStyle.paragraph, required=True))

    async def on_submit(self, interaction: discord.Interaction):
        sql_cursor.execute("SELECT * FROM ticket_config WHERE panel_id = %s AND guild_id = %s", (self.panel_id, interaction.guild.id))
        config = sql_cursor.fetchone()

        category = interaction.guild.get_channel(config["category_id"]) if config else None
        if not category:
            category = await interaction.guild.create_category(config["category_name"] if config else self.panel_id)
            sql_cursor.execute("REPLACE INTO ticket_config (panel_id, guild_id, category_id, category_name) VALUES (%s, %s, %s, %s)",
                               (self.panel_id, interaction.guild.id, category.id, category.name))
            sql_db.commit()

        sql_cursor.execute("SELECT * FROM tickets WHERE user_id = %s AND guild_id = %s AND category_id = %s",
                           (interaction.user.id, interaction.guild.id, category.id))
        existing = sql_cursor.fetchone()

        if existing:
            existing_channel = interaction.guild.get_channel(existing["channel_id"])
            if existing_channel:
                await interaction.response.send_message(
                    f"❌ You already have an open ticket here: {existing_channel.mention}", ephemeral=True
                )
                return
            else:
                sql_cursor.execute("DELETE FROM tickets WHERE id = %s", (existing["id"],))

        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
        }

        if config and config.get("whitelist_roles"):
            for role_id in json.loads(config["whitelist_roles"]):
                role = interaction.guild.get_role(role_id)
                if role:
                    overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)

        ticket_channel = await interaction.guild.create_text_channel(
            name=f"ticket-{interaction.user.name}",
            category=category,
            overwrites=overwrites
        )

        sql_cursor.execute("""
            INSERT INTO tickets (user_id, channel_id, guild_id, category_id, claimed, created_at)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (interaction.user.id, ticket_channel.id, interaction.guild.id, category.id, False, datetime.utcnow()))
        sql_db.commit()

        embed = discord.Embed(
            title="🎫 New Ticket",
            description=f"**IGN**: {self.children[0].value}\n"
                        f"**Date**: {self.children[1].value}\n"
                        f"**Gamemode**: {self.children[2].value}\n"
                        f"**Reason**: {self.children[3].value}",
            color=discord.Color.green(),
            timestamp=datetime.utcnow()
        )
        embed.set_footer(text=f"Opened by {interaction.user}", icon_url=interaction.user.display_avatar.url)

        await ticket_channel.send(content=f"{interaction.user.mention}", embed=embed, view=TicketControls())
        await ticket_channel.send("""
**📢 Please wait while staff reviews your ticket.**
🚫 Do not ping staff. Doing so may result in your ticket being deleted.
""", allowed_mentions=discord.AllowedMentions.none())

        await interaction.response.send_message(f"✅ Ticket created: {ticket_channel.mention}", ephemeral=True)

class TicketControls(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(Button(label="📝 Claim", style=discord.ButtonStyle.primary, custom_id="ticket_claim"))
        self.add_item(Button(label="🔒 Close", style=discord.ButtonStyle.secondary, custom_id="ticket_close"))
        self.add_item(Button(label="🗑️ Delete", style=discord.ButtonStyle.danger, custom_id="ticket_delete"))
        self.add_item(Button(label="📄 Transcript", style=discord.ButtonStyle.success, custom_id="ticket_transcript"))

    async def interaction_check(self, interaction: discord.Interaction):
      sql_cursor.execute("SELECT * FROM tickets WHERE channel_id = %s", (interaction.channel.id,))
      doc = sql_cursor.fetchone()
      if not doc:
        return False
      sql_cursor.execute("SELECT * FROM ticket_config WHERE guild_id = %s AND category_id = %s",
                       (interaction.guild.id, doc["category_id"]))
      config = sql_cursor.fetchone()
      if not config:
        return False
      return any(role.id in json.loads(config.get("whitelist_roles", "[]")) for role in interaction.user.roles)


class TicketPanelView(View):
    def __init__(self, panel_configs: list[dict]):
        super().__init__(timeout=None)
        for config in panel_configs:
            panel_id = config["panel_id"]
            self.add_item(Button(
                label=f"🎫 {panel_id.title()} Ticket",
                style=discord.ButtonStyle.blurple,
                custom_id=f"open_{panel_id}"
            ))

class ClosedTicketControls(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(Button(label="📄 Transcript", style=discord.ButtonStyle.primary, custom_id="ticket_transcript"))
        self.add_item(Button(label="🗑️ Delete", style=discord.ButtonStyle.danger, custom_id="ticket_delete"))

async def ticket_buttons(bot: commands.Bot):
    @bot.event
    async def on_interaction(interaction: discord.Interaction):
        if not interaction.type == discord.InteractionType.component:
            return

        custom_id = interaction.data["custom_id"]

        sql_cursor.execute("SELECT * FROM tickets WHERE channel_id = %s", (interaction.channel.id,))
        doc = sql_cursor.fetchone()

        if doc:
          sql_cursor.execute("SELECT * FROM ticket_config WHERE guild_id = %s AND category_id = %s",
                       (interaction.guild.id, doc["category_id"]))
          config = sql_cursor.fetchone()

          whitelist = json.loads(config.get("whitelist_roles", "[]")) if config else []

          is_creator = interaction.user.id == doc["user_id"]
          is_whitelisted = any(role.id in whitelist for role in interaction.user.roles)

         
        if custom_id.startswith("open_"):
            panel_id = custom_id.split("_", 1)[1]
            return await interaction.response.send_modal(TicketModal(panel_id, bot))

        elif custom_id == "ticket_claim":
          if not is_whitelisted:
            return await interaction.response.send_message("🚫 You don’t have permission to claim this ticket.", ephemeral=True)

          if doc and not doc["claimed"]:
            sql_cursor.execute("UPDATE tickets SET claimed = TRUE WHERE channel_id = %s", (interaction.channel.id,))
            sql_db.commit()
            await interaction.channel.send(f"🔒 Claimed by {interaction.user.mention}")
            await interaction.response.send_message("Ticket claimed.", ephemeral=True)
          else:
            await interaction.response.send_message("Already claimed.", ephemeral=True)


        elif custom_id == "ticket_close":
          if not is_whitelisted:
            return await interaction.response.send_message("🚫 You don’t have permission to close this ticket.", ephemeral=True)
    
          member = interaction.guild.get_member(doc["user_id"])
          await interaction.channel.set_permissions(member, send_messages=False, view_channel=True, attach_files=False)

          embed = discord.Embed(
            title="🔒 Ticket Closed",
            description="This ticket is now closed.\n\n"
                    "**Options:**\n"
                    "📄 Transcript\n"
                    "🗑️ Delete",
            color=discord.Color.orange(),
            timestamp=datetime.utcnow()
            )
          embed.set_footer(text=f"Closed by {interaction.user}", icon_url=interaction.user.display_avatar.url)

          await interaction.response.send_message(embed=embed, view=ClosedTicketControls())



        elif custom_id == "ticket_delete":
          if not is_whitelisted:
            return await interaction.response.send_message("🚫 You don’t have permission to delete this ticket.", ephemeral=True)

          await interaction.response.send_message("🗑️ Ticket will be deleted in 5 seconds.", ephemeral=True)
          await asyncio.sleep(5)
          await interaction.channel.delete()



      
        elif custom_id == "ticket_transcript":
            if not is_whitelisted:
                return await interaction.response.send_message("🚫 You don’t have permission to generate a transcript.", ephemeral=True)

            messages = [msg async for msg in interaction.channel.history(limit=200)]
            messages.reverse()
            content = "\n".join([f"[{m.created_at.strftime('%Y-%m-%d %H:%M')}] {m.author}: {m.content}" for m in messages])
            filename = f"transcript-{interaction.channel.id}.txt"
            with open(filename, "w", encoding="utf-8") as f:
                f.write(content)

            transcript_channel = discord.utils.get(interaction.guild.text_channels, name="transcripts")
            if not transcript_channel:
                transcript_channel = await interaction.guild.create_text_channel("transcripts")

            # Collect message counts per user
            user_message_counts = {}
            for m in messages:
                user_message_counts[m.author] = user_message_counts.get(m.author, 0) + 1

            counts_str = "\n".join([f"• **{user.display_name}**: {count} message(s)" for user, count in user_message_counts.items()])

            # Fetch ticket and panel info
            sql_cursor.execute("SELECT * FROM tickets WHERE channel_id = %s", (interaction.channel.id,))
            ticket_data = sql_cursor.fetchone()

            sql_cursor.execute("SELECT panel_id FROM ticket_config WHERE guild_id = %s AND category_id = %s",
                               (interaction.guild.id, ticket_data["category_id"]))
            panel_row = sql_cursor.fetchone()
            panel_id = panel_row["panel_id"] if panel_row else "Unknown"

            creator = interaction.guild.get_member(ticket_data["user_id"]) if ticket_data else None
            ticket_name = interaction.channel.name

            embed = discord.Embed(
                title="📄 Ticket Transcript",
                description=(
                    f"**Creator:** {creator.mention if creator else 'Unknown'}\n"
                    f"**Ticket Name:** `{ticket_name}`\n"
                    f"**Panel:** `{panel_id}`\n\n"
                    f"**Message Counts:**\n{counts_str or 'No messages recorded.'}"
                ),
                color=discord.Color.teal(),
                timestamp=datetime.utcnow()
            )
            embed.set_footer(text=f"Generated by {interaction.user}", icon_url=interaction.user.display_avatar.url)

            await transcript_channel.send(
                content=f"Transcript for {interaction.channel.mention}:",
                file=discord.File(filename),
                embed=embed
            )
            await interaction.response.send_message("📄 Transcript sent to #transcripts.", ephemeral=True)


@commands.command()
@commands.has_permissions(manage_channels=True)
async def setticketpanel(ctx, panel_id: str, category: discord.CategoryChannel):
    sql_cursor.execute("REPLACE INTO ticket_config (panel_id, guild_id, category_id, category_name) VALUES (%s, %s, %s, %s)",
                       (panel_id, ctx.guild.id, category.id, category.name))
    sql_db.commit()
    await ctx.send(f"✅ Panel `{panel_id}` linked to category: {category.name}")

@commands.command()
@commands.has_permissions(manage_channels=True)
async def whitelistpanelrole(ctx, panel_id: str, role: discord.Role):
    sql_cursor.execute("SELECT whitelist_roles FROM ticket_config WHERE panel_id = %s AND guild_id = %s", (panel_id, ctx.guild.id))
    result = sql_cursor.fetchone()
    roles = []
    if result and result["whitelist_roles"]:
        roles = json.loads(result["whitelist_roles"])
    if role.id not in roles:
        roles.append(role.id)
    sql_cursor.execute("UPDATE ticket_config SET whitelist_roles = %s WHERE panel_id = %s AND guild_id = %s",
                       (json.dumps(roles), panel_id, ctx.guild.id))
    sql_db.commit()
    await ctx.send(f"✅ Whitelisted {role.name} for panel `{panel_id}`")

@commands.command()
async def createticketpanels(ctx):
    sql_cursor.execute("SELECT * FROM ticket_config WHERE guild_id = %s", (ctx.guild.id,))
    panel_configs = [{"panel_id": row["panel_id"], "category_name": row["category_name"]} for row in sql_cursor.fetchall()]
    if not panel_configs:
        return await ctx.send("❌ No ticket panels configured.")
    view = TicketPanelView(panel_configs)
    await ctx.send("🎟️ Click below to open a ticket for the desired panel:", view=view)

@commands.command()
@commands.has_permissions(manage_channels=True)
async def resetwhitelist(ctx, panel_id: str):
    sql_cursor.execute("UPDATE ticket_config SET whitelist_roles = %s WHERE panel_id = %s AND guild_id = %s",
                       (json.dumps([]), panel_id, ctx.guild.id))
    sql_db.commit()
    await ctx.send(f"🔁 Whitelist for panel `{panel_id}` has been reset.")

@commands.command()
@commands.has_permissions(manage_channels=True)
async def adduser(ctx, member: discord.Member):
    await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, attach_files= False)
    await ctx.send(f"✅ {member.mention} added to the ticket.")

@commands.command()
@commands.has_permissions(manage_channels=True)
async def removeuser(ctx, member: discord.Member):
    await ctx.channel.set_permissions(member, overwrite=None)
    await ctx.send(f"❌ {member.mention} removed from the ticket.")

async def setup(bot):
    initialize_ticket_db()  # Ensure ticket-related tables exist

    bot.add_command(setticketpanel)
    bot.add_command(whitelistpanelrole)
    bot.add_command(createticketpanels)
    bot.add_command(adduser)
    bot.add_command(removeuser)
    bot.add_command(resetwhitelist)

    sql_cursor.execute("SELECT panel_id, category_name FROM ticket_config")
    panel_configs = [{"panel_id": row["panel_id"], "category_name": row["category_name"]} for row in sql_cursor.fetchall()]

    if panel_configs:
        bot.add_view(TicketPanelView(panel_configs))

    await ticket_buttons(bot)
