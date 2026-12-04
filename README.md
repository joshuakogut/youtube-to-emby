# YouTube Channel Backup — Home RenoVision DIY

Backs up the [Home RenoVision DIY](https://www.youtube.com/@HomeRenoVisionDIY)
YouTube channel (regular uploads, no Shorts) as an Emby-ready TV series:
one series, **Season 01**, episodes numbered by upload order (oldest = S01E001).

## Layout

```
backup.sh              <- run this; resumable, safe to re-run any time
yt-dlp.conf            <- download settings (quality, metadata, subtitles)
organize.py            <- renumbers episodes into strict upload order
make-metadata.py       <- builds Emby NFO files + channel art
state/
├── archive.txt        <- downloaded video IDs (resume/update tracking)
├── tab.tsv            <- cached channel listing order
└── backup.log         <- log of the running/last backup
media -> /media/emby/youtube   (symlink)
└── Home RenoVision DIY/       <- point the Emby library at the REAL path
    ├── tvshow.nfo             <- series metadata (Emby NFO reader)
    ├── poster.jpg / fanart.jpg   <- channel art
    └── Season 01/
        ├── Home RenoVision DIY S01E684 - Title [VIDEOID].mp4
        ├── Home RenoVision DIY S01E684 - Title [VIDEOID].nfo
        ├── Home RenoVision DIY S01E684 - Title [VIDEOID].info.json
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

Each run does three things:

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

The channel has 684 unique uploads; 682 are downloadable (~100 GB at 480p —
the videos tab lists a couple of duplicates, and 2 videos are members-only).
Expect several hours for the first run.

## Emby setup (separate group from Movies / TV)

1. **Emby Dashboard → Media Libraries → Add Media Library**
2. Content type: **TV Shows** — this gives the series/season/episode UI in its
   own library, independent of your Movies and existing TV libraries.
   (Alternative: *Home Videos* if you prefer a plain video list.)
3. Folder: `/media/emby/youtube` (the container sees this exact path via its
   existing `/media/emby` mount)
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
  (⚠ ~500–700 GB — does **not** fit in the current free space of 253 GB)
- Remove the subtitle lines if you don't want captions.

## Notes

- Episode numbers follow upload order; for strict chronological browsing in
  Emby, sort a season by **Premiere date** (the NFO "aired" dates are exact).
- Deleted/privated videos leave a gap in the numbering; members-only videos
  are skipped (they need account cookies to download).
- Warnings about a missing JavaScript runtime / "n challenge" are expected:
  they only affect exotic format variants, not the 480p h264 downloads.
- If downloads fail with a "sign in to confirm you're not a bot" error,
  add `--cookies-from-browser firefox` (or chrome etc.) to `yt-dlp.conf`.
- To pick up yt-dlp fixes after a while: `.venv/bin/pip install -U "yt-dlp[default]"`
