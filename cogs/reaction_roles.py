import json
import re

import discord
from discord.ext import commands

HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")


class ReactionRoles(commands.Cog):
    category = "Roles"

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        cur = self.db.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reaction_roles (
                guild_id BIGINT,
                message_id BIGINT,
                channel_id BIGINT,
                roles_json TEXT,
                PRIMARY KEY (guild_id, message_id)
            )
        """)
        self.db.commit()

    def _panel(self, guild_id, message_id):
        cur = self.db.cursor(dictionary=True)
        cur.execute("SELECT * FROM reaction_roles WHERE guild_id = %s AND message_id = %s", (guild_id, message_id))
        return cur.fetchone()

    def _save_roles(self, guild_id, message_id, roles):
        cur = self.db.cursor()
        cur.execute("UPDATE reaction_roles SET roles_json = %s WHERE guild_id = %s AND message_id = %s",
                    (json.dumps(roles), guild_id, message_id))
        self.db.commit()

    async def _refresh_panel(self, guild, panel, roles):
        channel = guild.get_channel(panel["channel_id"])
        if channel is None:
            return
        try:
            message = await channel.fetch_message(panel["message_id"])
        except discord.HTTPException:
            return
        if not message.embeds or message.author != guild.me:
            return
        embed = message.embeds[0]
        lines = [f"{emoji} → <@&{rid}>" for emoji, rid in roles.items()]
        field = "\n".join(lines) or "No roles yet."
        for i, f in enumerate(embed.fields):
            if f.name == "Roles":
                embed.set_field_at(i, name="Roles", value=field[:1024], inline=False)
                break
        else:
            embed.add_field(name="Roles", value=field[:1024], inline=False)
        await message.edit(embed=embed)

    @commands.command()
    @commands.has_permissions(manage_messages=True)
    async def createembed(self, ctx, hexcolor: str, *, content: str):
        """Post a simple colored embed, e.g. createembed #ffcc00 Hello."""
        if not HEX.match(hexcolor):
            return await ctx.send("❌ Invalid hex format. Use something like `#ffcc00`.")
        await ctx.send(embed=discord.Embed(description=content, color=discord.Color(int(hexcolor.lstrip("#"), 16))))

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True, add_reactions=True)
    async def reactionpanel(self, ctx, channel: discord.TextChannel, *, title: str):
        """Create a reaction-role panel in a channel."""
        embed = discord.Embed(title=title, description="React below to get a role. Remove your reaction to drop it.",
                              color=discord.Color.blurple())
        message = await channel.send(embed=embed)
        cur = self.db.cursor()
        cur.execute("INSERT INTO reaction_roles (guild_id, message_id, channel_id, roles_json) VALUES (%s, %s, %s, %s)",
                    (ctx.guild.id, message.id, channel.id, json.dumps({})))
        self.db.commit()
        await ctx.send(f"✅ Panel created in {channel.mention} (message ID `{message.id}`). "
                       f"Now use `{ctx.clean_prefix}addreactionrole {message.id} <emoji> <role>`.")

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True, add_reactions=True)
    async def addreactionrole(self, ctx, message_id: int, emoji: str, *, role: discord.Role):
        """Link an emoji on a panel to a role."""
        panel = self._panel(ctx.guild.id, message_id)
        if not panel:
            return await ctx.send("❌ Reaction role panel not found. Create one with `reactionpanel`.")
        if role >= ctx.guild.me.top_role or role.managed:
            return await ctx.send("❌ I can't give that role. It is managed or above my highest role.")
        if role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            return await ctx.send("❌ You can't hand out a role equal to or above your own.")
        channel = ctx.guild.get_channel(panel["channel_id"])
        try:
            message = await channel.fetch_message(message_id)
            await message.add_reaction(emoji)
        except discord.HTTPException:
            return await ctx.send("❌ I couldn't react with that emoji. Use a standard emoji or one from this server.")
        roles = json.loads(panel["roles_json"] or "{}")
        roles[str(discord.PartialEmoji.from_str(emoji))] = role.id
        self._save_roles(ctx.guild.id, message_id, roles)
        await self._refresh_panel(ctx.guild, panel, roles)
        await ctx.send(f"✅ Linked {emoji} to {role.mention}.", allowed_mentions=discord.AllowedMentions.none())

    @commands.command()
    @commands.has_permissions(manage_roles=True)
    async def removereactionrole(self, ctx, message_id: int, emoji: str):
        """Unlink an emoji from a panel."""
        panel = self._panel(ctx.guild.id, message_id)
        if not panel:
            return await ctx.send("❌ Reaction role panel not found.")
        roles = json.loads(panel["roles_json"] or "{}")
        key = str(discord.PartialEmoji.from_str(emoji))
        if roles.pop(key, None) is None:
            return await ctx.send("❌ That emoji isn't linked on this panel.")
        self._save_roles(ctx.guild.id, message_id, roles)
        channel = ctx.guild.get_channel(panel["channel_id"])
        try:
            message = await channel.fetch_message(message_id)
            await message.clear_reaction(emoji)
        except discord.HTTPException:
            pass
        await self._refresh_panel(ctx.guild, panel, roles)
        await ctx.send(f"✅ Removed {emoji} from the panel.")

    @commands.command()
    @commands.has_permissions(manage_messages=True)
    async def editreactionembed(self, ctx, message_id: int, *, new_desc: str):
        """Change the description of a panel embed."""
        panel = self._panel(ctx.guild.id, message_id)
        if not panel:
            return await ctx.send("❌ Reaction role panel not found.")
        channel = ctx.guild.get_channel(panel["channel_id"])
        message = await channel.fetch_message(message_id)
        if not message.embeds:
            return await ctx.send("❌ No embed found on that message.")
        embed = message.embeds[0]
        embed.description = new_desc
        await message.edit(embed=embed)
        await ctx.send("✅ Embed updated.")

    async def _toggle(self, payload, add):
        if payload.guild_id is None or payload.user_id == self.bot.user.id:
            return
        panel = self._panel(payload.guild_id, payload.message_id)
        if not panel:
            return
        role_id = json.loads(panel["roles_json"] or "{}").get(str(payload.emoji))
        if not role_id:
            return
        guild = self.bot.get_guild(payload.guild_id)
        member = payload.member if add else None
        member = member or guild.get_member(payload.user_id)
        role = guild.get_role(role_id)
        if member is None or role is None or member.bot:
            return
        try:
            if add and role not in member.roles:
                await member.add_roles(role, reason="Reaction role")
            elif not add and role in member.roles:
                await member.remove_roles(role, reason="Reaction role")
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        await self._toggle(payload, True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload):
        await self._toggle(payload, False)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        if payload.guild_id:
            cur = self.db.cursor()
            cur.execute("DELETE FROM reaction_roles WHERE guild_id = %s AND message_id = %s",
                        (payload.guild_id, payload.message_id))
            self.db.commit()


async def setup(bot):
    await bot.add_cog(ReactionRoles(bot))
