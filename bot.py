import discord
from discord import app_commands
import sqlite3
import random
import os
from datetime import datetime, timedelta

# ================== CONFIG ==================
TOKEN = os.environ.get("TOKEN")

if not TOKEN:
    print("❌ TOKEN non trovato nelle variabili d'ambiente!")
    exit(1)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

# ================== DATABASE ==================
conn = sqlite3.connect('rdr2_economy.db')
c = conn.cursor()

c.execute('''CREATE TABLE IF NOT EXISTS users 
             (user_id INTEGER PRIMARY KEY, dollars INTEGER DEFAULT 0, 
              tokens INTEGER DEFAULT 0, last_daily TEXT)''')

c.execute('''CREATE TABLE IF NOT EXISTS jackpot 
             (id INTEGER PRIMARY KEY CHECK (id=1), 
              jackpot_number INTEGER, total_bets INTEGER DEFAULT 0)''')

c.execute("INSERT OR IGNORE INTO jackpot (id, jackpot_number, total_bets) VALUES (1, 7, 0)")
conn.commit()

# ================== FUNZIONI ==================
def get_user(user_id):
    c.execute("SELECT dollars, tokens FROM users WHERE user_id=?", (user_id,))
    result = c.fetchone()
    if not result:
        c.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()
        return 0, 0
    return result[0], result[1]

def add_dollars(user_id, amount):
    c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    c.execute("UPDATE users SET dollars = dollars + ? WHERE user_id=?", (amount, user_id))
    conn.commit()

def add_tokens(user_id, amount):
    c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    c.execute("UPDATE users SET tokens = tokens + ? WHERE user_id=?", (amount, user_id))
    conn.commit()

def update_jackpot():
    c.execute("SELECT jackpot_number, total_bets FROM jackpot WHERE id=1")
    current = c.fetchone()
    new_total = current[1] + 1
    
    if new_total % 10 == 0:
        new_jackpot = random.randint(1, 20)
        c.execute("UPDATE jackpot SET jackpot_number=?, total_bets=? WHERE id=1", (new_jackpot, new_total))
        return new_jackpot
    else:
        c.execute("UPDATE jackpot SET total_bets=? WHERE id=1", (new_total,))
        return current[0]

# ================== EVENTI ==================
@bot.event
async def on_ready():
    await tree.sync()
    print(f'✅ Bot RDR2 RP avviato correttamente come {bot.user}')

# ================== COMANDI ==================
@tree.command(name="balance", description="Mostra il tuo saldo")
async def balance(interaction: discord.Interaction):
    dollars, tokens = get_user(interaction.user.id)
    await interaction.response.send_message(f"**{interaction.user.display_name}**\n💵 Dollari: **{dollars}**\n🎟️ Token: **{tokens}**")

@tree.command(name="daily", description="Ritira il bonus giornaliero")
async def daily(interaction: discord.Interaction):
    user_id = interaction.user.id
    c.execute("SELECT last_daily FROM users WHERE user_id=?", (user_id,))
    result = c.fetchone()
    
    if result and result[0]:
        last = datetime.fromisoformat(result[0])
        if datetime.now() - last < timedelta(days=1):
            return await interaction.response.send_message("❌ Hai già ritirato il daily oggi!")
    
    reward = random.randint(120, 250)
    add_dollars(user_id, reward)
    c.execute("UPDATE users SET last_daily=? WHERE user_id=?", (datetime.now().isoformat(), user_id))
    conn.commit()
    await interaction.response.send_message(f"🎉 **Daily ritirato!** +**{reward} 💵**")

@tree.command(name="buy", description="Compra Token (10💵 = 1 Token)")
@app_commands.describe(quantità="Quanti token vuoi comprare")
async def buy(interaction: discord.Interaction, quantità: int):
    if quantità < 1:
        return await interaction.response.send_message("❌ La quantità deve essere maggiore di 0!")
    
    dollars, _ = get_user(interaction.user.id)
    costo = quantità * 10
    if dollars < costo:
        return await interaction.response.send_message(f"❌ Ti servono **{costo} 💵** per comprare {quantità} Token!")
    
    add_dollars(interaction.user.id, -costo)
    add_tokens(interaction.user.id, quantità)
    await interaction.response.send_message(f"✅ Hai comprato **{quantità} 🎟️** per **{costo} 💵**!")

@tree.command(name="bet", description="Scommetti su un numero (1-20)")
@app_commands.describe(numero="Numero su cui puntare", quantità="Token da puntare")
async def bet(interaction: discord.Interaction, numero: int, quantità: int):
    if not (1 <= numero <= 20) or quantità < 1:
        return await interaction.response.send_message("❌ Usa un numero tra 1 e 20 e almeno 1 Token!")

    _, tokens = get_user(interaction.user.id)
    if tokens < quantità:
        return await interaction.response.send_message(f"❌ Hai solo **{tokens} Token**!")

    jackpot_number = update_jackpot()
    winning_numbers = random.sample(range(1, 21), 3)
    is_jackpot = numero == jackpot_number
    is_win = numero in winning_numbers

    add_tokens(interaction.user.id, -quantità)

    embed = discord.Embed(title="🎰 Scommessa RDR2", color=0xFFD700 if is_jackpot else (0x00ff00 if is_win else 0xff0000))

    if is_jackpot:
        vincita = quantità * 10
        add_dollars(interaction.user.id, vincita)
        embed.description = f"**JACKPOT!** 🎉 Il numero **{numero}** era il Jackpot!"
        embed.add_field(name="Vincita", value=f"+ **{vincita} 💵** (x10)", inline=False)
    elif is_win:
        vincita = quantità * 2
        add_dollars(interaction.user.id, vincita)
        embed.description = f"**Vittoria!** Il numero **{numero}** era vincente."
        embed.add_field(name="Vincita", value=f"+ **{vincita} 💵** (x2)", inline=False)
    else:
        embed.description = f"**Perso...** Il numero **{numero}** non era vincente."

    embed.add_field(name="Puntata", value=f"{quantità} Token sul numero **{numero}**", inline=False)
    embed.add_field(name="Numeri Vincenti", value=str(sorted(winning_numbers)), inline=True)
    embed.add_field(name="Jackpot", value=f"**{jackpot_number}**", inline=True)

    await interaction.response.send_message(embed=embed)

@tree.command(name="give", description="Dai soldi o token (solo Admin)")
async def give(interaction: discord.Interaction, membro: discord.Member, dollari: int = 0, token: int = 0):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Solo gli amministratori possono usare questo comando!", ephemeral=True)
    
    if dollari > 0:
        add_dollars(membro.id, dollari)
    if token > 0:
        add_tokens(membro.id, token)
    
    await interaction.response.send_message(f"✅ Consegnato a {membro.mention}!")

bot.run(MTUyMzk4NTYyOTkyOTY3MjcwNA.GrnciA.ThRI-pHzLcTUsKOjTv5RFnLg99wuShAVX7nrmU)
