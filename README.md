# yte - YouTube Video Info CLI

A small [Click](https://click.palletsprojects.com/)-powered CLI that extracts
title, duration, and time codes from a YouTube video, rendered with
[Rich](https://rich.readthedocs.io/) tables and panels.

## Installation

```bash
pip install -e .
```

## Usage

```bash
yte info <youtube_url>            # title, duration, and time codes (table)
yte timecodes <youtube_url>       # only the time codes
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

| Option                  | Description                                    |
| ----------------------- | ---------------------------------------------- |
| `-o PATH`, `--output PATH` | Write time codes to a file.                |
| `--format plain\|csv\|md`   | Output format (default: `plain`).         |
| `-h`, `--help`          | Show help.                                     |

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

## Features

- Built on [Click](https://click.palletsprojects.com/) — proper command groups,
  `--help`, automatic completion, and conventional options.
- Rich-rendered panels, tables, and colored output.
- Extracts time codes from YouTube chapters (up to 20 by default).
- Falls back to subtitle timestamps when chapters are not available.
- Handles CJK characters in titles via Rich's width-aware rendering.
