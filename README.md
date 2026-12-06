# youtube-to-emby

Back up YouTube channels as Emby-ready TV series: one series per channel,
**Season 01**, episodes numbered by upload order (oldest = S01E001), with
descriptions, captions and channel art baked in as local metadata.

Channels to back up are listed in `channels.list` — the scripts handle the
rest: resumable downloads, stable episode numbering, and Emby metadata.

## Layout

```
channels.list          <- your channel list: HANDLE | Series title [| Max age in months]
backup.sh              <- run this; resumable, safe to re-run any time
yt-dlp.conf            <- download settings (quality, metadata, subtitles)
organize.py            <- renumbers episodes into strict upload order
make-metadata.py       <- builds Emby NFO files + channel art
channels.py            <- shared channels.list reader (used by the scripts)
state/
├── archive.txt        <- downloaded video IDs (resume/update tracking)
├── tab-<HANDLE>.tsv   <- cached channel listing order (one per channel)
└── backup.log         <- log of the running/last backup
media -> /media/emby/youtube   (symlink)
└── <Series title>/               <- one folder per channel
    ├── tvshow.nfo                <- series metadata (Emby NFO reader)
    ├── poster.jpg / fanart.jpg   <- channel art
    └── Season 01/
        ├── <Series title> S01E001 - Title [VIDEOID].mp4
        ├── <Series title> S01E001 - Title [VIDEOID].nfo
        ├── <Series title> S01E001 - Title [VIDEOID].info.json
        └── ... .en.srt (english captions)
```

The videos physically live in `/media/emby/youtube` (alongside `movies/` and
`tv/`), which the emby docker container already bind-mounts at the same
path — no compose changes needed. The `media` symlink here keeps all the
backup scripts working unchanged.

## Usage

```bash
./backup.sh                        # full backup + incremental updates
./backup.sh --playlist-items 1:3   # test: only the 3 newest videos
.venv/bin/python3 make-metadata.py # regenerate NFO metadata only
```

Each run does three things for every channel in `channels.list`:

1. **Download** new videos (480p h264/aac mp4, embedded thumbnail, chapters,
   english captions). Already-downloaded videos are skipped via
   `state/archive.txt`, so Ctrl+C mid-run is fine — re-run when ready.
2. **Renumber** (`organize.py`): filenames during the download are provisional;
   this pass renames everything into strict upload order. A newly uploaded
   video always takes the next free number — existing episodes are never
   renumbered by new uploads. It also self-repairs after an interrupted run.
3. **Metadata** (`make-metadata.py`): writes per-episode `.nfo` (title, plot,
   air date, episode number), `tvshow.nfo`, `poster.jpg` and `fanart.jpg`.
   Descriptions are cleaned of link/promo boilerplate (subscribe blocks,
   affiliate links, membership plugs, credits/disclaimer blocks) before they
   go into the `<plot>` fields — you just see the actual description.

## Adding a channel

Append a line to `channels.list`:

```
<YouTubeHandle>|<Series title to show in Emby>[|<Max age in months>]
```

The optional third field limits the channel to videos uploaded within the
last N months — `0` or omitted means no limit, e.g.
`EngineeringExplained|Engineering Explained|12` backs up only the newest
12 months of that channel.

then run `./backup.sh`. The channel gets its own folder, its own episode
numbering (S01E001 = its oldest upload), and its own series entry in Emby.

## Emby setup (separate group from Movies / TV)

1. **Emby Dashboard → Media Libraries → Add Media Library**
2. Content type: **TV Shows** — this gives the series/season/episode UI in its
   own library, independent of your Movies and existing TV libraries.
   (Alternative: *Home Videos* if you prefer a plain video list.)
3. Folder: `/media/emby/youtube` (the container sees this exact path via its
   existing `/media/emby` mount). One library covers every channel in the
   folder; each channel appears as its own series.
4. In the library options:
   - Enable **NFO** under *Metadata Readers* (Emby gets all titles, plots and
     air dates from the `.nfo` files; it cannot scrape YouTube on its own).
   - Untick internet metadata providers (TheMovieDB etc.) so it never
     misidentifies the series.
5. Permissions are already correct: the container runs as UID/GID 1000 and
   the files are owned by your user (1000).

## Changing quality

Edit `yt-dlp.conf`:

- 720p: change the two `height<=480` filters and `res:480` to `720`
- Remove the subtitle lines if you don't want captions.
- Rough disk math: ~2.5 MB per minute of video at 480p, ~5 MB/min at 720p —
  multiply by the total runtime of the channels you back up.

## Notes

- Episode numbers follow upload order; for strict chronological browsing in
  Emby, sort a season by **Premiere date** (the NFO "aired" dates are exact).
- Age-limited channels (`|N` in `channels.list`) never sweep the channel's
  tab API: the download pass reads the newest `N×15+20` IDs from the cached
  tab listing (`state/tab-<HANDLE>.tsv`, refreshed by `organize.py` after
  each run) and fetches those videos directly — the per-video API is far
  more rate-limit tolerant than the tab API, whose pagination silently
  truncates under a session limit. Brand-new uploads join the backup one
  run late (the cache refreshes at the end of each run).
- Deleted/privated videos leave a gap in the numbering; members-only videos
  are skipped (they need account cookies to download).
- If a subtitle download is rate-limited, the video still downloads and is
  archived, just without its `.srt` — captions for those videos can be
  recovered by deleting the video's ID line from `state/archive.txt` and
  re-running `./backup.sh` once the rate limit has cleared.
- Warnings about a missing JavaScript runtime / "n challenge" are expected:
  they only affect exotic format variants, not the 480p h264 downloads.
- If downloads fail with a "sign in to confirm you're not a bot" error,
  add `--cookies-from-browser firefox` (or chrome etc.) to `yt-dlp.conf`.
- To pick up yt-dlp fixes after a while: `.venv/bin/pip install -U "yt-dlp[default]"`
