import asyncio
import datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery, DeleteMessage, EditMessageCaption, EditMessageText, GetMe, SendAnimation, SendMediaGroup, SendMessage, SendPhoto, SendVideo,
    SetMyProfilePhoto,
)
from aiogram.types import CallbackQuery, Chat, Message, PhotoSize, Update, User

from bot import downloader, handlers, photos, texts
from bot.config import Config
from bot.profile import update_profile
from bot.downloader import Option, VideoFile, VideoInfo

LINK = "https://www.tiktok.com/@a/video/1"
PHOTO = [PhotoSize(file_id="banner-id", file_unique_id="u", width=1, height=1)]
TWO = [Option(720, "a", 24_000_000), Option(360, "b", None)]


def video(title, options):
    return VideoInfo(LINK, title, "", "Автор", ("кіт",), options)


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="B", username="my_bot")
        if isinstance(method, SendPhoto):
            return Message(message_id=98, date=datetime.datetime.now(), chat=Chat(id=1, type="private"), photo=PHOTO).as_(bot)
        if isinstance(method, (SendMessage, SendVideo, EditMessageText)):
            return Message(message_id=99, date=datetime.datetime.now(), chat=Chat(id=1, type="private")).as_(bot)
        return True

    async def stream_content(self, *args, **kwargs):
        yield b""

    async def close(self):
        pass


class Env:
    def __init__(self, **config):
        self.session = FakeSession()
        self.bot = Bot("1:token", session=self.session)
        self.dispatcher = Dispatcher()
        self.dispatcher.include_router(handlers.create_router(Config(token="1:token", **config)))

    async def say(self, text, user=1, chat="private"):
        message = Message(message_id=1, date=datetime.datetime.now(), chat=Chat(id=user, type=chat),
                          from_user=User(id=user, is_bot=False, first_name="A"), text=text)
        await self.dispatcher.feed_update(self.bot, Update(update_id=1, message=message))

    async def press(self, data, user=1, photo=None):
        message = Message(message_id=99, date=datetime.datetime.now(), chat=Chat(id=1, type="private"), photo=photo)
        query = CallbackQuery(id="1", from_user=User(id=user, is_bot=False, first_name="A"),
                              chat_instance="1", message=message, data=data)
        await self.dispatcher.feed_update(self.bot, Update(update_id=2, callback_query=query))

    def of(self, kind):
        return [c for c in self.session.calls if isinstance(c, kind)]

    def buttons(self):
        rows = self.of(EditMessageText)[-1].reply_markup.inline_keyboard
        return [button for row in rows for button in row]


@pytest.fixture
def downloads(monkeypatch, tmp_path):
    made = []

    def download(url, option, folder):
        path = folder / "video.mp4"
        path.write_bytes(b"x")
        made.append((option, path))
        return VideoFile(path, 1280, 720, 5)

    monkeypatch.setattr(downloader, "probe", lambda url: video("Назва", TWO))
    monkeypatch.setattr(downloader, "download", download)
    return made


@pytest.mark.parametrize("text, answer", [
    ("/help", texts.HELP), ("привіт", texts.NO_LINK),
    ("https://example.com/a", texts.UNSUPPORTED), ("https://youtu.be/abc", texts.YOUTUBE),
])
async def test_simple_answers(text, answer):
    env = Env()
    await env.say(text)
    assert [c.text for c in env.of(SendMessage)] == [answer]


async def test_choose_quality_and_get_video(downloads):
    env = Env()
    await env.say(LINK)
    assert [b.text for b in env.buttons()] == ["720p · 24 МБ", "360p"]
    data = env.buttons()[1].callback_data
    await env.press(data)
    sent = env.of(SendVideo)[0]
    assert sent.caption == "Назва\n\nАвтор: Автор\n\n#кіт #tiktok\n\n✅ Відео зроблено\n@my_bot"
    assert sent.supports_streaming
    assert downloads[0][0] == TWO[1]
    assert not downloads[0][1].exists()
    assert env.of(DeleteMessage)
    await env.press(data)
    assert env.of(AnswerCallbackQuery)[-1].text == texts.EXPIRED
    assert len(env.of(SendVideo)) == 1


async def test_single_quality_is_sent_at_once(downloads, monkeypatch):
    monkeypatch.setattr(downloader, "probe", lambda url: video("", TWO[:1]))
    env = Env()
    await env.say(LINK)
    assert len(env.of(SendVideo)) == 1


async def test_someone_elses_button_is_refused(downloads):
    env = Env()
    await env.say(LINK)
    await env.press(env.buttons()[0].callback_data, user=2)
    assert env.of(AnswerCallbackQuery)[-1].text == texts.EXPIRED


@pytest.mark.parametrize("error, answer", [
    (downloader.Blocked("x"), texts.BLOCKED), (downloader.Unavailable("x"), texts.UNAVAILABLE),
    (downloader.TooBig("x"), texts.TOO_BIG), (RuntimeError("x"), texts.FAILED),
])
async def test_errors_are_explained_and_do_not_block_the_user(monkeypatch, error, answer):
    def probe(url):
        raise error

    monkeypatch.setattr(downloader, "probe", probe)
    env = Env()
    for _ in range(2):
        await env.say(LINK)
    assert [c.text for c in env.of(EditMessageText)] == [answer, answer]


async def test_daily_limit(downloads, monkeypatch):
    monkeypatch.setattr(downloader, "probe", lambda url: video("", TWO[:1]))
    env = Env(daily_limit=1)
    await env.say(LINK)
    await env.say(LINK)
    assert env.of(SendMessage)[-1].text == texts.DAILY_LIMIT


async def test_second_link_while_busy(downloads, monkeypatch):
    import threading
    release = threading.Event()

    def probe(url):
        release.wait(5)
        return video("", TWO)

    monkeypatch.setattr(downloader, "probe", probe)
    env = Env()
    first = asyncio.create_task(env.say(LINK))
    await asyncio.sleep(0.1)
    await env.say(LINK)
    assert env.of(SendMessage)[-1].text == texts.BUSY
    release.set()
    await first


async def test_groups_are_ignored(downloads):
    env = Env()
    await env.say(LINK, chat="group")
    assert not env.session.calls


async def test_start_menu_and_site_choice():
    env = Env()
    await env.say("/start")
    first = env.of(SendPhoto)[0]
    names = [b.text for row in first.reply_markup.inline_keyboard for b in row]
    assert first.caption == texts.START and names[:2] == ["TikTok", "Instagram"] and len(names) == 7

    await env.press("site:instagram", photo=PHOTO)
    chosen = env.of(EditMessageCaption)[-1]
    assert "Instagram" in chosen.caption and texts.HINTS["instagram"] in chosen.caption
    await env.press("menu", photo=PHOTO)
    assert env.of(EditMessageCaption)[-1].caption == texts.MENU
    await env.press("site:reddit")
    assert "Reddit" in env.of(EditMessageText)[-1].text

    await env.press("again")
    assert env.of(SendPhoto)[1].photo == "banner-id"


def test_every_site_has_a_hint():
    assert set(texts.HINTS) == {site.key for site in handlers.SITES}


async def test_profile_is_set_once(tmp_path):
    env = Env()
    for _ in range(2):
        await update_profile(env.bot, tmp_path / "state")
    assert len(env.of(SetMyProfilePhoto)) == 1
    assert len(texts.SHORT_DESCRIPTION) <= 120 and len(texts.DESCRIPTION) <= 512
    assert len(texts.START) <= 1024


@pytest.mark.parametrize("names, albums, singles", [
    (["1.jpg"], [], 1), (["1.jpg", "2.jpg"], [2], 0), ([f"{i}.jpg" for i in range(11)], [10], 1),
])
async def test_photo_post_is_recognised_automatically(monkeypatch, names, albums, singles):
    def probe(url):
        raise downloader.NotAVideo(url)

    monkeypatch.setattr(downloader, "probe", probe)
    monkeypatch.setattr(photos, "download_photos", lambda url, folder: photos.PhotoPost(
        LINK, "Кіт", "", "olena", (), [folder / name for name in names]))
    env = Env()
    await env.say(LINK)
    assert [len(c.media) for c in env.of(SendMediaGroup)] == albums
    assert len(env.of(SendPhoto)) == singles
    last = (env.of(SendMessage) if albums else env.of(SendPhoto))[-1]
    text = last.text if albums else last.caption
    assert text == "Кіт\n\nАвтор: olena\n\n#tiktok\n\n✅ Фото зроблено\n@my_bot"
    assert last.reply_markup == handlers.AGAIN_KEYBOARD


async def test_gif_and_nothing_found(monkeypatch):
    def nothing(*args):
        raise downloader.NotAVideo("x")

    monkeypatch.setattr(downloader, "probe", nothing)
    monkeypatch.setattr(photos, "download_photos", lambda url, folder: photos.PhotoPost(
        LINK, "", "", "", (), [folder / "1.gif"]))
    env = Env()
    await env.say(LINK)
    assert len(env.of(SendAnimation)) == 1
    monkeypatch.setattr(photos, "download_photos", nothing)
    await env.say(LINK)
    assert env.of(EditMessageText)[-1].text == texts.NO_MEDIA
    await env.say("https://www.instagram.com/p/x/")
    assert env.of(EditMessageText)[-1].text == texts.NOT_A_VIDEO
