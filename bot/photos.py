"""Photo posts from TikTok and Pinterest, downloaded with gallery-dl. The functions block."""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from bot.downloader import Blocked, Media, NotAVideo, classify, follow

PHOTO_SITES = ("tiktok", "pinterest")
MAX_PHOTOS = 35
TIMEOUT = 180
# Larger files are shrunk: Telegram takes photos up to 10 MB and 10000 px on both sides together.
MAX_ORIGINAL_BYTES = 3_000_000
# Only single posts: a profile or a board would bring thousands of pictures.
POST_RE = re.compile(
    r"https://(?:(?:www\.|m\.)?tiktok\.com/@[\w.-]*/(?:photo|video)/\d+"
    r"|(?:[\w-]+\.)?pinterest\.[a-z.]{2,6}/pin/[\w-]+)"
)


@dataclass(frozen=True)
class PhotoPost(Media):
    files: list[Path]


def _author(info: dict) -> str:
    author = info.get("user") or info.get("native_creator") or info.get("pinner") or ""
    if isinstance(author, dict):
        author = author.get("full_name") or author.get("username") or ""
    return str(author)


def _tags(info: dict) -> tuple[str, ...]:
    return tuple(tag for tag in info.get("hashtags") or () if isinstance(tag, str))


def _to_jpeg(path: Path) -> Path:
    if path.suffix in (".jpg", ".jpeg") and path.stat().st_size <= MAX_ORIGINAL_BYTES:
        return path
    result = path.with_name(path.stem + "-photo.jpg")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", path, "-frames:v", "1", "-q:v", "2",
         "-vf", "scale='min(4096,iw)':'min(4096,ih)':force_original_aspect_ratio=decrease", result],
        check=True, timeout=60,
    )
    return result


def download_photos(url: str, folder: Path) -> PhotoPost:
    post_url = POST_RE.match(follow(url, lambda address: bool(POST_RE.match(address)))).group()
    return fetch(post_url, folder)


def fetch(url: str, folder: Path) -> PhotoPost:
    command = [
        sys.executable, "-m", "gallery_dl", "--config-ignore", "--quiet", "--no-part",
        "--range", f"1-{MAX_PHOTOS}", "--filesize-max", "45M", "--write-metadata",
        "-o", "audio=false", "-o", "videos=false",
        "--directory", str(folder), "--filename", "{num|1:>03}.{extension}", url,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as error:
        raise Blocked("photo download took too long") from error

    files = sorted(p for p in folder.iterdir() if p.suffix in (".jpg", ".jpeg", ".png", ".webp", ".gif"))
    if not files:
        raise classify(result.stderr) if result.returncode else NotAVideo(url)
    info = json.loads(files[0].with_name(files[0].name + ".json").read_text())
    if len(files) > 1 or files[0].suffix != ".gif":
        files = [_to_jpeg(path) for path in files]
    return PhotoPost(
        url=url,
        title=info.get("title") or info.get("grid_title") or "",
        description=info.get("desc") or info.get("description") or "",
        author=_author(info),
        tags=_tags(info),
        files=files,
    )
