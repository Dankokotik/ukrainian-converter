"""Everything that touches yt-dlp. These functions block, so call them in a thread."""

import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

import yt_dlp

from bot.links import is_supported

# Telegram accepts 50 MB from bots; the margin covers the request overhead.
MAX_BYTES = 49_000_000
MAX_QUALITY = 1080
DOWNLOAD_TIMEOUT = 600
ALLOWED_EXTRACTORS = [
    r"TikTok", r"vm\.tiktok", r"Instagram", r"facebook", r"facebook:reel",
    r"twitter", r"Pinterest", r"Reddit", r"SnapchatSpotlight",
]
SNAPCHAT_PROFILE_RE = re.compile(r"(snapchat\.com)/@[^/]+(/spotlight/)")
MAX_REDIRECTS = 5
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"


class DownloadError(Exception):
    pass


class TooBig(DownloadError):
    pass


class Unavailable(DownloadError):
    pass


class Blocked(DownloadError):
    pass


class LiveStream(DownloadError):
    pass


class NotAVideo(DownloadError):
    pass


@dataclass(frozen=True)
class Option:
    quality: int | None  # None when the site does not report dimensions
    format_spec: str
    size: int | None


@dataclass(frozen=True)
class Media:
    url: str  # the full address, after short links are followed
    title: str
    description: str
    author: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class VideoInfo(Media):
    options: list[Option]


@dataclass(frozen=True)
class VideoFile:
    path: Path
    width: int | None
    height: int | None
    duration: int | None


BLOCKED_SIGNS = (
    "not a bot", "rate-limit", "rate limit", "http error 429", "http error 403",
    "login required", "account authentication is required",
    "ip address is blocked", "empty media response", "timed out", "unable to connect",
)
UNAVAILABLE_SIGNS = (
    "private", "unavailable", "removed", "not available", "does not exist",
    "deleted", "http error 404", "registered users", "requires authentication", "not authorized", "sign in to confirm your age", "members-only",
)


NO_VIDEO_SIGNS = (
    "no video in this post", "no video formats", "no video could be found", "no media found",
    "no suitable extractor", "unsupported url",
)


def classify(message: str) -> DownloadError:
    text = message.lower()
    if any(sign in text for sign in NO_VIDEO_SIGNS):
        return NotAVideo(message)
    if any(sign in text for sign in BLOCKED_SIGNS):
        return Blocked(message)
    if any(sign in text for sign in UNAVAILABLE_SIGNS):
        return Unavailable(message)
    return DownloadError(message)


def _ydl_options(**extra) -> dict:
    return {
        "allowed_extractors": ALLOWED_EXTRACTORS,
        "noplaylist": True,
        "playlist_items": "1",  # a post with several videos gives its first one
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 20,
        "retries": 3,
        "cachedir": False,
        **extra,
    }


def _size(fmt: dict, duration: float | None) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if not size and fmt.get("tbr") and duration:
        size = fmt["tbr"] * 1000 / 8 * duration
    return int(size) if size else None


def _quality(fmt: dict) -> int | None:
    """The smaller side, so a vertical 1080x1920 video is 1080p."""
    sides = [side for side in (fmt.get("width"), fmt.get("height")) if side]
    return min(sides) if sides else None


def _is_h264(fmt: dict) -> bool:
    return (fmt.get("vcodec") or "").startswith(("avc", "h264"))


def build_options(info: dict) -> list[Option]:
    """One option per quality, best first, including those too big to send."""
    duration = info.get("duration")
    formats = [
        f for f in info.get("formats") or []
        if not f.get("has_drm") and "watermark" not in (f.get("format_note") or "").lower()
    ]
    audios = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    audio = max(
        audios,
        key=lambda f: (
            f.get("language_preference") or -1,
            (f.get("acodec") or "").startswith("mp4a"),
            (f.get("audio_channels") or 2) <= 2,  # surround sound only wastes the size limit
            f.get("abr") or f.get("tbr") or 0,
        ),
        default=None,
    )

    by_quality: dict[int | None, list[dict]] = {}
    for fmt in formats:
        if fmt.get("vcodec") == "none":
            continue
        quality = _quality(fmt)
        if quality is None or quality <= MAX_QUALITY:
            by_quality.setdefault(quality, []).append(fmt)
    if len(by_quality) > 1:
        by_quality.pop(None, None)

    options = []
    for quality in sorted(by_quality, key=lambda q: q or 0, reverse=True):
        video = max(by_quality[quality], key=lambda f: (_is_h264(f), f.get("tbr") or 0))
        spec, size = video["format_id"], _size(video, duration)
        if video.get("acodec") == "none" and audio:
            spec += "+" + audio["format_id"]
            audio_size = _size(audio, duration)
            size = size + audio_size if size and audio_size else None
        options.append(Option(quality, spec, size))
    return options


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _next_address(url: str) -> str | None:
    """Where a short link points, or None if it does not redirect."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=20):
            return None
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location")
        if location and 300 <= error.code < 400:
            return urljoin(url, location)
        raise classify(str(error)) from error
    except OSError as error:
        raise Blocked(str(error)) from error


def follow(url: str, is_final: Callable[[str], bool]) -> str:
    """Follow the short links that phones share, never leaving the supported sites."""
    for _ in range(MAX_REDIRECTS + 1):
        url = SNAPCHAT_PROFILE_RE.sub(r"\1\2", url)
        if is_final(url):
            return url
        target = _next_address(url)
        if not target or not is_supported(target):
            break
        url = target
    raise NotAVideo(url)


def resolve(url: str) -> str:
    with yt_dlp.YoutubeDL(_ydl_options()) as ydl:
        extractors = list(ydl._ies.values())
    return follow(url, lambda address: any(ie.suitable(address) for ie in extractors))


def _single_video(info: dict | None, url: str) -> dict:
    if info and info.get("_type") == "playlist":
        info = next((entry for entry in info.get("entries") or [] if entry), None)
    if not info:
        raise NotAVideo(url)
    return info


def probe(url: str) -> VideoInfo:
    url = resolve(url)
    try:
        with yt_dlp.YoutubeDL(_ydl_options()) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.YoutubeDLError as error:
        raise classify(str(error)) from error
    info = _single_video(info, url)
    if info.get("is_live") or info.get("live_status") == "is_upcoming":
        raise LiveStream(url)

    options = build_options(info)
    if not options:
        raise NotAVideo(url)
    fitting = [o for o in options if o.size is None or o.size <= MAX_BYTES]
    if not fitting:
        raise TooBig(url)
    return VideoInfo(
        url=url,
        title=info.get("title") or "",
        description=info.get("description") or "",
        author=info.get("uploader") or info.get("channel") or info.get("uploader_id") or "",
        tags=tuple(info.get("tags") or ()),
        options=fitting,
    )


def download(url: str, option: Option, folder: Path) -> VideoFile:
    deadline = time.monotonic() + DOWNLOAD_TIMEOUT
    received: dict[str, int] = {}

    def watch(status: dict) -> None:
        # Sites often misreport sizes, so the real byte count is checked here.
        received[status.get("filename", "")] = status.get("downloaded_bytes") or 0
        if sum(received.values()) > MAX_BYTES:
            raise TooBig(url)
        if time.monotonic() > deadline:
            raise Blocked("download took too long")

    options = _ydl_options(
        format=option.format_spec,
        outtmpl=str(folder / "video.%(ext)s"),
        merge_output_format="mp4",
        postprocessors=[{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        progress_hooks=[watch],
    )
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.YoutubeDLError as error:
        raise classify(str(error)) from error

    info = _single_video(info, url)
    path = Path(info["requested_downloads"][0]["filepath"])
    if path.stat().st_size > MAX_BYTES:
        raise TooBig(url)
    duration = info.get("duration")
    return VideoFile(path, info.get("width"), info.get("height"), int(duration) if duration else None)
