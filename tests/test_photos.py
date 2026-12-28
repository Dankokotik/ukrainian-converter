import functools
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from bot import downloader, photos
from bot.photos import POST_RE


@pytest.mark.parametrize("url", [
    "https://www.tiktok.com/@a.b/photo/72405", "https://www.tiktok.com/@/video/72405",
    "https://www.pinterest.com/pin/123/", "https://uk.pinterest.com/pin/123/sent/?x=1", "https://www.pinterest.co.uk/pin/1/",
])
def test_single_posts(url):
    assert POST_RE.match(url)


@pytest.mark.parametrize("url", [
    "https://www.tiktok.com/@user", "https://www.pinterest.com/user/board/", "https://evil.com/pin/1",
    "https://evil.com/?https://www.pinterest.com/pin/1",
])
def test_profiles_and_boards_are_refused(monkeypatch, url):
    monkeypatch.setattr(downloader, "_next_address", lambda address: None)
    with pytest.raises(downloader.NotAVideo):
        photos.download_photos(url, None)


def test_short_link_is_followed_and_cleaned(monkeypatch):
    hops = {"https://vt.tiktok.com/x/": "https://www.tiktok.com/@a/photo/72405?_r=1"}
    monkeypatch.setattr(downloader, "_next_address", hops.__getitem__)
    monkeypatch.setattr(photos, "fetch", lambda url, folder: url)
    assert photos.download_photos("https://vt.tiktok.com/x/", None) == "https://www.tiktok.com/@a/photo/72405"


@pytest.fixture
def pictures(tmp_path, monkeypatch):
    for name in ("a.jpg", "a.png", "a.webp", "a.gif"):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=64x48:d=1",
                        "-frames:v", "1", tmp_path / name], check=True)
    monkeypatch.setenv("no_proxy", "127.0.0.1")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp_path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.mark.parametrize("name, suffix", [("a.jpg", ".jpg"), ("a.png", ".jpg"), ("a.webp", ".jpg"), ("a.gif", ".gif")])
def test_real_download(pictures, tmp_path, name, suffix):
    folder = tmp_path / "out"
    folder.mkdir()
    post = photos.fetch(f"{pictures}/{name}", folder)
    assert [p.suffix for p in post.files] == [suffix] and post.files[0].stat().st_size > 0


def test_missing_picture(pictures, tmp_path):
    folder = tmp_path / "out"
    folder.mkdir()
    with pytest.raises(downloader.DownloadError):
        photos.fetch(f"{pictures}/none.jpg", folder)


def test_author_and_tags():
    assert photos._author({"user": "olena"}) == "olena"
    assert photos._author({"native_creator": None, "pinner": {"full_name": "Олена", "username": "o"}}) == "Олена"
    assert photos._tags({"hashtags": ["кіт", {"x": 1}]}) == ("кіт",)
