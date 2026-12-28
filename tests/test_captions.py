from bot.captions import build_caption
from bot.downloader import VideoInfo


def caption(url="https://www.tiktok.com/@a/video/1", title="", description="", author="", tags=()):
    return build_caption(VideoInfo(url, title, description, author, tags, []), "my_bot")


def test_full_caption():
    text = "Кіт стрибає @friend #кіт #Cat https://t.co/x"
    assert caption(title=text, description=text, author="@olena", tags=("cat", "fun")) == (
        "Кіт стрибає friend\n\nАвтор: olena\n\n#cat #fun #кіт #tiktok\n\n✅ Відео зроблено\n@my_bot"
    )


def test_nothing_known():
    assert caption() == "#tiktok\n\n✅ Відео зроблено\n@my_bot"


def test_reddit_uses_title():
    result = caption("https://www.reddit.com/r/a/comments/b/c/", title="Заголовок", description="Довгий опис")
    assert result.startswith("Заголовок\n")


def test_long_text_fits_telegram_limit():
    result = caption(description="слово " * 1000, author="а" * 2000, tags=tuple("тег" + "я" * i for i in range(40)))
    assert len(result) <= 1024 and "слово…" in result and result.count("#") == 6
