# yte - YouTube Video Info CLI

CLI utility to extract YouTube video information including title, duration, and time codes from chapters or subtitles.

## Installation

```bash
pip install -e .
```

## Usage

```bash
yte <youtube_url>
```

## Example

```bash
yte https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

Output:

```
Title: Video Title
URL: https://www.youtube.com/watch?v=dQw4w9WgXcQ
Duration: 00:03:30
Time codes:
    00:00:00 - Intro [https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=0s]
    00:01:00 - Section 1 [https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=60s]
    00:02:30 - Section 2 [https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=150s]
```

## Features

- Extracts video title, URL, and duration
- Extracts time codes from YouTube chapters (up to 20)
- Falls back to subtitle timestamps if no chapters available
- Handles CJK characters in titles (proper visual width calculation)