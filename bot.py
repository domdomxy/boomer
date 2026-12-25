"""Entry point: run with `python bot.py`."""
import asyncio
import os

from dotenv import load_dotenv

from core.bot import Boomer


async def main():
    load_dotenv()
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("DISCORD_TOKEN is missing from .env")

    async with Boomer() as bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
