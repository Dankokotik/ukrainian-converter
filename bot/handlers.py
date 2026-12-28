import asyncio
import logging
import secrets
import tempfile
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction, ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
)

from bot import downloader, photos, texts
from bot.captions import build_caption
from bot.config import Config
from bot.downloader import Option, VideoInfo
from bot.limits import Limits
from bot.links import SITES, find_url, is_youtube, site_of

log = logging.getLogger(__name__)

CHOICE_LIFETIME = 15 * 60
MAX_CHOICES = 1000
UPLOAD_TIMEOUT = 600
ALBUM_SIZE = 10
BANNER = Path(__file__).parent / "assets" / "banner.jpg"

ERROR_TEXTS = {
    downloader.TooBig: texts.TOO_BIG,
    downloader.Unavailable: texts.UNAVAILABLE,
    downloader.Blocked: texts.BLOCKED,
    downloader.LiveStream: texts.LIVE,
    downloader.NotAVideo: texts.NOT_A_VIDEO,
}


@dataclass(frozen=True)
class Choice:
    """A video waiting for its user to pick a quality."""

    user_id: int
    video: VideoInfo
    created: float


def button_label(option: Option) -> str:
    label = f"{option.quality}p" if option.quality else "Завантажити"
    if option.size:
        label += f" · {max(1, round(option.size / 1_000_000))} МБ"
    return label


def quality_keyboard(key: str, options: list[Option]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=button_label(option), callback_data=f"q:{key}:{index}")
        for index, option in enumerate(options)
    ]
    return _rows(buttons)


def _rows(buttons: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[buttons[i:i + 2] for i in range(0, len(buttons), 2)])


SITES_KEYBOARD = _rows([InlineKeyboardButton(text=site.name, callback_data=f"site:{site.key}") for site in SITES])
BACK_KEYBOARD = _rows([InlineKeyboardButton(text=texts.BACK, callback_data="menu")])
AGAIN_KEYBOARD = _rows([InlineKeyboardButton(text=texts.AGAIN, callback_data="again")])


async def edit(message: Message, text: str, **kwargs) -> None:
    # The user may have deleted the status message; the work goes on regardless.
    with suppress(TelegramAPIError):
        await message.edit_text(text, parse_mode=ParseMode.HTML, **kwargs)


def create_router(config: Config) -> Router:
    router = Router()
    router.message.filter(F.chat.type == ChatType.PRIVATE)
    limits = Limits(config.daily_limit, config.max_parallel + config.max_waiting)
    slots = asyncio.Semaphore(config.max_parallel)
    choices: dict[str, Choice] = {}
    banner: FSInputFile | str = FSInputFile(BANNER)

    def remember(choice: Choice) -> str:
        now = time.monotonic()
        for key in [k for k, c in choices.items() if now - c.created > CHOICE_LIFETIME]:
            del choices[key]
        while len(choices) >= MAX_CHOICES:
            del choices[next(iter(choices))]
        key = secrets.token_urlsafe(8)
        choices[key] = choice
        return key

    def refusal(user_id: int) -> str | None:
        if user_id in limits.active:
            return texts.BUSY
        if limits.daily_reached(user_id):
            return texts.DAILY_LIMIT
        if limits.overloaded():
            return texts.OVERLOADED
        return None

    async def send_menu(message: Message, caption: str) -> None:
        nonlocal banner
        sent = await message.answer_photo(
            banner, caption=caption, parse_mode=ParseMode.HTML, reply_markup=SITES_KEYBOARD
        )
        if sent.photo:
            banner = sent.photo[-1].file_id  # Telegram keeps the picture, no need to upload it again

    async def change_menu(message: Message, text: str, keyboard: InlineKeyboardMarkup) -> None:
        with suppress(TelegramAPIError):
            if message.photo:
                await message.edit_caption(caption=text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
            else:
                await message.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)

    async def send_video(bot: Bot, status: Message, user_id: int, video: VideoInfo, option: Option) -> None:
        with tempfile.TemporaryDirectory(prefix="converter-") as folder:
            await edit(status, texts.DOWNLOADING)
            file = await asyncio.to_thread(downloader.download, video.url, option, Path(folder))
            await edit(status, texts.SENDING)
            with suppress(TelegramAPIError):
                await bot.send_chat_action(status.chat.id, ChatAction.UPLOAD_VIDEO)
            await bot.send_video(
                status.chat.id,
                FSInputFile(file.path, filename="video.mp4"),
                caption=build_caption(video, (await bot.me()).username),
                reply_markup=AGAIN_KEYBOARD,
                width=file.width,
                height=file.height,
                duration=file.duration,
                supports_streaming=True,
                request_timeout=UPLOAD_TIMEOUT,
            )
        limits.count_video(user_id)
        with suppress(TelegramAPIError):
            await status.delete()

    async def send_photos(bot: Bot, status: Message, user_id: int, url: str) -> None:
        chat_id = status.chat.id
        with tempfile.TemporaryDirectory(prefix="converter-") as folder:
            await edit(status, texts.DOWNLOADING_PHOTOS)
            post = await asyncio.to_thread(photos.download_photos, url, Path(folder))
            await edit(status, texts.SENDING)
            caption = build_caption(post, (await bot.me()).username, texts.DONE_PHOTO)
            files = [FSInputFile(path) for path in post.files]
            single = {"caption": caption, "reply_markup": AGAIN_KEYBOARD, "request_timeout": UPLOAD_TIMEOUT}
            if len(files) == 1 and post.files[0].suffix == ".gif":
                await bot.send_animation(chat_id, files[0], **single)
            elif len(files) == 1:
                await bot.send_photo(chat_id, files[0], **single)
            else:
                for start in range(0, len(files), ALBUM_SIZE):
                    album = files[start:start + ALBUM_SIZE]
                    if len(album) == 1:
                        await bot.send_photo(chat_id, album[0], request_timeout=UPLOAD_TIMEOUT)
                    else:
                        await bot.send_media_group(
                            chat_id, [InputMediaPhoto(media=file) for file in album], request_timeout=UPLOAD_TIMEOUT
                        )
                # Albums cannot carry buttons, so the caption follows as its own message.
                await bot.send_message(chat_id, caption, reply_markup=AGAIN_KEYBOARD)
        limits.count_video(user_id)
        with suppress(TelegramAPIError):
            await status.delete()

    async def report(status: Message, error: Exception, url: str) -> None:
        if isinstance(error, downloader.DownloadError):
            log.warning("%s: %s", url, error)
        else:
            log.exception("Unexpected error for %s", url)
        await edit(status, ERROR_TEXTS.get(type(error), texts.FAILED))

    @router.message(CommandStart())
    async def start(message: Message) -> None:
        await send_menu(message, texts.START)

    @router.message(Command("help"))
    async def help_(message: Message) -> None:
        await message.answer(texts.HELP)

    @router.message()
    async def on_link(message: Message, bot: Bot) -> None:
        url = find_url(message.text or message.caption or "")
        if not url:
            await message.answer(texts.NO_LINK, reply_markup=SITES_KEYBOARD)
            return
        if is_youtube(url):
            await message.answer(texts.YOUTUBE)
            return
        site = site_of(url)
        if not site:
            await message.answer(texts.UNSUPPORTED)
            return
        user_id = message.from_user.id
        if reason := refusal(user_id):
            await message.answer(reason)
            return

        limits.active.add(user_id)
        try:
            status = await message.answer(texts.QUEUED if slots.locked() else texts.CHECKING, parse_mode=ParseMode.HTML)
            try:
                async with slots:
                    try:
                        video = await asyncio.to_thread(downloader.probe, url)
                    except downloader.NotAVideo:
                        if site.key not in photos.PHOTO_SITES:
                            raise
                        await send_photos(bot, status, user_id, url)
                        return
                    if len(video.options) == 1:
                        await send_video(bot, status, user_id, video, video.options[0])
                        return
                key = remember(Choice(user_id, video, time.monotonic()))
                await edit(status, texts.CHOOSE, reply_markup=quality_keyboard(key, video.options))
            except downloader.NotAVideo:
                await edit(status, texts.NO_MEDIA if site.key in photos.PHOTO_SITES else texts.NOT_A_VIDEO)
            except Exception as error:
                await report(status, error, url)
        finally:
            limits.active.discard(user_id)

    @router.callback_query(F.data.startswith("site:"))
    async def on_site(query: CallbackQuery) -> None:
        await query.answer()
        site = next((site for site in SITES if query.data == f"site:{site.key}"), None)
        if site and isinstance(query.message, Message):
            text = texts.SITE_CHOSEN.format(
                name=site.name,
                what=texts.WHAT_ANY if site.key in photos.PHOTO_SITES else texts.WHAT_VIDEO,
                hint=texts.HINTS[site.key],
            )
            await change_menu(query.message, text, BACK_KEYBOARD)

    @router.callback_query(F.data == "menu")
    async def on_back(query: CallbackQuery) -> None:
        await query.answer()
        if isinstance(query.message, Message):
            await change_menu(query.message, texts.MENU, SITES_KEYBOARD)

    @router.callback_query(F.data == "again")
    async def on_again(query: CallbackQuery) -> None:
        await query.answer()
        if isinstance(query.message, Message):
            await send_menu(query.message, texts.MENU)

    @router.callback_query(F.data.startswith("q:"))
    async def on_quality(query: CallbackQuery, bot: Bot) -> None:
        _, key, index = query.data.split(":")
        user_id = query.from_user.id
        choice = choices.get(key)
        expired = choice is None or time.monotonic() - choice.created > CHOICE_LIFETIME
        if expired or choice.user_id != user_id or not isinstance(query.message, Message):
            await query.answer(texts.EXPIRED, show_alert=True)
            return
        if reason := refusal(user_id):
            await query.answer(reason, show_alert=True)
            return

        limits.active.add(user_id)
        try:
            del choices[key]
            with suppress(TelegramAPIError):
                await query.answer()
            status = query.message
            if slots.locked():
                await edit(status, texts.QUEUED)
            try:
                async with slots:
                    option = choice.video.options[int(index)]
                    await send_video(bot, status, user_id, choice.video, option)
            except downloader.TooBig:
                await edit(status, texts.TOO_BIG_QUALITY)
            except Exception as error:
                await report(status, error, choice.video.url)
        finally:
            limits.active.discard(user_id)

    return router
