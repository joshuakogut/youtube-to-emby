#!/usr/bin/env bash
# YouTube -> Emby-ready local backup. Channels are configured in channels.list.
#
#   ./backup.sh                 full/incremental run (resumable, safe to re-run)
#   ./backup.sh --playlist-items 1:3   test: only the 3 newest videos
#
# Downloads each channel's regular uploads (no Shorts) as a dated TV series,
# renumbers episodes into upload order and generates Emby NFO metadata.
# Re-running picks up only new videos (tracked in state/archive.txt).
# A channels.list line can set a max video age in months (see channels.list):
# that channel only downloads videos newer than the limit.
set -euo pipefail
cd "$(dirname "$0")"

mkdir -p state
touch state/archive.txt

if [ ! -x .venv/bin/yt-dlp ]; then
    echo "==> Setting up virtual environment (first run)"
    # yt-dlp requires Python >= 3.11; prefer the newest interpreter available
    PYTHON=python3
    for candidate in python3.14 python3.13 python3.12 python3.11 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
            PYTHON="$candidate"
            break
        fi
    done
    echo "    using $PYTHON"
    "$PYTHON" -m venv .venv
    .venv/bin/pip install --quiet --upgrade "yt-dlp[default]"
fi

echo "==> Downloading new videos (this is resumable; Ctrl+C any time and re-run)"
while IFS= read -r raw; do
    case "$raw" in \#*|"") continue ;; esac
    line="${raw%%$'\r'}"
    IFS='|' read -r -a fields <<< "$line"
    handle="${fields[0]// /}"
    title="${fields[1]:-}"
    months="${fields[2]:-0}"
    months="${months// /}"
    if [ -z "$handle" ] || [ -z "$title" ] || ! [[ "$months" =~ ^[0-9]+$ ]]; then
        echo "!! malformed channels.list line: $raw"
        continue
    fi
    age_args=()
    if [ "$months" -gt 0 ]; then
        age_args=(--dateafter "now-${months}months")
    fi
    echo "==> Channel: $title (@$handle)"
    if [ "$months" -gt 0 ]; then
        echo "    Age limit: only videos from the last $months months"
    fi
    .venv/bin/yt-dlp --ignore-config --config-locations yt-dlp.conf "$@" \
        "${age_args[@]}" \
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
