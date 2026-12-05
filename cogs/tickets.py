import asyncio
import io
import json
from datetime import datetime, timezone

import discord
from discord.ext import commands


def _roles(raw):
    try:
        return json.loads(raw) if raw else []
    except ValueError:
        return []


class TicketModal(discord.ui.Modal):
    def __init__(self, cog, panel_id):
        super().__init__(title="Submit Ticket")
        self.cog = cog
        self.panel_id = panel_id
        self.ign = discord.ui.TextInput(label="In-game Name", max_length=100)
        self.date = discord.ui.TextInput(label="Date", placeholder="YYYY-MM-DD", max_length=20)
        self.mode = discord.ui.TextInput(label="Gamemode", max_length=100)
        self.reason = discord.ui.TextInput(label="Reason", style=discord.TextStyle.paragraph, max_length=1500)
        for item in (self.ign, self.date, self.mode, self.reason):
            self.add_item(item)

    async def on_submit(self, interaction):
        await self.cog.open_ticket(interaction, self.panel_id, {
            "IGN": self.ign.value, "Date": self.date.value, "Gamemode": self.mode.value, "Reason": self.reason.value,
        })


def ticket_controls(closed=False):
    view = discord.ui.View(timeout=None)
    if not closed:
        view.add_item(discord.ui.Button(label="📝 Claim", style=discord.ButtonStyle.primary, custom_id="ticket_claim"))
        view.add_item(discord.ui.Button(label="🔒 Close", style=discord.ButtonStyle.secondary, custom_id="ticket_close"))
    view.add_item(discord.ui.Button(label="📄 Transcript", style=discord.ButtonStyle.success,
                                    custom_id="ticket_transcript"))
    view.add_item(discord.ui.Button(label="🗑️ Delete", style=discord.ButtonStyle.danger, custom_id="ticket_delete"))
    return view


def panel_view(panel_ids):
    view = discord.ui.View(timeout=None)
    for panel_id in panel_ids[:25]:
        view.add_item(discord.ui.Button(label=f"🎫 {panel_id.title()} Ticket"[:80], style=discord.ButtonStyle.blurple,
                                        custom_id=f"open_{panel_id}"))
    return view


class Tickets(commands.Cog):
    category = "Tickets"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ticket_config (
                panel_id VARCHAR(100),
                guild_id BIGINT,
                category_id BIGINT,
                category_name TEXT,
                whitelist_roles TEXT,
                PRIMARY KEY (panel_id, guild_id)
            )
        """)
        cur.execute("""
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
        self.db.commit()

    def _config(self, guild_id, panel_id=None, category_id=None):
        cur = self.db.cursor(dictionary=True)
        if panel_id is not None:
            cur.execute("SELECT * FROM ticket_config WHERE panel_id = %s AND guild_id = %s", (panel_id, guild_id))
        else:
            cur.execute("SELECT * FROM ticket_config WHERE guild_id = %s AND category_id = %s", (guild_id, category_id))
        return cur.fetchone()

    def _ticket(self, channel_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM tickets WHERE channel_id = %s", (channel_id,))
        return cur.fetchone()

    def _is_staff(self, member, config):
        if member.guild_permissions.manage_channels or member.guild_permissions.administrator:
            return True
        allowed = _roles(config["whitelist_roles"]) if config else []
        return any(role.id in allowed for role in member.roles)

    async def open_ticket(self, interaction, panel_id, answers):
        guild = interaction.guild
        config = self._config(guild.id, panel_id=panel_id)
        if config is None:
            return await interaction.response.send_message("❌ This ticket panel isn't configured anymore.",
                                                           ephemeral=True)
        category = guild.get_channel(config["category_id"])
        if not isinstance(category, discord.CategoryChannel):
            category = await guild.create_category(config["category_name"] or panel_id)
            cur = self.db.cursor()
            cur.execute("UPDATE ticket_config SET category_id = %s WHERE panel_id = %s AND guild_id = %s",
                        (category.id, panel_id, guild.id))
            self.db.commit()
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM tickets WHERE user_id = %s AND guild_id = %s AND category_id = %s",
                    (interaction.user.id, guild.id, category.id))
        for existing in cur.fetchall():
            channel = guild.get_channel(existing["channel_id"])
            if channel:
                return await interaction.response.send_message(
                    f"❌ You already have an open ticket here: {channel.mention}", ephemeral=True)
            cur.execute("DELETE FROM tickets WHERE id = %s", (existing["id"],))
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True,
                                                          read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True,
                                                  read_message_history=True),
        }
        for role_id in _roles(config["whitelist_roles"]):
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True,
                                                               read_message_history=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel = await guild.create_text_channel(name=f"ticket-{interaction.user.name}"[:100], category=category,
                                                  overwrites=overwrites)
        cur.execute("INSERT INTO tickets (user_id, channel_id, guild_id, category_id, claimed, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (interaction.user.id, channel.id, guild.id, category.id, False, datetime.now(timezone.utc)))
        self.db.commit()
        embed = discord.Embed(title="🎫 New Ticket", color=discord.Color.green(), timestamp=discord.utils.utcnow(),
                              description="\n".join(f"**{k}**: {v}" for k, v in answers.items()))
        embed.set_footer(text=f"Opened by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await channel.send(content=interaction.user.mention, embed=embed, view=ticket_controls())
        await channel.send("**📢 Please wait while staff reviews your ticket.**\n"
                           "🚫 Do not ping staff. Doing so may result in your ticket being deleted.",
                           allowed_mentions=discord.AllowedMentions.none())
        await interaction.followup.send(f"✅ Ticket created: {channel.mention}", ephemeral=True)

    async def transcript(self, channel):
        lines = []
        counts = {}
        async for m in channel.history(limit=None, oldest_first=True):
            counts[m.author] = counts.get(m.author, 0) + 1
            extra = " ".join(a.url for a in m.attachments)
            lines.append(f"[{m.created_at:%Y-%m-%d %H:%M}] {m.author}: {m.content} {extra}".rstrip())
        return "\n".join(lines), counts

    @commands.Cog.listener()
    async def on_interaction(self, interaction):
        if interaction.type != discord.InteractionType.component or interaction.guild is None:
            return
        custom_id = (interaction.data or {}).get("custom_id", "")
        if custom_id.startswith("open_"):
            return await interaction.response.send_modal(TicketModal(self, custom_id[5:]))
        if not custom_id.startswith("ticket_"):
            return
        ticket = self._ticket(interaction.channel.id)
        if ticket is None:
            return await interaction.response.send_message("❌ This isn't an active ticket.", ephemeral=True)
        config = self._config(interaction.guild.id, category_id=ticket["category_id"])
        if not self._is_staff(interaction.user, config):
            return await interaction.response.send_message("🚫 Only ticket staff can do that.", ephemeral=True)

        if custom_id == "ticket_claim":
            if ticket["claimed"]:
                return await interaction.response.send_message("Already claimed.", ephemeral=True)
            cur = self.db.cursor()
            cur.execute("UPDATE tickets SET claimed = %s WHERE id = %s", (True, ticket["id"]))
            self.db.commit()
            await interaction.response.send_message(f"🔒 Claimed by {interaction.user.mention}")

        elif custom_id == "ticket_close":
            member = interaction.guild.get_member(ticket["user_id"])
            if member:
                await interaction.channel.set_permissions(member, view_channel=True, send_messages=False,
                                                          attach_files=False)
            embed = discord.Embed(title="🔒 Ticket Closed", color=discord.Color.orange(),
                                  description="This ticket is now closed.", timestamp=discord.utils.utcnow())
            embed.set_footer(text=f"Closed by {interaction.user}", icon_url=interaction.user.display_avatar.url)
            await interaction.response.send_message(embed=embed, view=ticket_controls(closed=True))

        elif custom_id == "ticket_delete":
            await interaction.response.send_message("🗑️ Deleting this ticket in 5 seconds.")
            cur = self.db.cursor()
            cur.execute("DELETE FROM tickets WHERE id = %s", (ticket["id"],))
            self.db.commit()
            await asyncio.sleep(5)
            try:
                await interaction.channel.delete(reason=f"Ticket deleted by {interaction.user}")
            except discord.HTTPException:
                pass

        elif custom_id == "ticket_transcript":
            await interaction.response.defer(ephemeral=True, thinking=True)
            text, counts = await self.transcript(interaction.channel)
            guild = interaction.guild
            target = discord.utils.get(guild.text_channels, name="transcripts")
            if target is None:
                overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
                              guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)}
                for role_id in _roles(config["whitelist_roles"] if config else None):
                    role = guild.get_role(role_id)
                    if role:
                        overwrites[role] = discord.PermissionOverwrite(view_channel=True)
                target = await guild.create_text_channel("transcripts", overwrites=overwrites)
            creator = guild.get_member(ticket["user_id"])
            summary = "\n".join(f"• **{u.display_name}**: {n}" for u, n in counts.items()) or "No messages."
            embed = discord.Embed(title="📄 Ticket Transcript", color=discord.Color.teal(),
                                  timestamp=discord.utils.utcnow(),
                                  description=(f"**Creator:** {creator.mention if creator else ticket['user_id']}\n"
                                               f"**Ticket:** `{interaction.channel.name}`\n"
                                               f"**Panel:** `{config['panel_id'] if config else 'unknown'}`\n\n"
                                               f"**Messages:**\n{summary[:3500]}"))
            embed.set_footer(text=f"Closed by {interaction.user}", icon_url=interaction.user.display_avatar.url)
            file = discord.File(io.BytesIO(text.encode("utf-8")), filename=f"transcript-{interaction.channel.name}.txt")
            await target.send(embed=embed, file=file)
            await interaction.followup.send(f"📄 Transcript sent to {target.mention}.", ephemeral=True)

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def setticketpanel(self, ctx, panel_id: str, *, category: discord.CategoryChannel):
        """Create or update a ticket panel that opens tickets in a category."""
        panel_id = panel_id.lower()[:50]
        existing = self._config(ctx.guild.id, panel_id=panel_id)
        cur = self.db.cursor()
        if existing:
            cur.execute("UPDATE ticket_config SET category_id = %s, category_name = %s WHERE panel_id = %s AND guild_id = %s",
                        (category.id, category.name, panel_id, ctx.guild.id))
        else:
            cur.execute("INSERT INTO ticket_config (panel_id, guild_id, category_id, category_name, whitelist_roles) "
                        "VALUES (%s, %s, %s, %s, %s)", (panel_id, ctx.guild.id, category.id, category.name, "[]"))
        self.db.commit()
        await ctx.send(f"✅ Panel `{panel_id}` linked to category **{category.name}**.")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def removeticketpanel(self, ctx, panel_id: str):
        """Delete a ticket panel's configuration."""
        cur = self.db.cursor()
        cur.execute("DELETE FROM ticket_config WHERE panel_id = %s AND guild_id = %s", (panel_id.lower(), ctx.guild.id))
        self.db.commit()
        await ctx.send(f"🗑️ Panel `{panel_id}` removed. Re-send panels with `createticketpanels`.")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def whitelistpanelrole(self, ctx, panel_id: str, *, role: discord.Role):
        """Let a role see and manage tickets from a panel."""
        config = self._config(ctx.guild.id, panel_id=panel_id.lower())
        if not config:
            return await ctx.send("❌ No panel with that ID. Create it with `setticketpanel`.")
        roles = _roles(config["whitelist_roles"])
        if role.id not in roles:
            roles.append(role.id)
        cur = self.db.cursor()
        cur.execute("UPDATE ticket_config SET whitelist_roles = %s WHERE panel_id = %s AND guild_id = %s",
                    (json.dumps(roles), panel_id.lower(), ctx.guild.id))
        self.db.commit()
        await ctx.send(f"✅ {role.name} can now manage `{panel_id}` tickets.")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def resetwhitelist(self, ctx, panel_id: str):
        """Clear the staff roles for a panel."""
        cur = self.db.cursor()
        cur.execute("UPDATE ticket_config SET whitelist_roles = %s WHERE panel_id = %s AND guild_id = %s",
                    ("[]", panel_id.lower(), ctx.guild.id))
        self.db.commit()
        await ctx.send(f"🔁 Whitelist for panel `{panel_id}` has been reset.")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def createticketpanels(self, ctx):
        """Post the buttons members click to open tickets."""
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT panel_id FROM ticket_config WHERE guild_id = %s", (ctx.guild.id,))
        panel_ids = [row["panel_id"] for row in cur.fetchall()]
        if not panel_ids:
            return await ctx.send("❌ No ticket panels configured. Use `setticketpanel` first.")
        embed = discord.Embed(title="🎟️ Support", description="Click a button below to open a ticket.",
                              color=discord.Color.blurple())
        await ctx.send(embed=embed, view=panel_view(panel_ids))

    async def _ticket_staff_only(self, ctx):
        ticket = self._ticket(ctx.channel.id)
        if ticket is None:
            await ctx.send("❌ Use this inside a ticket channel.")
            return False
        return True

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def adduser(self, ctx, member: discord.Member):
        """Add a member to the current ticket."""
        if await self._ticket_staff_only(ctx):
            await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
            await ctx.send(f"✅ {member.mention} added to the ticket.")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def removeuser(self, ctx, member: discord.Member):
        """Remove a member from the current ticket."""
        if await self._ticket_staff_only(ctx):
            await ctx.channel.set_permissions(member, overwrite=None)
            await ctx.send(f"❌ {member.mention} removed from the ticket.")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        cur = self.db.cursor()
        cur.execute("DELETE FROM tickets WHERE channel_id = %s", (channel.id,))
        self.db.commit()


async def setup(bot):
    await bot.add_cog(Tickets(bot))
