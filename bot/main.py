import asyncio
import logging

from aiogram import Bot, Dispatcher

from bot.config import load_config
from bot.handlers import create_router
from bot.profile import update_profile


async def main() -> None:
    config = load_config()
    bot = Bot(config.token)
    dispatcher = Dispatcher()
    dispatcher.include_router(create_router(config))
    await update_profile(bot)
    logging.info("The bot is running. Press Ctrl+C to stop it.")
    await dispatcher.start_polling(bot, allowed_updates=dispatcher.resolve_used_update_types())


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
