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
# If YouTube rate-limits a channel pass (HTTP 429), the pass waits a while
# and retries (BACKOFF_MINS below); everything is resumable between attempts.
set -euo pipefail
cd "$(dirname "$0")"

# Log of the running/last backup (script output is tee'd here)
exec > >(tee state/backup.log) 2>&1

# 429 rate-limit handling: when a channel pass hits rate limits (HTTP 429 or
# YouTube's session-level "rate-limited by YouTube"), wait this long before
# retrying the pass. YouTube limits sessions "up to an hour", so the wait
# covers a full hour; MAX_ATTEMPTS bounds how many passes to try per channel.
BACKOFF_MINS=75
MAX_ATTEMPTS=3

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
    # curl-cffi enables browser impersonation; without it YouTube 429s
    # subtitle and metadata requests
    .venv/bin/pip install --quiet --upgrade "yt-dlp[default,curl-cffi]"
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
        # --dateafter alone would extract metadata for EVERY un-archived video
        # in the channel's history on every run - ~1000 requests for a big
        # channel, which trips and then re-triggers YouTube's session rate
        # limit (each failed request counts too). The tab is ordered
        # newest-first, so only the newest entries can be in the window:
        # cap the sweep at ~1 year of typical upload rates (15/month) + margin.
        age_args=(--dateafter "now-${months}months" --playlist-items "1:$((months * 15 + 20))")
    fi
    echo "==> Channel: $title (@$handle)"
    if [ "$months" -gt 0 ]; then
        echo "    Age limit: only videos from the last $months months"
    fi
    attempt=1
    while true; do
        had_429=$(grep -cE "HTTP Error 429|rate-limited by YouTube" state/backup.log 2>/dev/null || true)
        rc=0
        .venv/bin/yt-dlp --ignore-config --config-locations yt-dlp.conf \
            "${age_args[@]}" \
            "$@" \
            "https://www.youtube.com/@${handle}/videos" || rc=$?
        new_429=$(($(grep -cE "HTTP Error 429|rate-limited by YouTube" state/backup.log 2>/dev/null || true) - had_429))
        [ "$rc" -eq 0 ] && break
        # Retry only when the pass was rate-limited; other failures (e.g.
        # members-only videos) are permanent and just need a later re-run
        if [ "$new_429" -gt 0 ] && [ "$attempt" -lt "$MAX_ATTEMPTS" ]; then
            attempt=$((attempt + 1))
            echo "!! $handle: rate-limited ($new_429 x HTTP 429) - waiting $BACKOFF_MINS minutes, then retrying (attempt $attempt/$MAX_ATTEMPTS)"
            sleep "$((BACKOFF_MINS * 60))"
        else
            echo "!! yt-dlp reported failures for $handle - re-run ./backup.sh later to retry"
            break
        fi
    done
done < channels.list

echo "==> Renumbering episodes into upload order"
.venv/bin/python3 organize.py \
    || echo "!! renumbering failed - videos are fine, re-run later"

echo "==> Generating Emby metadata (NFO files, poster, fanart)"
.venv/bin/python3 make-metadata.py \
    || echo "!! metadata generation failed - videos are fine, re-run later"

echo "==> Done. Videos: media/<series>/Season 01/"
