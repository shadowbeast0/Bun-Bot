import discord
from discord.ext import commands
import asyncio

class Duel(commands.Cog):
    category = "BunWars"

    def __init__(self, bot):
        self.bot = bot
        if not hasattr(self.bot, "duel_requests"):
            self.bot.duel_requests = {}

    @commands.command()
    @commands.guild_only()
    async def duel(self, ctx, opponent: discord.Member):
        """Challenge someone to a duel with your deck."""
        if opponent == ctx.author:
            return await ctx.send("You can't duel yourself.")
        if opponent.bot:
            return await ctx.send("You can't duel a bot.")

        self.bot.duel_requests[opponent.id] = ctx.author.id
        await ctx.send(f"{opponent.mention}, {ctx.author.display_name} has challenged you to a duel! Type `!accept` to proceed.")

    @commands.command()
    @commands.guild_only()
    async def accept(self, ctx):
        """Accept a pending duel challenge."""
        challenger_id = self.bot.duel_requests.get(ctx.author.id)
        if not challenger_id:
            return await ctx.send("You have no pending duel requests.")

        challenger = ctx.guild.get_member(challenger_id)
        if not challenger:
            return await ctx.send("The challenger is no longer in the server.")

        del self.bot.duel_requests[ctx.author.id]
        await self.start_duel(ctx, challenger, ctx.author)

    async def start_duel(self, ctx, player_a, player_b):
        db = self.bot.db
        cursor = db.cursor(dictionary=True)

        def get_deck(user_id):
            cursor.execute("SELECT slot1, slot2, slot3 FROM user_deck WHERE user_id = %s", (user_id,))
            return cursor.fetchone()

        def get_item(item_id):
            cursor.execute("SELECT * FROM loot_items WHERE id = %s", (item_id,))
            return cursor.fetchone()

        deck_a = get_deck(player_a.id)
        deck_b = get_deck(player_b.id)

        def full(deck):
            return deck and all(deck[f"slot{i}"] for i in range(1, 4))

        if not full(deck_a) or not full(deck_b):
            return await ctx.send("Both players need a full deck of 3 items. Use `!setdeck` first.")

        results = []
        a_wins, b_wins = 0, 0

        for i in range(1, 4):
            item_a = get_item(deck_a[f"slot{i}"])
            item_b = get_item(deck_b[f"slot{i}"])
            winner = None

            if item_a and item_b:
                score_a = item_a['attack'] + item_a['defense']
                score_b = item_b['attack'] + item_b['defense']

                if score_a > score_b:
                    a_wins += 1
                    winner = player_a.display_name
                elif score_b > score_a:
                    b_wins += 1
                    winner = player_b.display_name
                else:
                    winner = "Tie"

                results.append((item_a['name'], item_b['name'], winner))

        embed = discord.Embed(title="⚔️ Duel Results", color=discord.Color.blue())
        for idx, (a_name, b_name, winner) in enumerate(results, 1):
            embed.add_field(
                name=f"Round {idx}",
                value=f"**{player_a.display_name}**: {a_name} vs **{player_b.display_name}**: {b_name}\nWinner: **{winner}**",
                inline=False
            )

        if a_wins > b_wins:
            duel_winner = player_a
            duel_loser = player_b
        elif b_wins > a_wins:
            duel_winner = player_b
            duel_loser = player_a
        else:
            embed.add_field(name="Result", value="🤝 It's a draw!", inline=False)
            return await ctx.send(embed=embed)

        
        cursor.execute("""
            INSERT INTO user_data (user_id, kills)
            VALUES (%s, 1)
            ON DUPLICATE KEY UPDATE kills = kills + 1
        """, (duel_winner.id,))
        cursor.execute("""
            INSERT INTO user_data (user_id, deaths)
            VALUES (%s, 1)
            ON DUPLICATE KEY UPDATE deaths = deaths + 1
        """, (duel_loser.id,))

        
        loser_deck = get_deck(duel_loser.id)
        weapon_options = []
        for i in range(1, 4):
            item = get_item(loser_deck[f"slot{i}"])
            if item:
                weapon_options.append((item['id'], item['name']))

        if not weapon_options:
            db.commit()
            embed.add_field(name="🏆 Winner", value=duel_winner.mention, inline=False)
            return await ctx.send(embed=embed)

        desc = "\n".join([f"{idx+1}. {name}" for idx, (_, name) in enumerate(weapon_options)])
        embed.add_field(
            name=f"{duel_winner.display_name}, choose a weapon to steal:",
            value=desc,
            inline=False
        )
        await ctx.send(embed=embed)

        def check(m):
            return (
                m.author.id == duel_winner.id and
                m.channel == ctx.channel and
                m.content.isdigit() and
                1 <= int(m.content) <= len(weapon_options)
            )

        try:
            msg = await self.bot.wait_for('message', check=check, timeout=30.0)
            chosen_index = int(msg.content) - 1
            item_id, item_name = weapon_options[chosen_index]

            
            cursor.execute("SELECT count FROM user_inventory WHERE user_id = %s AND item_id = %s", (duel_loser.id, item_id))
            record = cursor.fetchone()

            if not record:
                db.commit()
                return await ctx.send(f"{duel_loser.mention} no longer owns **{item_name}**, so nothing was stolen.")
            if record:
                if record['count'] > 1:
                    cursor.execute("UPDATE user_inventory SET count = count - 1 WHERE user_id = %s AND item_id = %s", (duel_loser.id, item_id))
                else:
                    cursor.execute("DELETE FROM user_inventory WHERE user_id = %s AND item_id = %s", (duel_loser.id, item_id))

                
                cursor.execute("""
                    UPDATE user_deck SET
                        slot1 = NULLIF(slot1, %s),
                        slot2 = NULLIF(slot2, %s),
                        slot3 = NULLIF(slot3, %s)
                    WHERE user_id = %s
                """, (item_id, item_id, item_id, duel_loser.id))

            
            cursor.execute("""
                INSERT INTO user_inventory (user_id, item_id, count)
                VALUES (%s, %s, 1)
                ON DUPLICATE KEY UPDATE count = count + 1
            """, (duel_winner.id, item_id))

            embed2 = discord.Embed(
                title="🏆 Weapon Stolen",
                description=f"{duel_winner.mention} stole **{item_name}** from {duel_loser.mention}!",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed2)
        except asyncio.TimeoutError:
            await ctx.send(f"{duel_winner.mention}, you took too long to respond. No weapon stolen.")

        db.commit()

async def setup(bot):
    await bot.add_cog(Duel(bot))
