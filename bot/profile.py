"""Sets the bot's avatar and descriptions in Telegram, but only when they have changed."""

import hashlib
import logging
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, FSInputFile, InputProfilePhotoStatic

from bot import texts

log = logging.getLogger(__name__)
AVATAR = Path(__file__).parent / "assets" / "avatar.jpg"
STATE = Path(".profile")


async def update_profile(bot: Bot, state: Path = STATE) -> None:
    content = AVATAR.read_bytes() + "\0".join([texts.DESCRIPTION, texts.SHORT_DESCRIPTION]).encode()
    version = hashlib.sha256(content).hexdigest()
    if state.exists() and state.read_text() == version:
        return
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Обрати сайт"),
            BotCommand(command="help", description="Як користуватися"),
        ])
        await bot.set_my_description(texts.DESCRIPTION)
        await bot.set_my_short_description(texts.SHORT_DESCRIPTION)
        await bot.set_my_profile_photo(InputProfilePhotoStatic(photo=FSInputFile(AVATAR)))
        state.write_text(version)
    except (TelegramAPIError, OSError) as error:
        # The bot works without a new avatar, so try again at the next start.
        log.warning("Profile was not updated: %s", error)
