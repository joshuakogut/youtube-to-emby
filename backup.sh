#!/usr/bin/env bash
# YouTube -> Emby-ready local backup. Channels are configured in channels.list.
#
#   ./backup.sh                 full/incremental run (resumable, safe to re-run)
#   ./backup.sh --playlist-items 1:3   test: only the 3 newest videos
#
# Downloads each channel's regular uploads (no Shorts) as a dated TV series,
# renumbers episodes into upload order and generates Emby NFO metadata.
# Re-running picks up only new videos (tracked in state/archive.txt).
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
while IFS= read -r raw; do
    case "$raw" in \#*|"") continue ;; esac
    line="${raw%%$'\r'}"
    handle="${line%%|*}"
    handle="${handle// /}"
    title="${line#*|}"
    if [ -z "$handle" ] || [ -z "$title" ]; then
        echo "!! malformed channels.list line: $raw"
        continue
    fi
    echo "==> Channel: $title (@$handle)"
    .venv/bin/yt-dlp --ignore-config --config-locations yt-dlp.conf "$@" \
        "https://www.youtube.com/@${handle}/videos" \
        || echo "!! yt-dlp reported failures for $handle - re-run ./backup.sh later to retry"
done < channels.list

echo "==> Renumbering episodes into upload order"
.venv/bin/python3 organize.py \
    || echo "!! renumbering failed - videos are fine, re-run later"

echo "==> Generating Emby metadata (NFO files, poster, fanart)"
.venv/bin/python3 make-metadata.py \
    || echo "!! metadata generation failed - videos are fine, re-run later"

echo "==> Done. Videos: media/<series>/Season 01/"
