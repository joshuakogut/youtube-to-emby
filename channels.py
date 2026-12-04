"""Shared channel configuration for the youtube-to-emby backup scripts.

channels.list contains one channel per line:
    HANDLE | Series title
Lines starting with '#' are comments.

The handle is the YouTube handle (youtube.com/@HANDLE); the series title is
used as the folder name under media/ and as the series name in Emby.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHANNELS_FILE = ROOT / "channels.list"


def load_channels() -> list[tuple[str, str]]:
    """Return a list of (handle, series_title) pairs."""
    channels = []
    for raw in CHANNELS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        handle, title = (part.strip() for part in line.split("|", 1))
        if handle and title:
            channels.append((handle, title))
    return channels
