import discord
from discord.ext import commands
import asyncio
import re
from datetime import datetime, timedelta

class PollView(discord.ui.View):
    def __init__(self, options, timeout):
        super().__init__(timeout=timeout)
        self.votes = {option: set() for option in options}
        self.options = options
        self.message = None  # Will be set after sending the embed

        for option in options:
            self.add_item(PollButton(option, self))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        await self.message.edit(view=self)

        results = sorted(self.votes.items(), key=lambda x: len(x[1]), reverse=True)
        desc = "\n".join(
            f"**{opt}** - {len(voters)} vote(s)" for opt, voters in results
        )

        embed = self.message.embeds[0]
        embed.title += " (Closed)"
        embed.description = desc
        embed.color = discord.Color.red()
        await self.message.edit(embed=embed)


class PollButton(discord.ui.Button):
    def __init__(self, label: str, poll_view: PollView):
        super().__init__(label=label, style=discord.ButtonStyle.secondary)
        self.poll_view = poll_view
        self.option = label

    async def callback(self, interaction: discord.Interaction):
        user_id = interaction.user.id

        # Remove user's previous vote
        for voters in self.poll_view.votes.values():
            voters.discard(user_id)

        # Add vote for this option
        self.poll_view.votes[self.option].add(user_id)

        await interaction.response.send_message(
            f"✅ You voted for **{self.option}**.", ephemeral=True
        )


class Polls(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def parse_duration(self, duration_str):
        match = re.match(r"(\d+)([smhd])", duration_str)
        if not match:
            return None
        value, unit = match.groups()
        value = int(value)
        if unit == "s":
            return timedelta(seconds=value)
        if unit == "m":
            return timedelta(minutes=value)
        if unit == "h":
            return timedelta(hours=value)
        if unit == "d":
            return timedelta(days=value)

    @commands.command()
    @commands.has_permissions(manage_messages=True)
    async def poll(self, ctx, question: str, *args):
        if not args:
            return await ctx.send("❌ You must specify poll options.")

        args = list(args)
        duration = timedelta(minutes=1)  # Default duration

        if "--duration" in args:
            i = args.index("--duration")
            if i + 1 < len(args):
                d = self.parse_duration(args[i + 1])
                if d:
                    duration = d
                del args[i:i+2]

        if not (2 <= len(args) <= 25):
            return await ctx.send("❌ You must provide between 2 and 25 options.")

        embed = discord.Embed(
            title=question,
            description="\n".join([f"{i+1}. {opt}" for i, opt in enumerate(args)]),
            color=discord.Color.blurple(),
            timestamp=datetime.utcnow()
        )
        embed.set_footer(text=f"Poll ends in {duration}.")

        view = PollView(args, timeout=duration.total_seconds())
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg  # Save the message for timeout editing

async def setup(bot):
    await bot.add_cog(Polls(bot))
