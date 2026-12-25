import asyncio
import os
import uvicorn
from pathlib import Path
from dotenv import load_dotenv

# Load .env BEFORE importing routes — routes.py instantiates ModelRouter and
# neo_driver at module level, so env vars must be set first.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from api.routes import app as fastapi_app
from bot.bot import bot, start_bot

async def start_api_server():
    config = uvicorn.Config(fastapi_app, host="0.0.0.0", port=8000, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()

async def main():
    print("Starting D&D Engine...")
    # Start both FastAPI and Discord Bot asynchronously
    # If Discord token is empty, warn and only run FastAPI
    discord_token = os.getenv("DISCORD_BOT_TOKEN")
    
    tasks = [start_api_server()]
    
    if discord_token and discord_token != "your_bot_token_here":
        tasks.append(start_bot(discord_token))
    else:
        print("WARNING: DISCORD_BOT_TOKEN not set properly in .env. Running FastAPI only.")
        
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    asyncio.run(main())
