import discord
from discord.ext import commands

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="/", intents=intents)

@bot.event
async def on_ready():
    print(f"Discord Bot {bot.user} has connected to Discord!")

# Example Command
@bot.command(name="ping")
async def ping(ctx):
    await ctx.send("Pong! D&D Engine is online.")

async def start_bot(token: str):
    await bot.start(token)
