import discord
from discord.ext import commands

from utils.helpers import format_duration, parse_duration

MAX_POLL = 7 * 86400


def results_text(options, votes):
    total = sum(len(v) for v in votes.values())
    lines = []
    for i, option in enumerate(options, 1):
        count = len(votes[option])
        share = count / total if total else 0
        bar = "█" * round(share * 12) + "░" * (12 - round(share * 12))
        lines.append(f"**{i}. {option}**\n`{bar}` {count} vote(s) ({share:.0%})")
    return "\n".join(lines), total


class PollView(discord.ui.View):
    def __init__(self, question, options, timeout):
        super().__init__(timeout=timeout)
        self.question = question
        self.options = options
        self.votes = {option: set() for option in options}
        self.message = None
        for i, option in enumerate(options):
            self.add_item(PollButton(i, option, self))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message is None:
            return
        text, total = results_text(self.options, self.votes)
        embed = discord.Embed(title=f"📊 {self.question} (Closed)", description=text, color=discord.Color.red())
        if total:
            top = max(len(v) for v in self.votes.values())
            leaders = [o for o, v in self.votes.items() if len(v) == top]
            embed.add_field(name="Result", value=("Tie: " if len(leaders) > 1 else "Winner: ") + ", ".join(leaders))
        embed.set_footer(text=f"{total} total vote(s)")
        try:
            await self.message.edit(embed=embed, view=self)
        except discord.HTTPException:
            pass


class PollButton(discord.ui.Button):
    def __init__(self, index, option, poll_view):
        super().__init__(label=f"{index + 1}. {option}"[:80], style=discord.ButtonStyle.secondary)
        self.poll_view = poll_view
        self.option = option

    async def callback(self, interaction):
        votes = self.poll_view.votes
        user_id = interaction.user.id
        if user_id in votes[self.option]:
            votes[self.option].discard(user_id)
            return await interaction.response.send_message(f"↩️ Removed your vote for **{self.option}**.",
                                                           ephemeral=True)
        for voters in votes.values():
            voters.discard(user_id)
        votes[self.option].add(user_id)
        await interaction.response.send_message(f"✅ You voted for **{self.option}**.", ephemeral=True)


class Polls(commands.Cog):
    category = "Community"

    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    async def poll(self, ctx, question: str, *options: str):
        """Button poll: poll "Question?" opt1 opt2 ... [--duration 2h]."""
        options = list(options)
        seconds = 60
        if "--duration" in options:
            i = options.index("--duration")
            if i + 1 < len(options):
                seconds = parse_duration(options[i + 1]) or seconds
            del options[i:i + 2]
        seconds = min(seconds, MAX_POLL)
        options = list(dict.fromkeys(o.strip() for o in options if o.strip()))
        if not 2 <= len(options) <= 25:
            return await ctx.send("❌ Give between 2 and 25 different options. Wrap multi-word options in quotes.")
        embed = discord.Embed(title=f"📊 {question}"[:256],
                              description="\n".join(f"**{i}.** {o}" for i, o in enumerate(options, 1)),
                              color=discord.Color.blurple())
        end = discord.utils.utcnow().timestamp() + seconds
        embed.add_field(name="Ends", value=f"<t:{int(end)}:R> ({format_duration(seconds)})")
        embed.set_footer(text=f"Poll by {ctx.author.display_name} • click again to remove your vote")
        view = PollView(question, options, timeout=seconds)
        view.message = await ctx.send(embed=embed, view=view)

    @commands.hybrid_command(aliases=["yesno", "qpoll"])
    @commands.guild_only()
    @commands.bot_has_permissions(add_reactions=True)
    async def quickpoll(self, ctx, *, question: str):
        """Yes/no poll using reactions."""
        embed = discord.Embed(title="📊 Quick poll", description=question[:4000], color=discord.Color.blurple())
        embed.set_footer(text=f"Asked by {ctx.author.display_name}")
        message = await ctx.send(embed=embed)
        for emoji in ("👍", "👎", "🤷"):
            await message.add_reaction(emoji)


async def setup(bot):
    await bot.add_cog(Polls(bot))
