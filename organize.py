#!/usr/bin/env python3
"""
Renumber downloaded episodes into strict upload order (oldest = S01E001).

Numbering rule: episode = (videos on channel) - (position in the channel's
Videos tab, newest = 1) + 1.  This means:

  * the channel's first upload is S01E001
  * a brand-new upload always gets the next free number
  * existing episode numbers never change when new videos are published

Renames each video together with its sidecar files (.nfo, .info.json,
subtitles, thumbnails). Idempotent - re-running changes nothing unless the
channel's listing itself changed. Works on every channel in channels.list.

Usage:  python3 organize.py
"""

import re
import subprocess
import sys
from pathlib import Path

from channels import load_channels

ROOT = Path(__file__).resolve().parent
YTDLP = ROOT / ".venv" / "bin" / "yt-dlp"
TEMP_PREFIX = "__renaming__"

MEDIA_EXTS = {".mp4", ".mkv", ".webm"}

FILENAME_RE = re.compile(
    r"^(?P<series>.+?) S(?P<season>\d+)E(?P<episode>\d+) - (?P<ep>.+) "
    r"\[(?P<id>[A-Za-z0-9_-]{11})\]\.(?P<ext>.+)$"
)


def refresh_tab_order(channel_url, cache_path):
    """Fetch the channel's Videos tab (flat, fast) and cache id -> position."""
    result = subprocess.run(
        # --ignore-config: never let stray configs / download archives
        # filter this listing - it must contain every public video
        [str(YTDLP), "--ignore-config", "--flat-playlist", "--print",
         "%(playlist_index)s\t%(id)s", channel_url],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        if cache_path.exists():
            print(f"  ! could not refresh {channel_url}; using cached order")
            return load_tab_cache(cache_path)
        sys.exit("Could not fetch the channel listing: " + result.stderr.strip()[-300:])

    positions = {}
    for line in result.stdout.splitlines():
        if "\t" not in line:
            continue
        pos, vid = line.split("\t", 1)
        positions.setdefault(vid, int(pos))
    if not positions:
        sys.exit(f"Channel listing came back empty: {channel_url}")

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        "\n".join(f"{vid}\t{pos}" for vid, pos in sorted(positions.items(), key=lambda kv: kv[1]))
        + "\n",
        encoding="utf-8",
    )
    return positions


def load_tab_cache(cache_path):
    positions = {}
    for line in cache_path.read_text().splitlines():
        if "\t" in line:
            vid, pos = line.split("\t", 1)
            positions[vid] = int(pos)
    return positions


def recover_temps(files):
    """Repair a previous crashed run: strip the __renaming__ prefix."""
    for p in files:
        if not p.name.startswith(TEMP_PREFIX):
            continue
        target = p.with_name(p.name[len(TEMP_PREFIX):])
        if target.exists():
            print(f"  ! recovery: {target.name} already exists, leaving {p.name}")
            continue
        p.rename(target)
        print(f"  recovery: {target.name}")


def organize_channel(season_dir, channel_url, cache_path):
    if not season_dir.is_dir():
        print(f"  {season_dir.parent.name}: no season folder yet - skipped.")
        return

    files = list(season_dir.iterdir())
    recover_temps(files)
    files = list(season_dir.iterdir())

    positions = refresh_tab_order(channel_url, cache_path)
    count = max(positions.values(), default=0)
    print(f"  {season_dir.parent.name}: {count} videos on channel (newest = position 1)")

    media_files = [
        p for p in files
        if p.suffix.lower() in MEDIA_EXTS and FILENAME_RE.match(p.name)
    ]

    # Plan: for every video, the final name of the media file and of every
    # file carrying its [videoId] marker. Files are compared to their final
    # name independently, so a correctly numbered video with stale sidecars
    # is fixed too. Two-phase rename so E001 <-> E686-style swaps never
    # collide with not-yet-renamed targets.
    renames = []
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
        series = season_dir.parent.name
        final_stem = f"{series} S{m['season']}E{expected:03d} - {m['ep']}"
        marker = f"[{vid}]"

        for candidate in files:
            idx = candidate.name.find(marker)
            if idx == -1:
                continue
            suffix = candidate.name[idx + len(marker):]
            final = candidate.with_name(f"{final_stem} {marker}{suffix}")
            if candidate != final and not candidate.name.startswith(TEMP_PREFIX):
                renames.append((candidate, final))

        if expected != int(m["episode"]):
            print(f"  E{int(m['episode']):03d} -> E{expected:03d}: {m['ep'][:60]}")

    renames = list({(src, dst) for src, dst in renames})

    if renames:
        moved = []
        for src, dst in renames:
            tmp = src.with_name(TEMP_PREFIX + dst.name)
            if tmp.exists():
                print(f"  ! {tmp.name} already exists - skipping {src.name}")
                continue
            moved.append((tmp, dst))
            src.rename(tmp)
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

    media_now = [p for p in season_dir.iterdir()
                 if p.suffix.lower() in MEDIA_EXTS and FILENAME_RE.match(p.name)]
    print(f"  Episodes on disk: {len(media_now)}"
          + (f", {unmapped} no longer on the channel" if unmapped else "")
          + f", {len(renames)} file(s) renamed this run")


def main():
    for handle, title, _max_age_months in load_channels():
        season_dir = ROOT / "media" / title / "Season 01"
        channel_url = f"https://www.youtube.com/@{handle}/videos"
        cache_path = ROOT / "state" / f"tab-{handle}.tsv"
        organize_channel(season_dir, channel_url, cache_path)


if __name__ == "__main__":
    sys.exit(main())
