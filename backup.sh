#!/usr/bin/env bash
# Home RenoVision DIY -> Emby-ready local backup.
#
#   ./backup.sh                 full/incremental run (resumable, safe to re-run)
#   ./backup.sh --playlist-items 1:3   only the 3 newest videos (test run)
#
# Downloads the channel's regular uploads (no Shorts) as a dated TV series,
# renumbers them into upload order and generates Emby NFO metadata + channel
# art. Re-running picks up only new videos (tracked in state/archive.txt).
set -euo pipefail
cd "$(dirname "$0")"

mkdir -p state
touch state/archive.txt

if [ ! -x .venv/bin/yt-dlp ]; then
    echo "==> Setting up virtual environment (first run)"
    python3 -m venv .venv
    .venv/bin/pip install --quiet --upgrade "yt-dlp[default]"
fi

echo "==> Downloading new videos (this is resumable; Ctrl+C any time and re-run)"
.venv/bin/yt-dlp --ignore-config --config-locations yt-dlp.conf "$@" \
    "https://www.youtube.com/@HomeRenoVisionDIY/videos" \
    || echo "!! yt-dlp reported failures - re-run ./backup.sh later to retry"

echo "==> Renumbering episodes into upload order"
.venv/bin/python3 organize.py \
    || echo "!! renumbering failed - videos are fine, re-run later"

echo "==> Generating Emby metadata (NFO files, poster, fanart)"
.venv/bin/python3 make-metadata.py \
    || echo "!! metadata generation failed - videos are fine, re-run later"

echo "==> Done. Videos: media/Home RenoVision DIY/Season 01/"
