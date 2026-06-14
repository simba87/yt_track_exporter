# yte - YouTube Video Info CLI

A small [Click](https://click.palletsprojects.com/)-powered CLI that extracts
title, duration, and time codes from a YouTube video, and can optionally split
and download the video into per-chapter clips. Rendered with
[Rich](https://rich.readthedocs.io/) tables, panels, and progress bars.

## Installation

```bash
pip install -e .
```

Or with [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run yte --help
```

`yte timecodes --download` requires `ffmpeg` to be installed and available on
your `PATH` (used by yt-dlp for audio extraction and video merging).

## Usage

```bash
yte info <youtube_url>                # title, duration, and time codes (table)
yte info <url1> <url2>                # same, for two videos in sequence
yte info "<url1>,<url2>"              # same, comma-separated
yte timecodes <youtube_url>           # only the time codes
yte timecodes <url1>,<url2> \
  --download --download-type audio --download-dir ./out
yte --help
yte info --help
```

### `yte info` options

| Option              | Description                                      |
| ------------------- | ------------------------------------------------ |
| `--max N`           | Maximum number of time codes to show (1–100).    |
| `--no-url` / `--url`| Show or hide the video URL (default: show).      |
| `-h`, `--help`      | Show help.                                       |

### `yte timecodes` options

| Option                              | Description                                                                 |
| ----------------------------------- | --------------------------------------------------------------------------- |
| `-o PATH`, `--output PATH`          | Write time codes to a file.                                                 |
| `--format plain\|csv\|md`           | Output format (default: `plain`).                                           |
| `--no-download` / `--download`      | Whether to also download the clips (default: `--no-download`).              |
| `--download-dir PATH`               | Directory to save downloads into. Created if missing. Default: CWD.        |
| `--download-type audio\|video`      | Download only the audio track or the full video (default: `video`).         |
| `--audio-format mp3\|m4a\|opus\|wav\|flac` | Audio container/codec (default: `mp3`).                              |
| `--audio-quality K`                 | Audio bitrate in kbps (default: `192`).                                     |
| `--video-format mp4\|mkv\|webm`     | Video container (default: `mp4`).                                           |
| `--video-quality H`                 | Max video height in pixels (default: `720`).                                |
| `--download-list SPEC`              | Select which segments to download. SPEC is a list of 1-based indices as printed above, e.g. `1,2,5-7,10` (commas separate items, `-` denotes a closed range). Use with `--download`. |
| `-j`, `--parallel N`                | Maximum number of segments to download concurrently when the video is split into chapters. Defaults to a safe value based on CPU count (`min(3, cpu_count)`, capped at 3). `1` forces sequential downloads. |
| `--concurrent-fragments N`          | Number of HLS/DASH transport-stream fragments to download in parallel within a single segment (forwarded to yt-dlp's `concurrent_fragment_downloads`). Multiplies the per-segment chunk parallelism on top of `--parallel`. Off by default; only effective for manifest-based sources. |
| `-h`, `--help`                      | Show help.                                                                  |

### Multiple URLs

Both `info` and `timecodes` accept one or more URLs, either as separate
arguments or as a single comma-separated value. Whitespace around the
commas is tolerated. With more than one URL, each result is preceded by
a numbered header (e.g. `(1/3) https://…`) so output from different
videos stays clearly separated:

```bash
yte info "https://youtu.be/aaa,https://youtu.be/bbb"
yte timecodes URL1 URL2 URL3 --download --download-dir ./out
```

- `--output PATH` with multiple URLs writes one file per URL. An `_N`
  suffix is inserted before the file's extension (e.g. `times.csv` →
  `times_1.csv`, `times_2.csv`). With a single URL the original
  `PATH` is used unchanged.
- `--download-list SPEC` with multiple URLs is interpreted as a global
  list of segment indices applied to each video in turn. Indices that
  fall outside a particular video's range are skipped with a yellow
  warning (e.g. `Segment 5 skipped for <url>: video has only 4 time
  code(s).`) and the rest of the batch continues. With a single URL,
  out-of-range indices still raise an error as before.

#### Download behavior

- If the video has YouTube **chapters**, the video is split into per-chapter
  files using yt-dlp's start/end range support.
- If there are **no native chapters** but time codes are available (e.g. from
  subtitles), the video is split into N+1 segments:
  `[tc1:tc2], [tc2:tc3], ..., [tcN:end]`, named `CLIP_TITLE-Timecode_NN`.
- If neither chapters nor time codes exist, the full video is downloaded as a
  single file.
- File names use the form `CLIP_TITLE-Section` (or `CLIP_TITLE-Chapter_NN` for
  unnamed chapters). The video title is used as-is when there are no chapters.

## Example

```bash
yte info https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

Output (rendered in your terminal with colors and a rounded table border):

```
╭──────────────────────────────────────────────────────────────╮
│ Rick Astley - Never Gonna Give You Up (Official Music Video) │
╰──────────────────────────────────────────────────────────────╯
            Time codes (4)
╭────┬──────────┬──────────────┬───────────────────────────╮
│  # │   Time   │   Section    │            URL            │
├────┼──────────┼──────────────┼───────────────────────────┤
│  1 │ 00:00:00 │ Intro        │ https://...&t=0s          │
│  2 │ 00:01:00 │ Section 1    │ https://...&t=60s         │
│  3 │ 00:02:30 │ Section 2    │ https://...&t=150s        │
╰────┴──────────┴──────────────┴───────────────────────────╯
```

Export time codes as CSV:

```bash
yte timecodes https://www.youtube.com/watch?v=dQw4w9WgXcQ --format csv -o times.csv
```

Download the video split into chapter files (MP4, max 720p):

```bash
yte timecodes https://www.youtube.com/watch?v=dQw4w9WgXcQ --download --download-dir ./clips
```

Download only the audio track as MP3 (192 kbps):

```bash
yte timecodes https://www.youtube.com/watch?v=dQw4w9WgXcQ \
  --download --download-type audio --audio-format mp3 --audio-quality 192 \
  --download-dir ./audio
```

Download only a selection of segments (1, 2, 5, 6, 7, and 10):

```bash
yte timecodes https://www.youtube.com/watch?v=dQw4w9WgXcQ \
  --download --download-list 1,2,5-7,10 --download-dir ./clips
```

Download the chapters in parallel with up to 4 concurrent segments:

```bash
yte timecodes https://www.youtube.com/watch?v=dQw4w9WgXcQ \
  --download --parallel 4 --download-dir ./clips
```

Combine segment-level and HLS/DASH fragment-level parallelism (4
segments × 8 fragments = up to 32 concurrent connections):

```bash
yte timecodes https://www.youtube.com/watch?v=dQw4w9WgXcQ \
  --download --parallel 4 --concurrent-fragments 8 --download-dir ./clips
```

Process several videos in one invocation and download only the audio
of each as MP3 into `./out`:

```bash
yte timecodes "https://youtu.be/aaa,https://youtu.be/bbb" \
  --download --download-type audio --download-dir ./out
```

The time codes are printed first, then a live progress bar (powered by
[Rich](https://rich.readthedocs.io/)) shows the download status for each
segment. When the video is split into chapters, segments are downloaded
concurrently (subject to the `--parallel` cap) and the re-encode step
runs in the same worker, so the per-segment `.part` byte counter and
transfer speed reflect what is actually being processed. `--concurrent-fragments`
further multiplies the per-segment transport-stream chunk parallelism
for HLS/DASH sources and is off by default.

## Features

- Built on [Click](https://click.palletsprojects.com/) — proper command groups,
  `--help`, automatic completion, and conventional options.
- Rich-rendered panels, tables, and colored output.
- Extracts time codes from YouTube chapters (up to 20 by default).
- Falls back to subtitle timestamps when chapters are not available.
- Handles CJK characters in titles via Rich's width-aware rendering.
- Optional `--download` mode: split the video by chapters into separate files
  (or download the full clip when no chapters exist), with live progress bars.

## Development

This project uses [uv](https://docs.astral.sh/uv/) for dependency management
and [Hatchling](https://hatch.pypa.io/) as the build backend.

### Getting the source

```bash
git clone <repo-url>
cd yt_track_exporter
```

### Syncing dependencies

`uv sync` reads `pyproject.toml` and installs the project in editable mode
into `.venv/`, along with the declared runtime dependencies
(`yt-dlp`, `click`, `rich`).

```bash
uv sync
```

### Running the CLI

```bash
uv run yte --help
uv run yte info <youtube_url>
uv run yte timecodes <youtube_url> --download --download-dir ./out
```

### Running tests

```bash
uv run pytest
```

### Project layout

```
src/yte/
├── __init__.py
├── cli.py            # Click group + info / timecodes commands + handle_errors
├── console.py        # console, stderr_console, format_duration, MAX_TIMECODES, DEFAULT_*
├── errors.py         # YtDlpError, NoTimeCodesError, DownloadError
├── info.py           # fetch_info, extract_time_codes, _get_chapter_segments
├── selection.py      # parse_selection
├── formatting.py     # _sanitize_filename, _humanize_bytes, _format_timecodes
├── render.py         # render_info, render_timecodes_table
└── download/
    ├── __init__.py
    ├── options.py    # _build_ydl_options, _resolve_saved_file, _part_path_for
    ├── progress.py   # _progress_hook_for, _part_size_poller
    └── segments.py   # _download_segments
```

Module responsibilities:

- **`cli.py`** — entry point declared in `pyproject.toml` (`yte = "yte.cli:cli"`).
  Defines the `info` and `timecodes` commands and the `handle_errors`
  decorator that maps typed submodule exceptions to formatted CLI output
  and a non-zero exit code.
- **`console.py`** — Rich console singletons, format/length constants used as
  Click option defaults, and `format_duration`.
- **`info.py`** — yt-dlp interaction: `fetch_info` raises `YtDlpError`; time
  codes are extracted from native chapters or, as a fallback, parsed from
  VTT subtitles.
- **`selection.py`** — `parse_selection(spec, total)` turns a
  comma/range `SPEC` into a sorted, de-duplicated list of 1-based indices.
- **`formatting.py`** — pure helpers for filenames, byte sizes, and
  time-code text output (`plain` / `csv` / `md`).
- **`render.py`** — Rich renderers for the `info` command.
- **`errors.py`** — `YtDlpError`, `NoTimeCodesError`, and `DownloadError`
  (carrying `failures` count and `partial_saved` file list). Submodules
  raise these; `cli.py` translates them to user-facing output.
- **`download/options.py`** — builds yt-dlp option dicts and resolves
  the path of the file yt-dlp/ffmpeg actually wrote.
- **`download/progress.py`** — Rich progress hooks and a background
  `.part`-size poller used to drive live progress for the
  ffmpeg-pipe / `download_ranges` path.
- **`download/segments.py`** — `_download_segments` is the single
  yt-dlp / threading / urllib consumer; it splits a video into chapter
  files (or downloads the full clip) and raises `DownloadError` on
  partial / total failure.

Tests live in `tests/` and currently cover `parse_selection` only.
`pyproject.toml` declares the entry point, dependencies, and Python
version requirement (`>=3.11`); no other config files are required.

