# yte - YouTube Video Info CLI

A small [Click](https://click.palletsprojects.com/)-powered CLI that extracts
title, duration, and time codes from a YouTube video, and can optionally split
and download the video into per-chapter clips. Rendered with
[Rich](https://rich.readthedocs.io/) tables, panels, and progress bars.

## Installation

```bash
pip install -e .
```

`yte timecodes --download` requires `ffmpeg` to be installed and available on
your `PATH` (used by yt-dlp for audio extraction and video merging).

## Usage

```bash
yte info <youtube_url>               # title, duration, and time codes (table)
yte timecodes <youtube_url>          # only the time codes
yte timecodes <youtube_url> --download --download-type audio --download-dir ./out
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
| `-h`, `--help`                      | Show help.                                                                  |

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

The time codes are printed first, then a live progress bar (powered by
[Rich](https://rich.readthedocs.io/)) shows the download status for each
segment.

## Features

- Built on [Click](https://click.palletsprojects.com/) — proper command groups,
  `--help`, automatic completion, and conventional options.
- Rich-rendered panels, tables, and colored output.
- Extracts time codes from YouTube chapters (up to 20 by default).
- Falls back to subtitle timestamps when chapters are not available.
- Handles CJK characters in titles via Rich's width-aware rendering.
- Optional `--download` mode: split the video by chapters into separate files
  (or download the full clip when no chapters exist), with live progress bars.

