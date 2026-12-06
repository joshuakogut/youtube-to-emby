"""Shared channel configuration for the youtube-to-emby backup scripts.

channels.list contains one channel per line:
    HANDLE | Series title [| Max age in months]
Lines starting with '#' are comments.

The handle is the YouTube handle (youtube.com/@HANDLE); the series title is
used as the folder name under media/ and as the series name in Emby; the
optional max age limits the backup to videos uploaded within the last N
months (0 or omitted = unlimited).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHANNELS_FILE = ROOT / "channels.list"


def load_channels() -> list[tuple[str, str, int]]:
    """Return a list of (handle, series_title, max_age_months) triples.

    max_age_months of 0 means no age limit; otherwise only videos uploaded
    within the last N months are backed up (applied by backup.sh).
    """
    channels = []
    for raw in CHANNELS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        fields = [part.strip() for part in line.split("|")]
        if len(fields) not in (2, 3):
            raise ValueError(
                f"{CHANNELS_FILE.name}: expected 'HANDLE | Series title [| Max age in months]',"
                f" got: {line}")
        handle, title = fields[0], fields[1]
        max_age = fields[2] if len(fields) == 3 else "0"
        if not max_age.isdigit():
            raise ValueError(
                f"{CHANNELS_FILE.name}: max age must be a whole number of months"
                f" (0 = unlimited), got: {max_age!r} in line: {line}")
        if handle and title:
            channels.append((handle, title, int(max_age)))
    return channels
