import functools
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
import yt_dlp

from bot import downloader
from bot.downloader import Option, build_options, classify


def video(id_, height, vcodec="avc1.64", acodec="none", tbr=1000, **extra):
    return {"format_id": id_, "width": height * 16 // 9, "height": height,
            "vcodec": vcodec, "acodec": acodec, "tbr": tbr, **extra}


def audio(id_, acodec="mp4a.40.2", abr=128, **extra):
    return {"format_id": id_, "vcodec": "none", "acodec": acodec, "abr": abr, "tbr": abr, **extra}


def test_prefers_h264_and_adds_original_audio():
    info = {"duration": 80, "formats": [
        audio("dub", abr=256, language_preference=-1), audio("orig", language_preference=10),
        audio("surround", abr=384, language_preference=10, audio_channels=6),
        audio("opus", "opus", 160, language_preference=10),
        video("vp9", 720, "vp9", tbr=9000), video("avc", 720), video("4k", 2160), video("360", 360, acodec="mp4a"),
    ]}
    assert [(o.quality, o.format_spec) for o in build_options(info)] == [(720, "avc+orig"), (360, "360")]
    assert build_options(info)[0].size == (1000 + 128) * 1000 // 8 * 80


def test_vertical_video_uses_smaller_side():
    info = {"formats": [{"format_id": "a", "width": 1080, "height": 1920, "vcodec": "h264", "acodec": "aac"}]}
    assert build_options(info)[0].quality == 1080


def test_skips_watermark_drm_and_unknown_size_when_better_exists():
    info = {"formats": [
        video("wm", 720, format_note="watermarked"), video("drm", 480, has_drm=True),
        {"format_id": "plain", "vcodec": None}, video("ok", 360),
    ]}
    assert [o.format_spec for o in build_options(info)] == ["ok"]


def test_keeps_format_without_dimensions_when_it_is_the_only_one():
    assert build_options({"formats": [{"format_id": "0"}]}) == [Option(None, "0", None)]


@pytest.mark.parametrize("message, kind", [
    ("Sign in to confirm you're not a bot", downloader.Blocked),
    ("HTTP Error 403: Forbidden", downloader.Blocked),
    ("Private video. Sign in", downloader.Unavailable),
    ("There is no video in this post", downloader.NotAVideo),
    ("[TikTok] 7403429404: something odd", downloader.DownloadError),
    ("No video could be found in this tweet", downloader.NotAVideo),
    ("Account authentication is required", downloader.Blocked),
    ("NSFW tweet requires authentication", downloader.Unavailable),
    ("something odd", downloader.DownloadError),
])
def test_classify(message, kind):
    assert type(classify(message)) is kind


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """A local site with a DASH video whose picture and sound are separate."""
    folder = tmp_path_factory.mktemp("site")
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=4",
        "-f", "lavfi", "-i", "sine=d=4", "-map", "0:v", "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-s:v:1", "426x240", "-c:a", "aac",
        "-f", "dash", str(folder / "video.mpd"),
    ], check=True)

    class Handler(SimpleHTTPRequestHandler):
        extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mpd": "application/dash+xml"}

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/video.mpd"
    server.shutdown()


@pytest.fixture
def generic_allowed(monkeypatch):
    monkeypatch.setattr(downloader, "ALLOWED_EXTRACTORS", ["generic"])
    monkeypatch.setenv("no_proxy", "127.0.0.1")


def test_downloads_chosen_quality_as_mp4(site, generic_allowed, tmp_path):
    info = downloader.probe(site)
    assert [o.quality for o in info.options] == [360, 240]
    result = downloader.download(site, info.options[1], tmp_path)
    streams = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,height", "-of", "csv=p=0", result.path],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    assert result.path.suffix == ".mp4"
    assert (result.width, result.height) == (426, 240)
    assert streams == ["h264,240", "aac"]


def test_stops_when_file_is_too_big(site, generic_allowed, tmp_path, monkeypatch):
    option = downloader.probe(site).options[0]
    monkeypatch.setattr(downloader, "MAX_BYTES", 5000)
    with pytest.raises(downloader.TooBig):
        downloader.download(site, option, tmp_path)


def test_other_sites_are_refused(site):
    with pytest.raises(downloader.DownloadError):
        downloader.probe(site)


@pytest.mark.parametrize("url", [
    "https://vm.tiktok.com/ZMabcdef/",
    "https://www.tiktok.com/@user/video/7000000000000000000", "https://www.instagram.com/reel/Cabcdefghij/",
    "https://www.instagram.com/p/Cabcdefghij/", "https://www.facebook.com/reel/1195289147628387",
    "https://www.facebook.com/watch/?v=647537299265662", "https://x.com/a/status/1577855540407197696",
    "https://uk.pinterest.com/pin/664281013778109217/", "https://www.reddit.com/r/videos/comments/6rrwyj/title/",
    "https://www.snapchat.com/spotlight/W7_EDlXWTBiXAEEniNoMPwAAY",
])
def test_real_links_have_an_allowed_extractor(url):
    with yt_dlp.YoutubeDL(downloader._ydl_options()) as ydl:
        assert any(ie.suitable(url) for ie in ydl._ies.values())


FB, REDDIT = "https://www.facebook.com/reel/1195289147628387", "https://www.reddit.com/r/videos/comments/6rrwyj/t/"


@pytest.mark.parametrize("url, hops, result", [
    (FB, {}, FB),
    ("https://fb.watch/a/", {"https://fb.watch/a/": FB}, FB),
    ("https://v.redd.it/a", {"https://v.redd.it/a": "https://www.reddit.com/video/a",
                             "https://www.reddit.com/video/a": REDDIT}, REDDIT),
    ("https://www.snapchat.com/@user/spotlight/W7_abc", {}, "https://www.snapchat.com/spotlight/W7_abc"),
])
def test_short_links_are_followed(monkeypatch, url, hops, result):
    monkeypatch.setattr(downloader, "_next_address", hops.__getitem__)
    assert downloader.resolve(url) == result


@pytest.mark.parametrize("target", [
    None, "http://127.0.0.1/admin", "http://169.254.169.254/", "https://evil.com/", "https://pin.it/a",
])
def test_short_links_cannot_leave_supported_sites_or_loop(monkeypatch, target):
    asked = []
    monkeypatch.setattr(downloader, "_next_address", lambda url: asked.append(url) or target)
    with pytest.raises(downloader.NotAVideo):
        downloader.resolve("https://pin.it/a")
    assert set(asked) == {"https://pin.it/a"} and len(asked) <= 6


def test_next_address_reads_redirect_without_following_it(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302 if self.path == "/go" else 200)
            if self.path == "/go":
                self.send_header("Location", "/there")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    assert downloader._next_address(base + "/go") == base + "/there"
    assert downloader._next_address(base + "/there") is None
    server.shutdown()


def test_first_video_of_a_post_with_several():
    assert downloader._single_video({"_type": "playlist", "entries": [None, {"id": "a"}]}, "u") == {"id": "a"}
    with pytest.raises(downloader.NotAVideo):
        downloader._single_video({"_type": "playlist", "entries": []}, "u")
