#!/usr/bin/env python3
"""
Renumber downloaded episodes into strict upload order (oldest = S01E001).

Numbering rule: episode = (videos on channel) - (position in the channel's
Videos tab, newest = 1) + 1.  This means:

  * the channel's first upload is S01E001
  * a brand-new upload always gets the next free number
  * existing episode numbers never change when new videos are published

Every file that belongs to a video (media, .nfo, .info.json, subtitles,
thumbnails) is identified by the [videoId] marker in its name and moved to the
final name independently, so sidecar files can never be left behind. Renames
go through a __renaming__ temp phase, which also makes renumbering safe when
nearly every number changes at once (E001 <-> E686 style swaps) and lets a
crashed run be repaired by simply re-running this script.

Usage:  python3 organize.py
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERIES_DIR = ROOT / "media" / "Home RenoVision DIY"
SEASON_DIR = SERIES_DIR / "Season 01"
CHANNEL_URL = "https://www.youtube.com/@HomeRenoVisionDIY/videos"
YTDLP = ROOT / ".venv" / "bin" / "yt-dlp"
TAB_CACHE = ROOT / "state" / "tab.tsv"
TEMP_PREFIX = "__renaming__"

FILENAME_RE = re.compile(
    r"^(?P<series>.+?) S(?P<season>\d+)E(?P<episode>\d+) - (?P<ep>.+) "
    r"\[(?P<id>[A-Za-z0-9_-]{11})\]\.(?P<ext>.+)$"
)


def refresh_tab_order() -> dict[str, int]:
    """Fetch the channel's Videos tab (flat, fast) and cache id -> position."""
    result = subprocess.run(
        # --ignore-config: never let stray configs / download archives
        # filter this listing - it must contain every public video
        [str(YTDLP), "--ignore-config", "--flat-playlist", "--print",
         "%(playlist_index)s\t%(id)s", CHANNEL_URL],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        if TAB_CACHE.exists():
            print("  ! could not refresh channel listing; using cached order")
            return load_tab_cache()
        sys.exit("Could not fetch the channel listing: " + result.stderr.strip()[-300:])

    positions: dict[str, int] = {}
    for line in result.stdout.splitlines():
        if "\t" not in line:
            continue
        pos, vid = line.split("\t", 1)
        positions.setdefault(vid, int(pos))
    if not positions:
        sys.exit("Channel listing came back empty")

    TAB_CACHE.parent.mkdir(parents=True, exist_ok=True)
    TAB_CACHE.write_text(
        "\n".join(f"{vid}\t{pos}" for vid, pos in sorted(positions.items(), key=lambda kv: kv[1]))
        + "\n",
        encoding="utf-8",
    )
    return positions


def load_tab_cache() -> dict[str, int]:
    positions: dict[str, int] = {}
    for line in TAB_CACHE.read_text().splitlines():
        if "\t" in line:
            vid, pos = line.split("\t", 1)
            positions[vid] = int(pos)
    return positions


def recover_temps(all_files: list[Path]) -> None:
    """Repair a previous crashed run: strip the __renaming__ prefix."""
    for p in all_files:
        if not p.name.startswith(TEMP_PREFIX):
            continue
        target = p.with_name(p.name[len(TEMP_PREFIX):])
        if target.exists():
            print(f"  ! recovery: {target.name} already exists, leaving {p.name}")
            continue
        p.rename(target)
        print(f"  recovery: {target.name}")


def main() -> int:
    if not SEASON_DIR.is_dir():
        print(f"No season folder yet ({SEASON_DIR}) - nothing to organize.")
        return 0

    all_files = list(SEASON_DIR.iterdir())
    recover_temps(all_files)
    all_files = list(SEASON_DIR.iterdir())

    positions = refresh_tab_order()
    count = max(positions.values(), default=0)
    print(f"Channel listing: {count} videos (newest = position 1)")

    media_files = [
        p for p in all_files
        if p.suffix.lower() in {".mp4", ".mkv", ".webm"} and FILENAME_RE.match(p.name)
    ]

    # Plan: for every video, the final name of the media file and of every
    # file carrying its [videoId] marker. Files are compared to their final
    # name independently, so a correctly numbered video with stale sidecars
    # is fixed too.
    renames: list[tuple[Path, Path]] = []
    unmapped = 0
    for path in sorted(media_files):
        m = FILENAME_RE.match(path.name)
        assert m
        vid = m["id"]
        if vid not in positions:
            print(f"  ? {vid} not in the channel listing anymore (deleted/private) - left as is")
            unmapped += 1
            continue

        expected = count - positions[vid] + 1
        final_stem = f"{m['series']} S{m['season']}E{expected:03d} - {m['ep']}"
        marker = f"[{vid}]"

        for candidate in all_files:
            idx = candidate.name.find(marker)
            if idx == -1:
                continue
            suffix = candidate.name[idx + len(marker):]
            final = candidate.with_name(f"{final_stem} {marker}{suffix}")
            if candidate != final:
                if candidate.name.startswith(TEMP_PREFIX) or final.name.startswith(TEMP_PREFIX):
                    continue  # handled by recovery / never planned
                renames.append((candidate, final))

        if expected != int(m["episode"]):
            print(f"  E{int(m['episode']):03d} -> E{expected:03d}: {m['ep'][:60]}")

    # De-duplicate (a file could theoretically be planned twice)
    renames = list({(src, dst) for src, dst in renames})

    if renames:
        # Phase 1: move everything out of the way
        moved: list[tuple[Path, Path]] = []
        for src, dst in renames:
            tmp = src.with_name(TEMP_PREFIX + dst.name)
            moved.append((tmp, dst))
            if tmp.exists():
                print(f"  ! {tmp.name} already exists - skipping {src.name}")
                continue
            src.rename(tmp)
        # Phase 2: land on the final names
        for tmp, dst in moved:
            if not tmp.exists():
                if dst.exists():
                    continue
                print(f"  ! expected temp file missing: {tmp.name}")
                continue
            if dst.exists():
                print(f"  ! {dst.name} already exists - leaving {tmp.name} behind")
                continue
            tmp.rename(dst)

    media_now = [p for p in SEASON_DIR.iterdir()
                 if p.suffix.lower() in {".mp4", ".mkv", ".webm"} and FILENAME_RE.match(p.name)]
    print(f"Episodes on disk: {len(media_now)}"
          + (f", {unmapped} no longer on the channel" if unmapped else "")
          + f", {len(renames)} file(s) renamed this run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
