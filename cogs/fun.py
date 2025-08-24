import discord
from discord.ext import commands
import random
import asyncio

class FunGames(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_tictactoe = {}

    def make_embed(self, title, description, ctx):
        embed = discord.Embed(
            title=title,
            description=description,
            color=random.randint(0x7000FF, 0xFFFF00)  # Bright color range
        )
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        return embed

    @commands.command()
    async def rps(self, ctx, choice: str):
        options = ["rock", "paper", "scissors"]
        user_choice = choice.lower()
        bot_choice = random.choice(options)
        if user_choice not in options:
            return await ctx.send(embed=self.make_embed("Error", "Choose rock, paper, or scissors!", ctx))
        result = "It's a tie!"
        if (user_choice == "rock" and bot_choice == "scissors") or \
           (user_choice == "paper" and bot_choice == "rock") or \
           (user_choice == "scissors" and bot_choice == "paper"):
            result = "You win!"
        elif user_choice != bot_choice:
            result = "You lose!"
        await ctx.send(embed=self.make_embed("Rock Paper Scissors",
                                             f"You chose **{user_choice}**, I chose **{bot_choice}**.\n**{result}**",
                                             ctx))

    @commands.command()
    async def flip(self, ctx):
        result = 'heads' if random.choice([True, False]) else 'tails'
        await ctx.send(embed=self.make_embed("🪙 Coin Flip", f"It's **{result}**!", ctx))

    @commands.command(name="8ball")
    async def eightball(self, ctx, *, question):
        responses = [
            "Yes.", "No.", "Maybe.", "Definitely.", "I don't think so.", "Absolutely!", "Ask again later."
        ]
        await ctx.send(embed=self.make_embed("🎱 8Ball", random.choice(responses), ctx))

    @commands.command()
    async def triviaship(self, ctx, user1: discord.User, user2: discord.User):
        score = random.randint(0, 100)
        await ctx.send(embed=self.make_embed("💘 Triviaship",
                                             f"{user1.mention} + {user2.mention} = **{score}% compatibility**!",
                                             ctx))

    @commands.command()
    async def mock(self, ctx, *, text):
        mocked = ''.join(c.upper() if i % 2 else c.lower() for i, c in enumerate(text))
        await ctx.send(embed=self.make_embed("🌀 Mocked Text", mocked, ctx))

    @commands.command()
    async def rate(self, ctx, *, thing):
        rating = random.randint(1, 10)
        await ctx.send(embed=self.make_embed("🔢 Rating", f"I'd rate **{thing}** a **{rating}/10**!", ctx))

    @commands.command()
    async def bun(self, ctx, user: discord.User):
        msg = f"Holy cow! {ctx.author.mention} bunned {user.mention}!\n{user.mention} has exactly 5 seconds to bun someone else 🍔"
        await ctx.send(embed=self.make_embed("🍔 Bun Attack!", msg, ctx))

    @commands.command()
    async def tictactoe(self, ctx, opponent: discord.Member):
        if ctx.channel.id in self.active_tictactoe:
            return await ctx.send(embed=self.make_embed("❌ Error", "A game is already in progress in this channel!", ctx))

        board = [":white_large_square:" for _ in range(9)]
        player1 = ctx.author
        player2 = opponent
        turn = player1
        marks = {player1: ":regional_indicator_x:", player2: ":o:"}

        def render():
            return f"{board[0]}{board[1]}{board[2]}\n{board[3]}{board[4]}{board[5]}\n{board[6]}{board[7]}{board[8]}"

        def check_winner(mark):
            combos = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
            return any(board[a] == board[b] == board[c] == mark for a,b,c in combos)

        self.active_tictactoe[ctx.channel.id] = True
        await ctx.send(embed=self.make_embed("🎮 Tic-Tac-Toe",
                                             f"Started between {player1.mention} and {player2.mention}!",
                                             ctx))

        for _ in range(9):
            await ctx.send(embed=self.make_embed(f"{turn.display_name}'s Turn",
                                                 f"{marks[turn]}\n{render()}\nReply with a number (1–9):", ctx))

            def check(msg):
                return msg.author == turn and msg.channel == ctx.channel

            try:
                msg = await self.bot.wait_for("message", timeout=30, check=check)
                pos = int(msg.content) - 1
                if board[pos] != ":white_large_square:":
                    await ctx.send(embed=self.make_embed("❗ Invalid", "Invalid move! Try again.", ctx))
                    continue
                board[pos] = marks[turn]
                if check_winner(marks[turn]):
                    await ctx.send(embed=self.make_embed("🏆 Game Over", f"{render()}\n🎉 {turn.mention} wins!", ctx))
                    break
                turn = player1 if turn == player2 else player2
            except (asyncio.TimeoutError, ValueError, IndexError):
                await ctx.send(embed=self.make_embed("⚠️ Game Over", f"Game ended due to invalid input or timeout.", ctx))
                break
        else:
            await ctx.send(embed=self.make_embed("🤝 Tie", f"{render()}\nIt's a tie!", ctx))
        self.active_tictactoe.pop(ctx.channel.id)

    @commands.command()
    async def typingrace(self, ctx, *, sentence: str):
        if len(sentence) > 250:
            return await ctx.send(embed=self.make_embed("❌ Error", "Text is too long. Max 250 characters.", ctx))

        await ctx.send(embed=self.make_embed("📝 Typing Race", f"Type this as fast as you can:\n`{sentence}`", ctx))

        def check(msg):
            return msg.channel == ctx.channel and msg.content.strip() == sentence

        try:
            msg = await self.bot.wait_for("message", timeout=30.0, check=check)
            await ctx.send(embed=self.make_embed("🏁 Winner", f"{msg.author.mention} won the typing race!", ctx))
        except asyncio.TimeoutError:
            await ctx.send(embed=self.make_embed("⌛ Timeout", "No one completed the race in time.", ctx))

    @commands.command()
    async def slots(self, ctx):
        emojis = ["🍒", "🍋", "🍇", "🍊", "🔔"]
        result = [random.choice(emojis) for _ in range(3)]
        slot_result = f"🎰 {' '.join(result)}"
        if len(set(result)) == 1:
            result_msg = "🎉 Jackpot! You win!"
        elif len(set(result)) == 2:
            result_msg = "✨ Nice! Two matched!"
        else:
            result_msg = "😢 Better luck next time."
        await ctx.send(embed=self.make_embed("🎰 Slot Machine", f"{slot_result}\n{result_msg}", ctx))


async def setup(bot):
    await bot.add_cog(FunGames(bot))
