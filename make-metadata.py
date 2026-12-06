#!/usr/bin/env python3
"""Build Emby NFO metadata for the Home RenoVision DIY backup.

Reads the .info.json sidecar files yt-dlp writes next to each video and
generates tvshow.nfo, poster.jpg, fanart.jpg and per-episode .nfo files.
Descriptions are cleaned of link/promo boilerplate before they go into the
<plot> fields. Re-running is safe: NFOs are rewritten on every run.
"""

import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from channels import load_channels

ROOT = Path(__file__).resolve().parent
SERIES_DIR = ROOT / "media" / "Home RenoVision DIY"
SEASON_DIR = SERIES_DIR / "Season 01"
CHANNEL_HANDLE = "HomeRenoVisionDIY"
CHANNEL_TITLE = "Home RenoVision DIY"
CHANNEL_URL = f"https://www.youtube.com/@{CHANNEL_HANDLE}"
GENRES = ["DIY", "Home Improvement"]

MEDIA_EXTS = {".mp4", ".mkv", ".webm"}

FILENAME_RE = re.compile(
    r"^(?P<series>.+?) S(?P<season>\d+)E(?P<episode>\d+) - (?P<ep>.+) "
    r"\[(?P<id>[A-Za-z0-9_-]{11})\]\.(?P<ext>.+)$"
)

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# --- Description cleanup -----------------------------------------------------
# Descriptions on this channel start with the real synopsis and then turn into
# a wall of subscribe/affiliate/membership boilerplate. A line is dropped when
# it looks like a link, a promo line, a hashtag line or a symbol separator.
URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
PROMO_RE = re.compile(
    r"subscribe|follow us|follow me on|instagram|facebook\.com|tiktok|twitter\.com"
    r"|pinterest|patreon|watch (?:this next|here)|how did this project turn out"
    r"|\bshop\b|wayfair|\bamazon\b|amzn|geni\.us|jdoqocy|sjv\.io"
    r"|affiliate|coupon|promo code|discount"
    r"|member(?:ship)?|become a diy|diy crew|join the channel"
    r"|newsletter|sign[- ]?up|epidemic sound|music in this video"
    r"|are you a brand|wanting to work with us|homerenovisiondiy\.com"
    r"|click (?:here|the link)|'show more'|show more'"
    r"|comment or question|leave it below|got a comment"
    r"|for important links|help support|thanks for watching"
    r"|answers or advice"
    r"|want to watch more|most popular|playlist|provided by|\bltd\.",
    re.IGNORECASE,
)
# a line matching one of these ends the description - everything after it is
# credits / legal boilerplate
TAIL_RE = re.compile(r"produced by|disclaimer|music in this video|royalty free", re.IGNORECASE)
SYMBOL_RE = re.compile(r"^\s*(?:[►⬇▼👇▶★☆]|\*|-|~|=)+\s*$")
BULLET_PREFIX = "►⬇▼👇▶★☆"


def clean_description(text: str | None) -> str:
    """Strip links, hashtags and promo boilerplate from a description."""
    if not text:
        return ""
    kept = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            if kept:
                kept.append("")
            continue
        if TAIL_RE.search(s):
            break  # credits/disclaimer block: drop the rest as well
        if URL_RE.search(s) or PROMO_RE.search(s) or SYMBOL_RE.match(s):
            continue
        if s.startswith("#") or s[0] in BULLET_PREFIX:
            continue
        kept.append(line)
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    # if the video was effectively all promo, keep the original text
    return cleaned if cleaned else text

def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def fmt_date(yyyymmdd: str) -> str | None:
    try:
        return datetime.strptime(yyyymmdd, "%Y%m%d").strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def parse_info(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"  ! unreadable info json {path.name}: {exc}")
        return {}


def episode_nfo(info: dict, season: int, episode: int, channel_title: str) -> str:
    title = info.get("title") or "Untitled"
    aired = fmt_date(info.get("upload_date") or "")
    runtime = int(info["duration"] // 60) if info.get("duration") else None
    plot = clean_description(info.get("description"))

    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        "<episodedetails>",
        f"  <title>{escape(title)}</title>",
        f"  <showtitle>{escape(channel_title)}</showtitle>",
        f"  <season>{season}</season>",
        f"  <episode>{episode}</episode>",
    ]
    if aired:
        lines.append(f"  <aired>{aired}</aired>")
        lines.append(f"  <year>{aired[:4]}</year>")
    if runtime:
        lines.append(f"  <runtime>{runtime}</runtime>")
    if plot:
        lines.append(f"  <plot>{escape(plot)}</plot>")
    lines.append(f"  <studio>{escape(channel_title)}</studio>")
    for genre in GENRES:
        lines.append(f"  <genre>{escape(genre)}</genre>")
    lines.append(
        f'  <uniqueid type="youtube" default="true">{escape(info.get("id", ""))}</uniqueid>'
    )
    if info.get("channel_id"):
        lines.append(
            f'  <uniqueid type="youtube-channel" default="false">'
            f"{escape(info['channel_id'])}</uniqueid>"
        )
    lines.append("</episodedetails>")
    return "\n".join(lines) + "\n"


def tvshow_nfo(channel_title: str, channel_id: str | None, plot: str | None,
               premiered: str | None, poster_url: str | None) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        "<tvshow>",
        f"  <title>{escape(channel_title)}</title>",
    ]
    if plot:
        lines.append(f"  <plot>{escape(plot)}</plot>")
    if premiered:
        lines.append(f"  <premiered>{premiered}</premiered>")
    lines.append(f"  <studio>{escape(channel_title)}</studio>")
    for genre in GENRES:
        lines.append(f"  <genre>{escape(genre)}</genre>")
    if channel_id:
        lines.append(f"  <id>{escape(channel_id)}</id>")
        lines.append(
            f'  <uniqueid type="youtube-channel" default="true">{escape(channel_id)}</uniqueid>'
        )
    if poster_url:
        lines.append(f'  <thumb aspect="poster">{escape(poster_url)}</thumb>')
    lines.append("</tvshow>")
    return "\n".join(lines) + "\n"


def largest_thumbnail(thumbs_json: str) -> str | None:
    try:
        thumbs = json.loads(thumbs_json)
    except json.JSONDecodeError:
        return None
    if not thumbs:
        return None
    best = max(thumbs, key=lambda t: t.get("width", 0))
    return best.get("url")


def fetch_channel_art(channel_handle: str) -> tuple[str | None, str | None, str | None]:
    """Return (poster_url, fanart_url, channel_description) from the channel page."""
    url = f"https://www.youtube.com/@{channel_handle}"
    try:
        html = http_get(url).decode("utf-8", "ignore")
    except OSError as exc:
        print(f"  ! could not fetch channel page ({exc}); skipping channel art/description")
        return None, None, None

    poster = fanart = description = None

    m = re.search(r'"avatar":\{"thumbnails":(\[.*?\])\}', html)
    if m:
        poster = largest_thumbnail(m.group(1))
    if not poster:
        m = re.search(r'<meta property="og:image" content="([^"]+)"', html)
        if m:
            poster = m.group(1)

    # 2026 channel pages keep the banner under imageBannerViewModel
    m = re.search(r'"imageBannerViewModel":\{"image":\{"sources":(\[.*?\])\}', html)
    if m:
        fanart = largest_thumbnail(m.group(1))
    if not fanart:
        m = re.search(r'"banner":\{"thumbnails":(\[.*?\])\}', html)
        if m:
            fanart = largest_thumbnail(m.group(1))

    m = re.search(r'<meta property="og:description" content="([^"]*)"', html)
    if m:
        description = m.group(1)

    return poster, fanart, description


def download_image(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        return True
    try:
        dest.write_bytes(http_get(url))
        return True
    except OSError as exc:
        print(f"  ! could not download {dest.name}: {exc}")
        return False


def normalize_thumbnail(dest: Path, tmp_dir: Path) -> None:
    """Convert a downloaded thumbnail to real JPEG in place.

    ffmpeg's image demuxer interprets ?, % and $ in input filenames as
    glob/sequence patterns, so the file is converted under a plain ASCII
    temp name (both input and output) and the result is moved into place.
    """
    if not dest.exists() or dest.stat().st_size == 0:
        return
    with dest.open("rb") as f:
        head = f.read(3)
    if head == b"\xff\xd8\xff":  # already jpeg
        return
    tmp_in = tmp_dir / "thumb.original.img"
    tmp_out = tmp_dir / "thumb.converting.jpg"
    dest.replace(tmp_in)
    conv = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp_in), "-q:v", "2",
         str(tmp_out)],
        capture_output=True,
    )
    if conv.returncode == 0 and tmp_out.exists():
        tmp_out.replace(dest)  # converted jpeg takes the original name
        print(f"  converted thumbnail: {dest.name[-50:]}")
    else:
        tmp_in.replace(dest)  # original back where it was
        print(f"  ! could not convert thumbnail: {dest.name[-50:]}\n    {conv.stderr.decode()[-200:]}")


def download_image(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        return True
    try:
        dest.write_bytes(http_get(url))
        return True
    except OSError as exc:
        print(f"  ! could not download {dest.name}: {exc}")
        return False


def metadata_channel(handle: str, title: str) -> None:
    season_dir = ROOT / "media" / title / "Season 01"
    if not season_dir.is_dir():
        print(f"{title}: no season folder yet - skipped.")
        return

    videos = sorted(
        p for p in season_dir.iterdir()
        if p.suffix.lower() in MEDIA_EXTS and FILENAME_RE.match(p.name)
    )
    if not videos:
        print(f"{title}: no video files matching the expected naming pattern - skipped.")
        return

    print(f"{title}: {len(videos)} episode file(s).")

    poster_url, fanart_url, channel_desc = fetch_channel_art(handle)
    series_dir = season_dir.parent
    if poster_url:
        download_image(poster_url, series_dir / "poster.jpg")
    if fanart_url:
        download_image(fanart_url, series_dir / "fanart.jpg")

    written = no_info = 0
    channel_id = None
    first_aired = None

    for path in videos:
        match = FILENAME_RE.match(path.name)
        assert match
        info_path = path.with_name(path.stem + ".info.json")
        if not info_path.exists():
            print(f"  ! missing info json for {path.name} (re-run ./backup.sh to fix)")
            no_info += 1
            continue

        info = parse_info(info_path)
        if not info:
            continue
        channel_id = channel_id or info.get("channel_id")
        aired = fmt_date(info.get("upload_date") or "")
        if aired and (first_aired is None or aired < first_aired):
            first_aired = aired

        nfo_path = path.with_suffix(".nfo")
        nfo_path.write_text(
            episode_nfo(info, int(match["season"]), int(match["episode"]), title),
            encoding="utf-8",
        )
        if info.get("thumbnail"):
            download_image(info["thumbnail"], path.with_suffix(".jpg"))
            normalize_thumbnail(path.with_suffix(".jpg"), season_dir)
        written += 1

    show_nfo = series_dir / "tvshow.nfo"
    show_nfo.write_text(
        tvshow_nfo(title, channel_id, clean_description(channel_desc),
                   first_aired, poster_url),
        encoding="utf-8",
    )
    print(f"  Wrote {show_nfo.relative_to(ROOT)}")

    poster = series_dir / "poster.jpg"
    fanart = series_dir / "fanart.jpg"
    for img in (poster, fanart):
        state = "ok" if img.exists() else "not available"
        print(f"  Channel art {img.name}: {state}")

    print(f"  Episode NFOs: {written} written"
          + (f", {no_info} missing info json" if no_info else ""))


def main() -> int:
    for handle, title, _max_age_months in load_channels():
        metadata_channel(handle, title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
