import re
from dataclasses import dataclass
from urllib.parse import urlsplit

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
YOUTUBE = ("youtube.com", "youtu.be")
PINTEREST_RE = re.compile(r"(?:^|\.)pinterest\.(?:com|[a-z]{2}|com?\.[a-z]{2})$")


@dataclass(frozen=True)
class Site:
    key: str
    name: str
    hosts: tuple[str, ...]


SITES = (
    Site("tiktok", "TikTok", ("tiktok.com",)),
    Site("instagram", "Instagram", ("instagram.com",)),
    Site("facebook", "Facebook", ("facebook.com", "fb.watch")),
    Site("twitter", "X (Twitter)", ("x.com", "twitter.com")),
    Site("pinterest", "Pinterest", ("pin.it",)),
    Site("reddit", "Reddit", ("reddit.com", "redd.it")),
    Site("snapchat", "Snapchat", ("snapchat.com",)),
)


def find_url(text: str) -> str | None:
    match = URL_RE.search(text)
    return match.group().rstrip(".,;:!?)]}»") if match else None


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _belongs_to(host: str, sites: tuple[str, ...]) -> bool:
    return any(host == site or host.endswith("." + site) for site in sites)


def site_of(url: str) -> Site | None:
    host = _host(url)
    if PINTEREST_RE.search(host):
        return next(site for site in SITES if site.key == "pinterest")
    return next((site for site in SITES if _belongs_to(host, site.hosts)), None)


def is_supported(url: str) -> bool:
    return site_of(url) is not None


def is_youtube(url: str) -> bool:
    return _belongs_to(_host(url), YOUTUBE)
