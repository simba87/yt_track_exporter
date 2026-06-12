# Plan: YouTube Video Info CLI Utility (`yte`)

## Goal
Create a console utility `yte` that extracts and displays metadata from YouTube videos.

## Tech Stack
- **Language**: Python 3.11+
- **Package Manager**: `uv`
- **YouTube Backend**: `yt-dlp` (standard tool for YouTube extraction)
- **CLI Framework**: `click` or built-in `argparse`

## Implementation Steps

### 1. Project Setup
```bash
uv init --name yte
```

### 2. Dependencies (pyproject.toml)
- `yt-dlp` - video extraction
- `click` - CLI framework

### 3. Project Structure
```
yt_track_exporter/
├── src/
│   └── yte/
│       ├── __init__.py
│       └── main.py        # CLI entry point
├── pyproject.toml
└── README.md
```

### 4. CLI Interface (`src/yte/main.py`)
```python
@click.command()
@click.argument("url")
def cli(url):
    """Extract YouTube video information."""
    # Use yt-dlp to extract metadata
    # Output: Title, URL, Duration, Time codes
```

### 5. Output Format
```
Title: <video title>
URL: <video url>
Duration: <duration in HH:MM:SS>
Time codes: <list of timestamps if available>
```

### 6. Build & Install
- Install in editable mode: `uv pip install -e .`
- Entry point configured in pyproject.toml: `yte = yte.main:cli`

## Alternative Approaches
- Use `pytube` instead of `yt-dlp` - less reliable for extracting metadata
- Use `youtube-dl` directly - older, less maintained

## Time Codes Note
Time codes are extracted from subtitles/captions if available. If no captions exist, output "No time codes available".
