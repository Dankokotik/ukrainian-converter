"""The text under a finished video or photo: what it is, who made it, tags and the bot's name."""

import re

from bot import texts
from bot.downloader import Media
from bot.links import site_of

MAX_TEXT = 300
MAX_TAGS = 6
HASHTAG_RE = re.compile(r"#(\w+)")
NOISE_RE = re.compile(r"https?://\S+|#\w+")
# These sites keep the meaning in the title; elsewhere the title is often just "Video by ...".
TITLE_FIRST = ("reddit", "pinterest")


def _clean(text: str) -> str:
    # "@name" would link to an unrelated Telegram user with the same name.
    text = " ".join(NOISE_RE.sub(" ", text).replace("@", "").split())
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT].rsplit(" ", 1)[0] + "…"
    return text


def _tags(media: Media, site_key: str) -> list[str]:
    found = [*media.tags, *HASHTAG_RE.findall(f"{media.title} {media.description}")]
    tags: dict[str, str] = {}
    for tag in found:
        tag = re.sub(r"\W", "", tag)
        if 1 < len(tag) <= 30 and not tag.isdigit():
            tags.setdefault(tag.casefold(), tag)
    tags.pop(site_key, None)
    return [*list(tags.values())[:MAX_TAGS - 1], site_key]


def build_caption(media: Media, bot_name: str, done: str = texts.DONE) -> str:
    site = site_of(media.url)
    site_key = site.key if site else "video"
    title, description = _clean(media.title), _clean(media.description)
    text = title or description if site_key in TITLE_FIRST else description or title
    author = _clean(media.author)
    parts = [
        text,
        f"{texts.AUTHOR}: {author}" if author else "",
        " ".join(f"#{tag}" for tag in _tags(media, site_key)),
        f"{done}\n@{bot_name}",
    ]
    return "\n\n".join(part for part in parts if part)
