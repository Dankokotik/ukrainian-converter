import pytest

from bot.links import find_url, is_supported, is_youtube


def test_finds_url_inside_text():
    assert find_url("дивись https://youtu.be/abc, круте!") == "https://youtu.be/abc"
    assert find_url("просто текст") is None


@pytest.mark.parametrize("url", [
    "https://vm.tiktok.com/x/",
    "https://www.tiktok.com/@a/video/1", "https://www.instagram.com/reel/x/",
    "https://fb.watch/x/", "https://m.facebook.com/reel/1", "https://x.com/a/status/1", "https://twitter.com/a/status/1",
    "https://pin.it/x", "https://uk.pinterest.com/pin/1/", "https://www.pinterest.co.uk/pin/1/",
    "https://www.reddit.com/r/a/s/x", "https://v.redd.it/x", "https://t.snapchat.com/x",
])
def test_supported(url):
    assert is_supported(url) and not is_youtube(url)


@pytest.mark.parametrize("url", [
    "https://example.com/", "https://tiktok.com.evil.com/a", "https://nottiktok.com/",
    "http://127.0.0.1/?tiktok.com", "https://tiktok.com@evil.com/", "http://[bad", "https://netflix.com/", "https://pinterest.com.evil.com/", "https://notpinterest.com/",
])
def test_unsupported(url):
    assert not is_supported(url)


@pytest.mark.parametrize("url", ["https://www.youtube.com/watch?v=abc", "https://youtu.be/abc"])
def test_youtube_is_recognised_but_not_supported(url):
    assert is_youtube(url) and not is_supported(url)
